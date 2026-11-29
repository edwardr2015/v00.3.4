"""2.1 live trader, against a fake exchange: no real orders are ever sent by these tests."""
import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient

from prophet import live
from prophet.app import create_app
from prophet.store import Store

H = {"X-Prophet-Control": "local-dashboard"}


class FakeOrders:
    def __init__(self, fail=False, fill=True, late=False):
        self.sent, self.previews, self.fail, self.fill, self.late, self.book = [], [], fail, fill, late, {}

    def retrieve(self, order_id):
        return dict(order=self.book.get(order_id, dict(cumQuantity=0)))

    def create(self, req):
        self.sent.append(req)
        if self.fail:
            raise RuntimeError("timeout")
        if not self.fill:
            return dict(id="x", executions=[])
        if self.late:                                   # reply says nothing filled; Polymarket reports the fill later
            oid = "late%d" % len(self.sent)
            self.book[oid] = dict(cumQuantity=req["quantity"], avgPx=dict(value=req["price"]["value"]),
                                  commissionNotionalTotalCollected=dict(value="0.08"))
            return dict(id=oid, executions=[dict(type="EXECUTION_TYPE_NEW", order=dict(cumQuantity=0))])
        px = float(req["price"]["value"])
        if req["intent"].startswith("ORDER_INTENT_SELL"):
            px = max(px, .30)
        return dict(id="o%d" % len(self.sent), executions=[dict(type="EXECUTION_TYPE_FILL", lastShares=str(req["quantity"]),
                    lastPx=dict(value=str(px), currency="USD"), commissionNotionalCollected=dict(value="0.08", currency="USD"))])

    def preview(self, params):
        self.previews.append(params)
        return dict(order=dict(state="ORDER_STATE_NEW"))


class FakeAccount:
    def __init__(self, power=50):
        self.power = power

    def balances(self):
        return dict(balances=[dict(currentBalance=self.power, buyingPower=self.power)])


class FakeClient:
    def __init__(self, **kw):
        self.orders, self.account = FakeOrders(**{k: v for k, v in kw.items() if k in ("fail", "fill", "late")}), FakeAccount(kw.get("power", 50))


def setup(tmp_path, mode="LIVE", **kw):
    store = Store(str(tmp_path / "prophet.sqlite3"))
    create_app(store.path, collect=False, auth_required=False)
    (tmp_path / "live-keys.json").write_text(json.dumps(dict(key_id="k", secret_key="s")))
    (tmp_path / "live-convention.json").write_text(json.dumps(dict(short_price="down")))
    (tmp_path / "live-mode").write_text(mode)
    (tmp_path / "live-follows").write_text(kw.pop("follows", "selective"))
    trader = live.LiveTrader(store)
    trader.client = FakeClient(**kw)
    live.CONFIRM_WAIT = 0
    live.QUOTE = None                                  # tests: no network; recorded book if fresh
    return store, trader


def market(store, now, slug="m1", side="UP", status="OPEN", bid=.55, ask=.57):
    store.put("book", dict(slug=slug, bids=[dict(price=bid, quantity=500)], asks=[dict(price=ask, quantity=500)], timestamp=now))
    store.put("health_market", dict(ok=True, checked=now))
    with store.connect() as db:
        from prophet import selective50
        selective50.initialize(db)
        db.execute("INSERT OR REPLACE INTO selective50_trades(slug,time,end,side,quantity,cost,status,details) VALUES (?,?,?,?,5,2.9,?,'{}')",
                   (slug, now - 1, now + 100, side, status))


def run(trader, now):
    asyncio.run(trader.step(now))


def test_off_by_default_and_needs_keys_and_convention(tmp_path):
    store = Store(str(tmp_path / "p.sqlite3"))
    assert live.mode(store) == "OFF"
    with pytest.raises(ValueError):
        live.set_mode(store, "preview", "t")                       # no keys yet
    (tmp_path / "live-keys.json").write_text(json.dumps(dict(key_id="k", secret_key="s")))
    assert live.set_mode(store, "preview", "t") == "PREVIEW"
    with pytest.raises(ValueError):
        live.set_mode(store, "live", "t")                          # test order step not done


def test_live_buys_once_with_3_dollar_cap_and_correct_intent(tmp_path):
    store, trader = setup(tmp_path)
    now = time.time()
    market(store, now, side="DOWN")                                # DOWN: buy short at 1-.55 = 45c
    run(trader, now)
    run(trader, now + 1)                                           # second pass: no duplicate order
    sent = trader.client.orders.sent
    assert len(sent) == 1 and sent[0]["intent"] == "ORDER_INTENT_BUY_SHORT"
    assert sent[0]["tif"] == "TIME_IN_FORCE_IMMEDIATE_OR_CANCEL" and sent[0]["price"]["value"] == "0.48"   # 2.6.11: up to 3c over the 45c ask
    assert sent[0]["quantity"] * .46 <= 3
    with store.connect() as db:
        r = db.execute("SELECT * FROM live_orders").fetchone()
    assert r["state"] == "FILLED" and r["cost"] + r["fees"] <= 3.1


def test_error_is_never_retried_and_switches_live_off(tmp_path):
    store, trader = setup(tmp_path, fail=True)
    now = time.time()
    market(store, now)
    run(trader, now)
    run(trader, now + 1)
    assert len(trader.client.orders.sent) == 1 and live.mode(store) == "OFF"


def test_preview_mode_sends_no_orders(tmp_path):
    store, trader = setup(tmp_path, mode="PREVIEW")
    now = time.time()
    market(store, now)
    run(trader, now)
    assert not trader.client.orders.sent and len(trader.client.orders.previews) == 1


def test_guards_stale_book_price_and_exchange_buying_power(tmp_path):
    store, trader = setup(tmp_path)
    now = time.time()
    market(store, now, ask=.93)                                    # above 90c
    run(trader, now)
    market(store, now, slug="m2")
    store.put("health_market", dict(ok=True, checked=now - 10))    # stale book
    run(trader, now)
    with store.connect() as db:
        states = dict(db.execute("SELECT slug, state FROM live_orders").fetchall())
    assert "PRICE_ABOVE_90C" in states["m1"] and "STALE_BOOK" in states["m2"]
    store2, trader2 = setup(tmp_path / "b" if (tmp_path / "b").mkdir() is None else tmp_path, power=1)
    market(store2, now, slug="m3")
    run(trader2, now)
    assert not trader2.client.orders.sent                           # exchange has less than $3


def test_bankroll_never_below_zero_and_daily_loss_stop(tmp_path):
    store, trader = setup(tmp_path)
    store.put("live_start", dict(time=time.time() - 120, balance=50, seen=50))
    with store.connect() as db:
        for i in range(4):                                         # four settled losers today: -$12
            db.execute("""INSERT INTO live_orders(slug,time,mode,side,limit_price,quantity,request,state,filled,cost,fees,pnl,end)
                VALUES (?,?,'LIVE','UP',.5,6,'{}','SETTLED',6,2.92,.08,-3,?)""", (f"old{i}", time.time() - 60, time.time()))
    now = time.time()
    market(store, now)
    run(trader, now)
    assert not trader.client.orders.sent
    with store.connect() as db:
        assert "DAILY_LOSS_LIMIT" in db.execute("SELECT state FROM live_orders WHERE slug='m1'").fetchone()[0]
        assert live.ledger(db)["cash"] == 50 - 12


def test_reversal_exit_sells_once_and_settles_pnl(tmp_path):
    store, trader = setup(tmp_path)
    now = time.time()
    market(store, now, side="UP")
    run(trader, now)                                               # bought UP
    market(store, now + 5, side="UP", status="SOLD", bid=.30, ask=.32)   # paper Selective sold: model flipped
    run(trader, now + 5)
    run(trader, now + 6)
    sells = [r for r in trader.client.orders.sent if r["intent"] == "ORDER_INTENT_SELL_LONG"]
    assert len(sells) == 1 and sells[0]["price"]["value"] == "0.29"
    with store.connect() as db:
        db.execute("INSERT INTO verified_markets VALUES ('m1',?,?,'DOWN',1,0,?,'f','{}')", (now - 200, now + 100, now + 110))
        trader._settle(db)
        r = db.execute("SELECT * FROM live_orders WHERE slug='m1'").fetchone()
    assert r["exit_state"] == "SOLD" and r["pnl"] == pytest.approx(r["exit_proceeds"] - r["exit_fees"] - r["cost"] - r["fees"])


def test_mode_switch_only_local_and_live_needs_confirmation(tmp_path):
    store = Store(str(tmp_path / "p.sqlite3"))
    app = create_app(store.path, collect=False, auth_required=False)
    (tmp_path / "live-keys.json").write_text(json.dumps(dict(key_id="k", secret_key="s")))
    (tmp_path / "live-convention.json").write_text(json.dumps(dict(short_price="down")))
    with TestClient(app) as c:
        assert c.post("/api/live/mode/live", headers=H).status_code == 428
        assert c.post("/api/live/mode/live", headers=dict(H, **{"X-Prophet-Confirm": "real-money"})).json() == {"mode": "LIVE"}
        assert c.get("/api/live").json()["mode"] == "LIVE"
        c.post("/api/control/emergency", headers=H)                # emergency stop turns real trading off
        assert c.get("/api/live").json()["mode"] == "OFF"


def test_watchdog_resumes_paper_after_disconnect_only_if_owner_chose_running(tmp_path):
    from prophet import watchdog
    store = Store(str(tmp_path / "p.sqlite3"))
    app = create_app(store.path, collect=False, auth_required=False)
    paper = app.state.paper
    now = time.time()
    fresh = dict(ok=True, checked=now)
    store.put("health_reference", fresh); store.put("health_market", fresh)
    paper.mode("OFF")
    assert watchdog.check(store, paper, now) is None                 # owner never chose running
    watchdog.remember(store, "resume")
    store.put("health_market", dict(ok=False, checked=now))
    assert watchdog.check(store, paper, now) == "WAITING_FOR_CONNECTION"
    store.put("health_market", fresh)
    assert watchdog.check(store, paper, now) == "RESUMED" and store.get("mode") == "SIMULATE"
    paper.mode("OFF"); watchdog.remember(store, "pause")
    assert watchdog.check(store, paper, now) is None                 # owner paused: stays paused
    watchdog.remember(store, "resume"); store.put("emergency", True)
    assert watchdog.check(store, paper, now) is None                 # emergency stop: never auto-resume
    assert live.mode(store) == "OFF"                                 # and it never touches real money


def adaptive_trade(store, now, slug="m1", side="UP", status="OPEN", bid=.55, ask=.57, rule="adaptive"):
    store.put("book", dict(slug=slug, bids=[dict(price=bid, quantity=500)], asks=[dict(price=ask, quantity=500)], timestamp=now))
    store.put("health_market", dict(ok=True, checked=now))
    with store.connect() as db:
        from prophet import fastfav
        fastfav.initialize(db)
        db.execute("DELETE FROM fast_trades WHERE slug=? AND rule=?", (slug, rule))
        db.execute("""INSERT INTO fast_trades(rule,slug,end,side,time,price,quantity,cost,status,details)
            VALUES (?,?,?,?,?,?,4,2.9,?,'{}')""", (rule, slug, now + 100, side, now - 1, ask, status))


def test_real_money_can_follow_the_adaptive_account_and_its_danger_exit(tmp_path):
    store, trader = setup(tmp_path)
    now = time.time()
    market(store, now, slug="sel", side="DOWN")                    # a Selective trade exists too
    live.set_follows(store, "adaptive")
    adaptive_trade(store, now, rule="g30_wide")                    # other paths are ignored
    run(trader, now)
    assert not trader.client.orders.sent
    adaptive_trade(store, now, side="UP")
    run(trader, now)
    run(trader, now + 1)
    buys = [r for r in trader.client.orders.sent if r["intent"] == "ORDER_INTENT_BUY_LONG"]
    assert len(buys) == 1 and buys[0]["marketSlug"] == "m1"
    adaptive_trade(store, now + 5, side="UP", status="SOLD", bid=.30, ask=.32)   # danger exit on paper
    run(trader, now + 5)
    sells = [r for r in trader.client.orders.sent if r["intent"] == "ORDER_INTENT_SELL_LONG"]
    assert len(sells) == 1


def test_go_live_starts_at_zero_with_real_balance_and_never_counts_new_deposits(tmp_path):
    store, trader = setup(tmp_path, mode="OFF", power=37.5)
    with store.connect() as db:
        live.initialize(db)
        db.execute("""INSERT INTO live_orders(slug,time,mode,side,limit_price,quantity,request,state,filled,cost,fees,pnl,end)
            VALUES ('old',?,'LIVE','UP',.5,6,'{}','SETTLED',6,2.92,.08,-3,?)""", (time.time() - 90000, time.time()))
    (tmp_path / "live-mode").write_text("PREVIEW")
    live.set_mode(store, "live", "test")                            # new session
    now = time.time()
    market(store, now)
    run(trader, now)
    with store.connect() as db:
        l = live.ledger(db)
    assert l["bankroll"] == 37.5 and l["trades"] == 0 and l["pnl"] == 0     # old results not counted
    trader.client.account.power = 500                               # owner deposits more later
    market(store, now + 400, slug="m2")
    run(trader, now + 400)
    with store.connect() as db:
        assert live.ledger(db)["bankroll"] == 37.5                    # the bot never re-ups itself


def test_auto_sits_out_until_a_path_is_proven_then_follows_it(tmp_path):
    store, trader = setup(tmp_path, follows="auto")
    now = time.time()
    market(store, now)                                              # Selective has an open trade
    run(trader, now)
    assert not trader.client.orders.sent                            # nothing proven: sits out
    with store.connect() as db:
        for i in range(40):                                         # 40 settled Selective trades, all small wins
            db.execute("INSERT INTO selective50_trades(slug,time,end,side,quantity,cost,status,pnl,details) VALUES (?,?,?,?,5,2.9,'SETTLED',?,'{}')",
                       (f"h{i}", now - 5000 + i, now - 4000 + i, "UP", .3 + (i % 3) * .1))
    market(store, now + 1, slug="m2")
    run(trader, now + 1)
    sent = trader.client.orders.sent
    assert len(sent) == 1 and sent[0]["marketSlug"] == "m2"
    with store.connect() as db:
        assert db.execute("SELECT path FROM live_orders WHERE slug='m2'").fetchone()[0] == "selective"


def test_sim_book_runs_in_background_never_forces_and_copies_results(tmp_path):
    from prophet import simbook
    store, trader = setup(tmp_path, mode="OFF", follows="auto")
    now = time.time()
    market(store, now)                                              # Selective open trade, nothing proven yet
    run(trader, now)
    with store.connect() as db:
        assert simbook.ledger(db)["trades"] == 0 and simbook.ledger(db)["open"] == 0   # sits out
        for i in range(40):
            db.execute("INSERT INTO selective50_trades(slug,time,end,side,quantity,cost,status,pnl,details) VALUES (?,?,?,?,5,2.9,'SETTLED',?,'{}')",
                       (f"h{i}", now - 5000 + i, now - 4000 + i, "UP", .3 + (i % 3) * .1))
    market(store, now + 1, slug="m2")
    run(trader, now + 1)                                            # real money OFF: no orders...
    assert not trader.client.orders.sent
    with store.connect() as db:
        assert simbook.ledger(db)["open"] == 1                     # ...but the sim book took it
        db.execute("UPDATE selective50_trades SET status='SETTLED', pnl=1.45 WHERE slug='m2'")   # +50% on paper
    run(trader, now + 2)
    with store.connect() as db:
        l = simbook.ledger(db)
    assert l["trades"] == 1 and abs(l["pnl"] - .5) < 1e-6 and l["cash"] == 50.5 - 1 * l["open"]   # 2.6.17: $1 trades


def test_cap_50_and_fade_guard_pauses_a_losing_pinned_path(tmp_path):
    store, trader = setup(tmp_path, mode="OFF", power=123.52)
    (tmp_path / "live-mode").write_text("PREVIEW")
    live.set_mode(store, "live", "test")
    now = time.time()
    market(store, now)
    run(trader, now)
    with store.connect() as db:
        assert live.ledger(db)["bankroll"] == 50                     # capped at $50 of the $123.52 account
        for i in range(50):                                          # Selective loses over its last 50 trades
            db.execute("INSERT INTO selective50_trades(slug,time,end,side,quantity,cost,status,pnl,details) VALUES (?,?,?,?,5,2.9,'SETTLED',?,'{}')",
                       (f"l{i}", now - 9000 + i, now - 8000 + i, "UP", -1.0 if i % 2 else .5))
        assert live.faded(db, "selective")
        assert live._followed_key(store, db) is None                 # paused, AUTO finds nothing proven


def test_clear_lock_button_approves_old_requests_and_resumes(tmp_path):
    from fastapi.testclient import TestClient
    store = Store(str(tmp_path / "p.sqlite3"))
    app = create_app(store.path, collect=False, auth_required=False)
    with TestClient(app) as c:
        store.put("emergency", True)
        r = c.post("/api/clear-lock", headers={"X-Prophet-Control": "local-dashboard"})
        assert store.get("emergency", True) is False
        assert r.status_code in (200, 409)                           # 409 only if market data is not ready in a test
        assert live.mode(store) == "OFF"                             # real money untouched


def test_fill_is_confirmed_with_polymarket_when_the_reply_says_not_filled(tmp_path):
    store, trader = setup(tmp_path, late=True)
    now = time.time()
    market(store, now)
    run(trader, now)
    with store.connect() as db:
        r = db.execute("SELECT * FROM live_orders WHERE slug='m1'").fetchone()
    assert r["state"] == "FILLED" and r["filled"] > 0 and r["fees"] == .08    # counted, so brakes and cash are right


def test_reconcile_corrects_old_not_filled_records(tmp_path):
    store, trader = setup(tmp_path)
    now = time.time()
    trader.client.orders.book["old1"] = dict(cumQuantity=5, avgPx=dict(value="0.55"), commissionNotionalTotalCollected=dict(value="0.10"))
    with store.connect() as db:
        live.initialize(db)
        db.execute("""INSERT INTO live_orders(slug,time,mode,side,limit_price,quantity,request,response,state,filled,end)
            VALUES ('old',?,'LIVE','UP',.56,5,'{}','{"id": "old1"}','NOT_FILLED',0,?)""", (now - 600, now - 300))
    run(trader, now)
    with store.connect() as db:
        r = db.execute("SELECT * FROM live_orders WHERE slug='old'").fetchone()
        ev = [e["kind"] for e in db.execute("SELECT kind FROM live_events")]
    assert r["state"] == "FILLED" and r["filled"] == 5 and abs(r["cost"] - 2.75) < 1e-9 and "RECONCILED" in ev


# ---------------- 2.6.11 ----------------

def test_down_fill_reported_in_up_terms_is_recorded_at_the_real_down_price(tmp_path):
    store, trader = setup(tmp_path)
    (tmp_path / "live-convention.json").write_text(json.dumps(dict(short_price="up")))
    now = time.time()
    market(store, now, side="DOWN", bid=.33, ask=.35)              # DOWN costs 1-.33 = 67c
    run(trader, now)
    sent = trader.client.orders.sent[0]
    assert sent["intent"] == "ORDER_INTENT_BUY_SHORT" and sent["price"]["value"] == "0.30"   # 70c DOWN, written as UP 30c
    with store.connect() as db:
        r = db.execute("SELECT * FROM live_orders").fetchone()
    assert abs(r["avg_price"] - .70) < 1e-9 and abs(r["cost"] - r["filled"] * .70) < 1e-9   # not 30c


def test_old_down_records_are_corrected_once(tmp_path):
    store, _ = setup(tmp_path)
    with store.connect() as db:
        live.initialize(db)
        db.execute("""INSERT INTO live_orders(slug,time,mode,side,limit_price,quantity,request,state,end,filled,avg_price,cost,fees,outcome,pnl)
            VALUES ('d1',1,'LIVE','DOWN',.68,4.26,?, 'SETTLED',300,4.26,.33,1.4058,.1,'DOWN',2.7542)""",
                   (json.dumps(dict(price=dict(value="0.32"))),))
        assert live.fix_down_records(db, "up") == ["d1"]
        assert live.fix_down_records(db, "up") == []              # never twice
        r = db.execute("SELECT * FROM live_orders").fetchone()
        assert abs(r["avg_price"] - .67) < 1e-9 and abs(r["cost"] - 4.26 * .67) < 1e-9
        assert abs(r["pnl"] - (4.26 - 4.26 * .67 - .1)) < 1e-6


def test_losing_streak_pause_survives_switching_live_off_and_on(tmp_path):
    store, trader = setup(tmp_path)
    now = time.time()
    with store.connect() as db:
        live.initialize(db)
        for i in range(5):                                          # 2.6.12b: 5 losses in a row
            db.execute("""INSERT INTO live_orders(slug,time,mode,side,limit_price,quantity,request,state,end,filled,cost,fees,pnl)
                VALUES (?,?, 'LIVE','UP',.5,6,'{}','SETTLED',?,6,3,0,-3)""", (f"L{i}", now - 1500 + i * 300, now - 1200 + i * 300))
    live.set_mode(store, "OFF", "test")
    (tmp_path / "live-mode").write_text("LIVE")                   # owner switches it back on
    market(store, now, slug="m9")
    run(trader, now)
    assert trader.client.orders.sent == []
    with store.connect() as db:
        assert "COOLING_OFF_AFTER_LOSING_STREAK" in db.execute("SELECT state FROM live_orders WHERE slug='m9'").fetchone()[0]
        assert live.cooling_off(db, now + 1800) == 0               # pause ends after 30 minutes


def test_now_card_says_playing_or_skipping_and_stop_works_from_anywhere(tmp_path):
    store, trader = setup(tmp_path)
    app = create_app(store.path, collect=False, auth_required=False)
    c = TestClient(app)
    now = time.time()
    store.put("market", dict(slug="m1"))
    market(store, now)
    run(trader, now)
    card = c.get("/api/live/now").json()
    assert card["mode"] == "LIVE" and card["status"] == "PLAYING" and "UP" in card["detail"]
    store.put("market", dict(slug="m2"))
    assert c.get("/api/live/now").json()["status"] == "WAITING"
    r = c.post("/api/live/mode/off", headers=H)
    assert r.status_code == 200 and live.mode(store) == "OFF"
    assert c.get("/api/live/now").json()["status"] == "OFF"
    page = c.get("/command").text                                  # 2.6.12b: redirects to the one page
    assert 'id="r-stop"' in page and 'id="r-status"' in page


def test_balance_breakdown_adds_up_to_the_polymarket_balance(tmp_path):
    store, _ = setup(tmp_path)
    store.put("live_start", dict(time=1000, balance=123.47, seen=147.02))
    acts = [dict(type="ACTIVITY_TYPE_REFERRAL_BONUS", accountBalanceChange=dict(status="ACCOUNT_BALANCE_CHANGE_STATUS_COMPLETED",
                 amount=dict(value="20"), updateTime="2026-11-29T13:50:12Z")),
            dict(type="ACTIVITY_TYPE_ACCOUNT_DEPOSIT", accountBalanceChange=dict(status="ACCOUNT_BALANCE_CHANGE_STATUS_PENDING",
                 amount=dict(value="100"), updateTime="2026-11-29T13:50:12Z"))]
    store.put("live_cash_moves", dict(total=live.cash_moves(acts, 1000), checked=1))
    with store.connect() as db:
        live.initialize(db)
        b = live.balance_breakdown(store, db)
    assert b["deposits_bonuses"] == 20                               # pending deposit not counted
    assert abs(b["start"] + b["bot"] - b["bot_open"] + b["deposits_bonuses"] + b["other"] - b["now"]) < 1e-9


def test_main_model_trust_learns_from_its_own_trades(tmp_path):
    import sqlite3
    from prophet import unified
    db = sqlite3.connect(":memory:"); db.row_factory = sqlite3.Row
    db.executescript("""CREATE TABLE unified_trades(slug,time,side,up,details);
        CREATE TABLE unified_rounds(slug,end); CREATE TABLE verified_markets(slug,end,outcome,verified_at);""")
    for i in range(100):                                             # model says 70%, market 50%, wins 55%
        db.execute("INSERT INTO unified_trades VALUES (?,?,?,?,?)", (f"s{i}", i, "UP", .7, json.dumps(dict(midpoint=.5))))
        db.execute("INSERT INTO unified_rounds VALUES (?,?)", (f"s{i}", 10 + i))
        db.execute("INSERT INTO verified_markets VALUES (?,?,?,?)", (f"s{i}", 10 + i, "UP" if i % 20 < 11 else "DOWN", 10 + i))
    k, n = unified.trust(db, 10_000)
    assert n == 100 and abs(k - .25) < .01                           # 50% + .25*(70-50) = 55%


# ---------------- 2.6.12 ----------------

def fake_quote(bid, ask, slow=False, fail=False):
    def q(slug, timeout):
        if fail:
            raise RuntimeError("down")
        if slow:
            time.sleep(live.FRESH_MAX_AGE + .1)
        return dict(bid=bid, ask=ask, bid_size=40, ask_size=60, source="bbo", cache="MISS")
    return q


def test_order_is_priced_from_a_fresh_quote_and_the_quote_is_saved(tmp_path):
    store, trader = setup(tmp_path)
    live.QUOTE = fake_quote(.60, .62)                              # the recorded book (55/57) is out of date
    now = time.time()
    market(store, now, side="UP", bid=.55, ask=.57)
    run(trader, now)
    sent = trader.client.orders.sent[0]
    assert sent["price"]["value"] == "0.65"                        # fresh 62c ask + 3c, not 57c + 3c
    with store.connect() as db:
        b = json.loads(db.execute("SELECT book FROM live_orders").fetchone()[0])
    assert b["asks"][0]["price"] == .62 and b["took"] < 2


def test_no_order_when_the_fresh_quote_is_slow_or_missing(tmp_path):
    for kind in ("slow", "fail"):
        store, trader = setup(tmp_path / kind)
        live.QUOTE = fake_quote(.60, .62, **{kind: True})
        now = time.time()
        market(store, now)
        run(trader, now)
        assert not trader.client.orders.sent
        with store.connect() as db:
            state = db.execute("SELECT state FROM live_orders").fetchone()[0]
        assert ("TOO_SLOW" if kind == "slow" else "NO_FRESH_PRICE") in state


# ---------------- 2.6.16 ----------------

def test_stop_test_copies_entries_and_stop_sells_below_30c_only_when_not_wild(tmp_path, monkeypatch):
    from prophet import simbook, stopbook
    store, trader = setup(tmp_path, mode="OFF", follows="selective")
    now = time.time()
    market(store, now, side="UP", bid=.60, ask=.62)                # Selective opens; sim book copies it
    run(trader, now)
    with store.connect() as db:
        assert simbook.ledger(db)["open"] == 1
        stopbook.step(db, now)
        t = {r["rule"]: r for r in db.execute("SELECT * FROM stop_trades")}
        assert set(t) == {"stop_hold", "stop_30", "tp_120", "tp_130", "skip_wild"} and t["stop_30"]["price"] == .62
    monkeypatch.setattr(stopbook, "_regime", lambda db, now: "CALM")
    store.put("book", dict(slug="m1", bids=[dict(price=.25, quantity=50)], asks=[dict(price=.27, quantity=50)], timestamp=now + 5))
    with store.connect() as db:
        stopbook.step(db, now + 5)
        t = {r["rule"]: r for r in db.execute("SELECT * FROM stop_trades")}
        assert t["stop_30"]["status"] == "SOLD" and t["stop_hold"]["status"] == "OPEN"
        db.execute("INSERT INTO verified_markets VALUES ('m1',?,?,'DOWN',1,0,?,'f','{}')", (now - 200, now + 100, now + 110))
        stopbook.step(db, now + 120)
        s = stopbook.summary(db)
    assert s["stop"]["saved"] == 1 and s["hold"]["full_losses"] == 1 and s["stop"]["net"] > s["hold"]["net"]


def test_wild_market_does_not_trigger_the_stop(tmp_path, monkeypatch):
    from prophet import stopbook
    store, trader = setup(tmp_path, mode="OFF", follows="selective")
    now = time.time()
    market(store, now, side="UP", bid=.60, ask=.62)
    run(trader, now)
    monkeypatch.setattr(stopbook, "_regime", lambda db, now: "WILD")
    store.put("book", dict(slug="m1", bids=[dict(price=.25, quantity=50)], asks=[dict(price=.27, quantity=50)], timestamp=now + 5))
    with store.connect() as db:
        stopbook.step(db, now)
        stopbook.step(db, now + 5)
        assert db.execute("SELECT status FROM stop_trades WHERE rule='stop_30'").fetchone()[0] == "OPEN"


def test_paths_count_only_trades_made_with_live_prices(tmp_path):
    from prophet import paths
    store, trader = setup(tmp_path, mode="OFF")
    now = time.time()
    with store.connect() as db:
        from prophet import selective50
        selective50.initialize(db)
        for i in range(40):                                          # 40 old (stale-price) winners
            db.execute("INSERT INTO selective50_trades(slug,time,end,side,quantity,cost,status,pnl,details) VALUES (?,?,?,?,5,2.9,'SETTLED',?,'{}')",
                       (f"h{i}", now - 9000 + i, now - 8000 + i, "UP", .5))
        assert paths.record(db, "selective")["status"] == "PROVEN"
    store.put("fresh_since", now - 100)                               # 2.6.16 started: old trades no longer count
    with store.connect() as db:
        r = paths.record(db, "selective")
    assert r["trades"] == 0 and r["status"].startswith("LEARNING")



# ---------------- 2.6.17 ----------------

def test_take_profit_copies_sell_at_their_multiple(tmp_path, monkeypatch):
    from prophet import stopbook
    store, trader = setup(tmp_path, mode="OFF", follows="selective")
    now = time.time()
    market(store, now, side="UP", bid=.58, ask=.60)
    run(trader, now)
    monkeypatch.setattr(stopbook, "_regime", lambda db, now: "NORMAL")
    with store.connect() as db:
        stopbook.step(db, now)
    store.put("book", dict(slug="m1", bids=[dict(price=.73, quantity=50)], asks=[dict(price=.75, quantity=50)], timestamp=now + 5))
    with store.connect() as db:
        stopbook.step(db, now + 5)                                   # 73c >= 1.2 x 60c = 72c, < 78c
        t = {r["rule"]: r["status"] for r in db.execute("SELECT rule, status FROM stop_trades")}
    assert t["tp_120"] == "SOLD" and t["tp_130"] == "OPEN" and t["stop_hold"] == "OPEN"


def test_real_money_skips_wild_markets_only_after_skip_wild_beats_holding(tmp_path, monkeypatch):
    from prophet import stopbook
    store, trader = setup(tmp_path, follows="selective")
    now = time.time()
    monkeypatch.setattr(stopbook, "_regime", lambda db, now: "WILD")
    with store.connect() as db:
        stopbook.initialize(db)
        for i in range(30):                                          # holding lost on wild rounds; skipping avoided them
            db.execute("INSERT INTO stop_trades(rule,slug,side,time,price,quantity,cost,status,pnl) VALUES ('stop_hold',?,?,?,.6,1.6,1,'SETTLED',?)",
                       (f"h{i}", "UP", i, -1.0 if i % 3 == 0 else .5))
            if i % 3:
                db.execute("INSERT INTO stop_trades(rule,slug,side,time,price,quantity,cost,status,pnl) VALUES ('skip_wild',?,?,?,.6,1.6,1,'SETTLED',.5)",
                           (f"h{i}", "UP", i))
        assert stopbook.skip_wild(db)
    market(store, now)
    run(trader, now)
    assert not trader.client.orders.sent
    with store.connect() as db:
        assert "WILD_MARKET_SKIPPED" in db.execute("SELECT state FROM live_orders WHERE slug='m1'").fetchone()[0]


def test_real_trades_are_one_dollar(tmp_path):
    store, trader = setup(tmp_path)
    now = time.time()
    market(store, now, side="UP", bid=.55, ask=.57)
    run(trader, now)
    sent = trader.client.orders.sent[0]
    assert sent["quantity"] * float(sent["price"]["value"]) <= 1.0
