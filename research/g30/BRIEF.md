# Brief: decode the "G30 / PROPHET 2.0" Polymarket BTC 5-minute bot from its YouTube streams

## Goal
From recorded/live YouTube streams of @G307G10's bot, extract every 5-minute round (traded AND skipped),
verify each against Polymarket's official data, and reverse-engineer the bot's entry/skip rule.

## Known facts (verified 2026-11-28)
- Markets: Polymarket US "BTC Up or Down 5m" (slug cpc-btc-updown-5m-YYYY-MM-DD-HHMMz, HHMM = window START in UTC).
  Settles on CF Benchmarks BRTI: UP if avg of 60 BRTI prices in the last minute before close >= same avg before open.
- On-screen PRICE TO BEAT matches Polymarket's official priceToBeat to the cent; on-screen trades verified as real wins.
- The hourglass TIMER counts DOWN (time LEFT in the round). Clock "10:45 AM EST" = round END time (EST = UTC-5).
- BALANCE is NOT a trading record (jumps with deposits/withdrawals). Use SESSION P/L and W/L.
- Entries seen: 2:00-2:45 into the round (2:15-3:00 left), side = where Coinbase BTC sits vs price to beat,
  price 70-85c, often right after BTC crosses/moves away; partial fills and "ATTEMPT REJECTED - RETRYING" happen;
  rounds are skipped ("BOT SKIPPED THIS ROUND"). Holds to settlement (no early exits seen).

## Per round, extract (one CSV row per round)
round_end_EST, price_to_beat, decision (UP/DOWN/SKIP/none), decision_time (HH:MM:SS from "TRADE CONFIRMED/PARTIAL
FILL/ATTEMPT REJECTED/SKIPPED" line), timer_left_at_decision, shares, entry_cents, now_cents samples, result (W/L change),
session_pl before/after, W/L after, Coinbase BTC price on chart at decision (the green/red price tag) and ~15 s before,
rejected/partial flags.

## Verify each row with Polymarket's public API (no key)
- GET https://gateway.polymarket.us/v1/markets?slug=<slug>  -> assetPriceTerms.priceToBeat / settlementPrice
- GET https://gateway.polymarket.us/v1/price-history?symbol=<slug>&timestamp.startTimestamp=<s>&timestamp.endTimestamp=<s+300>&fidelity=1
  -> per-minute longPrice/shortPrice (was the entry price realistic?)
- GET https://gateway.polymarket.us/v1/asset-prices/history?assets=crypto:btc&from=<t0>&to=<t1>&bucket=ASSET_PRICE_BUCKET_1S
  -> BRTI per second (values appear ~25-30 s behind real time)

## Questions to answer
1. Exact entry window and trigger: BTC distance from price to beat ($), momentum (last 10-30 s), time left.
2. Skip rule: what separates traded rounds from skipped ones (distance too small? price > 85c? too late?).
3. Price paid vs market at that second: does he buy before Polymarket reprices (speed edge)?
4. Profit per $1 over all rounds, using SESSION P/L; win rate with a 95% range.
5. A written rule that reproduces >= 80% of his trade/skip choices on held-out rounds.

## Context from our research (research/polymarket-5m, research/g30/fastfav.py)
- Plain "buy the favourite at 70-85c around 2:00-2:45" wins 76-79% on 5,101 markets: loses after fees.
- Same with live BTC trigger: profitable ONLY if filled mid-move (84-89% wins, +1..+8c per $1); loses if filled after
  the market catches up. The fill price is the whole question.

## Work in progress (cloud session, 2026-11-29) - not released, stream-reader.zip unchanged
- reader.py: added Reader.all_text() (whole-picture text with boxes) for calibrating the untested REGIONS.
- watch.py: frames() rewritten (pauses ffmpeg so the disk stays small, sends yt-dlp headers, reconnects
  when the YouTube address expires). STILL TO DO: --check mode (save a frame + all_text dump to calibrate),
  --minutes limit for a short test, per-link try/except + skip finished videos, nice -n 15 in the .command.
- links.txt is empty: owner must paste the G30 video links.
- Cloud box could not reach gateway.polymarket.us or YouTube; do steps 1-3 on the Mac.
