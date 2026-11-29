# BTC Prophet: notes for the next session

## What this is
A **paper-trading** bot (no real money) for Polymarket US 5-minute "Bitcoin Up or Down" markets.
The app is FastAPI + SQLite and runs on the owner's Mac from `~/Downloads/ai-btc-prophet-000.300.021`.
The baseline is v0.3.23, at commit `a764353` on this branch.

- Repo `edwardr2015/v00.3.4`, branch `claude/btc-prophet-completion-9ym8j7`. App code is in `btc-prophet/`.
- Latest build: `release/ai-btc-prophet-0.3.23-dev8.zip`. It passes 200 tests and 35 dashboard button checks, and its SHA-256 is in `release/SHA256SUMS`.
- To build a ZIP, list `git ls-files` in `btc-prophet/` and regenerate `MANIFEST.json` so it covers every file except itself. Keep the top folder named `ai-btc-prophet-*`, and make sure `prophet/updates.py verify()` passes.

## Rules the owner set (do not break)
- Keep real-money execution disabled. Never fabricate fills.
- Preserve all data and balances. Never overwrite or merge the two databases: the live one is `data/timing/prophet.sqlite3`, 637 MB. The old 177 MB one is in `BTC-Prophet-Backup-Before-023`.
- Don't merge to main or production without the owner's approval. Never put API keys in chat or GitHub.
- Future real-money plan: start with $50 and $3 bets. The bot can never add money or go negative.
- Give the owner terminal steps one line at a time. They are not a programmer.

## What we built (dev1 to dev8)
- **Bug fixes.** The SKIP reason was being overwritten. Model training is no longer capped at 300; the training limits are now settings.
- **Exits.** Holding to the end is the default. Set `PROPHET_PRIMARY_EXIT=probability` for early exit, which the owner now starts with. Shadow tables compare the two exit styles.
- **Model selection.** The automatic switch is off by default (`PROPHET_PRIMARY_SELECTION`). The dashboard shows which model it *would* pick and why.
- **Scoreboard.** A "Reset counter" button zeroes the dashboard numbers but keeps the all-time totals and data.
- **Vegas panel.** It shows the win streak, a roulette wheel that spins while the model decides (green and red slices only), the last 25 rounds (Up/Down/Win/Loss), and a win pop-up with sound that plays once and closes itself.
- **Sound.** The app looks for `win-sound.mp3/.m4a/.aac/.wav` next to the database, and otherwise plays the built-in `prophet/static/sounds/jackpot.wav`.
- **Reports and tools.** The Excel report gained exit and model-selection sheets and drops empty sheets. New tools: `tools/continuity_audit.py`, `tools/import_learning.py` (copies the old learning into a copy, never overwrites) and `tools/reproduce_primary.py`.
- **Research.** Scripts and results are in `research/`. Write-ups are in `release/` (SIMULATION-RESULTS, STRESS-TEST, OPTIONS-200 and others).

## What we found
- The best tested rule enters only between minutes 3 and 4. It needs three signals to agree: the reference gap, the market price and gap+speed. The price must be at most 90¢, and it sells early if the signal reverses. At $3 realistic fills it made **+$30.62 over 94 markets**. The reversal exit held up under testing, but part of its gain relies on stale order books, so treat it with caution. The sample is still small.
- A 90% win rate is only reachable by trading very rarely, at expensive prices. That means small profit per win and big losses when wrong. Profit matters more than win rate.
- In live Report 12 the models were retraining hourly. The **early-exit shadow was +$29.52 vs hold at −$17.73**, so early exit was turned on.
- The `polymarket-us` SDK 2.4.1 has no deposit or withdraw calls and no idempotency key, so never retry an order POST.

## Open items
1. DONE in dev9: the built-in win sound is now the owner's Pixabay casino jackpot MP3, made louder.
2. Confirm the owner is running dev8 with `PROPHET_PRIMARY_EXIT=probability`.
3. Next research build: run the "minute 3–4 + all-3-agree + ≤90¢ + reversal exit" rule as a separate shadow paper account, and compare it on fresh reports.
4. Optional: add read-only and dry-run Polymarket connection modes with the money rules above. Run `continuity_audit` and `import_learning` on the old 177 MB database.
5. The owner will upload new Excel Quick and Paper reports. Analyse wins, losses and P&L since dev8.

## dev10 (latest)
- New `prophet/selective50.py`: a separate paper account that starts at $50 and makes $3 trades with the best research rule (minute 3–4, all 3 agree, ≤90¢, reversal exit). It never goes below $0 and never adds money. It shows on the dashboard ("Selective $50 account") and in the Excel sheet "Selective $50 Account". The main $1,000 account is untouched. Tests are in `tests/test_selective50.py`.
- `scripts/polymarket_readonly_check.py`: a read-only connection test. The cloud session's network blocks gateway.polymarket.us and api.polymarket.us.

## dev13 (latest; built from the owner's dev12 ZIP, so it includes dev11–12)
- Owner was running dev12 (has Test Accounts and Selective $1000 at $50); dev11–12 were never pushed, so `btc-prophet/` now holds dev13 source built on the uploaded dev12.
- `prophet/remote.py` + `/remote` phone page: status, Pause/Resume, Quick report, **Check for update** and **Install now**. Nothing checks or installs on its own (owner's choice).
- Update feed: `release/LATEST.json` on this branch (build number, ZIP name, SHA-256). To ship dev14: build the ZIP (no directory entries: `zip -r -X -D`; no `data/` folder), add it to `release/`, update `LATEST.json` and `SHA256SUMS`, push. The owner then presses Check and Install on the phone.
- Launcher: restarts itself after Install/Restart (restart-requested marker in `data/timing/updates/`), resumes the prior paper mode. Phone access over Wi-Fi only when `data/timing/phone-remote-on` exists; it then requires a password.
- Not yet done: dev13 is not installed on the Mac. One-time install via the dev12 dashboard's Software updates page (ZIP + SHA-256 above), then quit and reopen Start Prophet.
- Tests: 222 passed, 3 skipped. The launcher restart loop has not been tested on a Mac yet.

## dev14
- Simulation (research, not in app): 60 days of Binance 1-second BTC (17,276 rounds); walk-forward GBM with momentum/volume/hour/path features + UP/DOWN mirror augmentation only tied the plain gap formula (Brier 0.1536 vs 0.1534). No extra predictive signal in BTC itself.
- On 174 live trades the bot's forecast averaged 68% vs market 58% vs actual 56% wins: overconfident; bigger "edge" lost more. Binance opening price differed from the bot's by ~$77 and gaps barely correlated, so the feed vs settlement source is suspect.
- dev14 adds shadow accounts reality_check / reality_check_hold (blend = market + 0.3*(model-market), 3% edge, 30-70c) and gap_40_49, plus `prophet/feed_check.py` and the "Price Feed Check" report sheet. Main account unchanged. Tests: 228 passed.

## dev15
- Fix: remote.Updater.restart used asyncio.get_event_loop() from a sync endpoint (thread pool); on Python 3.14 that raises, so dev13/14 installs staged and selected the release but never restarted (bot left paused, restart marker left behind). Now a threading.Timer sends SIGTERM.

## dev16
- LIVE CONFIRMED (cloud test, 10 rounds): the bot's BRTI (Polymarket /v1/asset-prices/history 1S) matches the official 60s averages only when shifted ~+29 s (0/10 exact at shift 0; $5-9 error at 0, ~$1 at best shift). Its timestamp says ~2 s old, but the values are ~30 s behind settlement. Next step (dev17): live reference from Kraken/Coinbase + measured basis, once the Mac recorder has spot data (cloud blocks those hosts).
- book_timestamp = exchange last-trade time (transactTime), NOT quote freshness. Earlier claim "exits on 30 s old prices" was wrong. Exit guard uses book_checked (fetch time) > 5 s.
- New: prophet/fresh.py (recorder, lag check, settlement_model account with learned vol scale, limit_down_55 maker sim), prophet/hourly.py (1h fade test), main-model switch /api/remote/main-model/{settlement|standard} (off), /api/export/recorder.csv.gz, report sheets Feed Lag Check / Fresh Data Accounts / 1-Hour Fade Test, exit_comparison uses real SOLD P&L.
- Horizon research: 5m 1/32 rules profitable out-of-sample, 15m 9/43, 1h 11/41; only 1h "fade 20c+ move at minute 45" held (+17.7% -> +17.0%, n=142, ~15% chance luck). Tests: 241 passed.

## 2.0.0 (build 20) = dev17 + system audit
- prophet/feeds.py: feed referee (Coinbase/Kraken/Bitstamp/Gemini WebSockets, median of healthy feeds, basis from official values, move-based lag check). Live cloud test: new feed shift +2/-6 s vs old Polymarket BRTI +25 s on the same rounds.
- prophet/audit.py: /api/audit + "System Audit" sheet + phone card (safety, reconciliation of every paper account, feed health, live-vs-official, stuck positions, calibration, profit with 95% range, errors).
- Main switch: standard (default) / settlement / settlement_live. websockets==15.0.1 added to dependencies; launcher checks it.

## 2.0.1 (build 21)
- fresh.settlement_up(live=True): the already-locked part of the closing average (last minute) now comes from the live feed referee (consensus + basis), not the ~25-30 s late Polymarket BRTI; refuses to forecast if live seconds have gaps (<80% coverage).

## 2.0.2 (build 22)
- main_model=selective: main mirrors selective50 entries ($5, <=90c) and its reversal exit. Launcher runs caffeinate -ims -w $$.
- fresh_sim.py (5,102 markets, BRTI history shifted -29 s): fresh-feed model error 0.1804 vs stale 0.2017 vs market 0.1576 at ~90 s; trading its edge: fresh -7.5c/$1 (62% wins) vs stale -11.7c/$1 (46%). Fresh data halves the gap but the market still forecasts better at minute resolution.

## 2.1.0 (build 23)
- prophet/live.py LiveTrader (owner asked to go live: $50, $3/trade). Follows selective50 paper decisions; IOC limit orders, sent once, never retried; error -> OFF. Reversal exit (SELL_LONG/SELL_SHORT IOC at bid-1 tick). Modes in data/timing/live-mode, local-only endpoint, LIVE needs X-Prophet-Confirm: real-money and a confirmed short-price convention (data/timing/live-convention.json from scripts/live_test.py --buy).
- NOT YET VERIFIED against the real exchange: how BUY_SHORT price is read (DOWN price vs UP price). live_test.py previews both; for marketable IOC orders both fill at market, only the protection limit differs.
- Audit: connection checks per feed, real-money check.

## 2.1.1 (build 24)
- prophet/watchdog.py: remembers owner Start/Resume vs Pause/Stop/Emergency (store owner_mode); every 30 s resumes SIMULATE when reference+book are fresh. Owner reported having to press Resume after disconnects; live trader depends on selective50 paper signals, which need SIMULATE.

## 2.2.0 (build 25)
- prophet/brain.py: brain_thoughts (one row per round-minute: market/main/settlement/settlement_live), per-minute Brier + learned trust (market + w*(model-market)), account leaderboard with 95% range, plain-English summary; /api/brain, phone card, "Brain" sheet. Recommends only.
- Neural stays off: torch>=2.5 has no macOS x86_64 wheels (owner iMac is Intel).

## 2.3.0 (build 26)
- paper.py loop: smart.tick() (research: lab, model_paper, exits, observer) isolated; its exceptions log a WARNING instead of halt(CRITICAL_SYSTEM_ERROR). Likely cause of owner's manual Resume after "disconnects".
- Lean default (PROPHET_LEAN=1, PROPHET_RESEARCH_MODELS=none unless data/timing/full-research exists): paper.smart=None, corrective research off, no research libs install.
- collector: book no longer archived (observations source=book was never read; likely most of the 637 MB).
- scripts/compact.py: needs prophet.lock free, backs up (needs 1.3x free disk), deletes observations source=book, recorder>21d, candles>30d, feed_ticks>14d, VACUUM + wal_checkpoint.

## 2.4.0 (build 27)
- write_quick_workbook = decision report (Start Here, Real Money Trades, DECISION_SHEETS via _Only filter). Old quick = write_research_workbook, /api/export/research.xlsx. add_live also in full workbook.
- Report sections wrapped in _section/_safe_init: read-only DB from older version no longer crashes (found on live17 DB: brain.initialize on read-only).

## 2.5.0 (build 28)
- static/winsound.js: Web Audio unlock on first gesture/"Enable sound", decoded once, plays on win (autoplay policy was blocking <audio>.play from timers). Dashboard + /remote (main, selective50, live wins). Browser-tested: scripts/browser_check_sound.js (node playwright).
- research-only panels hidden when /api/state lean=true; asset ?v=2.5.0 cache bust.

## 2.6.0 (build 29)
- prophet/fastfav.py: fast_scalp (take profit after both fees / reversal / 97c late, re-entry) and fast_hold; live trigger from feeds.live_brti: |gap|>=$30, 15 s move>=$5 same way, 60-165 s, ask 70-85c. Audit reconciles, brain ranks, sheet "Fast Favourite".
- prophet/livescreen.py + static/livescreen.*: /live and /api/live-screen (round history from feed_ticks).
- Stream Reader is separate: stream-reader/ and release/stream-reader.zip.

## 2.6.1 (build 30)
- livescreen._meter: settlement_model.probability with live price, live 1 s vol (vol_scale=1) and live locked closing seconds; market_up = book mid. /live?stream=1.

## 2.6.2 (build 31)
- fastfav opening_gap: 5-25 s, |live-ptb|>=$40, ask<=70c, hold; fast_calls logs every call + right/wrong. Sim (ideas.py): $40/70c +8.9c/$1 on 132 (earlier +29c, later -8c, unstable); lock-in idea dead (3 opportunities in 5,100).

## 2.6.3 (build 32)
- fastfav big_jump: |live(now)-live(now-10)|>=$25, 30-270 s, left>=30, side = jump direction; fair_up() from feed_ticks 10-min 1 s vol (settlement-average variance); trade if .05<ask<.95 and fair-(ask+fee)>=3c; hold; one call/round logged in fast_calls. Live screen row "Big jump".
- Evidence (sims/edge3.py, sharp_hist.py): market mid tracks live fair value from ~9-12 s earlier (17 live rounds, 2 s book polling); spread 1c 80%; $25+/10 s jumps on 5,097 past rounds +15c (earlier, 28) / +10c (later, 33) per $1, not proven; $10-15 jumps lose on later days.

## 2.6.4 (build 33)
- fastfav: g30_wide (70-92c hold); NO_BUY_LAST 60 s and MAX_PRICE 92c for new buys; opening_gap calls only.
- adaptive / adaptive_hold: copy a trade opened this second by g30_wide / big_jump / fast_hold whose score (last 200 settled pnl/cost, mean - 2*SE, needs 30; else ADAPT_PRIOR backtest) > 0, best score wins. adaptive has DANGER exit: last 60 s, projected 60-s average (locked feed_ticks+basis since end-60, rest = live) within $15 of line or past it -> sell at bid. accounts(): today, sold_then_lost, sold_a_winner.
- Evidence (research/edge/): stress.py (G30 70-85 -0.1c/$1, big jump +5c, opening gap -9.5c); adapt2.py careful adaptive $50->$103-104 on 5,613 rounds, +3.3 to +4.6c/$1, both halves positive; last60.py: within $15 of line in last minute loses 27-34%.

## 2.6.5 (build 34)
- livescreen.volatility(): 10-min 1 s consensus vol -> typical 5-min move ($); ranked vs vol_history (one sample/min, last 24 h, backfilled from feed_ticks; LEARNING under 360 samples): <1/3 CALM, <2/3 NORMAL, <0.9 WILD, else EXTREME. Sampled each minute in unified loop. /api/volatility; live screen card; phone card.
- Why ranked, not fixed $: Polymarket 1 s BRTI history is smoothed (1 s returns understate ~10x); live consensus 5-min move ~$35-40 vs index ~$4 (1 s) / $28 (60 s steps).
- Unseen test (research/edge/unseen.py, 5,351 rounds Oct 22-31 + Nov 18-28): every path negative (G30 70-85 -3.0c, wide -0.8c, big jump -10c, opening gap -13.5c); adaptive mostly sat out ($50 -> $44 worst). ADAPT_PRIOR in 2.6.4 is therefore optimistic (owner not yet asked to change it).
- trends.py: longshot bias stable (5-20c lose 18-36c/$1; 90-97c ~-0.5 to -2c); weekends ~2c worse; streaks/hour/vol no stable edge.

## 2.6.6 + 2.6.7 (build 36)
- playbook.py (master sheet, 13 rules, playbook_log scored vs verified_markets), paths.py (13 paths, PROVEN = 30+ live paper trades and mean-2SE>0; board() with at_3 and attribution), command.py + /command + /api/command (Command Center), simbook.py (background copy of what real money would do; stepped every second in LiveTrader.step in every mode).
- live.py: FOLLOWS auto (default) / selective / adaptive; live_orders.path; exits when the copied path SOLD; live_start (state) set on going LIVE; real balance read before trading becomes bankroll; ledger counts since live_start; daily brakes count the whole day.
- fastfav ADAPT_PRIOR={} (needs 30 live trades). fresh LIMIT_RETIRED. audit INFO status; stuck paper / stuck real checks. store.save_trades keeps 1 h; compact deletes raw trades.
- Start Prophet.command opens /command. Click test (Playwright) all pages: no errors; every button works (dashboard index-shift artefact verified one by one).
- Repo clean-up: old zips/docs/data/tests/tools removed from the branch tip (history keeps them). Repo name unchanged (owner chose), README titled MASTER BTC TRADE 5 MIN.

## 2.6.9 (build 38)
- live: BANKROLL_CAP 50 (bankroll = min(50, balance at go-live)); faded(db,key): pinned path with last 50 settled paper trades summing < 0 per $1 -> _followed_key falls back to AUTO. feeds: websockets ssl=certifi context. POST /api/clear-lock (approve PENDING intervention_requests, paper.review, clear emergency, SIMULATE); Command Center lock banner. live_test --buy: UP 25-75c only, DOWN-only test trying 'down' then 'up', saves the filled one.
- Note: owner's iMac reported "2.6.8" before this was released (a local Claude session likely edited it); installing 2.6.9 replaces that local code. Owner's go-live 2026-11-29 ~06:10 UTC: LIVE, followed Selective, bankroll read $123.47 (pre-cap).

## 2.6.10 (build 39)
- live.confirm_fill: after orders.create, orders.retrieve(id) -> cumQuantity/avgPx/commissionNotionalTotalCollected (CONFIRM_WAIT 1.5 s); used for buys and exits. Balance read before (power check) and after each buy (live_start.seen). _reconcile each LIVE step: up to 5 NOT_FILLED orders with an id re-checked once (live_orders.checked), corrected to FILLED with a RECONCILED event; balance refreshed every 60 s.
- Why: owner's report 2026-11-29 13:39Z showed ~40 LIVE orders NOT_FILLED (all DOWN, most UP) while the account balance was higher than the bot's record; the test trade showed a reply with cumQuantity 0 although the position filled.

## 2.6.11 (build 40)
- Owner's Mac session patch (commit above): side_fill/fix_down_records, EXTRA_CENTS=3, unified.trust (k fitted on last 200 trades), /api/live/now + realnow.js, live mode OFF allowed remotely, cooling_off after 3 losses, balance_breakdown with Polymarket activities (every 10 min).
- Cloud: write_workbook wrapped (FULL_ROW_CAP 20k last rows/sheet, FULL_BUDGET 420 s, crash -> "Report Notes", file always saved). compact.py clears 22 retired research tables (only those read solely by switched-off modules). Facts from the Mac session: 57 live orders, 5 filled (Polymarket-confirmed); balance gap = two $20 referral bonuses + owner's own trades; real bot P&L ~ +$0.30.

## 2.6.12 (build 41)
- live._fresh_book: markets.bbo(slug) right before each real order (FRESH_MAX_AGE 2 s, else SKIPPED:FRESH_PRICE_TOO_SLOW / NO_FRESH_PRICE); plan() prices from it; saved in live_orders.book (with took, recorded_age). Clients without a quote API fall back to the recorded book only if fresh (tests).
- One page: / = static/app.html + onepage.js (tabs real/round/paths/paper/settings; old pages in iframes at /classic, /classic/command, /classic/live, /classic/remote). /command,/live,/remote,/research-dashboard -> 307 /?tab=...; /live?stream=1 keeps the stream view. realnow.js in an iframe: no bar, links target _top.
- Owner's Mac session found: 2.6.11's first order (DOWN 55c) expired; dashboard book "STALE · 27s old".

## 2.6.13 (build 42)
- FOUND: gateway /v1/markets/{slug}/book is cached by Cloudflare (cf-cache-status HIT, age 17-21 s). Collector now adds fresh=<ms> per request; live.fetch_quote (QUOTE) = public /bbo with fresh tag + no-cache, fallback /book (~0.4 s, MISS). Paper results before 2.6.13 were priced from up-to-20 s old books (likely optimistic).
- 2.6.12's tabs were blank: CSP frame-ancestors 'none'. Replaced by static/home.html (built by sims/build_home.py from livescreen + command markup) + home.js; / serves it; /command,/live,/remote,/research-dashboard -> /#paths,#round,#controls,#paper; /classic/* keep the old pages; /live?stream=1 unchanged.
- LOSS_STREAK 5, COOL_OFF 1800 (replay: 3/1 h pause cost $16 of $69 on settlement_live).
- Owner's Mac on 2.6.12 showed every real order SKIPPED: NO_FRESH_PRICE (SDK bbo failed there; error now recorded).

## 2.6.14 (build 43)
- 2.6.13 plus: command.js and livescreen.js wrapped in their own scope (both declared const $; on the one page the second failed, leaving Paths/Master sheet/Flags empty). Verified in Chromium on a copy of real data: 13 paths, 13 rules, 4 flags, round, real money, 9 paper accounts, no page errors.

## 2.6.15 (build 44)
- home.html regenerated by scripts/build_home.py: Real money switch (c-off/c-preview/c-live; Go LIVE needs 127.0.0.1 + confirm + X-Prophet-Confirm), Trading/Research sections, .hm minmax(0,1fr) and one-column round cards on phones. home.js status() from /api/remote/status + /api/state + /api/live/now. scripts/fulltest.js = Playwright button-by-button test (38/38 on a copy of real data).

## 2.6.16 (build 45)
- paths.fresh_since (state fresh_since, set at first start): record() ignores trades before it. stopbook.py: stop_hold / stop_30 copy sim_book entries at the live ask; stop sells at bid < 30c only when volatility level CALM/NORMAL; summary() verdict after 30 trades. live.fill_stats on now_card. Exit study (sims/exits.py, exits_tp.py): on 6,372 favourite entries every stop and every take-profit (90c/95c, 1.1x-2.0x entry) lowered profit per $1 vs hold; stops cut full losses 29% -> 6-13%.

## 2.6.17 (build 46)
- live.STAKE 1.0; simbook STAKE 1.0; stopbook accounts stop_hold/stop_30/tp_120/tp_130/skip_wild ($1, live ask); stopbook.skip_wild() gates real entries in WILD/EXTREME once skip_wild net > hold net over >=30 hold trades (reason WILD_MARKET_SKIPPED). NEXT-AI-HANDOFF.md (repo root and btc-prophet/docs). Tests 317 pass; browser 39/39.
