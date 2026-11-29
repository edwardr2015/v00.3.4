"""Live trader: real orders on Polymarket US.

2.6.7 AUTONOMY: by default real money follows AUTO: the best PROVEN paper path (paths.py: 30+ live paper
trades and profit per $1 above zero after a safety margin). If that path stops qualifying it is dropped at
once; if none qualifies the bot sits out. The owner can also pin it to the Selective rule or the Adaptive
account. Going LIVE starts the real-money counters at zero and reads the actual Polymarket balance: the bot
trades only with that balance plus its own winnings, never with money added later.

Owner's rules (built in, not settings):
  * Bankroll $50 that the bot tracks itself; $3 per trade; it never adds money and never spends
    below $0. It also checks the exchange's buying power before every order.
  * One open position at a time, at most 40 trades a day, stops for the day after -$10.
  * Reversal exit, like the Selective rule on paper: when the paper Selective trade is sold because
    the model flipped sides, the live position is sold too (once, at no worse than one tick below
    the bid). Otherwise it is held to the end.
  * An order is sent ONCE. The SDK has no idempotency key, so an error is never retried: the trader
    switches itself OFF and waits for the owner.
  * Modes: OFF (default) -> PREVIEW (asks the exchange to check each order, sends nothing) -> LIVE.
    The mode lives in data/timing/live-mode and can only be changed from this computer.
  * Keys live in data/timing/live-keys.json (permission 600), written by scripts/setup_live.py.
    They are never printed, logged or sent anywhere except Polymarket.
"""
import asyncio
import datetime as dt
import json
import logging
import math
import os
import time
from pathlib import Path

log = logging.getLogger(__name__)

BANKROLL, STAKE, MAX_PRICE = 50.0, 1.0, .90   # 2.6.17: $1 per real trade
MAX_TRADES_PER_DAY, DAILY_LOSS_LIMIT = 40, 10.0
LOSS_STREAK, COOL_OFF = 5, 1800   # 2.6.12b: after 5 real losses in a row, sit out 30 min (3-loss/1-hour pause cost $16 of $69 on the followed path)
MIN_SECONDS_LEFT, MAX_BOOK_AGE = 30, 3.0
FEE_RATE = .11
EXTRA_CENTS = 3          # 2.6.11: most a buy may pay above the quoted ask (still never above 90c)
FRESH_MAX_AGE = 2.0      # 2.6.12: a real order is priced from a quote fetched right before it; skip if that took > 2 s


def folder(store):
    return Path(store.path).parent


def mode(store):
    try:
        value = (folder(store) / "live-mode").read_text().strip().upper()
    except OSError:
        return "OFF"
    return value if value in ("OFF", "PREVIEW", "LIVE") else "OFF"


def set_mode(store, value, reason):
    value = value.upper()
    if value not in ("OFF", "PREVIEW", "LIVE"):
        raise ValueError("Use off, preview or live")
    if value != "OFF" and not keys(store):
        raise ValueError("Run the key setup first (scripts/setup_live.py)")
    if value == "LIVE" and convention(store) is None:
        raise ValueError("Run the test order step first so the DOWN price convention is confirmed")
    if value == "LIVE" and mode(store) != "LIVE":
        store.put("live_start", dict(time=time.time(), balance=None, seen=None))   # counters start at zero
    path = folder(store) / "live-mode"
    path.write_text(value)
    os.chmod(path, 0o600)
    with store.connect() as db:
        initialize(db)
        db.execute("INSERT INTO live_events(time,kind,detail) VALUES (?,?,?)", (time.time(), "MODE", f"{value}: {reason}"))
    return value


FOLLOWS = ("auto", "selective", "adaptive")
BANKROLL_CAP = 50.0          # 2.6.8: at most $50 of the account is ever at risk (owner's plan)
FADE_TRADES = 50             # 2.6.8: a pinned path whose last 50 paper trades lose money is paused


def follows(store):
    """Which paper path real money copies: 'auto' (best proven path, default), 'selective' or 'adaptive'."""
    try:
        value = (folder(store) / "live-follows").read_text().strip().lower()
    except OSError:
        return "auto"
    return value if value in FOLLOWS else "auto"


def set_follows(store, value):
    value = str(value).strip().lower()
    if value not in FOLLOWS:
        raise ValueError("Real money can follow 'auto', 'selective' or 'adaptive'.")
    folder(store).mkdir(mode=0o700, exist_ok=True)
    (folder(store) / "live-follows").write_text(value)
    return value


def follows_name(folder_path):
    """Report helper (no store): what real money follows, from the data folder."""
    try:
        value = (folder_path / "timing" / "live-follows").read_text().strip().lower()
    except OSError:
        try:
            value = (folder_path / "live-follows").read_text().strip().lower()
        except OSError:
            value = "auto"
    return {"adaptive": "Adaptive account", "selective": "Selective rule (2.1)",
            "auto": "AUTO: best proven path"}.get(value, "AUTO: best proven path")


def _followed_key(store, db):
    """The paper path to copy now: a paths.py key, 'adaptive', or None (sit out)."""
    from . import paths
    f = follows(store)
    if f in ("selective", "adaptive"):
        if faded(db, f):
            chosen = paths.choose(db)             # pinned path is losing lately: fall back to AUTO
            return chosen["key"] if chosen else None
        return f
    chosen = paths.choose(db)
    return chosen["key"] if chosen else None


def faded(db, key):
    """True when the pinned path's last FADE_TRADES settled paper trades lost money overall."""
    rows = [r for r in _path_rows(db, key) if r[6] is not None and r[4]]
    rows.sort(key=lambda r: r[3] or 0)
    last = rows[-FADE_TRADES:]
    return len(last) >= FADE_TRADES and sum(r[6] / r[4] for r in last) < 0


def _path_rows(db, key):
    from . import paths
    if key == "adaptive":
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='fast_trades'").fetchone():
            return []
        return db.execute("SELECT slug, side, end, time, cost, status, pnl FROM fast_trades WHERE rule='adaptive'").fetchall()
    return paths.rows(db, key)


def start_info(db):
    """Real-money session: when it went LIVE and the actual Polymarket balance at that moment."""
    row = db.execute("SELECT payload FROM state WHERE key='live_start'").fetchone() \
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='state'").fetchone() else None
    return json.loads(row[0]) if row else None


def keys(store):
    try:
        data = json.loads((folder(store) / "live-keys.json").read_text())
        return data if data.get("key_id") and data.get("secret_key") else None
    except (OSError, ValueError):
        return None


def convention(store):
    """How the exchange reads the price of a DOWN (short) order: 'down' or 'up'. Set by the test step."""
    try:
        value = json.loads((folder(store) / "live-convention.json").read_text()).get("short_price")
    except (OSError, ValueError):
        return None
    return value if value in ("down", "up") else None


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS live_orders (
            slug TEXT PRIMARY KEY, time REAL NOT NULL, mode TEXT NOT NULL, side TEXT NOT NULL,
            limit_price REAL NOT NULL, quantity REAL NOT NULL, request TEXT NOT NULL, response TEXT,
            state TEXT NOT NULL, filled REAL, avg_price REAL, cost REAL, fees REAL, outcome TEXT, pnl REAL,
            end REAL NOT NULL, exit_state TEXT, exit_request TEXT, exit_response TEXT, exit_filled REAL,
            exit_proceeds REAL, exit_fees REAL);
        CREATE TABLE IF NOT EXISTS live_events (id INTEGER PRIMARY KEY, time REAL NOT NULL, kind TEXT NOT NULL,
            detail TEXT NOT NULL);""")
    cols = [r[1] for r in db.execute("PRAGMA table_info(live_orders)")]
    if "path" not in cols:
        db.execute("ALTER TABLE live_orders ADD COLUMN path TEXT")
    if "checked" not in cols:
        db.execute("ALTER TABLE live_orders ADD COLUMN checked REAL")
    if "book" not in cols:
        db.execute("ALTER TABLE live_orders ADD COLUMN book TEXT")   # 2.6.12: the fresh quote each order was priced from


def _day(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).date().isoformat()


def ledger(db, now=None):
    """Real money since going LIVE. Bankroll = the actual Polymarket balance read at go-live (else $50);
    cash = that + the bot's own results. Money added to the account later is never counted."""
    now = time.time() if now is None else now
    start = start_info(db)
    since = start["time"] if start else 0
    rows = db.execute("SELECT * FROM live_orders WHERE mode='LIVE' AND time>=? ORDER BY time", (since,)).fetchall()
    settled = [r for r in rows if r["pnl"] is not None]
    open_cost = sum((r["cost"] or 0) + (r["fees"] or 0) for r in rows if r["pnl"] is None and (r["filled"] or 0) > 0)
    pnl = sum(r["pnl"] for r in settled)
    # daily brakes count the whole day, so switching LIVE off and on never resets them
    today = [r for r in db.execute("SELECT * FROM live_orders WHERE mode='LIVE' AND time>=?", (now - 86400,)).fetchall()
             if _day(r["time"]) == _day(now) and (r["filled"] or 0) > 0]
    bankroll = min(BANKROLL_CAP, start["balance"]) if start and start.get("balance") is not None else BANKROLL
    streak = 0
    for r in reversed(settled):
        if r["pnl"] > 0:
            streak += 1
        else:
            break
    return dict(cash=bankroll + pnl - open_cost, pnl=pnl, trades=len(settled), bankroll=bankroll,
                since=since or None, exchange_balance=(start or {}).get("seen"), win_streak=streak,
                wins=sum(r["pnl"] > 0 for r in settled), losses=sum(r["pnl"] <= 0 for r in settled),
                open=sum(1 for r in rows if r["pnl"] is None and (r["filled"] or 0) > 0),
                today_trades=len(today), today_pnl=sum(r["pnl"] or 0 for r in today))


def plan(db, store_book, slug, side, now, end):
    """The exact order the trader would send, or (None, reason). Pure, testable."""
    book = store_book or {}
    if book.get("slug") != slug or not book.get("bids") or not book.get("asks"):
        return None, "NO_BOOK"
    if end - now < MIN_SECONDS_LEFT:
        return None, "TOO_LATE"
    up_bid, up_ask = book["bids"][0]["price"], book["asks"][0]["price"]
    price = up_ask if side == "UP" else round(1 - up_bid, 4)
    # 2.6.11: up to EXTRA_CENTS above the quote. With 1c, about 9 in 10 real orders missed because
    # the ask moved before the order arrived; the followed path earns ~+26c per $1 on paper.
    limit = round(min(MAX_PRICE, price + EXTRA_CENTS / 100), 2)
    if price > MAX_PRICE:
        return None, "PRICE_ABOVE_90C"
    qty = math.floor(STAKE / (limit * (1 + FEE_RATE * (1 - limit))) * 100) / 100
    if qty <= 0:
        return None, "TOO_SMALL"
    return dict(side=side, price=price, limit=limit, quantity=qty,
                max_cost=round(qty * limit * (1 + FEE_RATE * (1 - limit)), 4)), None


def request_for(slug, order, short_convention):
    intent = "ORDER_INTENT_BUY_LONG" if order["side"] == "UP" else "ORDER_INTENT_BUY_SHORT"
    price = order["limit"] if order["side"] == "UP" or short_convention == "down" else round(1 - order["limit"], 2)
    return dict(marketSlug=slug, intent=intent, type="ORDER_TYPE_LIMIT",
                price=dict(value=f"{price:.2f}", currency="USD"), quantity=order["quantity"],
                tif="TIME_IN_FORCE_IMMEDIATE_OR_CANCEL", manualOrderIndicator="MANUAL_ORDER_INDICATOR_AUTOMATIC",
                synchronousExecution=True)


def sell_plan(store_book, slug, side, quantity):
    """Exit order for the shares we own: limit one tick below the current bid for that side."""
    book = store_book or {}
    if book.get("slug") != slug or not book.get("bids") or not book.get("asks"):
        return None, "NO_BOOK"
    up_bid, up_ask = book["bids"][0]["price"], book["asks"][0]["price"]
    bid = up_bid if side == "UP" else round(1 - up_ask, 4)
    limit = round(max(.01, bid - .01), 2)
    return dict(side=side, price=bid, limit=limit, quantity=quantity), None


def sell_request_for(slug, order, short_convention):
    intent = "ORDER_INTENT_SELL_LONG" if order["side"] == "UP" else "ORDER_INTENT_SELL_SHORT"
    price = order["limit"] if order["side"] == "UP" or short_convention == "down" else round(1 - order["limit"], 2)
    return dict(marketSlug=slug, intent=intent, type="ORDER_TYPE_LIMIT",
                price=dict(value=f"{price:.2f}", currency="USD"), quantity=order["quantity"],
                tif="TIME_IN_FORCE_IMMEDIATE_OR_CANCEL", manualOrderIndicator="MANUAL_ORDER_INDICATOR_AUTOMATIC",
                synchronousExecution=True)


def _num(x):
    if isinstance(x, dict):
        x = x.get("value")
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def read_fill(response):
    """Filled quantity, average price and fees from a create-order response."""
    filled = cost = fees = 0.0
    for e in (response or {}).get("executions", []) or []:
        q, p = _num(e.get("lastShares")), _num(e.get("lastPx"))
        if q and p and e.get("type") in ("EXECUTION_TYPE_FILL", "EXECUTION_TYPE_PARTIAL_FILL"):
            filled += q
            cost += q * p
            fees += _num(e.get("commissionNotionalCollected")) or 0.0
    return filled, (cost / filled if filled else None), cost, fees


def _power(balances):
    return min((_num(b.get("buyingPower")) or 0) for b in balances.get("balances", [{}])) if balances.get("balances") else 0


CONFIRM_WAIT = 1.5


def side_fill(side, filled, avg, short_convention):
    """2.6.11: Polymarket quotes every price in UP (long) terms when short_convention is 'up', DOWN
    fills included. Return the price really paid per DOWN share and the real cost. (2.6.10 and
    earlier stored the UP-terms price, so DOWN trades looked cheaper and the brakes counted too little.)"""
    if not filled or avg is None:
        return avg, (filled or 0.0) * (avg or 0.0)
    if side == "DOWN" and short_convention == "up":
        avg = 1 - avg
    return avg, filled * avg


def confirm_fill(client, response, wait=None):
    """2.6.9b: the create-order reply can arrive before the fill is reported. Ask Polymarket for the order
    itself and trust its filled quantity, average price and fees (falling back to the reply)."""
    filled, avg, cost, fees = read_fill(response)
    order_id = (response or {}).get("id")
    if not order_id:
        return filled, avg, cost, fees
    time.sleep(CONFIRM_WAIT if wait is None else wait)
    try:
        o = (client.orders.retrieve(order_id) or {}).get("order", {})
    except Exception:  # noqa: BLE001 - keep what the reply said
        return filled, avg, cost, fees
    q = _num(o.get("cumQuantity")) or 0.0
    if q > filled:
        a = _num((o.get("avgPx") or {}).get("value") if isinstance(o.get("avgPx"), dict) else o.get("avgPx")) or avg
        f = o.get("commissionNotionalTotalCollected")
        f = _num(f.get("value") if isinstance(f, dict) else f) or fees
        return q, a, q * (a or 0), f
    return filled, avg, cost, fees


def fix_down_records(db, short_convention, now=None):
    """2.6.11, once per order: correct DOWN fills that 2.6.10 and earlier stored at the UP-terms price.

    A record is in UP terms when its average price sits next to the price that was SENT (1 - limit)
    rather than next to the DOWN limit. Cost and settled P&L are recomputed the same way _settle does.
    Ambiguous cases (limit near 50c) are left alone. Returns the slugs corrected."""
    if short_convention != "up":
        return []
    now = time.time() if now is None else now
    fixed = []
    for r in db.execute("""SELECT * FROM live_orders WHERE mode='LIVE' AND side='DOWN' AND filled>0
            AND avg_price IS NOT NULL""").fetchall():
        try:
            sent = float(json.loads(r["request"])["price"]["value"])
        except (TypeError, ValueError, KeyError):
            continue
        limit, avg = r["limit_price"], r["avg_price"]
        if abs(sent - limit) < .04 or abs(avg - sent) >= abs(avg - limit):
            continue
        avg = 1 - avg
        cost = r["filled"] * avg
        pnl = r["pnl"]
        if pnl is not None and r["outcome"]:
            held = r["filled"] - (r["exit_filled"] or 0)
            payout = held if r["side"] == r["outcome"] else 0.0
            pnl = round(payout + (r["exit_proceeds"] or 0) - (r["exit_fees"] or 0) - cost - (r["fees"] or 0), 6)
        db.execute("UPDATE live_orders SET avg_price=?, cost=?, pnl=? WHERE slug=?", (avg, cost, pnl, r["slug"]))
        db.execute("INSERT INTO live_events(time,kind,detail) VALUES (?,?,?)", (now, "CORRECTED",
                   f"{r['slug']}: DOWN price {avg:.2f} (was stored as {1 - avg:.2f}); cost ${cost:.2f}"))
        fixed.append(r["slug"])
    return fixed


MOVES_REFRESH, MOVES_PAGES = 600, 5
_MOVE_SIGN = {"ACTIVITY_TYPE_ACCOUNT_DEPOSIT": 1, "ACTIVITY_TYPE_REFERRAL_BONUS": 1, "ACTIVITY_TYPE_ACCOUNT_WITHDRAWAL": -1}


def _activity_time(a):
    for path in (("accountBalanceChange", "updateTime"), ("trade", "aggressorExecution", "transactTime"),
                 ("trade", "createTime"), ("positionResolution", "beforePosition", "updateTime")):
        x = a
        for p in path:
            x = x.get(p) if isinstance(x, dict) else None
        if x:
            try:
                return dt.datetime.fromisoformat(str(x)[:19]).replace(tzinfo=dt.timezone.utc).timestamp()
            except ValueError:
                return None
    return None


def cash_moves(activities, since):
    """Deposits, bonuses and withdrawals completed since `since` (from Polymarket activities)."""
    total = 0.0
    for a in activities:
        sign = _MOVE_SIGN.get(a.get("type"))
        ch = a.get("accountBalanceChange") or {}
        t = _activity_time(a)
        if sign and t is not None and t >= since and ch.get("status", "").endswith("COMPLETED"):
            total += sign * (_num(ch.get("amount")) or 0.0)
    return total


def balance_breakdown(store, db):
    """2.6.11: make real-money P&L add up to the Polymarket balance.

    balance now - balance at go-live = bot settled P&L - bot money in open trades
                                       + deposits/bonuses - withdrawals + everything else
    'Everything else' is what the bot did not do: your own trades on the account, test trades and
    positions not yet settled. Shown so the numbers always reconcile."""
    start = store.get("live_start", None) or {}
    if start.get("balance") is None or start.get("seen") is None:
        return None
    l = ledger(db)
    open_cost = l["bankroll"] + l["pnl"] - l["cash"]
    moves = (store.get("live_cash_moves", None) or {}).get("total", 0.0)
    change = start["seen"] - start["balance"]
    other = change - l["pnl"] + open_cost - moves
    return dict(start=start["balance"], now=start["seen"], change=change, bot=l["pnl"], bot_open=open_cost,
                deposits_bonuses=moves, other=other,
                checked=(store.get("live_cash_moves", None) or {}).get("checked"))


def cooling_off(db, now):
    """2.6.11 brake (2.6.12b: 5 losses, 30 min): seconds left in the pause after LOSS_STREAK real losses in a row (else 0)."""
    rows = db.execute("""SELECT pnl, end FROM live_orders WHERE mode='LIVE' AND pnl IS NOT NULL
        ORDER BY end DESC LIMIT ?""", (LOSS_STREAK,)).fetchall()
    if len(rows) < LOSS_STREAK or any(r["pnl"] > 0 for r in rows):
        return 0
    left = rows[0]["end"] + COOL_OFF - now
    return max(0, left)


STATE_WORDS = {"FILLED": "PLAYING", "SETTLED": "PLAYED", "SENDING": "SENDING ORDER", "SENT": "SENDING ORDER",
               "NOT_FILLED": "TRIED, NOT FILLED", "PREVIEWED": "PREVIEW ONLY (no money)", "ERROR": "ORDER ERROR"}


def fill_stats(db, limit=50):
    """2.6.16: real orders priced from a fresh quote: how many filled, and how far the quoted price was from
    what we were willing to pay (room) - to check whether 3c is enough."""
    rows = db.execute("""SELECT state, side, limit_price, book, filled FROM live_orders WHERE mode='LIVE' AND book IS NOT NULL
        AND state NOT LIKE 'SKIPPED%' ORDER BY time DESC LIMIT ?""", (limit,)).fetchall() \
        if "book" in [r[1] for r in db.execute("PRAGMA table_info(live_orders)")] else []
    tried = len(rows)
    filled = sum(1 for r in rows if (r["filled"] or 0) > 0)
    took = []
    for r in rows:
        try:
            took.append(json.loads(r["book"]).get("took") or 0)
        except (TypeError, ValueError):
            pass
    return dict(tried=tried, filled=filled, rate=(filled / tried) if tried else None,
                quote_seconds=(sorted(took)[len(took) // 2] if took else None))


def now_card(store, db, now=None):
    """2.6.11: one plain answer to 'is real money in this round, and what is it doing?'"""
    now = time.time() if now is None else now
    initialize(db)
    m = mode(store)
    market = db.execute("SELECT payload FROM state WHERE key='market'").fetchone()
    slug = json.loads(market[0]).get("slug") if market else None
    row = db.execute("SELECT * FROM live_orders WHERE slug=?", (slug,)).fetchone() if slug else None
    l = ledger(db, now)
    key = _followed_key(store, db)
    if m == "OFF":
        status, detail = "OFF", "Real money is switched off. Paper keeps learning."
    elif row is None:
        status = "WAITING"
        detail = "No proven path to follow: sitting out" if key is None else \
            f"Waiting for {key.replace('_', ' ')} to pick a side this round"
    elif row["state"].startswith("SKIPPED:"):
        status = "SKIPPING"
        detail = "Skipped: " + row["state"][8:].replace("_", " ").replace("/", ", ").lower()
    else:
        status = STATE_WORDS.get(row["state"], row["state"])
        price = row["avg_price"] or row["limit_price"]
        detail = f"{row['side']} · {row['filled'] or 0:g} shares · {price * 100:.0f}¢" if row["filled"] else \
            f"{row['side']} up to {row['limit_price'] * 100:.0f}¢"
        if row["pnl"] is not None:
            detail += f" · {'won' if row['pnl'] > 0 else 'lost'} ${abs(row['pnl']):.2f}"
    cool = cooling_off(db, now)
    return dict(mode=m, status=status, detail=detail, round=slug, follows=follows(store), path=key,
                cash=l["cash"], today_pnl=l["today_pnl"], today_trades=l["today_trades"],
                pnl=l["pnl"], trades=l["trades"], wins=l["wins"], losses=l["losses"],
                account=(store.get("live_start", None) or {}).get("seen"),
                cooling_minutes=round(cool / 60) if cool else 0, breakdown=balance_breakdown(store, db),
                fills=fill_stats(db),
                brakes=f"${STAKE:.0f} a trade · stops at -${DAILY_LOSS_LIMIT:.0f} a day · {COOL_OFF // 60}-min pause after {LOSS_STREAK} losses in a row")


def fetch_quote(slug, timeout=2.0):
    """2.6.12b: best UP bid/ask straight from Polymarket's public gateway, bypassing its CDN cache
    (unique tag + no-cache). Tries the quick quote, then the order book."""
    import httpx
    headers = {"Cache-Control": "no-cache", "Pragma": "no-cache"}
    base = "https://gateway.polymarket.us/v1/markets/" + slug

    def px(v):
        return _num(v.get("value") if isinstance(v, dict) else v)
    t0 = time.time()
    try:
        r = httpx.get(base + "/bbo", params=dict(fresh=int(time.time() * 1000)), headers=headers, timeout=timeout)
        r.raise_for_status()
        md = r.json().get("marketData", {})
        bid, ask = px(md.get("bestBid")), px(md.get("bestAsk"))
        if bid and ask:
            return dict(bid=bid, ask=ask, bid_size=md.get("bidDepth"), ask_size=md.get("askDepth"), source="bbo",
                        cache=r.headers.get("cf-cache-status"))
    except Exception:  # noqa: BLE001 - try the book
        pass
    left = max(.3, timeout - (time.time() - t0))
    r = httpx.get(base + "/book", params=dict(limit=5, fresh=int(time.time() * 1000)), headers=headers, timeout=left)
    r.raise_for_status()
    md = r.json().get("marketData", {})
    bids = [px(x.get("px")) for x in md.get("bids") or []]
    asks = [px(x.get("px")) for x in md.get("offers") or []]
    return dict(bid=max((x for x in bids if x), default=None), ask=min((x for x in asks if x), default=None),
                source="book", cache=r.headers.get("cf-cache-status"))


QUOTE = fetch_quote


class LiveTrader:
    def __init__(self, store):
        self.store, self.task, self.client = store, None, None
        with store.connect() as db:
            initialize(db)

    def _client(self):
        if self.client is None:
            from polymarket_us import PolymarketUS
            k = keys(self.store)
            self.client = PolymarketUS(key_id=k["key_id"], secret_key=k["secret_key"], max_retries=0)
        return self.client

    def _event(self, kind, detail):
        with self.store.connect() as db:
            db.execute("INSERT INTO live_events(time,kind,detail) VALUES (?,?,?)", (time.time(), kind, detail[:500]))

    def _stop(self, why):
        set_mode(self.store, "OFF", why)
        self._event("STOPPED", why)
        log.warning("Live trader stopped: %s", why)

    async def step(self, now=None):
        current = mode(self.store)
        now = time.time() if now is None else now
        with self.store.connect() as db:
            self._settle(db)
            try:
                from . import simbook
                db.execute("SAVEPOINT simbook")
                simbook.step(db, self.store, now)      # background sim book: what real money would do
                from . import stopbook
                stopbook.step(db, now)                 # 2.6.16: hold vs stop-below-30c on the same entries
                db.execute("RELEASE simbook")
            except Exception:  # noqa: BLE001 - the sim book must never stop the real trader
                db.execute("ROLLBACK TO simbook")
                db.execute("RELEASE simbook")
                log.warning("Sim book step failed", exc_info=True)
            if current == "OFF":
                return
            book = json.loads(db.execute("SELECT payload FROM state WHERE key='book'").fetchone()[0]) \
                if db.execute("SELECT 1 FROM state WHERE key='book'").fetchone() else None
            checked = db.execute("SELECT payload FROM state WHERE key='health_market'").fetchone()
            checked = json.loads(checked[0]).get("checked") if checked else None
            initialize(db)
            exiting = None
            for o in db.execute("""SELECT * FROM live_orders WHERE filled>0 AND pnl IS NULL AND exit_state IS NULL
                    AND mode='LIVE'""").fetchall():
                if any(r[0] == o["slug"] and r[5] == "SOLD" for r in _path_rows(db, o["path"] or "selective")):
                    exiting = o                  # the paper path it copied sold: sell the real position too
                    break
        if exiting and current == "LIVE":
            await self._exit(exiting, book)
            return
        if current == "LIVE":
            await self._reconcile(now)
            start = self.store.get("live_start", None)
            if start is None or start.get("balance") is None:
                try:                             # go-live: the actual Polymarket balance becomes the bankroll
                    balances = await asyncio.to_thread(self._client().account.balances)
                    power = min((_num(b.get("buyingPower")) or 0) for b in balances.get("balances", [{}])) \
                        if balances.get("balances") else 0
                except Exception as exc:  # noqa: BLE001 - no balance, no trading
                    self._event("BALANCE_ERROR", f"{type(exc).__name__}: {str(exc)[:200]}")
                    return
                start = start or dict(time=now, balance=None, seen=None)
                start.update(balance=power, seen=power)
                self.store.put("live_start", start)
                self._event("SESSION", f"Real-money session starts at zero with the account balance ${power:.2f}")
        with self.store.connect() as db:
            key = _followed_key(self.store, db)
            if key is None:
                return                           # AUTO: no proven path, sit out
            done = {r[0] for r in db.execute("SELECT slug FROM live_orders")}
            new = None
            for r in sorted(_path_rows(db, key), key=lambda r: -(r[3] or 0)):
                if r[5] == "OPEN" and r[0] not in done:
                    new = dict(slug=r[0], side=r[1], end=r[2])
                    break
            if not new:
                return
        fresh, fresh_why = await self._fresh_book(new["slug"], book, checked, now)
        with self.store.connect() as db:
            l = ledger(db, now)
            reasons = []
            if fresh_why:
                reasons.append(fresh_why)
            if l["open"] and current == "LIVE":
                reasons.append("POSITION_OPEN")
            if l["cash"] < STAKE + .1:
                reasons.append("BANKROLL_USED_UP")
            if l["today_trades"] >= MAX_TRADES_PER_DAY:
                reasons.append("DAILY_TRADE_LIMIT")
            if l["today_pnl"] <= -DAILY_LOSS_LIMIT:
                reasons.append("DAILY_LOSS_LIMIT")
            try:
                from . import stopbook
                if stopbook.skip_wild(db) and stopbook._regime(db, now) in ("WILD", "EXTREME"):
                    reasons.append("WILD_MARKET_SKIPPED")       # 2.6.17: proven on paper to beat holding
            except Exception:  # noqa: BLE001 - never blocks on a research error
                pass
            cooling = cooling_off(db, now)
            if cooling:
                reasons.append("COOLING_OFF_AFTER_LOSING_STREAK")
            order, why = plan(db, fresh, new["slug"], new["side"], now, new["end"])
            if why:
                reasons.append(why)
            if reasons:
                db.execute("INSERT OR IGNORE INTO live_orders(slug,time,mode,side,limit_price,quantity,request,state,end,path,book) "
                           "VALUES (?,?,?,?,0,0,'{}',?,?,?,?)", (new["slug"], now, current, new["side"], "SKIPPED:" + "/".join(reasons),
                                                                new["end"], key, json.dumps(fresh) if fresh else None))
                return
            request = request_for(new["slug"], order, convention(self.store) or "down")
            db.execute("INSERT INTO live_orders(slug,time,mode,side,limit_price,quantity,request,state,end,path,book) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (new["slug"], now, current, order["side"], order["limit"], order["quantity"], json.dumps(request), "SENDING",
                        new["end"], key, json.dumps(fresh)))
        try:
            client = self._client()
            if current == "PREVIEW":
                response = await asyncio.to_thread(client.orders.preview, dict(request=request))
                state = "PREVIEWED"
            else:
                balances = await asyncio.to_thread(client.account.balances)
                power = min((_num(b.get("buyingPower")) or 0) for b in balances.get("balances", [{}])) if balances.get("balances") else 0
                start = self.store.get("live_start", None)
                if start is not None:
                    if start.get("balance") is None:
                        start["balance"] = power          # first real order: this is the bankroll from now on
                    start["seen"] = power
                    self.store.put("live_start", start)
                if power < order["max_cost"]:
                    with self.store.connect() as db:
                        db.execute("UPDATE live_orders SET state=? WHERE slug=?", ("SKIPPED:EXCHANGE_BUYING_POWER", new["slug"]))
                    return
                response = await asyncio.to_thread(client.orders.create, request)   # sent ONCE, never retried
                state = "SENT"
                confirmed = await asyncio.to_thread(confirm_fill, client, response)
                try:
                    after = _power(await asyncio.to_thread(client.account.balances))
                    start = self.store.get("live_start", None)
                    if start is not None:
                        start["seen"] = after
                        self.store.put("live_start", start)
                except Exception:  # noqa: BLE001 - balance shown later
                    pass
        except Exception as exc:  # noqa: BLE001
            with self.store.connect() as db:
                db.execute("UPDATE live_orders SET state=?, response=? WHERE slug=?",
                           ("ERROR", json.dumps(dict(error=type(exc).__name__, message=str(exc)[:300])), new["slug"]))
            if current == "LIVE":
                self._stop(f"order error on {new['slug']}: {type(exc).__name__}. Not retried. Check positions on Polymarket.")
            else:
                self._event("PREVIEW_ERROR", f"{new['slug']}: {type(exc).__name__}: {str(exc)[:200]}")
            return
        filled, avg, cost, fees = confirmed if state == "SENT" else (0.0, None, 0.0, 0.0)
        if filled:
            avg, cost = side_fill(order["side"], filled, avg, convention(self.store) or "down")
        with self.store.connect() as db:
            db.execute("UPDATE live_orders SET state=?, response=?, filled=?, avg_price=?, cost=?, fees=? WHERE slug=?",
                       ("FILLED" if filled else state if state == "PREVIEWED" else "NOT_FILLED", json.dumps(response)[:4000],
                        filled, avg, cost, fees, new["slug"]))
            if state == "SENT" and cost + fees > STAKE * 1.1:
                self._stop(f"fill cost ${cost + fees:.2f} above the $3 limit on {new['slug']}")

    async def _fresh_book(self, slug, store_book, checked, now):
        """2.6.12b: price every real order from a quote fetched right before it, bypassing Polymarket's CDN
        cache (the plain book was 17-21 s old). Returns (book, None) or (None, skip reason); the book is saved
        with the order so misses can be measured."""
        if QUOTE is None:                               # tests without a quote source: recorded book if fresh
            if not checked or now - checked > MAX_BOOK_AGE:
                return None, "STALE_BOOK"
            return store_book, None
        t0 = time.time()
        try:
            q = await asyncio.to_thread(QUOTE, slug, FRESH_MAX_AGE)
        except Exception as exc:  # noqa: BLE001 - no fresh price, no order
            return None, "NO_FRESH_PRICE:" + type(exc).__name__
        took = time.time() - t0
        bid, ask = q.get("bid"), q.get("ask")
        if bid is None or ask is None or not 0 < bid < ask < 1:
            return None, "NO_FRESH_PRICE:EMPTY"
        if took > FRESH_MAX_AGE:
            return None, "FRESH_PRICE_TOO_SLOW"
        return dict(slug=slug, bids=[dict(price=bid, quantity=q.get("bid_size"))], asks=[dict(price=ask, quantity=q.get("ask_size"))],
                    source=q.get("source"), cache=q.get("cache"), fetched=round(time.time(), 3), took=round(took, 3),
                    recorded_age=(round(now - checked, 1) if checked else None)), None

    async def _reconcile(self, now, limit=5):
        """Ask Polymarket about orders recorded NOT_FILLED (each once) and the real balance (once a minute)."""
        with self.store.connect() as db:
            initialize(db)
            rows = db.execute("""SELECT slug, response, side FROM live_orders WHERE mode='LIVE' AND state='NOT_FILLED'
                AND (checked IS NULL) AND response LIKE '%"id"%' ORDER BY time DESC LIMIT ?""", (limit,)).fetchall()
        for r in rows:
            try:
                order_id = json.loads(r["response"]).get("id")
                o = (await asyncio.to_thread(self._client().orders.retrieve, order_id) or {}).get("order", {})
            except Exception:  # noqa: BLE001 - try again next minute
                return
            q = _num(o.get("cumQuantity")) or 0.0
            with self.store.connect() as db:
                if q > 0:
                    a = o.get("avgPx")
                    a = _num(a.get("value") if isinstance(a, dict) else a)
                    a, _ = side_fill(r["side"], q, a, convention(self.store) or "down")
                    f = o.get("commissionNotionalTotalCollected")
                    f = _num(f.get("value") if isinstance(f, dict) else f) or 0.0
                    db.execute("UPDATE live_orders SET state='FILLED', filled=?, avg_price=?, cost=?, fees=?, checked=? WHERE slug=?",
                               (q, a, q * (a or 0), f, now, r["slug"]))
                    db.execute("INSERT INTO live_events(time,kind,detail) VALUES (?,?,?)",
                               (now, "RECONCILED", f"{r['slug']}: Polymarket says {q:g} shares filled at {a}; record corrected"))
                else:
                    db.execute("UPDATE live_orders SET checked=? WHERE slug=?", (now, r["slug"]))
        await self._refresh_moves(now)
        start = self.store.get("live_start", None)
        if start is not None and now - (start.get("seen_at") or 0) >= 60:
            try:
                start["seen"] = _power(await asyncio.to_thread(self._client().account.balances))
                start["seen_at"] = now
                self.store.put("live_start", start)
            except Exception:  # noqa: BLE001
                pass

    async def _refresh_moves(self, now):
        """Deposits/bonuses since go-live, read from Polymarket at most every 10 minutes (read only)."""
        start = self.store.get("live_start", None)
        known = self.store.get("live_cash_moves", None) or {}
        if start is None or now - (known.get("checked") or 0) < MOVES_REFRESH:
            return
        items, cursor = [], None
        try:
            for _ in range(MOVES_PAGES):
                page = await asyncio.to_thread(self._client().portfolio.activities, {"cursor": cursor} if cursor else None)
                items += page.get("activities", [])
                cursor = page.get("nextCursor")
                oldest = min((t for t in map(_activity_time, items) if t), default=now)
                if page.get("eof") or not cursor or oldest < start["time"]:
                    break
        except Exception:  # noqa: BLE001 - try again in 10 minutes; never affects trading
            self.store.put("live_cash_moves", dict(known, checked=now))
            return
        self.store.put("live_cash_moves", dict(total=cash_moves(items, start["time"] - 60), checked=now))

    async def _exit(self, order, book):
        """Reversal exit: sell the shares we own, once. Never retried."""
        plan_, why = sell_plan(book, order["slug"], order["side"], order["filled"])
        if why:
            with self.store.connect() as db:
                db.execute("UPDATE live_orders SET exit_state=? WHERE slug=?", ("SKIPPED:" + why, order["slug"]))
            return
        request = sell_request_for(order["slug"], plan_, convention(self.store) or "down")
        with self.store.connect() as db:
            db.execute("UPDATE live_orders SET exit_state='SENDING', exit_request=? WHERE slug=?", (json.dumps(request), order["slug"]))
        try:
            response = await asyncio.to_thread(self._client().orders.create, request)   # sent ONCE
        except Exception as exc:  # noqa: BLE001
            with self.store.connect() as db:
                db.execute("UPDATE live_orders SET exit_state='ERROR', exit_response=? WHERE slug=?",
                           (json.dumps(dict(error=type(exc).__name__, message=str(exc)[:300])), order["slug"]))
            self._stop(f"exit order error on {order['slug']}: {type(exc).__name__}. Not retried. The position may still be open.")
            return
        sold, avg, proceeds, fees = await asyncio.to_thread(confirm_fill, self._client(), response)
        if sold:
            avg, proceeds = side_fill(order["side"], sold, avg, convention(self.store) or "down")
        with self.store.connect() as db:
            db.execute("""UPDATE live_orders SET exit_state=?, exit_response=?, exit_filled=?, exit_proceeds=?, exit_fees=?
                WHERE slug=?""", ("SOLD" if sold >= order["filled"] - 1e-9 else "PARTIAL" if sold else "NOT_FILLED",
                                  json.dumps(response)[:4000], sold, proceeds, fees, order["slug"]))

    def _settle(self, db):
        for r in db.execute("""SELECT o.*, v.outcome AS verified FROM live_orders o JOIN verified_markets v
                ON v.slug=o.slug WHERE o.pnl IS NULL AND o.filled>0""").fetchall():
            held = r["filled"] - (r["exit_filled"] or 0)          # shares still owned at the end
            payout = held if r["side"] == r["verified"] else 0.0
            pnl = payout + (r["exit_proceeds"] or 0) - (r["exit_fees"] or 0) - r["cost"] - r["fees"]
            db.execute("UPDATE live_orders SET outcome=?, pnl=?, state='SETTLED' WHERE slug=?",
                       (r["verified"], round(pnl, 6), r["slug"]))

    async def run(self):
        try:
            with self.store.connect() as db:
                initialize(db)
                fix_down_records(db, convention(self.store))
        except Exception:  # noqa: BLE001 - a record fix must never stop trading safety
            log.warning("DOWN record correction skipped", exc_info=True)
        while True:
            try:
                await self.step()
            except Exception:  # noqa: BLE001
                log.warning("Live trader step failed", exc_info=True)
            await asyncio.sleep(1)

    def start(self):
        self.task = asyncio.create_task(self.run())

    async def close(self):
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass


def status(store):
    with store.connect() as db:
        initialize(db)
        l = ledger(db)
        recent = [dict(r) for r in db.execute(
            "SELECT slug,time,mode,side,limit_price,quantity,state,filled,avg_price,cost,fees,exit_state,exit_filled,exit_proceeds,outcome,pnl FROM live_orders ORDER BY time DESC LIMIT 20")]
        events = [dict(r) for r in db.execute("SELECT time,kind,detail FROM live_events ORDER BY id DESC LIMIT 10")]
    return dict(mode=mode(store), keys=bool(keys(store)), convention=convention(store), follows=follows(store),
                stake=STAKE, **l, recent=recent, events=events)
