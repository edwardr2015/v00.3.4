"""2.6.6 Master sheet (playbook): everything the research learned, as rules the bot checks live every round.

Each rule says what to look for, the evidence behind it (A = Nov 1-18, B = unseen Oct 22-31 + Nov 18-28),
and its status:
  USE     held on both sets of days: the bot acts on it or warns about it
  WATCH   promising or one-sided: shown, logged, not acted on
  IGNORE  tested, no effect: never shown as a signal, listed so nobody re-tests it by hand

Rules that point at a side are logged once per round and checked against the official result, so the
sheet shows whether each one still holds LIVE ("confirming", "not confirming", or "too early").
Paper only. Nothing here places orders.
"""
import time

RULES = [
    dict(id="market_knows", status="USE", kind="LOOK",
         title="Market beats the bot when they disagree",
         look="Bot and market favour different sides",
         evidence="Forced calls on 5,097 rounds: market right 59-73% when they disagree; market favourite beats our call by 3-4 points",
         action="Trust the market's side, not the bot's", expect=.60),
    dict(id="danger_zone", status="USE", kind="CAUTION",
         title="Last-minute danger zone",
         look="Last 60 s and the projected 60-second average is within $15 of the line",
         evidence="Lost 27-34% of the time even when the trade looked won (10,693 rounds)",
         action="Adaptive account sells; never buy here", expect=.70),
    dict(id="wild_lead", status="USE", kind="CAUTION",
         title="Leads fail more when the market is wild",
         look="WILD or EXTREME market, $30+ lead, last 60 s",
         evidence="$30 lead with 1 minute left lost 6.7% when wild vs 1.9% calm",
         action="Treat a lead as less safe than the price says", expect=.93),
    dict(id="calm_lead", status="USE", kind="TREND",
         title="Calm market: leads hold",
         look="CALM market, $30+ lead, last 60 s",
         evidence="$30 lead with 1 minute left lost only 1.9% when calm",
         action="Lead is about as safe as the price says", expect=.98),
    dict(id="longshot_trap", status="USE", kind="CAUTION",
         title="Cheap side is a trap",
         look="A side priced under 20c",
         evidence="Buying 5-20c sides lost 18-36c per $1 on both sets of days",
         action="Never buy the cheap side", expect=None),
    dict(id="late_favourite", status="USE", kind="CAUTION",
         title="Strong favourite is only break-even",
         look="Favourite priced 90-97c",
         evidence="Buying at 90-97c: about -0.5c to -2c per $1 after fees on both sets of days",
         action="No profit in chasing it; only cheaper fills would help", expect=None),
    dict(id="weekend", status="WATCH", kind="CAUTION",
         title="Weekends are a little worse",
         look="Saturday or Sunday (US Eastern)",
         evidence="Favourite buyers lost about 2c more per $1 on weekends, both sets of days",
         action="Small effect: shown, not acted on", expect=None),
    dict(id="market_lag", status="WATCH", kind="LOOK",
         title="Market reacts 9-12 s late to jumps",
         look="Live BTC jumped $25+ in 10 s and the market price has not caught up",
         evidence="Live: market moves like BTC 9-12 s earlier (17 rounds). Big-jump trades: +5c (A) but -10c (B)",
         action="Logged and checked; not proven to pay", expect=None),
    dict(id="streaks", status="IGNORE", kind="IGNORE", title="Streaks (same as last round)",
         look="—", evidence="53.3% (A) but 49.9% (B): a fluke", action="Ignore", expect=None),
    dict(id="time_of_day", status="IGNORE", kind="IGNORE", title="Time of day",
         look="—", evidence="No hour profitable on both sets of days", action="Ignore", expect=None),
    dict(id="up_drift", status="IGNORE", kind="IGNORE", title="UP vs DOWN drift",
         look="—", evidence="UP won 47.9% (A) and 49.5% (B): too close to 50%", action="Ignore", expect=None),
    dict(id="opening_gap", status="IGNORE", kind="IGNORE", title="Opening gap",
         look="—", evidence="-9.5c (A) and -13.5c (B) per $1", action="Calls logged only, never traded", expect=None),
    dict(id="volatility_profit", status="IGNORE", kind="IGNORE", title="Volatility as a profit signal",
         look="—", evidence="Calm vs wild made no reliable difference to favourite profit", action="Used only for risk, not to pick sides",
         expect=None),
]
BY_ID = {r["id"]: r for r in RULES}
LOGGED = ("market_knows", "danger_zone", "wild_lead", "calm_lead", "market_lag")   # rules that point at a side


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS playbook_log (
        rule TEXT NOT NULL, slug TEXT NOT NULL, time REAL NOT NULL, side TEXT NOT NULL, detail TEXT,
        outcome TEXT, right INTEGER, PRIMARY KEY(rule, slug))""")


def evaluate(db, slug, now, start, end, opening, live, up_bid, up_ask, bot_up=None, vol=None):
    """Which rules are active right now. Returns [(rule_id, side or None, message)]."""
    from . import fastfav
    out = []
    if not (start and end and opening):
        return out
    left, elapsed = end - now, now - start
    market_up = (up_bid + up_ask) / 2 if up_bid is not None and up_ask is not None else None
    lead = (live - opening) if live is not None else None
    lead_side = None if lead is None else ("UP" if lead > 0 else "DOWN")
    if bot_up is not None and market_up is not None and (bot_up >= .5) != (market_up >= .5) \
            and abs(market_up - .5) >= .05 and 30 <= elapsed <= 240:
        side = "UP" if market_up >= .5 else "DOWN"
        out.append(("market_knows", side, f"Bot says {'UP' if bot_up >= .5 else 'DOWN'}, market says {side}: market usually right"))
    if live is not None and left <= 60:
        proj = fastfav.projected_average(db, now, end, live)
        if proj is not None and abs(proj - opening) < 15:
            out.append(("danger_zone", "UP" if proj > opening else "DOWN",
                        f"Last minute and only ${abs(proj - opening):.0f} from the line: about 1 in 3 of these flip"))
        elif proj is not None and abs(lead) >= 30 and vol and vol.get("level") in ("WILD", "EXTREME"):
            out.append(("wild_lead", lead_side, f"${abs(lead):.0f} lead in a {vol['level'].lower()} market: fails about 1 in 15"))
        elif proj is not None and abs(lead) >= 30 and vol and vol.get("level") == "CALM":
            out.append(("calm_lead", lead_side, f"${abs(lead):.0f} lead in a calm market: usually holds"))
    if market_up is not None and (market_up < .2 or market_up > .8):
        cheap = "UP" if market_up < .5 else "DOWN"
        out.append(("longshot_trap", None, f"{cheap} costs about {round(100 * min(market_up, 1 - market_up))}c: cheap side is a trap"))
    if market_up is not None and .90 <= max(market_up, 1 - market_up) <= .97:
        out.append(("late_favourite", None, "Favourite at 90-97c: about break-even after fees"))
    import datetime
    if datetime.datetime.fromtimestamp(now - 5 * 3600, datetime.timezone.utc).weekday() >= 5:
        out.append(("weekend", None, "Weekend: favourite buyers do about 2c worse per $1"))
    if live is not None and 30 <= elapsed and left >= 60:
        before = fastfav._live(db, now - fastfav.JUMP_SECONDS)
        if before is not None and abs(live - before) >= fastfav.JUMP and market_up is not None:
            side = "UP" if live > before else "DOWN"
            f = fastfav.fair_up(db, now, left, opening, live)
            if f is not None and ((f if side == "UP" else 1 - f) - (market_up if side == "UP" else 1 - market_up)) >= .03:
                out.append(("market_lag", side, f"BTC jumped ${abs(live - before):.0f} in 10 s; market has not caught up yet"))
    return out


def observe(db, slug, now, start, end, opening, live, up_bid, up_ask, bot_up=None, vol=None):
    """Log each side-pointing rule once per round (first time it fires) so it can be checked later."""
    initialize(db)
    for rule, side, message in evaluate(db, slug, now, start, end, opening, live, up_bid, up_ask, bot_up, vol):
        if side and rule in LOGGED:
            db.execute("INSERT OR IGNORE INTO playbook_log(rule,slug,time,side,detail) VALUES (?,?,?,?,?)",
                       (rule, slug, now, side, message))


def settle(db, now):
    initialize(db)
    db.execute("""UPDATE playbook_log SET outcome=(SELECT v.outcome FROM verified_markets v WHERE v.slug=playbook_log.slug
        AND v.verified_at<=?), right=(SELECT (v.outcome=playbook_log.side) FROM verified_markets v
        WHERE v.slug=playbook_log.slug AND v.verified_at<=?) WHERE outcome IS NULL""", (now, now))


def stats(db):
    """Live record of each logged rule: does it still hold here?"""
    try:
        rows = db.execute("SELECT rule, count(*), sum(right) FROM playbook_log WHERE outcome IS NOT NULL GROUP BY rule").fetchall()
    except Exception:            # table not created yet (read-only report on an old database)
        rows = []
    out = {}
    for rule, n, right in rows:
        r = BY_ID.get(rule)
        rate = (right or 0) / n
        expect = r["expect"] if r else None
        if n < 30:
            verdict = f"too early ({n} of 30 rounds)"
        elif expect is None:
            verdict = "logged"
        else:
            se = (rate * (1 - rate) / n) ** .5
            verdict = "confirming" if abs(rate - expect) <= 2 * se + .03 else "NOT confirming: review this rule"
        out[rule] = dict(rounds=n, right=right or 0, rate=round(rate, 3), verdict=verdict)
    return out


def path_status(db):
    """Which path the adaptive bot would copy right now, and why."""
    from . import fastfav
    try:
        scores = {rule: fastfav.score(db, rule) for rule in fastfav.ADAPT_SOURCES}
    except Exception:
        return dict(text="Adaptive bot not started yet", scores={})
    working = [(s, rule, n) for rule, (s, n, src) in scores.items() if s > 0]
    names = {r: fastfav.ACCOUNTS.get(r, (r,))[0] for r in scores}
    if working:
        s, rule, n = max(working)
        text = f"Adaptive follows {names[rule]} ({n} live trades, {100 * s:+.1f}c per $1 after safety margin)"
    else:
        waiting = ", ".join(f"{names[r]} {n}/{fastfav.ADAPT_MIN}" for r, (s, n, src) in scores.items() if n < fastfav.ADAPT_MIN)
        text = "Adaptive sits out: no path is making money yet" + (f" · live trades so far: {waiting}" if waiting else "")
    return dict(text=text, scores={r: dict(score=round(s, 4), trades=n, source=src) for r, (s, n, src) in scores.items()})


def read(db, slug, now, start, end, opening, live, up_bid, up_ask, bot_up=None, vol=None):
    """Plain-English market read for the screens: trend, what to look for, cautions, and the path."""
    lines = []
    if live is not None and opening:
        lead = live - opening
        moves = f" ({abs(lead) / vol['move']:.1f} typical moves)" if vol and vol.get("move") else ""
        lines.append(dict(kind="TREND", text=f"BTC is ${abs(lead):.0f} {'above' if lead > 0 else 'below'} the line{moves}"))
    if vol:
        lines.append(dict(kind="TREND", text=f"Market mood {vol['level']}: {vol['note']}"))
    for rule, side, message in evaluate(db, slug, now, start, end, opening, live, up_bid, up_ask, bot_up, vol):
        r = BY_ID[rule]
        lines.append(dict(kind=r["kind"] if r["status"] == "USE" else "WATCH", text=message, rule=rule, status=r["status"]))
    lines.append(dict(kind="PATH", text=path_status(db)["text"]))
    return lines


def sheet_rows(db):
    st = stats(db)
    rows = []
    for r in RULES:
        s = st.get(r["id"])
        live = f"{s['right']}/{s['rounds']} right ({100 * s['rate']:.0f}%) · {s['verdict']}" if s else \
            ("no rounds yet" if r["id"] in LOGGED else "standing rule (no side to check)")
        rows.append([r["status"], r["title"], r["look"], r["action"], r["evidence"],
                     "" if r["expect"] is None else f"{100 * r['expect']:.0f}%", live])
    return rows
