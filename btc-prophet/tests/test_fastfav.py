"""2.6 fast favourite accounts (paper). Live prices come from feed_ticks fixtures."""
from prophet import audit, fastfav, feeds, unified
from prophet.app import create_app
from prophet.store import Store

TERMS = dict(theta=.11, tick=.01, quantum=.01)


def setup(tmp_path):
    store = Store(str(tmp_path / "p.sqlite3"))
    app = create_app(store.path, collect=False, auth_required=False)
    app.state.paper.recover_startup(1000)
    return store


def ticks(db, start, prices):
    """prices: {second: live price}; fills every second in between with the last value."""
    last = None
    for t in range(min(prices), max(prices) + 1):
        last = prices.get(t, last)
        db.execute("INSERT OR REPLACE INTO feed_ticks VALUES (?,?,?,?)", (t, last, 4, "{}"))


def book(bid, ask):
    return dict(bids=[dict(price=bid, quantity=500)], asks=[dict(price=ask, quantity=500)])


def obs(db, now, level, opening=60000.0):
    d = dict(window_start=1000, window_end=1300, book_checked=now, reference_timestamp=now, reference_price=opening,
             opening_price=opening, volatility=.0005, book_timestamp=now)
    fastfav.observe(db, "r", now, d, level, TERMS, "SIMULATE")


def trades(db, rule):
    return db.execute("SELECT * FROM fast_trades WHERE rule=? ORDER BY id", (rule,)).fetchall()


def test_enters_when_live_price_is_30_past_and_moving_and_price_in_band(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        ticks(db, 1000, {1080: 60010.0, 1095: 60045.0})          # +$45 past the line, +$35 in 15 s
        obs(db, 1095, book(.73, .75))
        for rule in ("fast_scalp", "fast_hold"):
            t = trades(db, rule)
            assert len(t) == 1 and t[0]["side"] == "UP" and t[0]["price"] == .75 and t[0]["cost"] <= 3


def test_no_entry_when_too_expensive_too_early_or_not_moving(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        ticks(db, 1000, {1030: 60040.0, 1200: 60040.0})
        obs(db, 1045, book(.73, .75))                              # 0:45 in: too early
        obs(db, 1095, book(.73, .75))                              # not moving
        ticks(db, 1000, {1100: 60000.0, 1115: 60050.0})
        obs(db, 1115, book(.88, .90))                              # 90c: above 85c
        assert not trades(db, "fast_scalp") and not trades(db, "fast_hold")


def test_scalp_takes_profit_after_fees_hold_keeps_position_and_can_reenter(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        ticks(db, 1000, {1080: 60010.0, 1095: 60045.0, 1130: 60060.0})
        obs(db, 1095, book(.73, .75))
        obs(db, 1100, book(.76, .77))                              # +1c: not enough after both fees
        assert trades(db, "fast_scalp")[0]["status"] == "OPEN"
        obs(db, 1105, book(.82, .83))                              # caught up: sell for a real profit
        t = trades(db, "fast_scalp")[0]
        assert t["status"] == "SOLD" and t["exit_reason"] == "PROFIT" and t["pnl"] >= .01
        assert trades(db, "fast_hold")[0]["status"] == "OPEN"     # hold account does not sell
        obs(db, 1130, book(.76, .78))                              # setup again in the same round
        assert len(trades(db, "fast_scalp")) == 2                  # money came back: re-entered
        assert len(trades(db, "fast_hold")) == 1                   # hold: one trade per round


def test_scalp_reversal_exit_and_settlement_and_books_balance(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        ticks(db, 1000, {1080: 60010.0, 1095: 60045.0, 1110: 59990.0})
        obs(db, 1095, book(.73, .75))
        obs(db, 1110, book(.55, .57))                              # BTC crossed back below the line
        t = trades(db, "fast_scalp")[0]
        assert t["status"] == "SOLD" and t["exit_reason"] == "REVERSAL" and t["pnl"] < 0
        db.execute("INSERT INTO verified_markets VALUES ('r',1000,1300,'DOWN',60000,59980,1310,'f','{}')")
        fastfav.settle(db, 1320)
        h = trades(db, "fast_hold")[0]
        assert h["status"] == "SETTLED" and h["pnl"] == -h["cost"]  # held: lost everything
        assert trades(db, "fast_scalp")[0]["outcome"] == "DOWN"   # the sale cut the loss
        assert trades(db, "fast_scalp")[0]["pnl"] > h["pnl"]
        checks = {c["name"]: c for c in audit.run(db)["checks"]}
        assert checks["Test account fast_scalp reconciles"]["status"] == "PASS"
        assert checks["Test account fast_hold reconciles"]["status"] == "PASS"
        names = {a["rule"] for a in fastfav.accounts(db)}
        assert names == {"fast_scalp", "fast_hold", "opening_gap", "big_jump", "g30_wide", "adaptive", "adaptive_hold"}


def test_live_screen_endpoint_and_page(tmp_path):
    from fastapi.testclient import TestClient
    store = Store(str(tmp_path / "p.sqlite3"))
    app = create_app(store.path, collect=False, auth_required=False)
    with TestClient(app) as c:
        assert c.get("/live").status_code == 200
        s = c.get("/api/live-screen").json()
        assert s["decision"]["text"] == "WAITING" and s["real"]["cash"] == 50 and s["live_mode"] == "OFF"


def test_opening_gap_logs_every_call_but_no_longer_trades(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        ticks(db, 1000, {990: 60050.0, 1015: 60050.0})             # live $50 above the line at 0:15
        obs(db, 1015, book(.58, .60))                              # UP 60c: 2.6.3 traded, 2.6.4 only logs
        obs(db, 1020, book(.58, .60))                              # one call per round
        assert not trades(db, "opening_gap")
        db.execute("INSERT INTO verified_markets VALUES ('r',1000,1300,'DOWN',60000,59990,1310,'f','{}')")
        fastfav.settle(db, 1320)
        assert fastfav.calls(db)["opening_gap"] == dict(calls=1, right=0, traded=0, traded_right=0)


def test_opening_gap_call_logged_but_not_traded_when_expensive(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        ticks(db, 1000, {990: 59940.0, 1015: 59940.0})             # $60 below
        obs(db, 1015, book(.10, .12))                              # DOWN costs 90c: no trade, call still logged
        assert not trades(db, "opening_gap")
        assert db.execute("SELECT side, traded FROM fast_calls").fetchone()[:] == ("DOWN", 0)


def calm(db, start, end, price=60000.0):
    """Ten quiet minutes of live prices with small up/down wiggles, so volatility is known."""
    for t in range(start, end):
        db.execute("INSERT OR REPLACE INTO feed_ticks VALUES (?,?,?,?)", (t, price + (1 if t % 2 else -1), 4, "{}"))


def test_big_jump_buys_when_market_is_behind_and_logs_the_call(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        calm(db, 500, 1150)
        ticks(db, 1000, {1150: 60000.0, 1155: 60015.0, 1160: 60032.0})   # +$32 in 10 s at 2:40
        obs(db, 1160, book(.60, .62))                                    # market still at 62c: behind
        t = trades(db, "big_jump")
        assert len(t) == 1 and t[0]["side"] == "UP" and t[0]["cost"] <= 3
        d = __import__("json").loads(t[0]["details"])
        assert d["jump"] >= 25 and d["edge"] >= .03
        obs(db, 1162, book(.60, .62))                                    # one per round
        assert len(trades(db, "big_jump")) == 1
        db.execute("INSERT INTO verified_markets VALUES ('r',1000,1300,'UP',60000,60030,1310,'f','{}')")
        fastfav.settle(db, 1320)
        assert fastfav.calls(db)["big_jump"] == dict(calls=1, right=1, traded=1, traded_right=1)
        assert trades(db, "big_jump")[0]["pnl"] > 0
        checks = {c["name"]: c for c in audit.run(db)["checks"]}
        assert checks["Test account big_jump reconciles"]["status"] == "PASS"


def test_big_jump_skips_when_market_already_caught_up_or_move_small(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        calm(db, 500, 1150)
        ticks(db, 1000, {1150: 60000.0, 1160: 60010.0})                  # only +$10: no call
        obs(db, 1160, book(.55, .57))
        assert not db.execute("SELECT 1 FROM fast_calls WHERE rule='big_jump'").fetchone()
        ticks(db, 1000, {1160: 60010.0, 1170: 60040.0})                  # +$30, but the market is already 99c
        obs(db, 1170, book(.98, .99))
        assert not trades(db, "big_jump")
        row = db.execute("SELECT side, traded FROM fast_calls WHERE rule='big_jump'").fetchone()
        assert tuple(row) == ("UP", 0)                                   # call still logged


def history(db, rule, n=30, pnl=.5):
    """n settled paper trades for a path (other rounds), so the adaptive bot has a live record to judge."""
    for i in range(n):
        db.execute("""INSERT INTO fast_trades(rule,slug,end,side,time,price,quantity,cost,status,closed,pnl,outcome,details)
            VALUES (?,?,?,?,?,?,?,?,'SETTLED',?,?,?,'{}')""", (rule, f"old{i}", 100 + i, "UP", 50 + i, .75, 3.9, 3.0, 110 + i,
                                                               pnl if i % 3 else pnl / 2, "UP"))


def test_adaptive_waits_for_30_live_trades_before_copying(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        ticks(db, 1000, {1080: 60010.0, 1095: 60045.0})
        obs(db, 1095, book(.73, .75))
        assert trades(db, "g30_wide") and not trades(db, "adaptive")      # no live record yet: sits out


def test_wide_band_and_adaptive_copies_only_a_working_path(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        history(db, "g30_wide")
        ticks(db, 1000, {1080: 60010.0, 1095: 60045.0})
        obs(db, 1095, book(.88, .90))                              # 90c: only the 70-92c account buys
        assert not trades(db, "fast_hold") and len([t for t in trades(db, "g30_wide") if t["slug"] == "r"]) == 1
        for rule in ("adaptive", "adaptive_hold"):
            t = trades(db, rule)
            assert len(t) == 1 and t[0]["price"] == .90
            assert __import__("json").loads(t[0]["details"])["path"] == "g30_wide"


def test_adaptive_sits_out_when_the_only_path_is_losing(tmp_path, monkeypatch):
    monkeypatch.setitem(fastfav.ADAPT_PRIOR, "g30_wide", -.01)
    store = setup(tmp_path)
    with store.connect() as db:
        ticks(db, 1000, {1080: 60010.0, 1095: 60045.0})
        obs(db, 1095, book(.73, .75))                              # every G30 path buys; none is "working"
        assert trades(db, "g30_wide") and trades(db, "fast_hold")
        assert not trades(db, "adaptive") and not trades(db, "adaptive_hold")


def test_danger_exit_in_last_minute_and_hold_copy_keeps(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        history(db, "g30_wide")
        ticks(db, 1000, {1080: 60010.0, 1095: 60045.0, 1239: 60045.0, 1240: 60005.0, 1250: 60005.0})
        obs(db, 1095, book(.73, .75))
        obs(db, 1230, book(.90, .91))                              # 70 s left, still far: keep
        assert trades(db, "adaptive")[0]["status"] == "OPEN"
        obs(db, 1250, book(.62, .64))                              # 50 s left, projected average ~ $12 from line
        a = trades(db, "adaptive")[0]
        assert a["status"] == "SOLD" and a["exit_reason"] == "DANGER"
        assert trades(db, "adaptive_hold")[0]["status"] == "OPEN"
        db.execute("INSERT INTO verified_markets VALUES ('r',1000,1300,'DOWN',60000,59995,1310,'f','{}')")
        fastfav.settle(db, 1320)
        acct = {x["rule"]: x for x in fastfav.accounts(db, since=0)}
        assert acct["adaptive"]["sold_then_lost"] == 1 and acct["adaptive"]["net"] > acct["adaptive_hold"]["net"]
        checks = {c["name"]: c for c in audit.run(db)["checks"]}
        for r in ("adaptive", "adaptive_hold"):                         # g30_wide has seeded history rows
            assert checks[f"Test account {r} reconciles"]["status"] == "PASS"


def test_no_new_buys_in_last_minute(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        calm(db, 500, 1245)
        ticks(db, 1000, {1245: 60000.0, 1255: 60035.0})           # big jump with 45 s left
        obs(db, 1255, book(.60, .62))
        assert not trades(db, "big_jump") and not trades(db, "adaptive")


def test_volatility_flag_ranks_against_last_24_hours(tmp_path):
    from fastapi.testclient import TestClient
    from prophet import livescreen
    store = setup(tmp_path)
    with store.connect() as db:
        assert livescreen.volatility(db, 50) is None                     # not enough prices yet
        calm(db, 400, 1000)
        v = livescreen.volatility(db, 999)
        assert v["level"] == "LEARNING" and v["move"] > 0                # needs 6 h of history first
        db.executemany("INSERT OR REPLACE INTO vol_history VALUES (?,?)",
                       [(16 - 400 + i, 1.0 + i / 100) for i in range(400)])   # a day of moves from $1 to $5
        db.execute("DELETE FROM vol_history WHERE minute=16")
        for t in range(1000, 1600):                                      # perfectly quiet now
            db.execute("INSERT OR REPLACE INTO feed_ticks VALUES (?,?,?,?)", (t, 60000.0, 4, "{}"))
        assert livescreen.volatility(db, 1599, record=False)["level"] == "CALM"
        assert livescreen.volatility(db, 999, record=False)["level"] == "EXTREME"   # $1 wiggles: far above $1-5
    app = create_app(store.path, collect=False, auth_required=False)
    with TestClient(app) as c:
        assert "volatility" in c.get("/api/volatility").json()
        assert "volatility" in c.get("/api/live-screen").json()


def test_volatility_history_backfills_from_saved_prices(tmp_path):
    from prophet import livescreen
    store = setup(tmp_path)
    with store.connect() as db:
        calm(db, 100000 - 8 * 3600, 100000)                             # 8 hours of saved live prices
        v = livescreen.volatility(db, 100000)
        assert v["level"] != "LEARNING" and v["rank"] is not None
        assert db.execute("SELECT count(*) FROM vol_history").fetchone()[0] >= 360


def test_playbook_reads_market_logs_rules_and_checks_them(tmp_path):
    from prophet import playbook
    store = setup(tmp_path)
    with store.connect() as db:
        calm(db, 500, 1240)
        ticks(db, 1000, {1240: 60005.0, 1250: 60005.0})
        lines = playbook.read(db, "r", 1250, 1000, 1300, 60000.0, 60005.0, .55, .57, bot_up=.3, vol=None)
        kinds = {l.get("rule") for l in lines}
        assert "danger_zone" in kinds and any(l["kind"] == "PATH" for l in lines)
        playbook.observe(db, "r", 1250, 1000, 1300, 60000.0, 60005.0, .55, .57, bot_up=.3)
        playbook.observe(db, "r", 1150, 1000, 1300, 60000.0, 60005.0, .55, .57, bot_up=.3)   # 2:30 in: disagreement
        logged = {r[0] for r in db.execute("SELECT rule FROM playbook_log")}
        assert {"danger_zone", "market_knows"} <= logged
        db.execute("INSERT INTO verified_markets VALUES ('r',1000,1300,'UP',60000,60004,1310,'f','{}')")
        playbook.settle(db, 1320)
        st = playbook.stats(db)
        assert st["danger_zone"]["right"] == 1 and "too early" in st["danger_zone"]["verdict"]
        rows = playbook.sheet_rows(db)
        assert len(rows) == len(playbook.RULES) and {r[0] for r in rows} == {"USE", "WATCH", "IGNORE"}


def test_playbook_endpoint_and_follow_switch(tmp_path):
    from fastapi.testclient import TestClient
    from prophet import live
    store = Store(str(tmp_path / "p.sqlite3"))
    app = create_app(store.path, collect=False, auth_required=False)
    with TestClient(app) as c:
        p = c.get("/api/playbook").json()
        assert len(p["rules"]) >= 10 and "text" in p["path"]
        assert c.get("/api/live/follow").json()["follows"] == "auto"            # 2.6.7 default: autonomy
        h = {"X-Prophet-Control": "local-dashboard"}
        assert c.post("/api/live/follow/adaptive", headers=h).json()["follows"] == "adaptive"
        assert live.follows(app.state.store) == "adaptive"
        assert c.post("/api/live/follow/everything", headers=h).status_code == 422
        assert live.mode(app.state.store) == "OFF"                      # switching never turns real trading on


def test_audit_flags_stuck_paper_trades_and_info_for_unproven(tmp_path):
    store = setup(tmp_path)
    with store.connect() as db:
        ticks(db, 1000, {1080: 60010.0, 1095: 60045.0})
        obs(db, 1095, book(.73, .75))                                    # opens trades; round ended long ago
        r = audit.run(db, now=5000)
        checks = {c["name"]: c for c in r["checks"]}
        assert checks["No stuck paper trades"]["status"] == "WARN"
        assert checks["No stuck real-money orders"]["status"] == "PASS"
        assert "INFO" in r["totals"]


def test_raw_trades_keep_only_one_hour(tmp_path):
    store = Store(str(tmp_path / "p.sqlite3"))
    store.save_trades([(1, 1000, 100, .1, 1000)])
    store.save_trades([(2, 9000, 100, .1, 9000)])
    with store.connect() as db:
        assert [r[0] for r in db.execute("SELECT id FROM trades")] == [2]


def test_command_center_page_and_data(tmp_path):
    from fastapi.testclient import TestClient
    store = Store(str(tmp_path / "p.sqlite3"))
    app = create_app(store.path, collect=False, auth_required=False)
    with TestClient(app) as c:
        assert c.get("/command").status_code == 200
        s = c.get("/api/command").json()
        assert s["follows"] == "auto" and "sitting out" in s["following"]
        assert len(s["paths"]) == 13 and all("attribution" in p for p in s["paths"])
        assert [x["item"] for x in s["checklist"]][-1] == "Real trading switched LIVE"
        assert len(s["playbook"]) >= 10 and s["revert"] and s["rules_set"] and s["models"]
        assert all(f["clears"] for f in s["flags"])


def test_one_page_app_tabs_and_old_addresses_redirect(tmp_path):
    from fastapi.testclient import TestClient
    store = Store(str(tmp_path / "p.sqlite3"))
    app = create_app(store.path, collect=False, auth_required=False)
    with TestClient(app) as c:
        home = c.get("/").text
        for part in ("Trading", "Research", "Real money switch", "This round", "ls-chart", "t-paths", "Master sheet", "Flags", "Bot and updates", "Paper research", "home.js", "c-live"):
            assert part in home                                           # one page, all sections
        for old, part in (("/command", "paths"), ("/live", "round"), ("/remote", "controls"), ("/research-dashboard", "paper")):
            r = c.get(old, follow_redirects=False)
            assert r.status_code == 307 and r.headers["location"] == "/#" + part
        assert "lightweight-charts" in c.get("/classic").text           # the old dashboard still works inside its tab
        assert c.get("/live?stream=1").status_code == 200 and "ls-chart" in c.get("/live?stream=1").text
        for p in ("/classic/command", "/classic/live", "/classic/remote"):
            assert c.get(p).status_code == 200
