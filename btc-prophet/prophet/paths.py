"""2.6.7 Logic paths: every paper strategy read the same way, ranked, and the autonomous choice.

A path is PROVEN when it has at least MIN_TRADES settled live paper trades and its average profit per $1,
minus two standard errors (a safety margin), is above zero. In AUTO mode real money copies the best
proven path; when it stops qualifying the bot drops it at once and moves to the next proven one, or sits
out. Paper only here: this module never places orders.
"""
import math

MIN_TRADES, WINDOW, STAKE = 30, 200, 3.0

# key, name, what it does, SQL returning (slug, side, end, time, cost, status, pnl) with status OPEN/SOLD/SETTLED
_FAST = "SELECT slug, side, end, time, cost, status, pnl FROM fast_trades WHERE rule='{r}'"
_SHADOW = "SELECT slug, side, end, time, cost, status, pnl FROM shadow_rule_trades WHERE rule='{r}'"
_FRESH = ("SELECT slug, side, end, filled AS time, price*quantity+fee AS cost, "
          "CASE status WHEN 'FILLED' THEN 'OPEN' ELSE status END AS status, pnl FROM fresh_trades "
          "WHERE rule='{r}' AND status IN ('FILLED','SETTLED')")
PATHS = [
    dict(key="main", name="Main $1,000 model", does="Momentum model, every round it likes",
         sql="SELECT t.slug, t.side, r.end, t.time, t.cost, t.status, t.pnl FROM unified_trades t JOIN unified_rounds r ON r.slug=t.slug",
         table="unified_trades"),
    dict(key="selective", name="Selective rule", does="Official-rule model, only strong edges; sells on reversal",
         sql="SELECT slug, side, end, time, cost, status, pnl FROM selective50_trades", table="selective50_trades"),
    dict(key="settlement_model", name="Official-rule model", does="Settlement-rule forecast vs price",
         sql=_FRESH.format(r="settlement_model"), table="fresh_trades"),
    dict(key="settlement_live", name="Official rule + live feeds", does="Same, using live exchange prices",
         sql=_FRESH.format(r="settlement_live"), table="fresh_trades"),
    dict(key="g30_wide", name="G30 wide", does="BTC $30+ past the line and moving, 1:00-2:45, 70-92c, hold",
         sql=_FAST.format(r="g30_wide"), table="fast_trades"),
    dict(key="fast_hold", name="G30 fast favourite (hold)", does="Same at 70-85c, hold", sql=_FAST.format(r="fast_hold"), table="fast_trades"),
    dict(key="fast_scalp", name="G30 take-profit", does="Same at 70-85c, sells at first profit / reversal",
         sql=_FAST.format(r="fast_scalp"), table="fast_trades"),
    dict(key="big_jump", name="Big jump", does="BTC jumps $25+ in 10 s and the market lags", sql=_FAST.format(r="big_jump"), table="fast_trades"),
    dict(key="skip_minute_2", name="Skip minute 2", does="Test rule (2.0)", sql=_SHADOW.format(r="skip_minute_2"), table="shadow_rule_trades"),
    dict(key="cheap_40_55", name="Cheap 40-55c", does="Test rule (2.0)", sql=_SHADOW.format(r="cheap_40_55"), table="shadow_rule_trades"),
    dict(key="gap_40_49", name="Gap 40-49", does="Test rule (2.0)", sql=_SHADOW.format(r="gap_40_49"), table="shadow_rule_trades"),
    dict(key="agree_90s", name="Agree at 90 s", does="Test rule (2.0)", sql=_SHADOW.format(r="agree_90s"), table="shadow_rule_trades"),
    dict(key="reality_check", name="Reality check", does="Test rule (2.0)", sql=_SHADOW.format(r="reality_check"), table="shadow_rule_trades"),
]
BY_KEY = {p["key"]: p for p in PATHS}


def _table(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def rows(db, key):
    p = BY_KEY[key]
    if not _table(db, p["table"]) or (p["key"] == "main" and not _table(db, "unified_rounds")):
        return []
    return db.execute(p["sql"]).fetchall()


def fresh_since(db):
    """2.6.16: paper results before Polymarket's cached-book fix used prices up to 20 s old; AUTO and the
    PROVEN labels count only trades from this moment (set when 2.6.16 first starts)."""
    try:
        row = db.execute("SELECT payload FROM state WHERE key='fresh_since'").fetchone()
        return float(row[0]) if row else None
    except Exception:  # noqa: BLE001
        return None


def record(db, key):
    """Live paper record of one path, judged the same way for all."""
    data = rows(db, key)
    since = fresh_since(db)
    done = [r for r in data if r[6] is not None and r[4] and (since is None or (r[3] or 0) >= since)]
    done.sort(key=lambda r: r[3] or 0)
    returns = [r[6] / r[4] for r in done]
    recent = returns[-WINDOW:]
    n = len(returns)
    mean = sum(recent) / len(recent) if recent else None
    sd = math.sqrt(sum((x - mean) ** 2 for x in recent) / len(recent)) if recent else None
    score = (mean - 2 * sd / math.sqrt(len(recent))) if recent else None
    lo = (mean - 2 * sd / math.sqrt(len(recent))) if recent else None
    hi = (mean + 2 * sd / math.sqrt(len(recent))) if recent else None
    wins = sum(x > 0 for x in returns)
    streak = 0
    for x in reversed(returns):
        if x > 0:
            streak += 1
        else:
            break
    if n >= MIN_TRADES and score is not None and score > 0:
        status = "PROVEN"
    elif n >= MIN_TRADES and hi is not None and hi < 0:
        status = "LOSING"
    elif n >= MIN_TRADES:
        status = "NO EDGE YET"
    else:
        status = f"LEARNING {n}/{MIN_TRADES}"
    return dict(key=key, name=BY_KEY[key]["name"], does=BY_KEY[key]["does"], trades=n, wins=wins,
                win_rate=(wins / n) if n else None, net=round(sum(r[6] for r in done), 2),
                per_dollar=mean, low=lo, high=hi, score=score, status=status, win_streak=streak,
                at_3=round(sum(returns) * STAKE, 2), open=sum(1 for r in data if r[5] == "OPEN"))


def board(db):
    """All paths ranked (proven first, then by score), with each one's share of all paper profit."""
    recs = [record(db, p["key"]) for p in PATHS]
    total = sum(r["at_3"] for r in recs if r["at_3"] > 0) or 0
    for r in recs:
        r["attribution"] = round(r["at_3"] / total, 3) if total and r["at_3"] > 0 else 0.0
    recs.sort(key=lambda r: (r["status"] != "PROVEN", -(r["score"] if r["score"] is not None else -9)))
    return recs


def choose(db):
    """The path AUTO mode follows right now, or None (sit out)."""
    proven = [r for r in board(db) if r["status"] == "PROVEN"]
    return proven[0] if proven else None


def open_trade(db, key, slug=None):
    """Newest OPEN paper trade of a path (optionally for one round): (slug, side, end) or None."""
    for r in sorted(rows(db, key), key=lambda r: -(r[3] or 0)):
        if r[5] == "OPEN" and (slug is None or r[0] == slug):
            return r
    return None


def sold(db, key, slug):
    return any(r[0] == slug and r[5] == "SOLD" for r in rows(db, key))
