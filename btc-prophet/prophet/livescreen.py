"""2.6 live screen data: one call with everything the big-screen view shows."""
import time

from . import fastfav, feeds, live, unified
from .analytics import streaks
from .providers import timestamp


def _table(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def snapshot(store, db, now=None):
    now = time.time() if now is None else now
    market = store.get("market") or {}
    terms = market.get("assetPriceTerms") or {}
    try:
        start, end = timestamp(terms["windowStart"]), timestamp(terms["windowEnd"])
    except (KeyError, TypeError, ValueError):
        start = end = None
    try:
        opening = float((terms.get("priceToBeat") or {}).get("value"))
    except (TypeError, ValueError):
        opening = None
    slug = market.get("slug")
    price = feeds.live_brti(db, now) if _table(db, "feed_ticks") else None
    book = store.get("book") or {}
    up_bid = book["bids"][0]["price"] if book.get("slug") == slug and book.get("bids") else None
    up_ask = book["asks"][0]["price"] if book.get("slug") == slug and book.get("asks") else None

    # decision for this round: real money first, then the fast-favourite scalp account
    decision, position = dict(text="WAITING", note="Watching for a setup"), None
    if _table(db, "live_orders") and slug:
        o = db.execute("SELECT * FROM live_orders WHERE slug=?", (slug,)).fetchone()
        if o:
            if (o["filled"] or 0) > 0:
                decision = dict(text=o["side"], note=f"REAL MONEY · {o['state']}", real=True)
                position = dict(side=o["side"], shares=o["filled"], entry=o["avg_price"], real=True)
            elif str(o["state"]).startswith("SKIPPED"):
                decision = dict(text="SKIP", note=o["state"].replace("SKIPPED:", "Skipped: ").replace("_", " ").lower())
    if position is None and _table(db, "fast_trades") and slug:
        t = db.execute("SELECT * FROM fast_trades WHERE rule='fast_scalp' AND slug=? ORDER BY id DESC LIMIT 1", (slug,)).fetchone()
        if t:
            decision = dict(text=t["side"], note=f"Paper · fast favourite · {t['status'].lower()}"
                            + (f" ({t['exit_reason'].lower()})" if t["exit_reason"] else ""))
            position = dict(side=t["side"], shares=t["quantity"], entry=t["price"], open=t["status"] == "OPEN",
                            pnl=t["pnl"])
    if position:
        now_px = up_bid if position["side"] == "UP" else (round(1 - up_ask, 4) if up_ask is not None else None)
        position["now"] = now_px

    ledger = live.ledger(db, now) if _table(db, "live_orders") else dict(cash=live.BANKROLL, pnl=0, trades=0, wins=0, losses=0)
    real_results = [r[0] for r in db.execute("SELECT pnl FROM live_orders WHERE pnl IS NOT NULL ORDER BY time")] \
        if _table(db, "live_orders") else []
    import datetime
    midnight = datetime.datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    fast = {a["rule"]: a for a in fastfav.accounts(db, since=midnight)} if _table(db, "fast_accounts") else {}
    scalp_results = [r[0] for r in db.execute("SELECT pnl FROM fast_trades WHERE rule='fast_scalp' AND pnl IS NOT NULL ORDER BY closed")] \
        if _table(db, "fast_trades") else []
    seq = real_results or scalp_results
    st = streaks(["WIN" if p > 0 else "LOSS" for p in seq], "WIN", "LOSS")
    main = unified.summary(db, now) if _table(db, "unified_account") else None
    meter = None
    if price and opening and end and _table(db, "feed_ticks"):
        meter = _meter(db, now, start, end, opening, price)
    market_up = (up_bid + up_ask) / 2 if up_bid is not None and up_ask is not None else None
    history = []
    if start and _table(db, "feed_ticks"):
        b = feeds.basis(db)
        history = [[t, c + b] for t, c in db.execute(
            "SELECT time, consensus FROM feed_ticks WHERE time>=? AND time<=? AND consensus IS NOT NULL ORDER BY time",
            (int(start), int(now)))]
    return dict(
        now=now, meter=meter, market_up=market_up, slug=slug, history=history[::2] if len(history) > 160 else history, start=start, end=end, left=(end - now) if end else None, price_to_beat=opening,
        live_price=price, gap=(price - opening) if price and opening else None, up_bid=up_bid, up_ask=up_ask,
        decision=decision, position=position, live_mode=live.mode(store),
        real=dict(cash=ledger["cash"], pnl=ledger["pnl"], trades=ledger["trades"], wins=ledger["wins"], losses=ledger["losses"]),
        scalp=fast.get("fast_scalp"), hold=fast.get("fast_hold"), jump=fast.get("big_jump"), wide=fast.get("g30_wide"), adaptive=fast.get("adaptive"), adaptive_hold=fast.get("adaptive_hold"),
        streak=dict(current=st["length"] if st.get("current") == "WIN" else 0, longest=st["longest"]["WIN"]),
        main=dict(balance=main["balance"], net=main["all_time"]["net"], played=main["all_time"]["played"],
                  wins=main["all_time"]["wins"]) if main else None)


def _meter(db, now, start, end, opening, price):
    """Live chance of UP from the official settlement rule, using live exchange prices and their own
    one-second volatility over the last 15 minutes. Same rule the fast-favourite accounts read."""
    import math
    from . import fresh, settlement_model
    rows = [r[0] for r in db.execute(
        "SELECT consensus FROM feed_ticks WHERE time>=? AND time<=? AND consensus IS NOT NULL ORDER BY time",
        (int(now) - 900, int(now)))]
    if len(rows) < 120:
        return None
    rets = [math.log(b / a) for a, b in zip(rows, rows[1:]) if a and b]
    sigma1 = math.sqrt(sum(r * r for r in rets) / len(rets)) if rets else None
    if not sigma1:
        return None
    left = end - now
    fixed = ()
    if left <= settlement_model.WINDOW:
        lo, hi = end - settlement_model.WINDOW, now + 1
        secs = fresh._live_seconds(db, lo, hi)
        if secs:
            fixed = [sum(secs.values()) / len(secs)]
    # vol_scale=1: this volatility is measured on the live feeds themselves, so it needs no correction
    return settlement_model.probability(price, opening, sigma1 * math.sqrt(15), left, fixed, vol_scale=1.0)
