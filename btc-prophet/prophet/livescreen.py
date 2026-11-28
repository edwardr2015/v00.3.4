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
    vol = volatility(db, now) if _table(db, "feed_ticks") else None
    if vol and price and opening:
        vol["lead_moves"] = round(abs(price - opening) / vol["move"], 1) if vol["move"] else None
    try:
        from . import playbook
        market_read = playbook.read(db, slug, now, start, end, opening, price, up_bid, up_ask, meter, vol)
    except Exception as exc:  # noqa: BLE001 - the read is advice only
        market_read = [dict(kind="TREND", text=f"Market read unavailable: {type(exc).__name__}")]
    return dict(
        now=now, meter=meter, volatility=vol, market_read=market_read, market_up=market_up, slug=slug, history=history[::2] if len(history) > 160 else history, start=start, end=end, left=(end - now) if end else None, price_to_beat=opening,
        live_price=price, gap=(price - opening) if price and opening else None, up_bid=up_bid, up_ask=up_ask,
        decision=decision, position=position, live_mode=live.mode(store),
        real=dict(cash=ledger["cash"], pnl=ledger["pnl"], trades=ledger["trades"], wins=ledger["wins"], losses=ledger["losses"]),
        sim=_sim(db, now), scalp=fast.get("fast_scalp"), hold=fast.get("fast_hold"), jump=fast.get("big_jump"), wide=fast.get("g30_wide"), adaptive=fast.get("adaptive"), adaptive_hold=fast.get("adaptive_hold"),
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


# 2.6.5 volatility flag. Ranked against the bot's own last 24 hours of the same measure (live exchange prices
# move more than the smoothed official index, so fixed dollar cut-offs would mislabel). In 10,693 real rounds,
# a $30 lead with a minute left lost 1.9% of the time in the calmest third, 3.0% middle, 6.7% wildest third.
VOL_LEVELS = ((1 / 3, "CALM", "Quietest third of the last 24 h · leads usually hold"),
              (2 / 3, "NORMAL", "Normal swings for today"),
              (0.9, "WILD", "Wildest third of the day · a $30 lead with 1 minute left fails about 1 in 15"),
              (None, "EXTREME", "Top 10% wildest of the day · leads flip often · be careful"))
VOL_HISTORY_MIN = 360                       # minutes of history needed (6 h) before ranking


def volatility(db, now, record=True):
    """How far Bitcoin typically moves in 5 minutes (last 10 minutes of one-second live prices), ranked
    against the last 24 hours."""
    import math
    rows = [r[0] for r in db.execute("SELECT consensus FROM feed_ticks WHERE time>? AND time<=? AND consensus IS NOT NULL "
                                     "ORDER BY time", (int(now) - 600, int(now)))]
    if len(rows) < 120:
        return None
    r = [math.log(b / a) for a, b in zip(rows, rows[1:]) if a and b]
    mean = sum(r) / len(r)
    sd = math.sqrt(sum((x - mean) ** 2 for x in r) / len(r))
    move = sd * math.sqrt(300) * rows[-1]
    minute = int(now // 60)
    if record:
        try:
            db.execute("CREATE TABLE IF NOT EXISTS vol_history (minute INTEGER PRIMARY KEY, move REAL NOT NULL)")
            db.execute("INSERT OR IGNORE INTO vol_history VALUES (?,?)", (minute, move))
            db.execute("DELETE FROM vol_history WHERE minute<?", (minute - 3 * 1440,))
        except Exception:                   # read-only database (reports): just do not record
            pass
    try:
        past = [x for (x,) in db.execute("SELECT move FROM vol_history WHERE minute>=? AND minute<?",
                                         (minute - 1440, minute))]
        if len(past) < VOL_HISTORY_MIN and record:
            _backfill(db, minute)
            past = [x for (x,) in db.execute("SELECT move FROM vol_history WHERE minute>=? AND minute<?",
                                             (minute - 1440, minute))]
    except Exception:
        past = []
    if len(past) < VOL_HISTORY_MIN:
        return dict(level="LEARNING", move=round(move, 2), rank=None,
                    note=f"Learning today's normal · {len(past) // 60} of 6 hours", seconds=len(rows))
    rank = sum(x < move for x in past) / len(past)
    for cut, level, note in VOL_LEVELS:
        if cut is None or rank < cut:
            break
    return dict(level=level, move=round(move, 2), rank=round(rank, 3), note=note, seconds=len(rows))


def _backfill(db, minute):
    """Fill the last 24 h of one-per-minute volatility samples from saved live prices (once per minute at most)."""
    import math
    rows = db.execute("SELECT time, consensus FROM feed_ticks WHERE time>=? AND time<? AND consensus IS NOT NULL ORDER BY time",
                      ((minute - 1440) * 60 - 600, minute * 60)).fetchall()
    if len(rows) < 1200:
        return
    t = [r[0] for r in rows]
    p = [r[1] for r in rows]
    have = {m for (m,) in db.execute("SELECT minute FROM vol_history WHERE minute>=?", (minute - 1440,))}
    j0 = 0
    samples = []
    for m in range(minute - 1440, minute):
        if m in have:
            continue
        end = m * 60
        while j0 < len(t) and t[j0] <= end - 600:
            j0 += 1
        j1 = j0
        while j1 < len(t) and t[j1] <= end:
            j1 += 1
        w = p[j0:j1]
        if len(w) < 120:
            continue
        r = [math.log(b / a) for a, b in zip(w, w[1:]) if a and b]
        mean = sum(r) / len(r)
        sd = math.sqrt(sum((x - mean) ** 2 for x in r) / len(r))
        samples.append((m, sd * math.sqrt(300) * w[-1]))
    db.executemany("INSERT OR IGNORE INTO vol_history VALUES (?,?)", samples)


def _sim(db, now):
    try:
        from . import simbook
        return simbook.ledger(db, now)
    except Exception:  # noqa: BLE001 - display only
        return None
