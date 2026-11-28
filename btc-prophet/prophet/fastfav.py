"""2.6 fast favourite: the stream bot's system, rebuilt with our live exchange feeds. Paper only.

ENTRY   Between 1:00 and 2:45 into the round, when the LIVE Bitcoin price (feed referee) is at least
        $30 past the price to beat AND still moving that way (at least $5 over the last 15 seconds),
        buy that side at the real ask, only if it costs 70-85c.
EXITS   (scalp account) sell at the first real profit after BOTH fees; sell if Bitcoin crosses back
        over the price to beat (reversal); sell at 97c+ in the last 15 seconds; otherwise hold.
        After an exit it may enter again in the same round (money comes back at once).
        (hold account) same entry, no exits: holds to the official result. Comparing the two shows
        whether the exits really add money.

BIG JUMP (2.6.3) When live Bitcoin jumps $25+ in 10 seconds, buy the side it jumped toward if the market price
        has not caught up yet (our live fair value beats the ask plus fee by 3c+). One trade per round, holds.
        Every jump call is logged right or wrong. Past rounds: about +15c (earlier days) and +10c (later days)
        per $1 on 61 trades: promising, NOT proven.

2.6.4   G30 wide (70-92c, hold). Opening gap now LOGS calls only (it lost money in testing). No new buys in
        the last 60 s and never above 92c. ADAPTIVE: copies a trade from whichever path is working lately
        (recent result per $1 minus a safety margin must be above zero; since 2.6.6 a path needs 30 live
        paper trades first, otherwise it sits out). "Adaptive" has the DANGER exit: in the last 60 s, if the projected
        official 60-second average is within $15 of the line (or past it), sell. "Adaptive · hold" holds,
        so the two show whether the danger exit saves money.

$50 each, $3 trades, never below $0, never topped up. Fees use the market's fee rate on both sides.
"""
import json
import math

STARTING_CASH, STAKE = 50.0, 3.0
GAP, MOVE, LOOKBACK = 30.0, 5.0, 15
WINDOW = (60, 165)
BAND = (.70, .85)
LATE_SECONDS, LATE_PRICE = 15, .97
OPEN_WINDOW, OPEN_GAP, OPEN_CAP = (5, 25), 40.0, .70
JUMP, JUMP_SECONDS, JUMP_EDGE, JUMP_WINDOW = 25.0, 10, .03, (30, 240)
WIDE_BAND, MAX_PRICE, NO_BUY_LAST = (.70, .92), .92, 60
DANGER_SECONDS, DANGER_GAP = 60, 15.0
ADAPT_SOURCES = ("g30_wide", "big_jump", "fast_hold")
ADAPT_WINDOW, ADAPT_MIN, ADAPT_HAIRCUT = 200, 30, 2.0
ADAPT_PRIOR = {}   # 2.6.6: no backtest stand-in (unseen days showed it was too optimistic): a path needs 30 live trades
ACCOUNTS = {
    "adaptive": ("Adaptive · danger exit", "Copies the path that is working lately (or sits out) · sells in the last 60 s if the projected average is within $15 of the line"),
    "adaptive_hold": ("Adaptive · hold", "Same picks · holds to the official result"),
    "g30_wide": ("G30 wide · hold", "Live BTC $30+ past the line and moving · 1:00–2:45 · 70–92¢ · holds"),
    "opening_gap": ("Opening gap (calls only)", "First 25 s: live BTC $40+ away from the line · logs its call right or wrong · no trades since 2.6.4"),
    "fast_scalp": ("Fast favourite · take any profit", "Live BTC $30+ past the line and moving · 70–85¢ · sells at first profit after fees, on reversal or at 97¢+ late · may re-enter"),
    "fast_hold": ("Fast favourite · hold", "Same entry · holds to the official result"),
    "big_jump": ("Big jump", "Live BTC jumps $25+ in 10 s · buy that side if the market has not caught up (3¢+ below fair) · holds"),
}


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS fast_accounts (
            rule TEXT PRIMARY KEY, started REAL NOT NULL, balance REAL NOT NULL CHECK(balance>=0));
        CREATE TABLE IF NOT EXISTS fast_trades (
            id INTEGER PRIMARY KEY, rule TEXT NOT NULL, slug TEXT NOT NULL, end REAL NOT NULL, side TEXT NOT NULL,
            time REAL NOT NULL, price REAL NOT NULL, quantity REAL NOT NULL, cost REAL NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('OPEN','SOLD','SETTLED')), exit_reason TEXT, closed REAL,
            exit_price REAL, proceeds REAL, pnl REAL, outcome TEXT, details TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS fast_calls (
            rule TEXT NOT NULL, slug TEXT NOT NULL, end REAL NOT NULL, time REAL NOT NULL, side TEXT NOT NULL,
            gap REAL, price REAL, traded INTEGER NOT NULL, outcome TEXT, right INTEGER, PRIMARY KEY(rule, slug));""")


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
    _opening_gap(db, slug, now, start, end, elapsed, opening, live, ask, theta)
    _big_jump(db, slug, now, end, elapsed, opening, live, ask, theta)
    for rule in ("fast_scalp", "fast_hold", "g30_wide"):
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
        if not WINDOW[0] <= elapsed <= WINDOW[1] or left < NO_BUY_LAST:
            continue
        side, why = signal(db, now, start, opening)
        if side is None:
            continue
        p = ask[side]
        band = WIDE_BAND if rule == "g30_wide" else BAND
        if not band[0] <= p <= band[1]:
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
    _adaptive(db, slug, now, end, opening, live, ask, bid, theta)


def score(db, rule):
    """Recent profit per $1 minus a safety margin; the backtest result until the path has 30 live trades."""
    rows = [r[0] / r[1] for r in db.execute("""SELECT pnl, cost FROM fast_trades WHERE rule=? AND pnl IS NOT NULL
        AND cost>0 ORDER BY closed DESC LIMIT ?""", (rule, ADAPT_WINDOW))]
    if len(rows) < ADAPT_MIN:
        return ADAPT_PRIOR.get(rule, -1.0), len(rows), "backtest"
    mean = sum(rows) / len(rows)
    sd = math.sqrt(sum((x - mean) ** 2 for x in rows) / len(rows))
    return mean - ADAPT_HAIRCUT * sd / math.sqrt(len(rows)), len(rows), "live"


def projected_average(db, now, end, live):
    """The official result uses the 60-second average before close: seconds already passed are locked in,
    the rest assumed to stay at the live price."""
    from . import feeds
    if live is None:
        return None
    b = feeds.basis(db)
    locked = [c + b for (c,) in db.execute("SELECT consensus FROM feed_ticks WHERE time>=? AND time<=? AND consensus IS NOT NULL",
                                           (int(end - 60), int(now)))]
    left = max(0.0, end - now)
    return (sum(locked) + live * left) / (len(locked) + left) if (locked or left) else None


def _adaptive(db, slug, now, end, opening, live, ask, bid, theta):
    left = end - now
    # danger exit (adaptive only)
    t = db.execute("SELECT * FROM fast_trades WHERE rule='adaptive' AND slug=? AND status='OPEN'", (slug,)).fetchone()
    if t and left <= DANGER_SECONDS and opening:
        proj = projected_average(db, now, end, live)
        if proj is not None and (proj - opening if t["side"] == "UP" else opening - proj) < DANGER_GAP:
            b = bid[t["side"]]
            sale = t["quantity"] * (b - _fee(theta, b))
            db.execute("""UPDATE fast_trades SET status='SOLD', exit_reason='DANGER', closed=?, exit_price=?, proceeds=?, pnl=?
                WHERE id=?""", (now, b, round(sale, 6), round(sale - t["cost"], 6), t["id"]))
            db.execute("UPDATE fast_accounts SET balance=round(balance+?,10) WHERE rule='adaptive'", (sale,))
    # entry: copy a trade a working path opened right now
    if db.execute("SELECT 1 FROM fast_trades WHERE rule='adaptive_hold' AND slug=?", (slug,)).fetchone():
        return
    fresh = db.execute(f"""SELECT * FROM fast_trades WHERE slug=? AND time=? AND rule IN ({",".join("?" * len(ADAPT_SOURCES))})""",
                       (slug, now, *ADAPT_SOURCES)).fetchall()
    best = None
    for r in fresh:
        sc, n, src = score(db, r["rule"])
        if sc > 0 and (best is None or sc > best[0]):
            best = (sc, n, src, r)
    if not best:
        return
    sc, n, src, r = best
    p = r["price"]
    if p > MAX_PRICE or left < NO_BUY_LAST:
        return
    per_share = p + _fee(theta, p)
    for rule in ("adaptive", "adaptive_hold"):
        balance = _balance(db, rule, now)
        qty = math.floor(min(STAKE, balance) / per_share * 100) / 100
        if balance < STAKE or qty <= 0:
            continue
        cost = round(qty * per_share, 6)
        db.execute("""INSERT INTO fast_trades(rule,slug,end,side,time,price,quantity,cost,status,details)
            VALUES (?,?,?,?,?,?,?,?,'OPEN',?)""", (rule, slug, end, r["side"], now, p, qty, cost, json.dumps(dict(
                path=r["rule"], score=round(sc, 4), path_trades=n, score_from=src))))
        db.execute("UPDATE fast_accounts SET balance=round(balance-?,10) WHERE rule=?", (cost, rule))


def _opening_gap(db, slug, now, start, end, elapsed, opening, live, ask, theta):
    """Every round: the bot's call in the first 25 s is logged (right or wrong); it trades only if cheap enough."""
    rule = "opening_gap"
    if not OPEN_WINDOW[0] <= elapsed <= OPEN_WINDOW[1] or live is None or not opening:
        return
    if db.execute("SELECT 1 FROM fast_calls WHERE rule=? AND slug=?", (rule, slug)).fetchone():
        return
    gap = live - opening
    if abs(gap) < OPEN_GAP:
        return
    side = "UP" if gap > 0 else "DOWN"
    p = ask[side]
    traded = 0
    balance = _balance(db, rule, now)
    if False and .05 < p <= OPEN_CAP and balance >= STAKE:      # 2.6.4: calls only, it lost money in testing
        per_share = p + _fee(theta, p)
        qty = math.floor(STAKE / per_share * 100) / 100
        if qty > 0:
            cost = round(qty * per_share, 6)
            db.execute("""INSERT INTO fast_trades(rule,slug,end,side,time,price,quantity,cost,status,details)
                VALUES (?,?,?,?,?,?,?,?,'OPEN',?)""", (rule, slug, end, side, now, p, qty, cost,
                                                      json.dumps(dict(gap=gap, elapsed=elapsed, opening=opening))))
            db.execute("UPDATE fast_accounts SET balance=round(balance-?,10) WHERE rule=?", (cost, rule))
            traded = 1
    db.execute("INSERT INTO fast_calls VALUES (?,?,?,?,?,?,?,?,NULL,NULL)", (rule, slug, end, now, side, gap, p, traded))


def fair_up(db, now, left, opening, live):
    """Our live chance that UP wins: live price vs the price to beat, scaled by the last 10 minutes of
    one-second moves; the last minute counts less because settlement uses a 60-second average."""
    rows = [r[0] for r in db.execute("SELECT consensus FROM feed_ticks WHERE time>? AND time<=? AND consensus IS NOT NULL "
                                     "ORDER BY time", (int(now) - 600, int(now)))]
    if len(rows) < 120 or not opening or live is None or left <= 0:
        return None
    r = [math.log(b / a) for a, b in zip(rows, rows[1:]) if a and b]
    sig2 = sum(x * x for x in r) / len(r)
    var = sig2 * ((left - 60) + 20) if left > 60 else sig2 * (left / 60) ** 2 * left / 3
    if var <= 0:
        return None
    z = math.log(live / opening) / math.sqrt(var)
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def _big_jump(db, slug, now, end, elapsed, opening, live, ask, theta):
    """A $25+ jump in 10 s: log the call (right or wrong); trade only if the market price is still behind."""
    rule = "big_jump"
    left = end - now
    if not JUMP_WINDOW[0] <= elapsed <= JUMP_WINDOW[1] or left < 30 or live is None or not opening:
        return
    if db.execute("SELECT 1 FROM fast_calls WHERE rule=? AND slug=?", (rule, slug)).fetchone():
        return                                          # one call per round
    before = _live(db, now - JUMP_SECONDS)
    if before is None or abs(live - before) < JUMP:
        return
    side = "UP" if live > before else "DOWN"
    f = fair_up(db, now, left, opening, live)
    if f is None:
        return
    fair = f if side == "UP" else 1 - f
    p = ask[side]
    per_share = p + _fee(theta, p)
    edge = fair - per_share
    traded = 0
    balance = _balance(db, rule, now)
    if .05 < p <= MAX_PRICE and edge >= JUMP_EDGE and balance >= STAKE and left >= NO_BUY_LAST:
        qty = math.floor(STAKE / per_share * 100) / 100
        if qty > 0:
            cost = round(qty * per_share, 6)
            db.execute("""INSERT INTO fast_trades(rule,slug,end,side,time,price,quantity,cost,status,details)
                VALUES (?,?,?,?,?,?,?,?,'OPEN',?)""", (rule, slug, end, side, now, p, qty, cost, json.dumps(dict(
                    jump=round(live - before, 2), fair=round(fair, 4), edge=round(edge, 4), elapsed=elapsed, opening=opening))))
            db.execute("UPDATE fast_accounts SET balance=round(balance-?,10) WHERE rule=?", (cost, rule))
            traded = 1
    db.execute("INSERT INTO fast_calls VALUES (?,?,?,?,?,?,?,?,NULL,NULL)",
               (rule, slug, end, now, side, round(live - before, 2), p, traded))


def calls(db):
    """How often the bot's own calls were right, traded or not."""
    rows = db.execute("SELECT * FROM fast_calls WHERE outcome IS NOT NULL").fetchall()
    out = {}
    for r in rows:
        d = out.setdefault(r["rule"], dict(calls=0, right=0, traded=0, traded_right=0))
        d["calls"] += 1; d["right"] += r["right"]; d["traded"] += r["traded"]; d["traded_right"] += r["right"] and r["traded"]
    return out


def settle(db, now):
    db.execute("""UPDATE fast_calls SET outcome=(SELECT v.outcome FROM verified_markets v WHERE v.slug=fast_calls.slug
        AND v.verified_at<=?), right=(SELECT (v.outcome=fast_calls.side) FROM verified_markets v WHERE v.slug=fast_calls.slug
        AND v.verified_at<=?) WHERE outcome IS NULL""", (now, now))
    for t in db.execute("""SELECT t.*, v.outcome AS verified FROM fast_trades t JOIN verified_markets v ON v.slug=t.slug
            WHERE v.verified_at<=? AND (t.status='OPEN' OR (t.status='SOLD' AND t.outcome IS NULL))""", (now,)).fetchall():
        if t["status"] == "OPEN":
            payout = t["quantity"] if t["side"] == t["verified"] else 0.0
            db.execute("UPDATE fast_trades SET status='SETTLED', closed=?, proceeds=?, pnl=?, outcome=? WHERE id=?",
                       (now, payout, round(payout - t["cost"], 6), t["verified"], t["id"]))
            db.execute("UPDATE fast_accounts SET balance=round(balance+?,10) WHERE rule=?", (payout, t["rule"]))
        else:
            db.execute("UPDATE fast_trades SET outcome=? WHERE id=?", (t["verified"], t["id"]))


def accounts(db, since=None):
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
        avoided = sum(1 for r in rows if r["status"] == "SOLD" and r["outcome"] and r["outcome"] != r["side"])   # sold, then it flipped
        gave_up = sum(1 for r in rows if r["status"] == "SOLD" and r["outcome"] and r["outcome"] == r["side"])   # sold a trade that won
        today = round(sum(r[0] for r in db.execute("SELECT pnl FROM fast_trades WHERE rule=? AND pnl IS NOT NULL AND closed>=?",
                                                  (rule, since))), 4) if since else None
        c = calls(db).get(rule)
        if c:
            describe = describe + f" · its calls right {c['right']}/{c['calls']}"
        out.append(dict(rule=rule, name=name, describe=describe, calls=c, start=STARTING_CASH, stake=STAKE,
                        balance=acct["balance"] if acct else STARTING_CASH, trades=len(pnl),
                        wins=sum(p > 0 for p in pnl), losses=sum(p <= 0 for p in pnl), net=round(sum(pnl), 4),
                        exits=exits, would_have_lost_but_won=saved, today=today, sold_then_lost=avoided, sold_a_winner=gave_up,
                        open=db.execute("SELECT count(*) FROM fast_trades WHERE rule=? AND status='OPEN'", (rule,)).fetchone()[0]))
    return out
