"""2.6.16 Stop-loss test (paper only): is "sell if the price drops below 30c" worth it on the path real money follows?

Two paper accounts copy every entry the sim book makes (= exactly what real money would do), both bought at the
live ask at that second, $3 each:
  stop_hold  holds to the official result
  stop_30    sells at the live bid if its side drops below 30c, only in CALM or NORMAL markets (in WILD markets
             a stop cost more than it saved in the 10,693-round study: prices bounce back)
Same entries, same prices; the only difference is the stop. Never places real orders.
"""
import json
import time

STAKE, STOP, FEE = 3.0, .30, .11
ACCOUNTS = ("stop_hold", "stop_30")


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS stop_trades (
        rule TEXT NOT NULL, slug TEXT NOT NULL, side TEXT NOT NULL, time REAL NOT NULL, end REAL,
        price REAL NOT NULL, quantity REAL NOT NULL, cost REAL NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('OPEN','SOLD','SETTLED')), closed REAL, exit_price REAL,
        pnl REAL, outcome TEXT, regime TEXT, PRIMARY KEY(rule, slug))""")


def _fee(p):
    return FEE * p * (1 - p)


def _book(db, slug):
    row = db.execute("SELECT payload FROM state WHERE key='book'").fetchone()
    if not row:
        return None
    b = json.loads(row[0])
    if b.get("slug") != slug or not b.get("bids") or not b.get("asks"):
        return None
    up_bid, up_ask = b["bids"][0]["price"], b["asks"][0]["price"]
    return dict(ask={"UP": up_ask, "DOWN": round(1 - up_bid, 4)}, bid={"UP": up_bid, "DOWN": round(1 - up_ask, 4)})


def _regime(db, now):
    try:
        from . import livescreen
        v = livescreen.volatility(db, now, record=False)
        return v["level"] if v else None
    except Exception:  # noqa: BLE001
        return None


def step(db, now=None):
    now = time.time() if now is None else now
    initialize(db)
    # copy new sim-book entries into both accounts at the live ask
    for s in db.execute("""SELECT b.slug, b.side, b.end FROM sim_book b LEFT JOIN stop_trades t ON t.slug=b.slug AND t.rule='stop_hold'
            WHERE t.slug IS NULL AND b.status='OPEN'""").fetchall() if db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='sim_book'").fetchone() else []:
        bk = _book(db, s["slug"])
        if not bk:
            continue
        p = bk["ask"][s["side"]]
        if not .02 < p < .98:
            continue
        qty = STAKE / (p + _fee(p))
        for rule in ACCOUNTS:
            db.execute("""INSERT OR IGNORE INTO stop_trades(rule,slug,side,time,end,price,quantity,cost,status,regime)
                VALUES (?,?,?,?,?,?,?,?,'OPEN',?)""", (rule, s["slug"], s["side"], now, s["end"], p, qty, STAKE, _regime(db, now)))
    # the stop: sell below 30c in calm or normal markets
    for t in db.execute("SELECT * FROM stop_trades WHERE rule='stop_30' AND status='OPEN'").fetchall():
        bk = _book(db, t["slug"])
        if not bk or (t["end"] and now >= t["end"]):
            continue
        b = bk["bid"][t["side"]]
        if b < STOP:
            regime = _regime(db, now)
            if regime in ("CALM", "NORMAL"):
                sale = t["quantity"] * (b - _fee(b))
                db.execute("""UPDATE stop_trades SET status='SOLD', closed=?, exit_price=?, pnl=?, regime=? WHERE rule=? AND slug=?""",
                           (now, b, round(sale - t["cost"], 6), regime, t["rule"], t["slug"]))
    # settle with the official result
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='verified_markets'").fetchone():
        for t in db.execute("""SELECT t.*, v.outcome AS verified FROM stop_trades t JOIN verified_markets v ON v.slug=t.slug
                WHERE t.outcome IS NULL""").fetchall():
            if t["status"] == "OPEN":
                payout = t["quantity"] if t["side"] == t["verified"] else 0.0
                db.execute("UPDATE stop_trades SET status='SETTLED', closed=?, pnl=?, outcome=? WHERE rule=? AND slug=?",
                           (now, round(payout - t["cost"], 6), t["verified"], t["rule"], t["slug"]))
            else:
                db.execute("UPDATE stop_trades SET outcome=? WHERE rule=? AND slug=?", (t["verified"], t["rule"], t["slug"]))


def summary(db):
    """Side by side: hold vs stop, and what the stop did (losses avoided vs winners sold too early)."""
    try:
        initialize(db)
    except Exception:  # noqa: BLE001 - read-only report
        pass
    out = {}
    for rule in ACCOUNTS:
        rows = db.execute("SELECT * FROM stop_trades WHERE rule=? AND pnl IS NOT NULL", (rule,)).fetchall() \
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='stop_trades'").fetchone() else []
        out[rule] = dict(trades=len(rows), wins=sum(r["pnl"] > 0 for r in rows), net=round(sum(r["pnl"] for r in rows), 2),
                         full_losses=sum(r["pnl"] <= -r["cost"] * .97 for r in rows),
                         stops=sum(r["status"] == "SOLD" for r in rows),
                         saved=sum(1 for r in rows if r["status"] == "SOLD" and r["outcome"] and r["outcome"] != r["side"]),
                         cut_winners=sum(1 for r in rows if r["status"] == "SOLD" and r["outcome"] == r["side"]))
    h, s = out["stop_hold"], out["stop_30"]
    if h["trades"] < 30:
        verdict = f"Too early: {h['trades']} of 30 settled trades"
    elif s["net"] > h["net"]:
        verdict = f"The stop is helping: ${s['net'] - h['net']:+.2f} versus holding"
    else:
        verdict = f"The stop is costing money: ${s['net'] - h['net']:+.2f} versus holding"
    return dict(hold=h, stop=s, verdict=verdict)
