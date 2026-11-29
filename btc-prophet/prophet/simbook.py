"""2.6.7 Sim book: what real money WOULD be doing, run in the background on paper.

It makes exactly the real trader's choice (AUTO best proven path, or the pinned path) and applies the same
brakes ($1 per trade, one position at a time, 40 trades a day, -$10 a day, stop under $3), but never sends
an order. It runs whether real trading is OFF, PREVIEW, LIVE without funds, or LIVE. It never forces a
trade: when no path qualifies it sits out exactly as real money would. Each trade's result is the copied
paper trade's own result per $1, times $1 (so early sales and holds are both counted as they happened).
"""
import datetime as dt
import time

START, STAKE, MAX_PER_DAY, DAY_LOSS, MIN_LEFT = 50.0, 1.0, 40, 10.0, 30   # 2.6.17: $1 like real money


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS sim_book (
        slug TEXT PRIMARY KEY, path TEXT NOT NULL, side TEXT NOT NULL, time REAL NOT NULL, end REAL,
        cost REAL NOT NULL, status TEXT NOT NULL CHECK(status IN ('OPEN','CLOSED')), closed REAL,
        ret REAL, pnl REAL)""")


def _day(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).date().isoformat()


def ledger(db, now=None):
    now = time.time() if now is None else now
    initialize(db)
    rows = db.execute("SELECT * FROM sim_book ORDER BY time").fetchall()
    done = [r for r in rows if r["status"] == "CLOSED"]
    pnl = sum(r["pnl"] for r in done)
    open_cost = sum(r["cost"] for r in rows if r["status"] == "OPEN")
    today = [r for r in rows if _day(r["time"]) == _day(now)]
    streak = 0
    for r in reversed(done):
        if r["pnl"] > 0:
            streak += 1
        else:
            break
    last = rows[-1]["path"] if rows else None
    return dict(start=START, cash=round(START + pnl - open_cost, 4), pnl=round(pnl, 4), trades=len(done),
                wins=sum(r["pnl"] > 0 for r in done), losses=sum(r["pnl"] <= 0 for r in done),
                open=len(rows) - len(done), win_streak=streak, today_trades=len(today),
                today_pnl=round(sum(r["pnl"] or 0 for r in today), 4), last_path=last)


def step(db, store, now=None):
    from . import live
    now = time.time() if now is None else now
    initialize(db)
    # close: copy the paper trade's own outcome
    for o in db.execute("SELECT * FROM sim_book WHERE status='OPEN'").fetchall():
        for r in live._path_rows(db, o["path"]):
            if r[0] == o["slug"] and r[6] is not None and r[4]:
                ret = r[6] / r[4]
                db.execute("UPDATE sim_book SET status='CLOSED', closed=?, ret=?, pnl=? WHERE slug=?",
                           (now, ret, round(ret * o["cost"], 6), o["slug"]))
                break
    key = live._followed_key(store, db)
    if key is None:
        return None                                   # nothing qualifies: sit out, like real money
    l = ledger(db, now)
    if l["open"] or l["cash"] < STAKE + .1 or l["today_trades"] >= MAX_PER_DAY or l["today_pnl"] <= -DAY_LOSS:
        return None
    done = {r[0] for r in db.execute("SELECT slug FROM sim_book")}
    for r in sorted(live._path_rows(db, key), key=lambda r: -(r[3] or 0)):
        if r[5] == "OPEN" and r[0] not in done and (r[2] is None or r[2] - now >= MIN_LEFT):
            db.execute("INSERT INTO sim_book(slug,path,side,time,end,cost,status) VALUES (?,?,?,?,?,?,'OPEN')",
                       (r[0], key, r[1], now, r[2], STAKE))
            return r[0]
    return None
