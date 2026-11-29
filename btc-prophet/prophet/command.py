"""2.6.7 Command Center: one page with every logic path, what real money follows, the go-live checklist,
every flag with what clears it, the master caution list and the live market read."""
import os
import time

from . import audit, live, paths, playbook

REVERT = [
    "AUTO follows the best PROVEN path: 30+ live paper trades and profit per $1 above zero after a safety margin.",
    "Since 2.6.16 only trades made with live (uncached) prices count; older results used prices up to 20 s old.",
    "Every new round it re-checks. If the path stops qualifying it is dropped at once and the next proven path takes over; if none qualifies the bot sits out.",
    "An open real position is closed early only when the paper path it copied sells (reversal or danger exit); otherwise it is held to the result.",
    "Brakes stop all real trading: $1 per trade, one position at a time, 40 trades a day, -$10 a day, cash under $1, any order error (never retried).",
    "You can pin real money to Selective or Adaptive, switch real trading OFF, or press Emergency stop at any time.",
]
RULES_SET = [
    "Real money starts at zero when switched LIVE and uses the actual Polymarket balance read at that moment, capped at $50.",
    "A pinned path (Selective or Adaptive) is paused automatically if its last 50 paper trades lost money; AUTO then decides.",
    "It trades only with that balance plus its own winnings. Money added later is never used; it can never re-up itself.",
    "$1 per trade, never above 90c, never in the last 30 s, never with a book older than 3 s.",
    "Paper accounts never place real orders. Only the live trader does, and only in LIVE mode.",
]


def _clears(c):
    name, detail = c["name"], c.get("detail", "")
    if "profit" in name and "not proven yet" in detail:
        return "Needs data: clears by itself after 100 settled trades."
    if "profit" in name and "losing" in detail:
        return "Losing path: AUTO never follows it. Retire it if it stays below zero."
    if "BRTI feed delay" in name:
        return "By design: decisions use the live exchange feeds, not this late feed."
    if "Errors in the last 24h" in name:
        return "Clears after 24 hours without errors (usually network drops)."
    if "order book" in name.lower():
        return "Momentary: clears when the next order-book update arrives."
    if "Main forecast is honest" in name:
        return "Needs data: clears after 30 settled main-account trades."
    if "Live price matches" in name:
        return "Needs data: improves as more rounds are checked; must stay within 10 s."
    if "stuck" in name.lower():
        return "Action: a trade is stuck open. Check the round on Polymarket; restart the bot if it stays."
    if "feeds" in name.lower():
        return "Check internet; the referee needs 3 healthy exchanges."
    return "See detail."


def checklist(store, db, board):
    l = live.status(store)
    proven = [p for p in board if p["status"] == "PROVEN"]
    feeds_ok = db.execute("SELECT healthy FROM feed_ticks ORDER BY time DESC LIMIT 1").fetchone() \
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='feed_ticks'").fetchone() else None
    items = [
        ("Paper bot running", (store.get("mode", "OFF") == "SIMULATE"), "Press Start/Resume on the dashboard"),
        ("Live exchange feeds healthy", bool(feeds_ok and feeds_ok[0] >= 3), "Needs internet; 3 of 4 exchanges"),
        ("Polymarket API key saved", l["keys"], "Terminal: python3 scripts/setup_live.py"),
        ("Test order done (DOWN price checked)", bool(l["convention"]), "Terminal: python3 scripts/live_test.py"),
        ("A path is PROVEN on paper", bool(proven), "Needs data: 30+ live paper trades with profit above the safety margin"),
        ("Real trading switched LIVE", l["mode"] == "LIVE", "On the Mac: Controls → Go LIVE (after the steps above)"),
    ]
    return [dict(item=a, ok=bool(b), how=c) for a, b, c in items]


def models(store):
    lean = os.getenv("PROPHET_LEAN", "1") == "1"
    return [
        dict(name="Paper strategies (13 paths)", on=True, note="All trade on paper every round and are ranked below"),
        dict(name="Adaptive account", on=True, note="Copies a working path on paper; needs 30 live trades per path"),
        dict(name="AUTO path chooser (real money)", on=live.follows(store) == "auto", note="Follows the best PROVEN path or sits out"),
        dict(name="Master sheet rules", on=True, note="Checked live every round; side-pointing rules are logged and scored"),
        dict(name="Market mood (volatility)", on=True, note="CALM / NORMAL / WILD / EXTREME vs the last 24 h"),
        dict(name="Brain (forecast trust)", on=True, note="Scores each forecast per minute; advice only"),
        dict(name="Retired research models", on=not lean, note="Off in lean mode: no effect found, they slowed the bot"),
        dict(name="Neural model", on=False, note="Off: no Intel-Mac support for torch, and no edge shown"),
    ]


def snapshot(store, db, now=None):
    from . import livescreen
    now = time.time() if now is None else now
    playbook.initialize(db)
    board = paths.board(db)
    chosen = paths.choose(db)
    follows = live.follows(store)
    report = audit.run(db, now)
    flags = [dict(status=c["status"], name=c["name"], detail=c.get("detail", ""), clears=_clears(c))
             for c in report["checks"] if c["status"] in ("FAIL", "WARN", "INFO")]
    flags.sort(key=lambda f: {"FAIL": 0, "WARN": 1, "INFO": 2}[f["status"]])
    ledger = live.ledger(db, now) if db.execute("SELECT 1 FROM sqlite_master WHERE name='live_orders'").fetchone() \
        else dict(cash=live.BANKROLL, pnl=0, trades=0, wins=0, losses=0, win_streak=0, bankroll=live.BANKROLL, since=None, exchange_balance=None)
    if follows == "auto":
        following = f"AUTO → {chosen['name']}" if chosen else "AUTO → sitting out (no path proven yet)"
    else:
        following = {"selective": "Pinned: Selective rule", "adaptive": "Pinned: Adaptive account"}[follows]
        if live.faded(db, follows):
            following += " (paused: losing over its last 50 trades → AUTO)"
    from . import simbook, stopbook
    sim = simbook.ledger(db, now)
    stop_test = stopbook.summary(db)
    since = paths.fresh_since(db)
    snap = livescreen.snapshot(store, db, now)
    stats = playbook.stats(db)
    rules = [dict(r, live=stats.get(r["id"])) for r in playbook.RULES]
    return dict(
        locked=bool(store.get("emergency", False)) or store.get("mode", "OFF") != "SIMULATE",
        cap=live.BANKROLL_CAP, faded=bool(follows in ("selective", "adaptive") and live.faded(db, follows)),
        stop_test=stop_test, fresh_since=since, sim=sim, now=now, version=__import__("prophet.remote", fromlist=["x"]).RELEASE_NAME,
        paper_mode=store.get("mode", "OFF"), live_mode=live.mode(store), follows=follows, following=following,
        chosen=chosen and chosen["key"], ledger=ledger, paths=board, checklist=checklist(store, db, board),
        flags=flags, totals=report["totals"], revert=REVERT, rules_set=RULES_SET, models=models(store),
        playbook=rules, read=snap.get("market_read", []), volatility=snap.get("volatility"))
