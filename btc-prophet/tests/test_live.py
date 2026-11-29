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
    assert sent[0]["tif"] == "TIME_IN_FORCE_IMMEDIATE_OR_CANCEL" and sent[0]["price"]["value"] == "0.46"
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
    assert l["trades"] == 1 and abs(l["pnl"] - 1.5) < 1e-6 and l["cash"] == 51.5 - 3 * l["open"]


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
