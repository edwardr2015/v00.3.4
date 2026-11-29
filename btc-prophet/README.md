# BTC Prophet v0.3.23 research and audit update

See [the 0.3.23 audit and timed-exit notes](docs/0.3.23-research-completion.md) and the [0.3.22 research and verification notes](docs/0.3.22-corrective-research.md) for the synchronized model panel, independent paper comparisons and evidence limits.

## dev12: Selective rule at $50 per trade (paper)

- A second Selective ledger: $1,000 start, $50 per trade, same rule (minute 3–4, all 3 agree, ≤90¢, reversal exit). It never forces a trade: it enters only if at least 95% of the $50 can be bought at ≤90¢ right then, and sells early only if the whole position can be sold. It stops below $50, never adds money and never goes below $0. It shows in the Test accounts table and the Excel sheet "Selective $1000 at $50". Each Selective ledger runs in its own savepoint so one can never change the other.

## dev11: early exit stays on, test accounts, all models on the dashboard

- **Early exit is now the default.** The main account sells early unless `PROPHET_PRIMARY_EXIT=hold` is set. Before dev11 a restart without the setting silently switched to holding (Report 14: 1:58–9:10 PM on Nov 26, −$42.75). The dashboard shows "Early exit: ON/OFF".
- **Per-minute learning for the main model.** Forecasts are remembered once per minute of every round. After 30 settled same-minute forecasts in a confidence bucket, the bot judges a minute-3 call against earlier minute-3 calls instead of minute-0 calls. Until then it behaves exactly as before.
- **Reversal exit shadow.** Exit Shadow Comparison now also scores "sell when the model flips to the other side". It is a comparison only.
- **Three $50 test accounts ($3 trades, never below $0, never topped up, paper only):** main rule without minute-2 entries, main rule at 40–55¢ only, and the 90-second agreement research rule. They are on the dashboard and in the Excel sheet "Test Accounts". The main $1,000 account and the Selective $50 account are unchanged.
- **All models & learning panel.** Every model account, whether it retrains, learns from results or is a fixed rule, and the hourly training score compared with a coin flip.

## 0.3.23 on an existing Mac

Use the verified release ZIP through **Settings → Software updates** with paper decisions paused, or save the accompanying installer and ZIP in Downloads and run `bash "$HOME/Downloads/Install Prophet 000.300.023.command"`. The installer stops an identified Prophet process gracefully if needed, verifies the ZIP, backs up the database, selects 0.3.23 and launches it through the original install. Keep the existing project directory and its database. The scoreboard continues your 0.3.21 unified account. A first unified install starts its ledger at $1,000. Previous paper ledgers and all saved model versions remain available in Research Results and Excel.

The first 0.3.21 launch starts paper simulation automatically if there is no critical lock or frozen experiment. Ordinary later restarts resume the previous decision mode, including an intentional pause. Collection resumes automatically and fresh provider confirmations are required. A historical routine restart flag is cleared automatically. Explicit emergency stops and genuine critical locks still require review. An active older frozen experiment requires review because the protocol fingerprint has changed.

The paper strategy evaluates both directions while an eligible market is open. It starts from Volatility-Adjusted Reference Gap or a previously evaluated model selected by the existing matched forward model ranking. The model stays pinned while a $5 position is open. The estimate is shrunk toward the market midpoint with sparse data and updated from verified, earlier same-model forecasts in similar confidence buckets. This starts with an empty calibration ledger. The default $5 entry requires a 40–70¢ execution price before fees, at least 10% estimated return after costs, and at least 95% of the budget executable under modeled depth. The bot sells only if a later fresh bid can fill the entire position and net proceeds exceed the updated hold estimate by 3% of entry cost. Each closed position has a matched hold result when its official settlement arrives.

The frozen 90-second rule also logs a $100 hold comparison against standard and higher modeled costs. The primary account can try that size only after at least 100 distinct settled qualifying shadow fills, at least 90% wins on those stressed fills, positive results at both cost settings, and stress drawdown no greater than $250. It also requires a fresh current qualifying fill and $100 cash. These thresholds specify a research gate. They do not establish a future win rate. A $100 fill follows the tested hold rule. No live order functionality is present.

Select **Research Results** for individual models, history, matched challenger accuracy and Brier score, and $100 eligibility. Both Excel reports include the unified scoreboard and trades. Full Excel includes the $100 shadow audit.


BTC Prophet is a private, paper-only research application. The unified dashboard shows your adaptive account, eight source models and the derived Model Vote, 25 recent directional predictions, feed health, and the Excel workbook.

## Open on your Mac

1. Install Python 3.11 or newer from python.org. Python 3.14 was smoke-tested on Linux and macOS package resolution was checked. Native Mac operation still needs a test on your Mac.
2. Use `000.300.023.zip`. If upgrading, use the update controls below so your existing data remains attached.
3. Open **Start Prophet.command**. If macOS asks how to open it, open Terminal in that folder and paste `bash "Start Prophet.command"`.
4. Open `http://127.0.0.1:8000`. Choose **LEARN** to record research or **Start adaptive research** for a paper pilot.
5. Use **Pause** and **Resume** to suspend paper decisions. **Emergency stop** requires review before paper trading can resume. Use **Export Excel** to download the report. The new tab starts a Quick Report with up to 500 rows per detail sheet. Click **Full audit workbook** in the report tab for complete history and model evidence. You can keep using the dashboard while either workbook is prepared. A pending full audit does not block a quick report from a separate tab.

Momentum and Pattern & Odds run without extra model packages. Pattern & Odds waits for at least 20 verified outcomes. Logistic Regression and Ensemble need chronological labels. The launcher installs scikit-learn, XGBoost, and LightGBM into the app’s own virtual environment by default. On macOS, LightGBM needs the OpenMP runtime (`brew install libomp` if Homebrew is installed). Run the launcher from Terminal to see dependency errors. Settings and Model details show whether each participant has produced a forward forecast. Archived HMM research can be loaded separately with the `legacy-hmm` extra on supported Python versions. Native Intel Mac startup, market access and performance still need verification.

**Settings → Formal nine-model comparison** shows the preflight. A formal run requires 48 hours of recorded active learning, a fresh eligible market, and all nine participants producing forecasts in the same recent checkpoint. The clock persists across restarts and excludes unattended gaps. The earlier experiment record is archived as unverified. Its orders and balances remain in the ledger. A running comparison from an older build retains its code-change safety lock until reviewed.

The launcher binds to this computer only. Public market-data reads need no private wallet credentials. Optional password protection uses `PROPHET_AUTH_REQUIRED=1 bash "Start Prophet.command"`.

## Existing data

Stop the old application and make a private copy of any surviving application folder before upgrading. The release ZIP contains source and tests. It does not contain account databases, credentials, private research data, or trained artifacts. A deleted Mac database cannot be reconstructed from this ZIP. If your old folder exists, update the program files there and leave `data/` and model artifacts at their existing paths. Use `PROPHET_DB` and `PROPHET_HISTORY_DB` if your installation already points to a different data directory.

The first launch from 000.200.007 preserves its ledger and archives its previous experiment settings. Start a new session from the dashboard. Existing paper positions still settle through verified outcomes.

## Autonomous paper accounts

Select **SIMULATE** to run the existing comparisons and 11 independent autonomous paper accounts. The nine established forecast participants and two formula challengers each have their own $1,000 virtual bankroll and $3 entry budget. The two added hypotheses use market odds, the distance from the opening reference price, volatility, and remaining time. Their weights are fixed for forward research.

Each account evaluates the open market on new observations and chooses one action per evaluation. UP or DOWN opens a position, SKIP declines entry, HOLD keeps an open position, and settlement closes it. Each account can enter a given market once and carry one position at a time. Each funded paper position holds through official settlement. Model versions are pinned for the round. Missing or stale data and shallow depth block fills. A closed or paused round can still be accounted for when official settlement arrives.

All 12 autonomous accounts hold every open paper position to official settlement. Matched Exit Results and Matched Exit Audit compare the same entries with modeled early exits and a single calculated flip. Autonomous Timing Results and Autonomous Timing Audit compare 15, 30, 45, 60, 75, and 90 second checkpoints using the same model and $3 stake. The original leaderboard and fixed-time formal comparison remain available on the same dashboard. Primary adaptive accounts hold to settlement. Shadow flip and take-profit experiments continue. Download Excel for **Autonomous Model Accounts**, **Autonomous Model Decisions**, and **Autonomous Model Trades**. Decision evidence includes both candidate prices, estimated edge, source timestamps and the reason. Settled and cashed-out trades report their matched hold P&L when the official outcome is available.

## Models and execution

The competition shows Momentum, Logistic Regression, Random Forest, Gradient Boosting, Ensemble, XGBoost, LightGBM, Pattern & Odds, and Model Vote. It uses an independently funded $1,000 comparison account for the current version of each participant, with a $1 entry budget at 90 seconds for comparability. The rest of the fixed-time research continues separately. Stored HMM and LSTM research and model versions remain in the archive.

Adaptive paper trading waits for current executable quotes and positive modeled value after costs. Adaptive positions hold to official settlement. Eligible reversals are recorded as unfunded shadow comparisons. Historical funded flips stay in the ledger and settle with their original inputs. Each adaptive account has its own cash and fixed $1, $2 or $3 entry budget. The daily loss cap is off and the safety lock remains in place. The bot can change models automatically **between positions**. A challenger needs at least 20 matched verified trials in the relevant volatility group and better after-cost performance than the reference. When the current model cannot produce a usable forecast while a position is open, the bot waits. Automatic selections are logged. Observer and agreement research stay in the background.

Pattern & Odds blends smoothed verified-outcome transitions, volatility-adjusted reference-price distance, and observed contract odds. It records matching prior sequences, sample sizes, uncertainty, technical indicators, odds, execution assumptions and the official outcome. It waits when data is insufficient. Brier score and log loss measure probability accuracy separately from paper P&L. The archive-only walk-forward check tests the sequence component without presuming quote availability or profitability.

Model Vote counts all eight source forecasts from the same checkpoint. A 5 UP / 3 DOWN split gives a 62.5% UP vote share. This share is recorded separately from the mean model probability. Incomplete votes wait and a tied vote skips the paper entry. Model Vote has its own fixed-time paper accounts and recorded outcomes. Excel’s **Model Vote Trends** compares vote splits across entry checkpoints, volatility, spread and majority changes. Its rows are exploratory and share market outcomes. Automatic adaptive takeover uses the existing trained-challenger rule.

In **SIMULATE**, each newly filled fixed-time or adaptive entry also opens eight matched, unfunded research paths using the same entry. The paths compare holding, net take-profit targets at 1.2× through 1.6×, a probability-based exit, and one reversal funded by modeled sale proceeds. Early exits require enough fresh bid depth to close the whole position. Paths that do not meet their exit conditions hold to official settlement. A skipped entry has no matched exit result. Past orders and the earlier reversal research remain in the ledger.

Use **Matched Exit Results** in Excel to compare each policy with holding by model version, entry time, and stake. The results show whether the policy had enough data to act and how many settled rounds improved or worsened. **Matched Exit Audit** contains the individual entry and exit inputs. These exit comparisons collect forward shadow evidence. Live-money execution remains disabled.

Excel includes model standings, the directional pick record, research forecasts, two-sided unfunded SKIP comparisons, Pattern & Odds research, model switching, repair and downtime history, and the matched $3 **Hold vs Flip Summary** with one extra tick of cost sensitivity. A missing executable quote leaves modeled P&L blank. A model prediction can still be evaluated after settlement when no paper trade was placed.

## Forward viability research

At +45 seconds, the stake comparison tests $3 and $9 on the same book when all eight Model Vote inputs pick the same side. It uses their mean directional probability and requires the existing minimum after-cost edge and fill coverage independently at each size. Excel records misses, wins, losses, fills, and matched P&L in Shadow Stake Results, Shadow Stake Audit, and Paired Shadow Stakes. The same two stake sizes are also compared on actual $3 adaptive entry signals when the model and market midpoint favor the purchased side. These comparisons never debit a paper account or affect its entry and settlement rules.


The Agreement research records paired $3 hold-to-settlement examples at +45, +60 and +90 seconds. **Agreement Price Cap Results** compares the same setup with and without the 85¢ all-in cap. Its audit includes declined entries and fees. These are unfunded comparisons.

**Market Change Audit** compares the latest fresh observation to a strictly earlier observation within 30 seconds of the same market. It logs spreads, traded-contract midpoint, bid and ask depth, volatility, reference move, model votes and feed ages. The frozen alert rules check for spread widening, depth dropping by at least half, and volatility rising by at least 50%. **Timing and Market Conditions** shows a matched what-if result for skipping an alerted entry. This is a directly matched comparison of each entry. It does not recycle bankroll or alter the decision a model made.

**Model Trade Review** compares each resolved autonomous paper trade with its hold result and with the market quote midpoint. It distinguishes wrong direction, entry economics, and value gained or lost by cashing out. Each model’s shadow forecast adjustment uses its own earlier settled entries in the same score range with a minimum of 20 matches. Compare its calibration error with the unchanged forecast on the same new entries. Automated training continues on verified labels in LEARN and SIMULATE. The scheduled retraining interval is now 12 hours when sufficient data is available. Live-money execution remains locked.

## Diagnostics, updates and rollback

Use **Settings → Diagnose** to check database integrity and incidents. **Reconnect feed** is rate limited and requires fresh quotes before simulated fills resume. Critical safety reviews use **Deny**, **Approve**, and **Review complete**. The **Alternative solution** control records a safer review option and keeps the current lock.

For an update, select a trusted release ZIP and paste its published SHA-256 checksum into **Settings → Updates**. Click **Test update** to check the package and manifest, **Back up and stage approved update**, and **Apply approved update on restart**. Quit the terminal session and reopen your original launcher. It verifies the staged files again and opens the same data directory.

**Use installed release on restart** switches back to the original program without restoring old account balances. If the staged program cannot open the dashboard, start the original launcher with `bash "Start Prophet.command" --rollback`. Leave your current data directory in place. Backup snapshots are for recovery review. Do not copy an older database over a newer healthy ledger.

The private GitHub branch is the source of verified packages. The dashboard checks local update history and validates a supplied ZIP. It does not automatically discover private GitHub releases.

## Verification

See **docs/autonomous-release-checklist.md** for the release checks and open gates.

See **docs/competition-repair-verification.md** for this repair and **docs/release-verification.md** for the previous milestone audit. The release candidate can be tested with `python -m pytest -q` after installing `.[dev,research]`. The Linux browser smoke is available as `python scripts/browser_smoke.py` with Chromium and Playwright. The real-trading path remains disabled.

The **Reference Gap 20 Audit** and **Reference Gap 20 Results** sheets test a $20 shadow buy alongside each normal $3 Reference Gap entry. The larger trial requires the model and market midpoint to favor the purchased side, at least 95% modeled deployment of the $20 budget, and at least 10% estimated after-cost return at that size. The report compares both positions at official settlement and records confidence bands, same-side votes and skips. The $20 scenario is an unfunded comparison and never changes a paper account balance.

### Reference Gap agreement forward test

In SIMULATE the new **Reference Gap + Market Agreement** account begins with $1,000 in paper funds. It enters once per round for up to $3 on the first fresh executable quote where Reference Gap and the market midpoint favor the same side and estimated return after costs is at least 3%. If no entry qualifies before closing it records a skip. It holds every fill to official settlement. The original Reference Gap account and LightGBM at +45 seconds are scored on the same verified rounds in **Agreement Forward Rounds** and **Agreement Forward Results**. Archived rounds outside the new account’s observation period are excluded from the comparison.


### $100 pooled consensus shadow

In SIMULATE, one pooled shadow tests up to $100 whenever the eight underlying Vote models, Market Odds Adjustment, and Reference Gap all favor the same side at the same evaluation. Model Vote and Reference Gap + Market Agreement reuse existing forecasts, so they add no extra votes. The mean forecast for the side determines estimated return. Unanimity can occur at any point before closing. The same execution model used elsewhere requires fresh data, at least 95% of the budget fillable, and at least 3% estimated return after costs at that size. A fill holds to official settlement without debiting any account. The **Pooled 100 Results** and **Pooled 100 Round Audit** tabs compare eligible $100 fills with $3 priced at the same quote and log skipped rounds.

### Agreement Comparison

The $100 agreement comparison measures three shadow rules from the same release cohort: all 10 forecast sources agree, all 10 and the market midpoint agree, and Reference Gap and the market midpoint agree. All three wait for a fresh quote that can deploy at least $95 at an estimated after-cost return of at least 3%, and each fills at most once per round. Each uses the same costs and holds to official settlement. The two extra rules are independent comparisons with no effect on paper-account balances, model switching, or previous pooled results. Compare wins, losses, skips, and net P&L in **100 Agreement Comparisons** and trace entries in **100 Agreement Round Audit**.

The primary UP/DOWN card shows the model version that produced the fresh forecast for Adaptive $1. Once that account opens a paper position, the card shows the side and model actually used for entry through the end of that market. The separate $1 Momentum benchmark remains labeled below the signal. A waiting card labels the configured baseline.

Open **Research Results** beside **Settings** to review prediction history, model leaderboards, autonomous accounts, pooled comparisons, the paper ledger, and collector activity. The main dashboard retains the primary signal, market and account overview, and one-click Excel export.

The 90-second shadow records a call only when the Momentum score meets 65% and agrees with a move of at least 12 basis points from the official opening reference. It uses 21 completed 15-second candles and allows five seconds for publication. LEARN records calls, and SIMULATE separately models a $3 hold-to-settlement fill only with a fresh book, enough depth, and at least 3% estimated net return using the earlier historical accuracy estimate. Quick Excel includes a scorecard. Full Excel includes the trade and skip audit.

## Phone remote and updates (dev13)
- Turn on phone access: create an empty file named `phone-remote-on` next to the database (`data/timing/`), then reopen Start Prophet. It asks once for a password and prints the phone address (`http://<your-mac>.local:8000/remote`). Phone and Mac must be on the same Wi-Fi.
- Updates never install on their own. On the phone page press **Check for update** (reads `release/LATEST.json` on GitHub), then **Install now** when ready. It pauses, backs up the database, installs, restarts and resumes paper trading.
- Real-money trading stays locked.

## 2.6.17
- Real money trades $1 (was $3). The sim book and tests use $1 too.
- More paper tests on exactly what real money would do: hold · sell below 30c · take profit 1.2x · take profit 1.3x · skip wild markets. Once skipping wild markets has made more than holding over 30+ live trades, real money skips wild markets automatically.
- docs/NEXT-AI-HANDOFF.md: everything another AI needs to take over.

## 2.6.16
- AUTO and the PROVEN labels count only trades made with live (uncached) prices, from 2.6.16's first start. Older paper results used prices up to 20 s old and looked better than reality.
- Stop-loss test (paper, Research section): two copies of exactly what real money would do, bought at the live price: one holds, one sells below 30c (calm/normal markets only). Shows which made more, losses avoided and winners sold too early.
- Real-money fill rate since fresh quotes, and how long the quote took, shown under Real trades.
- Browser test: 39 of 39 checks pass (scripts/fulltest.js).

## 2.6.15
- Real money switch on the page: Real money OFF · PREVIEW · Go LIVE. Go LIVE asks to confirm and only works on the Mac running the bot; OFF works anywhere (phone too).
- Two sections only: Trading (real money, the switch, this round) and Research (paths, caution, flags, bot and updates, paper accounts collapsed).
- The status line is built from live facts (version, paper running or paused, real money mode); no more stale "Press Resume".
- Fits a phone screen with no sideways scrolling.
- Tested button by button in a real browser on a copy of the data: 38 of 38 checks pass (every switch, pause/resume, AUTO/Pin, Stop, updates, sound, reports, sections filled, no page or server errors). The test is scripts/fulltest.js.

## 2.6.14
- Same as 2.6.13, plus a fix: two page scripts clashed on the one page, so Paths, the master sheet and Flags stayed empty. Each script now runs in its own scope.

## 2.6.13 (replaced by 2.6.14)
- ONE page with everything (no tabs) at http://127.0.0.1:8000, also on the phone: Real money first (Polymarket cash, real profit, real trades, this round PLAYING/SKIPPING, Stop), then This round (chart, timer, meter, market mood), Paths (who is in charge, AUTO / Pin), Caution (master sheet, flags), Controls (pause/resume, updates, sound, reports), and Paper research collapsed at the bottom. The 2.6.12 tabs were blank (the pages refuse to show inside frames); they are gone.
- Prices were up to 20 s old: Polymarket's CDN served a cached order book (cache HIT, age 17-21 s). The collector and the pre-order quote now bypass the cache. Paper results recorded before 2.6.13 used those older prices and may look better than reality.
- Fresh quote before each real order uses the uncached public quote (about 0.4 s); a failed quote records its error name in the skip reason.
- Losing-streak pause: 5 losses in a row, 30 minutes (3 losses / 1 hour cost $16 of $69 on the followed path).

## 2.6.12 (replaced by 2.6.13)
- One page with tabs at http://127.0.0.1:8000 (and on the phone): Real money (default) · This round · Paths · Paper research · Settings. Real money shows only real figures: Polymarket cash, real profit today and since go-live, real trades won/lost, this round PLAYING/SKIPPING, and a Stop button. Paper accounts are in the Paper research tab. Old addresses (/command, /live, /remote) open the matching tab; /live?stream=1 still gives the full-screen stream view.
- Fills: right before each real order the bot asks Polymarket for a fresh best bid/ask and prices the order from it (plus up to 3c); if that quote takes over 2 seconds or fails, it skips. The quote is saved with each order so misses can be measured.

## 2.6.11
- Orders may pay up to 3c above the quoted price (was 1c; about 9 in 10 real orders missed). Still never above 90c.
- DOWN fills are recorded at the real DOWN price (Polymarket reports them in UP terms); old records are corrected once at start-up.
- Main model trusts itself only as much as its own settled trades justify (it said 66%, won 56%): it now blends toward the market price.
- Real-money bar on every page: PLAYING / SKIPPING / WAITING / OFF this round, today's and since-go-live results, the Polymarket balance broken down (bot, bonuses/deposits, your own trades), and a Stop button that also works from the phone.
- Brake: a 1-hour pause after 3 real losses in a row (switching off and on does not reset it).
- Full audit workbook always finishes: each sheet keeps its last 20,000 rows, sheets after 7 minutes are skipped with a note, and a sheet that fails is listed in "Report Notes" instead of breaking the file.
- Compact tool also clears 22 retired research tables nothing reads any more (with a backup first).

## 2.6.10
- Real fills are confirmed with Polymarket: after every buy or sell the bot asks Polymarket for the order itself (filled shares, average price, fees) instead of trusting the first reply, and reads the real account balance before and after. Older orders recorded "not filled" are re-checked once and corrected if they did fill. The real balance is refreshed every minute while LIVE.

## 2.6.9
- At most $50 of the Polymarket account is ever at risk: the go-live bankroll is the real balance capped at $50.
- Fade guard: if a pinned path (Selective or Adaptive) lost money over its last 50 paper trades, real money pauses it and AUTO decides instead.
- Feeds use trusted certificates built in (no macOS "Install Certificates" step).
- Command Center: "Clear old safety lock and resume paper" button appears when paper trading is not running (keeps balances; does not touch real money).
- Test trade (scripts.live_test --buy): only at normal prices (UP 25-75c); buys one DOWN share trying both price conventions, saves the one that fills, sells it back, and prints plainly what filled.

## 2.6.7 (includes 2.6.6)
- Command Center (/command; Start Prophet.command now opens it in your browser): every logic path ranked with trades, win %, profit per $1, 95% range, what it would have made at $3 per trade and its share of all paper profit (attribution index); the go-live checklist; the live market read; the master sheet of when to use caution and when not to trade; every audit flag with what clears it; how the bot decides and reverts; what is running.
- Autonomy: real money follows AUTO by default: the best PROVEN path (30+ live paper trades, profit per $1 above zero after a safety margin). It drops a path the moment it stops qualifying and sits out when none qualifies. You can pin Selective or Adaptive instead. Real trading itself keeps its own OFF / PREVIEW / LIVE switch.
- Going LIVE starts the real-money counters at zero and reads the actual Polymarket balance: the bot trades only with that balance plus its own winnings; money added later is never used. Daily brakes count the whole day, so switching off and on never resets them.
- Sim book: a background paper copy of exactly what real money would do (same path choice and brakes, $50, $3 trades). It runs whether real trading is off, unfunded or on, and never forces a trade.
- Master sheet (playbook): 13 rules (USE / WATCH / IGNORE) checked live every round; side-pointing rules are logged and scored against official results. New "Master Sheet" tab in the quick report; market read on the live screen and phone page.
- Adaptive account no longer uses backtest numbers: a path needs 30 live paper trades first (unseen past days showed the backtest was too optimistic).
- Clean-up: raw exchange trades are no longer stored (nothing read them; compact removes old ones); the losing limit-order account is retired (history kept); "not proven yet" is INFO instead of a warning; new audit checks for stuck paper trades and stuck real orders.

## 2.6.5
- Market mood flag (live screen and phone page): CALM / NORMAL / WILD / EXTREME, with how far Bitcoin typically moves in 5 minutes. It ranks the last 10 minutes against the bot's own last 24 hours (calmest third, middle, wildest third, top 10%). It fills its history from saved prices; with under 6 hours saved it shows LEARNING. In 10,693 real rounds a $30 lead with one minute left lost 1.9% of the time when calm and 6.7% when wild.
- /api/volatility for the flag.

## 2.6.4
- Adaptive paper accounts: each round the bot copies a trade from whichever path is working lately (G30 wide, big jump, G30 70-85c). A path counts as working only if its recent profit per $1, minus a safety margin, is above zero; until it has 30 trades the backtest result stands in. Otherwise it sits out.
- Danger exit ("Adaptive · danger exit"): in the last 60 seconds, if the projected official 60-second average is within $15 of the line (or past it), sell. In past rounds those trades lost 27-34% of the time even when they looked won. "Adaptive · hold" makes the same picks and holds, so you can see whether the exit saves money. Reports count "sold, then it flipped" and "sold a winner".
- G30 wide account: same entry as G30, pays 70-92c, holds.
- No new buys in the last 60 seconds and never above 92c. Opening gap now only logs its calls (it lost money in testing).
- Live screen: today's profit for the adaptive account and what it would be at $25 trades.

## 2.6.3
- Big jump paper account: when live Bitcoin jumps $25+ in 10 seconds, buy the side it jumped toward if the market price has not caught up (our live fair value beats the ask plus fee by 3c or more). One trade per round, holds to the result. Every jump call is logged right or wrong. On past rounds this made about +15c (earlier days) and +10c (later days) per $1 over 61 trades: promising, not proven. Shown on the live screen.

## 2.6.2
- Opening gap paper account: in the first 25 s, if live BTC is $40+ away from the price to beat (which is a one-minute average), buy that side at 70c or less and hold. Every call is logged right or wrong, traded or not ("its calls right X/Y").

## 2.6.1
- Live screen meter: a live UP/DOWN chance bar (white = our bot from the official rule with live prices, gold = the market). Stream mode: /live?stream=1 hides the buttons (for OBS).
- Dashboard: Live screen and Phone page buttons; sidebar shows the running version.

## 2.6.0: fast favourite and live screen
- Two paper accounts copying the decoded stream-bot system with our live feeds: buy the side live BTC is $30+ past the price to beat and still moving, 1:00-2:45 into the round, 70-85c. "Take any profit" sells at the first profit after both fees, on a reversal, or at 97c+ late, and may re-enter; "hold" keeps to the result. Report sheet "Fast Favourite"; audit and brain include them.
- Live screen: http://127.0.0.1:8000/live (round decision, time left, price to beat, live BTC line, position, real money and paper results, streaks, win sound).
- The video reader is a separate tool (stream-reader.zip).

## 2.5.0: win sound fixed, lean dashboard
- Win sound: browsers only allow sound after one click or tap on the page. Click "🔊 Enable sound" (or anywhere) once per tab; every win after that plays. The phone page (/remote) now also plays it, for main-account, Selective and real-money wins, with a "Test sound" button.
- Lean mode hides the 12 retired research panels on the dashboard (they return with full-research).

## 2.4.0: decision report
- Quick report = decision report: **Start Here** (one page: version, paper and real-money status, real-money cash and P&L, main account, audit result and every FAIL, live-feed accuracy, what the brain thinks, account ranking), **Real Money Trades**, then Main scoreboard and trades, Selective accounts, test accounts, live-feed proof, System Audit, Brain, Exit comparison.
- Research report (new download): the former quick report with the retired research models. Full audit unchanged (now also has Real Money Trades).
- Reports never write to the database and skip sections whose data does not exist yet.

## 2.3.0: lean and compact
- An error in a research model can no longer halt the paper engine (and with it the live trader).
- Lean mode is the default: the research models that never beat the simple formula (10 ML models, pooled $100 tests, corrective research shadows) stop running. Create an empty file `full-research` next to the database to bring them back.
- Full order books are no longer archived on every change (never read back; they were most of the database).
- `scripts/compact.py`: with the bot stopped, backs up and shrinks the database (removes the old book archive and old research seconds; keeps every trade, result, forecast and report).

## 2.2.0: the brain (full loop)
- Every minute of every round it records what each voice thinks (market, main model, official rule on the delayed and the live feed), grades each one when the round settles, learns per minute how much to trust the models versus the market, ranks every account by real results, and explains it in plain words: phone page "What the bot thinks", report sheet "Brain", `/api/brain`.
- It recommends; it never switches real money by itself.
- Neural (LSTM) stays off: PyTorch no longer ships for Intel Macs, and in testing it added nothing over the simple formula.

## 2.1.1
- Watchdog: after a disconnect or restart, paper trading resumes by itself when the connection is back, if the owner's last choice was Start/Resume (never after Pause, Stop or Emergency). Never changes real-money mode.

## 2.1.0: real money (owner's choice)
- Live trader follows the Selective rule with real orders: $50 bankroll tracked by the bot, $3 per trade, never below $0, one position at a time, 40 trades/day max, stops for the day at -$10, reversal exit like the paper rule, otherwise holds to the end. Orders are sent once and never retried; any order error switches real trading OFF.
- Modes OFF (default) / PREVIEW (exchange checks each order, nothing sent) / LIVE. Changing the mode only works on the Mac. Emergency stop also turns it OFF.
- Setup: `scripts/setup_live.py` (keys, typed locally, file permission 600), `scripts/live_test.py` (preview, then a ~$1 test).

## 2.0.2
- Main-account switch has a fourth choice, **selective**: the main $1,000 account takes exactly the Selective rule's trades at $5 and sells when its reversal exit fires (otherwise holds). Off by default.
- The launcher keeps the Mac awake while the bot window is open.
- 2.0.1: in the last minute, the already-locked part of the closing average comes from the live feeds.

## dev17
- **Feed referee**: live WebSocket prices from Coinbase, Kraken, Bitstamp and Gemini (exchanges inside BRTI), read the same way (USD mid-price, one clock). Each second every feed is checked (connected, alive within 2 s, not frozen while others move, within 0.3% of the median, clock within 2 s). The live price is the median of the healthy feeds (needs 2+), plus a basis learned from official settlement values. Fewer than 2 healthy feeds: no live price, the bot keeps using Polymarket's (delayed) BRTI.
- Proof: the "Feed Referee" report sheet and phone card show the time shift and dollar error of the live price against Polymarket's official opening/closing values for every round (target: 0 s and under $1; the old feed needs about +29 s).
- New test account **Settlement model + live feeds**. Main switch now has three choices: standard (default), official rule, official rule + live feeds.

## dev16
- **Data freshness check**: for every settled round the bot re-computes the official 60-second averages from its own saved BRTI seconds and finds the time shift that matches Polymarket. Shift 0 = live feed; any other number = the feed is that many seconds late. Shown on the phone page and in the report sheet "Feed Lag Check".
- **Recorder**: order book, BRTI and exchange price saved about once a second (download: phone page → Recorder, or `/api/export/recorder.csv.gz`).
- **Settlement model** test account: the official rule (60-second averages) with volatility learned from your own settled rounds.
- **Limit order: DOWN near 55¢** test account: rests a DOWN bid when UP is 40–50¢, counts a fill only if the market trades through it; P&L shown with and without the fee.
- **Main forecast switch** (off): phone page → "Main: use official rule". Only changes the main paper account’s forecast.
- Fixes: Exit Shadow Comparison now uses real sale prices (new row actual_early_sales_vs_hold); no exits on order books older than 5 s.

## dev15 (includes dev14)
- Fix: Install now / Restart now really restart the bot (dev13–14 could not on Python 3.14).

## dev14
- New test accounts ($50, $3 trades, paper only): **Reality check** (model pulled 70% toward the market price, sells early), **Reality check, holds**, and **Main rule, pays 40–49¢ only**. They show in Test Accounts on the dashboard, phone page and report.
- New report sheet **Price Feed Check**: the bot's opening/last price vs Polymarket's official opening/closing price for every settled round.
- The main $1,000 account is unchanged.
