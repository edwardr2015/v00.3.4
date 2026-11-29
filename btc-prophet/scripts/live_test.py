"""Check how Polymarket reads DOWN orders, then (only with --buy) make two tiny real test trades.

    .venv/bin/python -m scripts.live_test          # preview only: sends NO orders
    .venv/bin/python -m scripts.live_test --buy    # about $1: buys 1 DOWN share (finds the price convention), sells it back

Prints the exchange's answers (no keys). Paste the output in the chat so the DOWN price convention
can be confirmed before any $3 trade.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def slug_now():
    start = int(time.time()) // 300 * 300
    return datetime.fromtimestamp(start, timezone.utc).strftime("cpc-btc-updown-5m-%Y-%m-%d-%H%Mz"), start


def amount(x):
    return dict(value=f"{x:.2f}", currency="USD")


def main():
    folder = Path(os.getenv("PROPHET_DB", "data/timing/prophet.sqlite3")).parent
    keys = json.loads((folder / "live-keys.json").read_text())
    from polymarket_us import PolymarketUS
    client = PolymarketUS(key_id=keys["key_id"], secret_key=keys["secret_key"], max_retries=0)
    slug, start = slug_now()
    if time.time() - start > 200:
        print("Less than 100 seconds left in this round; wait for the next one and run again.")
        return 1
    bbo = client.markets.bbo(slug)
    print("Market:", slug)
    print("Best bid/offer (UP side):", json.dumps(bbo)[:400])
    def px(v):
        return float(v["value"] if isinstance(v, dict) else v)
    md = bbo.get("marketData", bbo)
    bid, ask = px(md.get("bestBid") or md["bid"]), px(md.get("bestAsk") or md["ask"])
    down_ask = round(1 - bid, 2)
    print(f"UP ask {ask:.2f}  ->  DOWN ask {down_ask:.2f}")
    base = dict(marketSlug=slug, type="ORDER_TYPE_LIMIT", quantity=1, tif="TIME_IN_FORCE_IMMEDIATE_OR_CANCEL",
                manualOrderIndicator="MANUAL_ORDER_INDICATOR_MANUAL", synchronousExecution=True)
    tests = [("UP buy at UP price", dict(base, intent="ORDER_INTENT_BUY_LONG", price=amount(ask))),
             ("DOWN buy, price written as DOWN price", dict(base, intent="ORDER_INTENT_BUY_SHORT", price=amount(down_ask))),
             ("DOWN buy, price written as UP price", dict(base, intent="ORDER_INTENT_BUY_SHORT", price=amount(1 - down_ask)))]
    for name, req in tests:
        try:
            out = client.orders.preview(dict(request=req))
            o = out.get("order", {})
            print(f"PREVIEW {name}: state={o.get('state')} price={o.get('price')} avgPx={o.get('avgPx')} "
                  f"cash={o.get('cashOrderQty')} fee={o.get('commissionNotionalTotalCollected')}")
        except Exception as exc:  # noqa: BLE001
            print(f"PREVIEW {name}: REFUSED {type(exc).__name__}: {str(exc)[:200]}")
    if "--buy" not in sys.argv:
        print("No orders were sent. Paste everything above into the chat.")
        return 0
    # 2.6.8: automatic DOWN test. Buys ONE DOWN share, trying the two possible price conventions in turn.
    # Orders are fill-now-or-cancel, so a wrong convention simply does not fill (nothing spent).
    if not .25 <= ask <= .75:
        print(f"UP is at {ask:.2f}: too lopsided for a clean test. Run again early in a round when UP is 25-75c.")
        return 1
    from prophet.live import read_fill
    found = None
    for convention in ("down", "up"):
        price = down_ask if convention == "down" else round(1 - down_ask, 2)
        out = client.orders.create(dict(base, intent="ORDER_INTENT_BUY_SHORT", price=amount(price)))   # sent once
        filled, avg, cost, fees = read_fill(out)
        print(f"DOWN buy written the '{convention}' way at {price:.2f}: "
              + (f"FILLED {filled:g} share at {avg:.2f}" if filled else "not filled"))
        if filled:
            found = convention
            break
    if not found:
        print("Neither way filled (thin market?). Nothing was bought. Run again early in the next round.")
        return 1
    time.sleep(2)
    sell = .01 if found == "down" else .99            # sell back at the best available price
    out = client.orders.create(dict(base, intent="ORDER_INTENT_SELL_SHORT", price=amount(sell)))
    filled, avg, cost, fees = read_fill(out)
    print("Sold the test share back: " + (f"{filled:g} at {avg:.2f}" if filled else "not filled (it will settle by itself)"))
    (folder / "live-convention.json").write_text(json.dumps(dict(short_price=found, tested=time.time())))
    print(f"CONFIRMED: DOWN prices are written the '{found}' way. Saved; the bot uses it on its next order.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
