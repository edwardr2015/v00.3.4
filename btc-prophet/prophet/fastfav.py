"""2.6 fast favourite: the stream bot's system, rebuilt with our live exchange feeds. Paper only.

ENTRY   Between 1:00 and 2:45 into the round, when the LIVE Bitcoin price (feed referee) is at least
        $30 past the price to beat AND still moving that way (at least $5 over the last 15 seconds),
        buy that side at the real ask, only if it costs 70-85c.
EXITS   (scalp account) sell at the first real profit after BOTH fees; sell if Bitcoin crosses back
        over the price to beat (reversal); sell at 97c+ in the last 15 seconds; otherwise hold.
        After an exit it may enter again in the same round (money comes back at once).
        (hold account) same entry, no exits: holds to the official result. Comparing the two shows
        whether the exits really add money.

$50 each, $3 trades, never below $0, never topped up. Fees use the market's fee rate on both sides.
"""
import json
import math

STARTING_CASH, STAKE = 50.0, 3.0
GAP, MOVE, LOOKBACK = 30.0, 5.0, 15
WINDOW = (60, 165)
BAND = (.70, .85)
LATE_SECONDS, LATE_PRICE = 15, .97
ACCOUNTS = {
    "fast_scalp": ("Fast favourite · take any profit", "Live BTC $30+ past the line and moving · 70–85¢ · sells at first profit after fees, on reversal or at 97¢+ late · may re-enter"),
    "fast_hold": ("Fast favourite · hold", "Same entry · holds to the official result"),
}


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS fast_accounts (
            rule TEXT PRIMARY KEY, started REAL NOT NULL, balance REAL NOT NULL CHECK(balance>=0));
        CREATE TABLE IF NOT EXISTS fast_trades (
            id INTEGER PRIMARY KEY, rule TEXT NOT NULL, slug TEXT NOT NULL, end REAL NOT NULL, side TEXT NOT NULL,
            time REAL NOT NULL, price REAL NOT NULL, quantity REAL NOT NULL, cost REAL NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('OPEN','SOLD','SETTLED')), exit_reason TEXT, closed REAL,
            exit_price REAL, proceeds REAL, pnl REAL, outcome TEXT, details TEXT NOT NULL);""")


def _fee(theta, p):
    return theta * p * (1 - p)


def _balance(db, rule, now):
    row = db.execute("SELECT balance FROM fast_accounts WHERE rule=?", (rule,)).fetchone()
    if row is None:
        db.execute("INSERT INTO fast_accounts VALUES (?,?,?)", (rule, now, STARTING_CASH))
        return STARTING_CASH
    return row[0]


def _live(db, t):
    from . import feeds
    return feeds.live_brti(db, t)


def signal(db, now, start, opening):
    """Which side the live price says, or None: $30+ past the line and still moving that way."""
    if not opening:
        return None, None
    live, before = _live(db, now), _live(db, now - LOOKBACK)
    if live is None or before is None:
        return None, None
    gap, move = live - opening, live - before
    if abs(gap) < GAP or abs(move) < MOVE or (gap > 0) != (move > 0):
        return None, dict(gap=gap, move=move)
    return ("UP" if gap > 0 else "DOWN"), dict(gap=gap, move=move, live=live)


def observe(db, slug, now, details, book, terms, mode):
    if mode != "SIMULATE" or not book.get("bids") or not book.get("asks"):
        return
    start, end = details["window_start"], details["window_end"]
    opening, theta = details.get("opening_price"), terms.get("theta", .11)
    up_bid, up_ask = book["bids"][0]["price"], book["asks"][0]["price"]
    ask = {"UP": up_ask, "DOWN": round(1 - up_bid, 4)}
    bid = {"UP": up_bid, "DOWN": round(1 - up_ask, 4)}
    live = _live(db, now)
    elapsed, left = now - start, end - now
    for rule in ACCOUNTS:
        open_ = db.execute("SELECT * FROM fast_trades WHERE rule=? AND slug=? AND status='OPEN'", (rule, slug)).fetchone()
        if open_ and rule == "fast_scalp":
            side, b = open_["side"], bid[open_["side"]]
            sale = open_["quantity"] * (b - _fee(theta, b))
            reason = None
            if sale - open_["cost"] >= .01:
                reason = "PROFIT"
            elif live is not None and opening and ((live - opening > 0) != (side == "UP")):
                reason = "REVERSAL"
            elif left <= LATE_SECONDS and b >= LATE_PRICE:
                reason = "LATE"
            if reason:
                db.execute("""UPDATE fast_trades SET status='SOLD', exit_reason=?, closed=?, exit_price=?, proceeds=?, pnl=?
                    WHERE id=?""", (reason, now, b, round(sale, 6), round(sale - open_["cost"], 6), open_["id"]))
                db.execute("UPDATE fast_accounts SET balance=round(balance+?,10) WHERE rule=?", (sale, rule))
            continue
        if open_:
            continue
        if rule == "fast_hold" and db.execute("SELECT 1 FROM fast_trades WHERE rule=? AND slug=?", (rule, slug)).fetchone():
            continue                                    # hold account: one trade per round
        if not WINDOW[0] <= elapsed <= WINDOW[1] or left < 30:
            continue
        side, why = signal(db, now, start, opening)
        if side is None:
            continue
        p = ask[side]
        if not BAND[0] <= p <= BAND[1]:
            continue
        balance = _balance(db, rule, now)
        per_share = p + _fee(theta, p)
        qty = math.floor(min(STAKE, balance) / per_share * 100) / 100
        if balance < STAKE or qty <= 0:
            continue
        cost = round(qty * per_share, 6)
        db.execute("""INSERT INTO fast_trades(rule,slug,end,side,time,price,quantity,cost,status,details)
            VALUES (?,?,?,?,?,?,?,?,'OPEN',?)""", (rule, slug, end, side, now, p, qty, cost,
                                                  json.dumps(dict(why, elapsed=elapsed, opening=opening))))
        db.execute("UPDATE fast_accounts SET balance=round(balance-?,10) WHERE rule=?", (cost, rule))


def settle(db, now):
    for t in db.execute("""SELECT t.*, v.outcome AS verified FROM fast_trades t JOIN verified_markets v ON v.slug=t.slug
            WHERE v.verified_at<=? AND (t.status='OPEN' OR (t.status='SOLD' AND t.outcome IS NULL))""", (now,)).fetchall():
        if t["status"] == "OPEN":
            payout = t["quantity"] if t["side"] == t["verified"] else 0.0
            db.execute("UPDATE fast_trades SET status='SETTLED', closed=?, proceeds=?, pnl=?, outcome=? WHERE id=?",
                       (now, payout, round(payout - t["cost"], 6), t["verified"], t["id"]))
            db.execute("UPDATE fast_accounts SET balance=round(balance+?,10) WHERE rule=?", (payout, t["rule"]))
        else:
            db.execute("UPDATE fast_trades SET outcome=? WHERE id=?", (t["verified"], t["id"]))


def accounts(db):
    out = []
    for rule, (name, describe) in ACCOUNTS.items():
        acct = db.execute("SELECT * FROM fast_accounts WHERE rule=?", (rule,)).fetchone()
        rows = db.execute("SELECT pnl, exit_reason, side, outcome, status FROM fast_trades WHERE rule=? AND pnl IS NOT NULL",
                          (rule,)).fetchall()
        pnl = [r["pnl"] for r in rows]
        exits = {}
        for r in rows:
            if r["status"] == "SOLD":
                exits[r["exit_reason"]] = exits.get(r["exit_reason"], 0) + 1
        saved = sum(1 for r in rows if r["status"] == "SOLD" and r["outcome"] and r["outcome"] != r["side"] and r["pnl"] > 0)
        out.append(dict(rule=rule, name=name, describe=describe, start=STARTING_CASH, stake=STAKE,
                        balance=acct["balance"] if acct else STARTING_CASH, trades=len(pnl),
                        wins=sum(p > 0 for p in pnl), losses=sum(p <= 0 for p in pnl), net=round(sum(pnl), 4),
                        exits=exits, would_have_lost_but_won=saved,
                        open=db.execute("SELECT count(*) FROM fast_trades WHERE rule=? AND status='OPEN'", (rule,)).fetchone()[0]))
    return out
