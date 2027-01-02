# discord alert — Victus Indicator Strategy

Python crypto alert bot. Watches a fixed watchlist on the `4h` timeframe, rebuilds the
active supply and demand zones from the TradingView Pine logic, and alerts when price
gets close to one of those levels. A separate, isolated 30-minute workflow uses the same
logic and watchlist but keeps its own cooldown state and its own Discord webhook.

The most active project here — 4,781 commits, and the only one with an offsite copy.

## Running it

Live, everything runs on GitHub Actions (README.md has the workflow table). Locally,
with the Windows venv (`.venv`):

```powershell
.venv\Scripts\python.exe scanner.py --once             # single zone scan
.venv\Scripts\python.exe fib_trendline_scanner.py --dry-run
.venv\Scripts\python.exe -m pytest -q
```

Bitunix, Delta and Yahoo may be unreachable from a sandbox; `research/` jobs that need
candles run on Actions through `bitunix_research.yml` (input `parts`, matched whole-word).

`pandas` resolved to **3.0.5**, a major version above the `>=2.0` in `requirements.txt`.
Nothing broke, but suspect it first for any dataframe-shaped bug.

## Test twice before "done" (lakky, 2026-10-10)

Never call a change done after one check. Every change gets two:

1. **Run the tests twice**: `python -m pytest -q`, two full runs. Both must pass; a pass
   then a fail is a flaky test to fix, not to ignore. CI runs it twice too (`tests.yml`).
2. **Check it a second, different way**: a `--dry-run` of the scanner you changed, a
   replay on real candles, a number recomputed by hand, or the code broken on purpose to
   confirm a test fails.

Say in the summary what both checks were. Summaries are short bullets: what changed,
what was checked, what's next.

## Configuration

All in `config.py`, which **is tracked in git**:

- `WATCHLIST` — the 49 symbols scanned, crypto only (2026-12-09: TSLA SNDK QQQ XAUT SLVON removed; earlier same day, lakky: FET ICP CRV AERO ATOM dropped, `NOT_DELTA_LISTED_CRYPTO` empty again; then trimmed to the top 30 by volume AND market cap on both brokers plus TRX XMR XLM WLD INJ TRUMP, 15 more removed: FIL ARB BCH ONDO ZRO DOT ASTER PENGU APT SHIB ETHFI OP ETC FARTCOIN BONK; then ASTER BCH VVV added back by the top 50 audit, part `top50`); then DOT FIL JUP added (audit safe picks): 30 crypto; **2026-12-10 (lakky, "for now only coindcx ... top 50"): 45 crypto** - `research/fill50_audit.py` (part `fill50`) checks the top 150 CoinDCX coins by volume or cap; added the clean 10 SHIB ZRO ICP APT FET ETHFI ATOM CRV OP BONK and 5 near misses (one 11-14x volume day, calm price) LTC ONDO ARB ETC TIA; FET ICP in `NOT_DELTA_LISTED_CRYPTO`. The live bot is CoinDCX only by default (`LIVE_DELTA` off; a trade left on Delta is still managed); **same day (card "Add gold + silver (XAU, XAG)"): 47** - XAUUSD / XAGUSD in `CRYPTO_WATCHLIST` (CoinDCX B-XAU_USDT / B-XAG_USDT, Bitunix XAUUSDT / XAGUSDT candles since Feb / Jan 2026; part `dcx-list`; the CoinDCX self-test on XAUUSD passed), `COMMODITY_SYMBOLS` keeps the crypto-only rules (24h-move warning, daily trend filter) off them and the reports class them other; **2026-12-26 (lakky, "i dont want to compromise on quality"): 44, and 49 again an hour later ("add those again which we removed")** - BONK ATOM JUP CRV (volume no longer steady at 10M a day) and TIA (17x volume day) removed after that day's `fill50` run, then put back: taking a coin out also erases its past trades from the journal's backtest (live strategy, full period: +463R -> +263R), so replay the live strategy before any list change; PUMP and LIT added (105M / 53M a day, no pump day, 4h / 1d candles as clean as the others): Bitunix has no perp for them, so `coindcx_data.py` feeds them CoinDCX's own candles through `bitunix_data.klines` / `last_price`, from `COINDCX_CANDLE_STARTS` on (LIT was another coin, Litentry, before); graded on them too; probe part `dcx-feed`; CoinDCX lists no xStocks (64 on
  2026-09-01, cut on Delta volume and again when CoinSwitch was dropped; 27 crypto added
  2026-10-13 (lakky): every CoinDCX USDT future with 24h volume >= 100M USDT that Bitunix
  lists, commodities left out - `research/coindcx_volume_probe.py`, part `coindcx`; same day
  TAC, ZORA, BLESS, H, VELVET, RIVER and BEAT dropped: 2-20M a day on CoinDCX. **2026-10-16
  (lakky): crypto = average >= 100M USDT a day over BOTH the last 7 and 30 days on CoinDCX or
  Delta, with a Bitunix perp** - `research/volume_7d_30d_probe.py`, part `volume`; 19 removed
  (BCH, AKE, ARB, LTC, TRUMP, INJ, APT, MAGIC, GTC, ZRO, TIA, OGN, W, S, BAT, CAP, RSR, CT, DOS),
  RLC added. A one-day 24h snapshot misleads: MAGIC/W/BAT spiked to 100M+ for a week on a ~40M month.
  **2026-11-08 (lakky): same rule plus no pump/dump chart** (Bitunix 1d, last 90 days: no 40%+ day, no day
  at 10x the median traded value, listed 90+ days) - `research/coin_list_review.py`, part `coin-list`;
  removed QNT, RLC, STRK, BTW (pump/dump), FIL, AVAX, TAO, AAVE, ONDO (under 100M); xStocks need 1M+ USD a
  day on Delta: SOXL (pump/dump), META, NVDA, MRVL removed, QQQ (QQQXUSD) added. A 7-day move alone is not
  a fail: ZEC/NEAR/ENA ran 76-97% in a week as steady trends. **2026-11-14 (lakky): top 30 on both brokers** -
  the market's top 30 by 30-day CoinDCX volume that Delta lists (`research/top30_brokers.py`, part `top30`) holds
  all 16; of the other 14 lakky added the 6 with a Bitunix perp and no pump/dump chart: AVAX, INJ, FIL, AAVE, TAO,
  ARB (82-115M a day). JCT, AKE, IRYS, BTW, AIN, INIT, TRUMP (pump/dump) and PUMP (no Bitunix) stay out. The live
  CoinDCX bot trades their 1D TL alerts too; the fib/TL history from 1 Jun was rebuilt (part `fibtl-rebuild-apply`).
  **2026-11-29 (lakky, "add those"): steady volume, not the 100M average** - median day >= 10M over 30 and 90 days on
  CoinDCX or Delta, >= 80% of 30 / 70% of 90 days at it (`research/volume_consistency_audit.py`, part `vol-consistency`),
  no pump/dump chart and no candles messier than the worst live coin (`research/candle_quality_audit.py`, part
  `candle-quality`); 22 added (TRUMP BCH XMR ONDO TRX ZRO XLM DOT ASTER PENGU APT SHIB ETHFI OP ETC FARTCOIN BONK, and
  FET ICP CRV AERO ATOM in `NOT_DELTA_LISTED_CRYPTO`), none removed. The live bot trades them too.)
- `DELTA_LISTED_SYMBOLS` — the 30 watchlist symbols Delta India lists. `WATCHLIST` equals it
  plus `NOT_DELTA_LISTED_CRYPTO` (5 coins since 2026-11-29, empty 2026-10-16 to then; such coins grade their daily backtest
  on the ccxt fallback venues). `entry_confirm.py` used to tag
  each ping with the venue ("Delta"); dropped 2026-10-08 (lakky) - its crypto prices come
  from Bitunix, so the tag read as the wrong source. Entry confirm watches only fib and
  trendline alerts on 1D/1W/1M, crypto and NSE, since the same day.
  Since 2026-10-10 (lakky) it posts one digest per market: NSE to `DISCORD_ENTRY_CONFIRM_NSE_WEBHOOK_URL`,
  crypto (incl. xStocks, XAUT, SLVON) to `DISCORD_ENTRY_CONFIRM_CRYPTO_WEBHOOK_URL`; either unset falls back
  to `DISCORD_ENTRY_CONFIRM_WEBHOOK_URL`.
  **Fills between checks (2026-10-21, lakky: 1D+ entry confirms missing).** 26 of 235 in-hours fills (9-21 Oct)
  got no ENTRY NOW: NSE read only the last 15m close, crypto swept a fixed hour that reached back before the
  alert, and a fill already LATE / stopped by the next check was silent. Now the sweep reads fine candles
  (Bitunix 1m, Yahoo 5m) since the later of the alert and the market's previous check (`sweep_since`,
  `_last_check|<market>` in the state, at most `SWEEP_MAX_SECONDS`), and such a fill sends one ENTRY NOW line
  "filled since the last check" / "filled and stopped since the last check" with the risk used.
  `research/entry_confirm_audit.py` / `entry_confirm_replay.py`, parts `ec-audit` / `ec-replay`.
  Static on purpose; re-audit against Delta's `/v2/products` when the watchlist changes
- `EXCHANGE_IDS` — exchange fallback order
- `MAX_DISTANCE_PCT` — how close price must get before alerting
- `DISCORD_WEBHOOK_URL`, `DISCORD_STATUS_WEBHOOK_URL`
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` — only if Telegram becomes available again

All four credential fields are currently empty strings, and that is deliberate. Fill them
locally and **never commit real values** — this repo is on GitHub. Verified clean as of
2026-09-01: the only webhook URLs anywhere in the tree are `webhooks/123/token` test
placeholders in `tests/test_daily_backtest_summary.py`.

## Git

- remote: `github.com/victus2034/victus-indicator-strategy`
- branch: `main`; runtime state on `scanner-runtime-state` (never merge it); `claude/*`
  branches are PR branches

## Staying in step with the indicator

The zone logic here is a port of `Shiva_Indicator_v7.pine` (in
`../indicator improvent by claude/`), and the point of running it live is that an
alert is one the chart would have fired. **`tests/test_indicator_scanner_parity.py`
holds that.** It replays `build_zones` against `tests/pine_v7_reference.py` — a
transcription of the Pine source, written from the Pine and not from this
scanner — and asserts the surviving zone sets are identical. Change either side
of the geometry and run it.

Two rules in there are unreachable from a synthetic random walk (over 24,000
generated bars neither fired once), so the test also carries 800 real 30m candles
in `tests/fixtures/`. Do not replace that fixture with generated data.

The one place the two legitimately differ: a wick with no height. The chart floors
the box at `syminfo.mintick`; the scanner has no tick size for a symbol and floors
at 1% of ATR. It moves only the near edge, and only on a wick that had no height
to begin with.

**`tests/test_six_worked_examples.py` is the other half — run it alongside the
parity test, not instead of it.** Six zones Shiva drew by hand on real TradingView
charts, then measured pixel-by-pixel off each chart's own price axis: both the
input candles and the expected box edges came from the screenshot, not from code.
The source images are in `TRADINGVIEW SCRIPT INDICATOR IMG EXAMPLE/EX 1`
through `EX 6` (untracked — local only, back them up separately), and every
example in the test names the exact screenshot it was measured from
(`"EX3/40"` → `EX 3/Screenshot (40).png`). EX6 is the case that caught the
4h `base_extra` bug the synthetic parity test could not — it never exercises 4h.

**Run this test after every change to `scanner.py`'s zone-building path
(`qualify_wick_zone`, `tighten_wide_zone`, ATR, `ZONE_BASE_EXTRA`, pivot/swing
logic) — not just when the geometry itself changes.** The 4h `base_extra` bug
was a change elsewhere that silently stopped re-deriving a value this test
depends on; nothing about the zone-building code itself looked different.

**When Shiva adds a new worked example (EX7 and beyond), it must be added
here too, the same way:** a new `EX N` folder of screenshots, and a new entry
in `EXAMPLES` in `tests/test_six_worked_examples.py` with the OHLC values and
drawn box measured off that image, named `"EX<N>/<screenshot number>"`. The
test file name will then undercount, but the loop iterates `EXAMPLES` itself,
so nothing else needs to change. Do not consider a scanner change verified
against these examples until every entry in `EXAMPLES` has been checked, not
just the ones that existed when the file was named.

## Fib + trendline alerts (added 2026-09-29)

`fib_trendline_scanner.py` — Shiva asked for fib and trendline alerts in Discord channels of
their own, on 4H / 1D / 1W / 1M, for crypto and NSE (30m is built but off - see below). Separate from the zone alerts in
every way: own state (`fib_trendline_state.json`, alert records and results, all on the
runtime-state branch), own workflow (`fib_trendline_scan.yml`, runs after each 30m crypto scan
finishes via `workflow_run`), and two webhooks — `DISCORD_FIB_WEBHOOK_URL` → `#fib-alerts`,
`DISCORD_TRENDLINE_WEBHOOK_URL` → `#trendline-alerts` (under CRYPTO in the VICTUS Alert System
server). Since 2026-10-02 each market can have its own pair: `DISCORD_{FIB,TRENDLINE}_{CRYPTO,NSE}_WEBHOOK_URL`,
each falling back to the shared one above when unset (so nothing changes until they are added). Every alert's first line
ends `· **4H NSE**` / `· **4H Crypto**` (bold). Since 2026-10-08 (lakky) alerts are 3-4 short lines, prices at five
significant figures (`price_text`); nothing parses the text - records carry the plan.

| File | Role |
|---|---|
| `fib_engine.py` | verbatim copy of `../indicator improvent by claude/fib_reference.py` (v12.3 fib spec). Re-copy below the marker when the reference changes; the test fails locally if they differ |
| `trendlines.py` | port of the indicator's Pine §6b (v11.0); `history=True` keeps trimmed lines for replay |
| `fib_trendline_data.py` | candles: Delta (paged, 4000/request) for crypto, Yahoo for NSE (4H built from 1h at 09:15) |
| `fib_trendline_trades.py` | the trade rules - one `simulate` for both the history backtest and the daily report |
| `fib_trendline_backtest.py` | history replay → `reports/FIB_TRENDLINE_BACKTEST.md` |
| `fib_trendline_daily_report.py` | scores live alerts once a day after 08:00 IST → daily-backtest channel |

- **Band (Shiva, 2026-09-29): alert from 0.75% away down to 0.00%** (`FIB_TL_MAX_DISTANCE_PCT`;
  it was 1.5% first - the backtest at both is in `config.py`),
  same for every timeframe. Fib distance is to the zone's near edge; trendline distance to the
  line, and price through the line before a close shows as 0.00%. Changing what counts as an
  alert means bumping `SEED_VERSION`, or the first pass posts everything the new rule catches
  (a bump also loses every alert due in that pass - see v12.10.3 below).
- **30m is off (Shiva, 2026-09-29).** At the 1.5% band the history backtest counted ~530 30m
  alerts a day (crypto + NSE), 90% of the total; 4H-1M is ~75/day. `FIB_TL_TIMEFRAMES` turns it back on.
- **Backtest verdict (2026-09-29): no edge.** Read win rates against the report's random-level
  baseline (37-46% at 1R under these rules), not 50%. Fibs and trendlines land at or below it on
  nearly every timeframe; crypto 1W fib is the only one above, on 115 trades.
- **Trade rules (Shiva's choice):** fib entry at the zone's near edge - his EX 2 ETH trades
  (2723.94); SL on the inner fib's 0.55 line until 2026-10-08 (now the S/R rule, below). The first version used the inner 0.66 as entry,
  which misread EX 2 and made stops ~4x too tight; trendline entry
  at the line, SL `TRENDLINE_SL_PCT` beyond it; 1R and 2R targets; wait 5 / hold 20 candles of
  the alert's timeframe. A candle touching SL and target counts as SL.
  **Breakeven (2026-10-03, Lakky):** the zone trades' rule - at +0.5R the stop moves past entry by
  `BREAK_EVEN_OFFSET_PCT` (NSE) / `CRYPTO_BREAK_EVEN_OFFSET_PCT` (crypto) from the next candle, imported
  from `daily_backtest_summary` so the two cannot drift. Exits there are `BE`: in net R, not in win rate.
- **Trendline trades, Lakky's way (2026-10-11, live).** SL = the most recent closed candle whose wick, or body,
  is at least `TRENDLINE_STOP_MIN_PCT` (0.75%) past the entry - the closer of the two (`trades.candle_stop`,
  matches 9 of 11 of his hand-marked 1D charts); `TRENDLINE_SL_PCT` only when none. One target at 1R, no
  breakeven, no hold limit (plan `"target_r": 1`, `trades.simulate_1r`); the alert prints `TP x (1R)`.
  Backtested Jun 1 - Oct 11 at ~-0.33R a trade, like the fixed stop - his call to run it and refine it.
  Old records (no `target_r`) keep the BE/2R rules above. Fibs are unchanged.
- Crypto and xStocks: Bitunix (`CRYPTO_CANDLE_SOURCE`), XAUT/SLVON: Delta. `1M` is built from
  daily candles by calendar month. **No Delta fallback here (2026-10-09):** Delta's history starts
  Dec 2023 and Bitunix's years earlier, so the same chart on Delta is a different fib under a new key -
  BNB 1M re-alerted on 2026-10-09 with a 2024 base and the entry above price. A pass with Bitunix
  down skips the symbol. `SEED_VERSION` v7 (xStocks moved to Bitunix) re-seeds silently.
  **A short Bitunix page is asked again (2026-10-12, lakky, BNB 1M).** `klines` took any short page
  as the listing reached; one that came back short by mistake cut the history mid-2024, and BNB 1M's
  fib took an Aug 2024 base (entry 838.05, sent with price already inside the zone) instead of the
  chart's Jun 2022 one (719.15, touched Oct 8). Now a short page that did not reach `start` is re-asked
  (`SHORT_PAGE_RECHECKS`). Bitunix history starts 2022-04-17; full history gives 719.15 on every one of
  12 fetches (`research/bnb_fib_start_trace.py`, part `bnb-fib`). Charts also start on a fixed
  `HISTORY_START` (2017-01-01), not "2000 days ago", which would slide once history passes 2000 days.
  Entry confirm skips any alert sent with price already past its entry
  (`entry_confirm.past_entry_when_sent`) - the fib alert is that level's only message.
  **No fib alert once this candle reached the entry (2026-10-12, lakky).** A fib zone alerts only
  while the candle forming on its own timeframe has not yet traded to the entry and price is not past
  it (`fib_trendline_scanner.entry_already_touched`; the range comes from finer charts,
  `current_candle_range`, since Bitunix has no forming candle). Inside the zone no longer alerts at
  0.00%. The replay does the same (`fib_trendline_backtest.SKIP_TOUCHED_ENTRY`;
  `research/fib_entry_touched_backtest.py`, part `fib-entry`). Entry confirm: a record first seen at
  LATE sends nothing, and the "moved fast" GET READY backfill only goes out within
  `APPROACH_THRESHOLD_PCT` of entry (it printed "10.21% away" for BNB).
  **The forming 4H candle counts (2026-10-16, lakky, QNT 1D).** Bitunix serves closed candles only, so that
  range missed the 4H candle forming now - a 4H chart had no range at all, a 1D one up to 4 hours. `scan_crypto`
  now adds `bitunix_data.forming_candle(pair, "4h")` (`current_candle_range(..., live)`). The replay already used full candles.
  **A wick into the band alerts (2026-10-17, lakky, QNT 1D), fibs and trendlines, crypto and NSE.** The band is
  judged on the deepest price traded since the previous pass (`band_price`; Bitunix 1m / Yahoo 5m since
  `__last_scan__`, at most `SWEEP_MAX_SECONDS` back), not only the price at that moment; the message still shows
  the price now. QNT's 20:50 IST wick to 201.38 alerted only at 21:20. Sep 1 - Oct 16 (`research/band_wick_backtest.py`,
  part `band-wick`): ~8% more alerts, 1 in 3 earlier (median 15 min); crypto fib 4H -0.15 -> -0.08 R/trade, TL flat to slightly worse.
  **Same rule on trendlines (2026-10-12, lakky: "apply for both")**, crypto and NSE: a touch whose forming
  candle already reached the line does not alert and does not re-arm the band (`line_already_touched`,
  replay `TL_SKIP_TOUCHED_ENTRY`). Sep 1 - Oct 12 (`research/tl_entry_touched_backtest.py`, part `tl-entry`):
  crypto 4H -0.315 -> -0.335 R/trade, 1D+ -0.512 -> -0.541; NSE 4H -0.415 -> -0.406, 1D+ -0.348 -> -0.339; ~10% fewer alerts.
  Entry confirm lines (lakky, 2026-10-12): `` `BNB` BUY · **1M FIB L3** · 724.10 → 719.15 · ... ``,
  trendlines `**1D TL**`. Fib levels L1-L4 (lakky, BNB 1D chart): the four box edges in the order
  price reaches them - L1/L2 the weaker box, L3/L4 the stronger; L4 is the one he likes most. The bot's
  fib entry (strong box near edge) is L3. This replaces the Oct 8 L1/L2 names.
  Fib channel alerts (lakky, 2026-10-12) are three lines - `**BNB · FIB L3 · BUY** · **1M Crypto**`,
  `Price .. · x% away`, `Entry .. · SL .. (x%) · TP .. (1R)` (display only; fib trades still score 2R + BE); the zone edges are left off (he checks the chart)
  and kept in the record: `base`, `top`, `levels` {L1..L4} (`fib_trendline_scanner.fib_levels`).
  Trendline alerts (lakky, 2026-10-12): touch = `**RIVER · S TL · BUY** · **1D Crypto**`, `Price .. · x% away`,
  `Entry .. · SL .. (x%) · TP .. (1R)`; broken = `**TSLA · R TL BROKEN** · **4H Crypto**`, `Close .. above line ..`.
  The line's two points are off Discord and kept in the touch record (`from`, `to`).
- **Risk warning (lakky, 2026-10-17), crypto fib + trendline touch alerts only.** The title carries the coin's
  24h move (`**SOL -5.2% · FIB L3 · BUY**`, `name_with_move`; Bitunix 1h close 24h ago vs price now, `move_24h`),
  and a 4th line `⚠️ **Big 24h move · Market down: BTC ↓ ETH ↓ SOL ↑**` appears when the move is >=
  `RISK_WARN_MOVE_PCT` (2%, lakky's pick for testing; the backtest liked 4%) either way and/or `RISK_WARN_MARKET_MIN_AGAINST` (2) of `RISK_WARN_MARKET_SYMBOLS`
  (BTC, ETH, SOL) are against the trade on their daily EMA50 (`scanner.daily_trend`, once a pass). The alert still
  sends; the line is kept in the record as `warning`. Zones, TL BROKEN, xStocks/XAUT/SLVON and NSE get neither.
  Sep 1 - Oct 17 (`research/risk_warning_backtest.py`, part `risk-warn`), no warning vs warned per trade: fib 4H
  +0.05R / +0.38% vs -0.19R / -0.65%, fib 1D+ +1.21R vs -0.20R, TL 4H -0.33R vs -0.48R, TL 1D+ both ~-0.6R.
  2 of 3 split fib 4H far better than BTC alone (-0.69% vs -0.05% against/with; BTC -0.35% vs -0.26%).
  Zones went the other way (warned +0.56R on 12 trades), so they get none.
- NSE: the zone scanner's 300 stocks (`nse_scanner.load_watchlist`, market-cap ranks 1-300 since 2026-12-21,
  lakky's card "Watch ranks 1-300" for the journal's Nifty Top 10-200 Stocks row; 101-300 before), scanned only in the
  session and at most every 8 minutes - that pass took ~3 minutes for 200 (Yahoo, 5 intervals). The fib/TL history
  (parts `fibtl-rebuild-apply`, `fibtl-rebuild-2025-apply`) was re-run for the 300.
  **From the 09:15 open, not 09:00 (2026-10-27, Discord audit).** `nse_session_open` used the zone
  scanner's 09:00 start, so the first pass ran at 09:12-09:13 on Yahoo's pre-open bar (195 alerts
  21-27 Oct, 81 outside the band at any traded price). Candles Yahoo stamps after "now" are dropped too
  (a 13:15 bar at 13:14 hid the morning's touch). `research/discord_alert_audit.py`, part `discord-audit`.
- **Audit, 2026-09-29** (fixed, each with a test): the fib engine is a state machine whose end
  state depends on where history starts - a 1500-candle 4H window disagreed with full history on
  5.7% of bars - so 4H and NSE daily+ load everything; trendlines converge and don't care. Touch
  alerts are approach-side only (price through a support before the close used to post BUY). One
  current price per symbol across timeframes. State is saved before anything that can raise, and
  persisted `if: always()`, so posted alerts can't be re-sent. Replay == live verified on 225 bars.
- **Trendline swing length stays 10 (Lakky, 2026-10-05).** A line appears only once its second
  swing has 10 candles after it, here and in Pine (`tl_len`). Backtested 3/5/7/10/15/20 on
  trendlines only (`research/trendline_length_backtest.py`, `research/out/trendline_length/`): every
  length scores ~-0.28R a trade at ~24% wins - the length only changes how many alerts there are.
  "Alert but no line on my chart" has so far always been the chart, not the bot: wrong timeframe
  (a 4H alert on a 30m chart) or feed (INDEX vs Bitunix/Delta); `research/trendline_trace.py` checks.
- **Trendline anchors, v12.5 (Lakky, 2026-10-07, HYPE 1D).** A support line is drawn only when a
  swing low is above the previous swing low, from the candle low between them that the line rests on
  (no low in between under it); resistance mirrors it. Up to v12.4 a swing joined the *earliest*
  earlier swing no swing in between cut, so lines started far back, came in twins, and candles sat
  through them (Aug 2 -> Sep 15 instead of Aug 19 -> Sep 15). Backtest
  (`research/trendline_anchor_backtest.py`): 27,862 alerts / -6,762R vs 46,452 / -10,670R, same
  ~-0.29R a trade. `SEED_VERSION` v4 re-seeds silently.
- **Trendlines, v12.6 (Lakky, 2026-10-07, HYPE 4h) - the live rule.** v12.5 drew nothing for a swing
  low below the one just before it, so HYPE 4h Aug 19 58.10 -> Sep 15 75.13 was missing (Sep 11 and
  Sep 13 are lower lows). Now a new swing low joins the most recent earlier swing low *below* it,
  still resting on the candle low between them, and a new line replaces an older one from the same
  candle (no twins). `anchor="last_lower_unique"`; `tangent` (v12.5) and the rest stay for research.
  Backtest: 46,909 alerts / -11,488R vs v12.5's 28,123 / -6,847R, same ~-0.30R a trade; no candle
  through a line, 0% twins on the chart (`research/out/trendline_anchor/`). `tests/test_trendline_anchor.py`
  holds the HYPE 1D and 4h lines (Bitunix fixtures) and a transcription of the Pine v12.6 6b loop -
  change both sides together. `SEED_VERSION` v5 re-seeds silently.
- **A fib dies past its stop (lakky, 2026-10-13, DOGE 1D) - v12.7.10 / v12.7.11.** Besides price taking out its base/top,
  a fib is dead once price trades past its strong box's far edge (L4, 0.66 of the range from the extreme);
  the new fib starts at the old extreme itself (not the last higher low / lower high). DOGE 1D ran
  0.06762 -> 0.1059 through both sell boxes of the May fib (top 0.11857) and the bot kept that SELL fib;
  now it is the BUY fib 0.06762 -> 0.1059 lakky drew (`tests/fixtures/doge_usdt_1d_bitunix_300.csv`).
  **v12.7.11 (same day): the kill line is the strong box's stop** (`fib_engine.KILL`, L4 + 25% of the box =
  0.6875 of the range), not L4: the Oct 13 wick to 0.07994 went under L4 (0.08064), not the stop (0.07959),
  and the BUY fib must hold. Sep 1 - Oct 13 R / % per trade: crypto old +0.19R / +1.82%, L4 -0.00R / +0.10%,
  stop +0.07R / +0.25%; NSE -0.19R / -1.07%, -0.17R / -0.44%, -0.14R / -0.48%.
  **v12.7.12 (lakky, MAGIC 4H, same day): no flip back on a wick.** A fib born from a stop kill is not
  stop-killed itself until it makes a new low/high (`fresh` in `fib_engine.run`); only its origin kills it.
  MAGIC's SELL fib 0.16358 -> 0.09225 (Oct 11) flipped back on the Oct 12 wick to 0.14649, 6 candles later
  (`tests/fixtures/magic_usdt_4h_bitunix_400.csv`). Sep 1 - Oct 13 R / % per trade: crypto -0.04R / -0.04% ->
  -0.01R / +0.07%, NSE -0.15R / -0.49% -> -0.14R / -0.59%; a 20-candle no-flip-back gate was the other option.
  Backtest: `research/fib_kill_backtest.py`, part `fib-kill`. `SEED_VERSION` v10 re-seeds silently.
  `fib_engine.py` is changed here first: copy it back into `fib_reference.py`.
  **v12.10.3 (lakky, ENA 4H, 2026-10-26; live here since 2026-12-22): the stop kill needs a wick more than 0.1% past
  the stop** (`fib_engine.KILL_BUFFER`; base/top kills unchanged). ENA's SELL fib 0.22579 -> 0.18371 died on a wick to
  0.21279, 0.07% past its stop 0.21264, and flipped to BUY (`tests/fixtures/ena_usdt_4h_bitunix_400.csv`).
  Jun 1 - Dec 22 R per trade, any wick -> 0.1%: crypto 4H -0.154 both ways, 1D+ -0.160 -> -0.166, NSE 4H -0.185 -> -0.180,
  1D+ -0.163 -> -0.165: no edge either way, the point is the chart's fib; 17 of 1,368 charts drew another fib on 22 Dec.
  `research/fib_kill_buffer_backtest.py`, part `fib-kill-buffer`. `SEED_VERSION` not bumped on purpose: a bump drops
  everything due in each market's next pass, breaks and touches too, with no record for the bot - on NSE the next open's
  25-73 alerts (151 on 22 Dec). Bump it only when most keys change; here 3 levels were in range.
- **Deeper fib zone only (Lakky, 2026-10-08, Notion 20).** Each fib has two boxes; only Zone 2, the
  deeper one, alerts - the lower box for a buy, the upper for a sell (`FIB_ALERT_ZONES`, crypto and NSE;
  the history backtest replays the same rule). Sep 1 - Oct 8 (`research/fib_zone_preference.py`): crypto
  -33.8R / 131 trades with both zones vs -4.6R / 47 deeper only; NSE -151.7R vs -71.7R, though NSE's
  deeper zone is worse per trade (-0.49R vs -0.33R) - kept on Lakky's call. Pine fib alerts are not changed.
- **Fib stop = the S/R zone rule (Lakky, 2026-10-08).** `FIB_SL_HEIGHT_PCT` (= `ZONE_SL_HEIGHT_PCT`, 25%)
  of the box's height beyond its far edge, as `scanner.planned_stop_price`; it was the inner 0.55 line
  inside the box. Deeper zone, Sep 1 - Oct 8 (`research/fib_sr_logic_backtest.py`): crypto -5.7R -> -3.1R,
  NSE -72.8R -> -30.5R, same alert count. The S/R 1.5% stop cap (-75% alerts) and daily trend filter
  (worse for crypto fibs) were tested and not applied. The Pine chart's fib SL lines still show 0.55/0.66.
  `SEED_VERSION` v6 re-seeds silently.
- **No late BROKEN alerts (Lakky, 2026-10-05).** A break posts only if its candle closed after
  the market's previous awake pass (`__last_scan__` in the state, `BREAK_GRACE_SECONDS` = 1h of
  catch-up). PFIZER's 1M break on September's close posted on Oct 5 while the other 1M breaks went
  out on Oct 1; a break first seen sessions later is now dropped.
- **Trendline breaks, v12.7.9 (Lakky, 2026-10-10).** A line is drawn `tl_len` candles after its second
  swing; the closes in those candles are now checked when it is drawn (DABUR 1D: Oct 6 closed through a line
  drawn Oct 8). Such a line ends there and never alerts, BROKEN included. ~9-11% of lines; Sep 1 - Oct 10
  backtest ~3% fewer TL alerts, same R/trade (`research/out/trendline_confirm/`). Pine v12.7.9 does the same.
- **NSE 1D gap fill (2026-10-10, GLENMARK).** During a session Yahoo's batch 1d download can leave out the
  previous session's row, so the close that broke a line was never seen and the line alerted again the next
  day. `fib_trendline_data.fill_daily_gaps` adds missing days from the 1h candles (`research/tl_after_break_audit.py`).
- **Every fib level its own SL (lakky, 2026-10-27, ENA 4H / HYPE 1D).** Until then L1-L4 all used L3's stop
  (and the chart's candle rule could land every level on one candle). His pick: `FIB_LEVEL_SL_RULE_BY_TF` -
  "next" on 4H / 1D (just past the next deeper level), "body" on 1W / 1M (`FIB_LEVEL_SL_RULE` set overrides
  all, `sl_rule_for`). "body": each level's SL is the nearest candle open/close at least `FIB_SL_MIN_GAP_PCT` (0.75%) and the box pad past it,
  short of the next deeper level (L4: within one box), over closed candles since the fib's origin; none ->
  "next" (just past the next deeper level). `fib_trendline_scanner.body_stops` / `check_level_stops` (a fib
  whose levels share or misorder SLs never alerts), `tests/test_fib_level_stops.py` (HYPE 1D fixture = his lines).
  Sep 1 - Oct 27 R/trade shared / next / body: crypto 4H -0.16/-0.12/-0.20, 1D +0.03/+0.03/-0.06, NSE 4H
  -0.34/-0.20/-0.26, NSE 1D -0.16/-0.10/-0.19; 1W/1M body as good or better, hence the split
  (`research/fib_level_sl_backtest.py`, part `fib-level-sl`, rule `split`). Pine v12.10.6. What-ifs keep the alert's stop.
- **One message per price (lakky, 2026-10-27).** Alerts one pass plans on the same channel, symbol and side with
  entries within `SAME_PRICE_PCT` (0.1%) go out as one message (`merge_same_price`): `**4H + 1D NSE**` in the
  title, one `4H · Entry .. · SL ..` line each (one line when the plans are identical; `FIB L1/L2` when levels
  differ). Keys and records stay one per timeframe. 92 of 1,017 alerts 21-27 Oct were such pairs.
- **TL BROKEN is a trade (lakky, 2026-10-31).** "i trade only when a candle closes below or above the trendline
  ... sl is above the previous candle": each TL BROKEN alert is recorded (kind `trendline`, `broken: true`, key
  `tlbreak|SYM|tf|line|x1|x2`) with `trades.break_plan` - entry at the price when it is sent (`"fill": "market"`,
  filled on the first evaluation candle after), stop past the candle before the break candle, one 1R target, no
  hold limit. Discord text unchanged; never merged with a touch; entry confirm skips it. The journal's SP / RS TL BR
  types read it. Backtest Jun 1 - Oct 31 (`research/tl_broken_alert_backtest.py`, parts `tl-broken` /
  `tl-broken-long`): crypto 1D +0.17R / +2.63% a trade, crypto 4H -0.03R, NSE ~-0.04R. Sep 1 - Oct 31 history for
  the journal: `research/fibtl_rebuild.py` adds the break trades (key `...|br`), part `fibtl-rebuild-apply`.
- **Journal history from 1 Jun (lakky, 2026-11-07: "add more data to backtest it more precisely").** `fibtl_rebuild.py`
  (part `fibtl-rebuild-apply`) replays from 2026-06-01 instead of 2026-09-01, ~2.5x the alerts; June / July CPI, PPI
  and FOMC were added to `zone_rebuild.NEWS_TS` so those fills are left out like the rest. Zones stay from Sep 1.
- **CoinDCX demo account (lakky, 2026-11-07: "trade 1d fib ... next week do a demo ... after that go with real money").**
  `coindcx_demo.py` (step in `entry_confirm.yml`) turns every 1D crypto fib alert (L1-L4) into a pretend CoinDCX
  order - NO real order, no API key in the repo. Limit at entry, the alert's SL, TP 1R, no BE; sized like the journal's
  Demo account (`COINDCX_DEMO_*`: 1,000 start, 50 fixed risk, 10x cap); margin held for working orders, an order that
  does not fit is skipped; cancelled after 5 days unfilled; graded on Bitunix 1m. State `coindcx_demo_state.json`
  (starts on its first tick, no backlog); digest to `DISCORD_COINDCX_DEMO_WEBHOOK_URL`, else the crypto entry-confirm
  channel. Replay 7 Oct - 7 Nov (part `coindcx-demo`): 1,000 -> 423 with the margin limit, 544 without; lakky started it anyway.
  **2026-11-08 (lakky, "so far final strategy", journal Signals): Exit 1.5R + Trail TP +0.25R with the stop 0.5R
  behind (locked at +1.5R), SL shift to +0.75R at +1R, held till the stop; fill within 20 days; risk 75, 20x**
  (`COINDCX_DEMO_TARGET_R` / `TRAIL_*` / `SHIFT_*` / `FILL_DAYS`). Same walk as the journal's tgtScore, also in
  `research/coindcx_strategy_backtest.py` (part `coindcx-strategy`; top 3 / top 5 CoinDCX-volume coins vs all).
  Real money needs his explicit go plus a live order path (API key secret, IP whitelist, CoinDCX fees).
- Each channel seeds silently per market on its first pass with a webhook, so adding a webhook
  never dumps a backlog. Deleting the state file re-seeds rather than bursting.
- `python fib_trendline_scanner.py --dry-run [--force-nse]` prints what would alert, sends nothing.

## Gotchas

- **There is a cap on zone width and deliberately no floor.** `ZONE_MAX_WIDTH_PCT`
  is the EX 6 rule and handles a zone that comes out too wide. Nothing handles one
  that comes out too thin: measured over 42 symbols, 91 of 886 live zones (10.3%)
  plan a stop under 0.10% — the round-trip cost
  (`daily_backtest_summary.CRYPTO_ROUND_TRIP_COST_PCT`) — the smallest at 0.003%,
  where fees are 2.7x the risk.

  **Asked and answered, 2026-09-07: leave it.** The zones are to be the ones the
  indicator draws, and nothing else. A minimum width would mute levels the chart
  shows, and matching the chart is the requirement that outranks it. Do not add
  one, on the alert side either — the stop distance is already printed on every
  alert, and skipping a thin one is a reading decision, not a code one.
- Alert state is gitignored and machine-local: `alert_state*.json`,
  `nse_alert_state*.json`, `crypto_alert_records*.jsonl`. Deleting these resets cooldowns
  and can cause a burst of duplicate alerts on the next run.
- The 30-minute workflow is deliberately isolated. Changing shared zone logic affects both
  it and the 4h flow — check both before assuming a fix is local. **Since 2026-09-25 it
  also affects NSE** (next bullet).
- **NSE runs crypto's zone engine — there is no second copy, and there must not be one.**
  `nse_scanner.py` used to keep a private copy of `atr / find_pivots / build_zones /
  qualify_wick_zone / record_zone_touch / too_young_to_alert / nearest_active_zone` and its
  own numbers in `nse_config.py`. When crypto moved to the v7 wick rules the copy stayed on
  the old ATR band, a plain drop-the-oldest buffer and a close-through break, so the two
  markets silently ran different strategies for weeks. Now `nse_scanner` aliases the
  `scanner` functions (`nse_scanner.build_zones is scanner.build_zones`) and `nse_config`
  imports its zone numbers from `config.py`, so a change to either is a change to both.
  `tests/test_nse_shares_crypto_engine.py` fails if a copy comes back.
  Since 2026-10-02 that includes the planned entry and stop (`planned_stop_price`, v7's
  `zone_pct` rule): NSE had kept a fixed 0.10%-beyond-the-far-edge stop until then.

  The engine reads one timeframe-dependent number, `ZONE_BASE_EXTRA` (30m → 5, 4h → 1).
  `nse_scanner.bind_zone_engine()` sets it from NSE's own timeframe when NSE actually scans
  (in `scan_symbol`), not at import, so a crypto-only process that merely imports
  `nse_scanner` is never reconfigured.

  NSE builds zones on the candle still forming, like crypto and the chart (since
  2026-09-25) - a wick through a zone's far edge kills it at once. A half-finished candle
  cannot kill a zone the finished one would not, since its range sits inside the full
  candle's: replayed over 700 mid-bar snapshots of 20 real stocks there were no false
  kills. The one thing that stays on confirmed candles is the range-filter *signal*,
  which unlike a zone can appear on the forming bar and be gone by the close.
  `tests/test_nse_forming_candle.py` pins both.

  Still NSE-only on purpose: session hours and holidays, the yfinance data, the
  500-candle lookback, the watchlist, webhooks and rating display. Not shared: watch
  rows / entry-confirm, the 90-second scan loop and the live ticker are crypto-only, and
  NSE paper trading is paused.
- **Delivery rules (2026-10-02).** A send that fails retries after `FAILED_ALERT_RETRY_SECONDS`
  (10 min), not the full 4h cooldown (`scanner.alert_due`, shared by NSE). Crypto and NSE save
  state right after each delivered alert; entry_confirm saves after each digest part and rolls
  back only the records whose lines did not land. The crypto range-filter *signal* runs on
  closed candles (`scanner.confirmed_candles`), like NSE; zones still use the forming candle.
- **Zone alert text (2026-10-12, lakky).** `**BTC | BUY | 4H**`, `Price .. · x% away`, `Entry .. · SL .. (x%)`
  (crypto and NSE, 30m and 4H; NSE may add its stop warning / sector lines). No rating and no zone edges on
  Discord - the record keeps both. Prices at most 3 decimals from 1 up, 2 from 1000 up (`scanner.price_text` /
  `short_places`, widened only if two levels would print the same; under 1 keeps `price_decimals`). The journal's
  pasted "Import Alert Signals" (`parseSignals`) still reads "SYMBOL | SIDE" and Price, but not the joint
  Entry/SL line (journal change, not done here); its record import is unaffected - `JournalImportCompat`.
- **Approach side only (2026-10-02, Lakky).** Distance to the entry is measured both ways, so price
  already through the entry used to alert as "0.15% away" (19-37% of alerts). `scanner.price_past_entry`
  now blocks those for crypto and NSE; the band is still consumed, so a bounce back out does not fire.
- **Daily trend filter, crypto only (2026-10-04, Lakky).** A crypto demand zone alerts only
  while the last closed daily candle is above its EMA50, a supply zone only below
  (`CRYPTO_TREND_FILTER`, `scanner.daily_trend`). Counter-trend zones get no alert; an unknown trend (fetch failed, short history) never blocks. Backtested on
  564 recorded trades: -79R -> -8R. NSE, xStocks and "other" are not filtered - it did
  not help them. Research and numbers: `research/out/RESULTS.md`.
- **Daily report scoring (2026-10-04).** Only +2R is an exit. A trade that touches +1R and
  comes back is closed by the live stop (BE), and "+1R" now means "reached +1R, closed by
  the time limit", priced at that close. It used to be credited a flat 1R either way.
- **Trail test shadow score (2026-10-04, Lakky).** Every filled zone trade is also scored as
  if the stop trailed 0.25R behind the best price once +0.5R traded (`TRAIL_START_R`,
  `TRAIL_DISTANCE_R`, `trail_shadow_r`) - the best of 119 exit rules in
  `research/out/RESULTS.md`. Stored as `trail_net_r` and shown as "Trail test" beside
  TOTAL in the daily report. It changes no trade and no alert; it is there to be watched.
- **Crypto alert candles come from Bitunix (2026-10-05, Lakky).** `CRYPTO_CANDLE_SOURCE`
  (`VICTUS_CRYPTO_CANDLE_SOURCE`, default `bitunix`; `delta` switches back). Zones, entry_confirm,
  the daily trend filter and fib/trendline levels are drawn from Bitunix (`bitunix_data.py`); a
  Bitunix failure falls back to Delta, except in the fib/trendline scan (below). Trades are still taken on Delta, so the daily backtest grades
  on Delta candles with Delta fees - do not move those, and paper trading fills on Delta too
  (`backtest.crypto_fetch_ohlcv`; it read Bitunix-first bars until 2026-10-09). XAUT and SLVON stay
  on Delta. **xStocks alert off Bitunix since 2026-10-09 (lakky)**: Bitunix lists all six under
  their own names (`BITUNIX_XSTOCK_PAIRS`, e.g. `TSLAXUSD` -> `TSLAUSDT`), and `bitunix_data.pair_for`
  maps them. Probe and replay: `research/xstock_bitunix_probe.py`, `research/out/xstock/`.
  Why: Delta prints thin/zero-volume candles on small coins. Research: `research/bitunix_compare.py`.
  **Bitunix's kline endpoint never returns the forming candle, and a page asked to end in the future
  comes back short** (`research/bitunix_window_probe.py`). Until 2026-10-07 that left the zone scan
  with 199 candles instead of `OHLCV_LIMIT` and no forming candle, and fib/trendline alerts measured
  against the last *closed* 4H close. Now `bitunix_data.klines` never asks past now, the zone scan
  builds the forming candle from 1m (`bitunix_data.forming_candle`), and fib/trendline crypto alerts
  use `bitunix_data.last_price`. `tests/test_bitunix_source.py`'s fake serves the API's real shape.
  **A page's endTime must sit on a candle open (2026-10-09).** There it is exclusive and correct; off
  an open Bitunix drops a candle and gives the next one its open (`research/bitunix_page_probe.py`).
  Paging by "oldest - 1ms" lost one candle per 200 (UNI 30m: 7 in 1500, a demand zone that did not
  rebuild). `klines` now pages on candle opens; the test fake refuses any other endTime.
- **Watch rows are gone (2026-10-09).** `crypto_watch_records*.jsonl` fed entry confirm's zone
  watch; once entry confirm moved to fib/trendline only nothing read them. Old `_watch` /
  `_silent_ready|` state keys are dropped on load. The old files may remain on the state branch.
- **XAUT is "other", not crypto, in the reports (2026-10-09).** `market_class` still named PAXG.
- **CoinSwitch is gone (2026-10-09, lakky: no longer trades there).** Its fetch, signing, 1m top-up,
  fine price and deep-history splice are removed, with the `COINSWITCH_*` secrets in the workflows
  (they can be deleted from GitHub too). The candle chain is Bitunix, Delta, then the ccxt fallbacks.
- **Status posts once per dispatch (2026-10-09, lakky).** The scan loop runs every ~90s; started /
  finished went out on every pass. Now only the first pass posts (`scanner.first_pass_this_loop`,
  shared by NSE); a later pass posts only when most symbols failed or, on NSE, an alert failed to send.
- **30m zone alerts are off (2026-10-16, lakky: "remove 30m for now"), crypto and NSE; 4H stays on (2026-10-18,
  lakky: "keep 4h on for fib, trendline and support and resistance").** `ZONE_ALERT_TIMEFRAMES`
  (`VICTUS_ZONE_ALERT_TIMEFRAMES`, default `4h`): a zone scanner on an unlisted timeframe exits before loading
  state and ends the scan loop. An off timeframe's daily and weekly zone cards stay quiet once nothing is left to
  grade; the paper table stays quiet only when every zone timeframe is off. Keep `scan_30m.yml` dispatched - `fib_trendline_scan.yml` runs off its
  `workflow_run`. Live Sep 1 - Oct 16: crypto 30m -0.28R / -0.13% a trade (326), NSE 30m -0.50R / -0.21% (512).
- **S/R zones on 1D / 1W / 1M (2026-10-16, lakky), in the old 30m channels.** `fib_trendline_scanner.zone_candidates`
  runs the zone engine on the fib/TL charts (`ZONE_HTF_TIMEFRAMES`, Bitunix / Yahoo, `ZONE_BASE_EXTRA` 1): nearest
  zone per side, too young, over-touched, stop too wide, approach side, 0.20% band, re-arm past band x
  `REARM_FACTOR` and the 4h cooldown, crypto daily trend; a forming-candle wick through the far edge kills it.
  Posts to `DISCORD_30M_WEBHOOK_URL` / `DISCORD_NSE_30M_WEBHOOK_URL` as `**HYPE | BUY | 1D**`, recorded as
  kind `zone` and scored in the daily report like fibs (2R + BE, wait 5 / hold 20). Seeds silently on first pass.
  Backtest: `research/zone_htf_backtest.py`, part `zone-htf`. Entry confirm does not watch them.
- **Stored daily grades are kept (2026-10-18, lakky).** The morning run re-grades the latest reported
  day when no new one exists (with 30m off, that is the same day every morning). A grade already in
  `daily_backtest_finalized_records.jsonl` is no longer overwritten, and a failed fetch (`data_missing`,
  `alert_before_data`) never replaces a row: Delta stopped serving W and OGN, the re-fetch fell back to
  OKX's 300 candles and W's +2R of 16 Oct became `alert_before_data`. `--regrade` overwrites on purpose
  (after a scoring-rule change). Paper vs backtest: they can pick different deliveries of one zone
  (backtest keeps the first, drops repeats for 6h; paper fills a later re-alert) - see
  `research/daily_scores_audit.py`, part `scores-audit`.
- **Money line on the daily cards (2026-10-18, lakky: "a budget of 10000 ... 5x leverage").** Under TOTAL, zone
  cards and the fib/TL/1D+ zone cards print `10,000 at 5x: +1,234 (+12.3%)` (`ACCOUNT_BUDGET`, `ACCOUNT_LEVERAGE`
  in `config.py`; `daily_backtest_summary.money_line`). Every trade is sized at the full budget x leverage, so its
  money = 50,000 x net R x stop %. Display only. A stop over 20% at 5x would lose more than the budget.
- **Late results on the fib/TL/1D+ zone cards (2026-10-19, lakky: "no trade result of 1w and 1m").** A card shows
  only its own day's alerts, and a 1W/1M (often a 1D) trade closes days later, so its result never reached Discord.
  Now each card adds `CLOSED SINCE LAST CARD (earlier alerts)`: earlier filled alerts closed since the last card,
  by timeframe, each shown once (`reported` in the results file; `fib_trendline_daily_report.CLOSED_SINCE`, nothing
  that closed before 19 Oct 09:00 IST is dumped). The history replay already scored 1W/1M; tables fold them into 1D+.
- **Every fib level alerts (2026-10-20, lakky, BTW 4H, "for testing").** `FIB_ALERT_LEVELS`: 4H L2-L4, 1D/1W/1M L1-L4,
  crypto and NSE; each level once, on its own entry, with the fib's one stop (`fib_trendline_scanner.fib_legs`). L3 keeps
  its old key; others end `|L1` / `|L2` / `|L4`. Title and entry confirm name the level; L1/L2/L4 alerts get no what-ifs.
  No repeats - the "again after 4h if touched" rule was backtested and made it worse (`research/fib_l3_l4_backtest.py`,
  `fib_levels_all_backtest.py`, parts `fib-l3l4`, `fib-levels-all`). Sep 1 - Oct 20, per trade: crypto 4H -0.03R -> -0.14R,
  1D +0.42R -> +0.07R, NSE worse at every level. BTW's 20 Oct drop to L4 had no alert because L3 had alerted on 16 Oct (one per zone).
- **L1 alerts are off (2026-11-10, lakky: "ignore l1 and include l2-l4"), crypto and NSE.** `FIB_ALERT_LEVELS` is now 4H L2-L4 and 1D/1W/1M L2-L4. Sep 1 - Nov 10 per trade R / %: crypto 1D+ -0.057 / +0.10 with L1 -> +0.003 / +0.67 without, NSE 1D+ -0.182 / -0.40 -> -0.173 / -0.39 (`research/fib_l1_void_backtest.py`, part `fib-l1-void`). His "no alert when the extreme candle or the next reached the level" idea was tested too (L1 only, `fib_trendline_backtest.FIB_VOID_LEVELS`): small gain, not shipped. Old L1 records still score. No `SEED_VERSION` bump (alerts only removed).
- **1W / 1M alert from 3% away (2026-10-21, lakky: "help me to get ready for big timeframe trades"), crypto and NSE.**
  Fibs, trendlines and 1W/1M S/R zones use `config.alert_band_pct(tf, ...)`: `EARLY_ALERT_BAND_PCT` (3%) on
  `EARLY_ALERT_TIMEFRAMES` (1w, 1M), else 0.75% (fib/TL) / `MAX_DISTANCE_PCT` (zones; re-arm at 3% x `REARM_FACTOR`).
  Entry, stop and target unchanged. The history replay does the same (`fib_trendline_backtest.band_for`,
  `EARLY_BAND`). `SEED_VERSION` not bumped on purpose: the first pass sends the 1W/1M levels already within 3% once.
  The L1/L2/L4 what-ifs keep 0.75%. Backtest: `research/early_band_backtest.py`, part `early-band`.
- **Fib what-ifs at L1 / L2 / L4 (2026-10-19, lakky).** The bot enters fibs at L3 only; once a day the fib report
  also scores each fib alert as if it had been sent at L1, L2 and L4 (`fib_level_whatif.py`): same stop as the
  alert, the level's own 0.75% band moment after the fib's top, then `trades.simulate`. Results go to
  `fib_level_results.json` (runtime-state branch) for the journal's Fib levels tab only - no Discord, no alert changes.
  **Backfill (2026-10-19, lakky: "make previous alerts correct, start from Oct").** Fib records saved before
  Oct 12 had only the plan; `research/fib_level_backfill.py` (part `fib-levels` dry run / `fib-levels-apply` of
  `bitunix_research.yml`, in the fib scan's concurrency group) adds `base`, `top`, `levels` and `level` to every
  fib alert since Oct 1 and scores the what-ifs at once; backup `fib_trendline_alert_records.pre_levels_2026-10-19.jsonl`.
  New fib records carry `level` too (L3; L1 for an old zone-1 alert).
- **Backtest cards are off Discord (2026-10-31, lakky: "i use journal more").** `config.DISCORD_BACKTEST_CARDS`
  (`VICTUS_DISCORD_BACKTEST_CARDS=1` turns them back on): the daily zone cards and quiet lines, the fib / trendline /
  1D+ zone card, the weekly workbook and the paper table are graded and stored as before (the journal reads those
  files) - only the post is skipped (`daily_backtest_summary.backtest_cards_on`, `fib_trendline_daily_report.send_card`).
- **Journal Demo account specs (2026-11-07, lakky: "is it possible to have my desire sl").** Part `demo-sl` of
  `bitunix_research.yml` (`research/demo_sl_audit.py`) saves every Delta perpetual's contract value, tick, max leverage
  (100 / `initial_margin`) and spread, plus Delta candles for 42 graded alerts (`research/in/demo_sl_audit_sample.json`);
  `demo-sl-dcx` saves CoinDCX's min orders / steps / leverage. The journal's Demo account embeds them (real orders: whole
  contracts, the coin's max leverage, min stop). Re-run both and re-copy when Delta changes contract sizes. Read only.
- **Range filter alerts are off (2026-10-10, lakky).** Alerts are S/R zones, fibs and trendlines
  (incl. TL BROKEN) only. `ALERT_RANGE_FILTER_SIGNALS` is False in `config.py` and `nse_config.py`; the
  range filter is still computed but never posts. Pine v12.7.8 drops its RF marker too.
- **Bad candles and torn records (weekly audit, 2026-11-01).** `scanner.clean_candles` drops rows with a
  missing, zero or negative price, widens high/low over open/close and keeps one row per timestamp - on the
  zone scan's candles, every fib/TL chart, the forming candle and the 1m/5m sweep (NSE's zone scanner drops
  zero prints too). One zero row used to raise ZeroDivisionError in `tighten_wide_zone` and skip the symbol's
  whole pass. The fib/TL daily report skips unreadable record lines and records with no usable plan instead of
  stopping; `append_record` starts a new line after a torn one. A pass where every chart failed no longer moves
  `__last_scan__`, so TL BROKEN alerts from an outage are not dropped as stale. `tests/test_weekly_audit_2026_11_01.py`.
- **CoinDCX demo delivery (weekly audit, 2026-11-08).** `coindcx_demo.deliver` posts the digest a message at a
  time and drops each message's events (saving the state) once Discord takes it: a Discord error used to raise past
  `save_state`, and a two-message digest re-posted its first half whenever the second failed. With no channel set
  up the events are dropped, not piled up in the state. An empty account takes no orders ("account empty"), and an
  alert id on file twice is one order. `tests/test_weekly_audit_2026_11_08.py`.
- **CoinDCX live orders (weekly audit, 2026-11-15).** `coindcx_live.py`: every stop goes out on the instrument's
  price step, rounded away from price (`stop_level`; the first stop was sent unrounded); a fill moves entry, stop % and
  risk to the price filled (`rebase_on_fill`, market breaks slip); an order with no id returned is an error, not
  pending; no API key = dry run, nothing saved or posted (keyless "dry-" orders used to block their coin for 20 days,
  and are dropped on load). `tests/test_weekly_audit_2026_11_15.py`.
- **Crypto fib / trendline scan runs all night (2026-11-15, lakky: "all my trades will be 24*7").** XRP's lower 1D
  line was touched 15 Nov 03:15 IST with the scanner asleep (01:00-08:00 IST), so the CoinDCX bot had no trade, and the
  05:30 IST daily-close breaks went out at 08:13. `config.FIB_TL_CRYPTO_NIGHT` (`VICTUS_FIB_TL_CRYPTO_NIGHT=0` = old
  hold): outside the alert window fib / TL / 1D+ zone alerts are recorded (bot, journal, entry confirm read the records)
  and marked sent, **not posted** - his pick, "night alerts silent". cron-job.org stops at night, so
  `fib_trendline_night.yml` dispatches the fib scan every 5 min 00:30-08:05 IST and re-dispatches itself; the fib scan's
  last step starts it. The replay has no night hold any more (`fib_trendline_backtest.crypto_held`). The 4H zone scanner
  keeps its hold. `tests/test_fib_tl_night.py`; `research/tl_touch_trace.py` (part `tl-touch`),
  `research/tl_lower_tf_entry_backtest.py` (part `tl-lower-tf`: lower-timeframe entry on 1D lines, asleep vs awake).
- **CoinDCX live: 1D TL touches enter on a 1h confirm (2026-11-16, lakky: "for more clear entry go with lower
  timeframe for entry accuracy only", decision card "1h confirm entry").** A touch alert no longer places a limit at
  the line: the order waits (`status` "waiting", counts against no limit) for a closed 1h candle that trades the line
  at its own hour and closes back on the trade's side, then goes in at market with his wick/body stop from candles
  closed before then (`coindcx_live.confirm_waiting`; the line comes from the record's `from` / `to`). The wait ends
  on a daily close through the line or after `COINDCX_DEMO_FILL_DAYS`; a confirm seen more than 15 min late is not
  chased. Breaks are unchanged. `VICTUS_COINDCX_LIVE_TOUCH_ENTRY=limit` is the old way. Backtest
  (`research/tl_lower_tf_entry_backtest.py`, part `tl-lower-tf`, night included): touches Jan 2025 - now -0.21R ->
  0.00R a trade, Sep 1 - now -0.30R -> -0.19R.
- **CoinDCX live: Delta-listed coins trade on Delta India (2026-11-16, lakky: "in delta fees is very less").**
  `delta_live.Delta` gives the bot's five calls on Delta (whole contracts, tick-rounded prices, leverage per order,
  the stop a reduce-only stop-market order, a moved stop placed before the old one is cancelled); `coindcx_live.Router`
  sends a `DELTA:` pair / `product:order` id there. New trades on a `DELTA_LISTED_SYMBOLS` coin go to Delta once
  `DELTA_API_KEY` / `DELTA_API_SECRET` reach the bot (`VICTUS_LIVE_DELTA=0` = all CoinDCX); open CoinDCX trades stay
  there; an order Delta refuses (e.g. wallet too small) goes to CoinDCX. A missing position / order is booked only after `LIVE_GONE_GRACE_SECONDS` (Delta's position list lags a fill).
  `python delta_live.py --self-test XRPUSD` (AWS runner) does one real 1-contract buy, stop, stop move, close.
- **Trail / SL-shift stops are re-sent until the exchange takes them (2026-11-21, lakky: "why trail sl is not place").**
  SUI's short (opened 15 Nov, before orders stored their price step) moved to +1.5R in the state on 18 Nov, but CoinDCX
  refused the unrounded price (422) and the move was only tried once, so the exchange kept the -1R stop for days. Now
  `coindcx_live.ensure_tick` reads a missing step from the instrument, and `stop_sent` (the level the exchange took) is
  compared with the wanted stop every tick: a refused move is sent again until it goes in. `tests/test_coindcx_live.py::StopMoves`.
- **A moved stop that price has already passed exits at market (2026-11-21, SUI).** Once the +1.5R stop finally went
  out, price was back above it: CoinDCX refused ("Trigger price should be greater than the current price") after its
  old stop had been cancelled, leaving the position bare. Now a moved stop the last 1m close has passed, or one refused
  for that reason, closes the position at market (`exit`: CoinDCX `positions/exit`, Delta `close`) and the trade is
  booked at that close. `tests/test_coindcx_live.py::PassedStop`.
- **CoinDCX / Delta live bot has no end date (2026-11-21, lakky, decision card "Keep trading, no end date").** The 13-20 Nov
  test week ended and new alerts stopped. `COINDCX_LIVE_DAYS` = 0 (default) lifts the state's `until_ts`; N > 0 sets an
  N-day window again. The kill switch (`COINDCX_LIVE_MAX_LOSS`, 10 USDT) still stops new trades.
- **The journal tags the bot's trades AUTO from its state (2026-11-21, lakky: "trades from auto trades needs to be mark
  as auto").** The journal (victus2034/journal, v.201) reads `coindcx_live_state.json` from trading-journal and marks a
  trade AUTO when an order fits it (pair - `DELTA:` = Delta, else CoinDCX - side, `qty`, `placed_ts`, `fill_ts`, `exit_ts`);
  every other trade is MANUAL. Keep those fields and never drop old orders from `orders`: a device that had not read
  them yet would show those trades as Manual. A round trip made outside the state (`delta_live.py --self-test`) is
  Manual unless its closing Delta order is added to the journal's `BOT_TEST_TRADES`.
- **Live bot safety (weekly audit, 2026-11-22).** `coindcx_live.py`: an unreadable state file (cut short, a conflict
  marker) stops the bot (`StateUnreadable`, nothing saved over it, a Discord line about once an hour) instead of starting
  fresh and forgetting open trades; an order that went out with no answer (timeout) is `error` "UNCONFIRMED: check ..."
  and is never re-sent to CoinDCX when Delta timed out (only a refusal falls back); a pending limit's best move starts at
  its fill, not at placing; the LIVE digest posts a message at a time and drops what Discord took (it re-posted the first
  half); an account read failure is posted once; a market exit is not re-sent for `EXIT_RETRY_SECONDS`; one bad record
  no longer stops the tick; daily candles for the wick/body stop are cleaned (a zero low made the stop 0).
  `scanner.price_text` prints NaN instead of raising. `tests/test_weekly_audit_2026_11_22.py`.
- **Live bot trades TL breaks only; kill switch counts from the best point (2026-11-22, lakky, decision card
  "Breaks only + own SL + kill fix").** `research/live_upgrade_replay.py` (offline, reads
  `research/out/journal_tl_setup/trades_2025-01-01.json`: the bot's exits, 16 crypto, Jan 2025 - 13 Nov 2026) runs
  the alerts through the account rules (one trade per coin, 5 open): touch + break -71R and the old 10 USDT
  loss-from-start switch tripped on 27 Jan 2025; breaks only +69R, 60% wins, max DD 13.2R, worst run 7, 18 of 23
  months up. `COINDCX_LIVE_TOUCHES` False (a touch still waiting for its 1h candle is called off),
  `COINDCX_LIVE_MAX_DRAWDOWN_R` 15 (x `COINDCX_LIVE_RISK`, from the realized peak, start = 0; 10R would have tripped
  in Apr 2026), `COINDCX_LIVE_MAX_LOSS` now 0 = off. The alert's own break SL (candle before the break) is built
  but not the default (`COINDCX_LIVE_BREAK_SL` "alert"): +0.21R vs +0.18R a trade, but its ~11% stops hold the
  slots longer - 277 trades / +58R / worst run 11 vs 393 / +69R / 7. A 24h loss cap was tested and left out (noise).
  The rules line is posted once to Discord when it changes (`state["rules"]`). Tests:
  `tests/test_live_breaks_only.py`; the older live tests pin the pre-22 Nov rules (`setUpModule`).
- **At most 5 new live trades one side a day (2026-12-05, lakky, decision card "Max 5 new one side a day").** 5 Dec the
  bot opened 11 shorts off one daily candle. `COINDCX_LIVE_MAX_SIDE_PER_DAY` (5; 0 = off) skips a new trade once 5 orders on
  that side were sent to the exchange the same UTC day; open trades are untouched. Replay Jan 2025 - Nov 2026
  (`research/open_risk_cap_replay.py`): no cap +127R / max DD -50R / worst day -10.5R, 5 a day +102R / -26R / -7.3R; hour-window
  caps no better (84% of fills land at the 00:00 UTC daily close). `tests/test_live_side_cap.py`.
- **New-trade rate caps (2026-12-07, lakky: "add per day and per hour trade like 5 trade per day or 5 per hour or 5 per 4 hour").**
  `COINDCX_LIVE_MAX_PER_HOUR` / `_PER_4H` / `_PER_DAY` (0 = off, the default): no new order while that many orders (either side)
  were sent to the exchange in the last 1h / 4h / 24h (rolling, `coindcx_live.blocked`). The journal sets them (`maxPerHour`,
  `maxPer4h`, `maxPerDay`, and the older side cap as `maxSidePerDay`); the rules line names them. `tests/test_live_rate_caps.py`.
- **No cap on open live trades (2026-11-23, lakky: "Stop this 5 trade limit").** `COINDCX_LIVE_MAX_OPEN` 0 (default) =
  no limit; N > 0 (`VICTUS_COINDCX_LIVE_MAX_OPEN`) caps it again. One trade per coin and the 15R kill switch stay. The miss
  audit (`research/live_bot_miss_audit.py`, part `bot-misses`) found the cap skipped ARB (+1.49R) and TAO on 15 Nov;
  `live_upgrade_replay.py`, breaks only Jan 2025 - Nov 2026: 5 open +69.4R / 393 trades vs no limit +67.0R / 426, same 13.2R max DD.
- **No missed alerts or trades (2026-11-23, lakky: "Make sure no trade now misses as well as alerts").** Miss audit
  13-23 Nov (`research/live_bot_miss_audit.py`, part `bot-misses`): misses were the 5-trade cap (lifted, above), BTC's
  smallest order, TAO / INJ before they joined the list, the night hold before 15 Nov, and SUI / BTC 1D lines on 21 Nov
  wicked through between two passes. (1) **A level first reached since the last pass alerts once** - fib levels and TL
  touches, every timeframe, crypto and NSE: `fib_trendline_scanner.first_reach` (the candle each level was seen reached in
  is kept under `__reached__` in the state, 40 days); the text says `touched since the last check`. A level the candle
  reached on an earlier pass stays silent as before. Replay on Bitunix 1m (`research/first_reach_replay.py`, part
  `first-reach`, full history): SUI 21 Nov 09:15 and BTC 09:45 IST alert once each. (2) **Smallest order up to 5x the
  plan risk** (`COINDCX_LIVE_MIN_ORDER_MAX_X`, lakky's card "Yes, allow up to 5x risk"): BTC's 0.001 (3.6 USDT) trades.
  (3) **Daily miss check** `alert_miss_check.py` / `alert_miss_check.yml` (08:45 IST): replays 48h of 1D crypto fib / TL
  alerts (touches + breaks) and posts to `DISCORD_STATUS_WEBHOOK_URL` only when one has no live record (dry run over
  13-23 Nov: the same 9 touches, no fib or break missed).
- **Live bot Discord: entries and exits only (2026-11-23, lakky: "In discord only punch alerts which is traded as buy
  or sell entry and exit thats it no other alert").** `coindcx_live.note(..., kind)` tags each line "entry" (a fill:
  `🟢/🔴 **SUI TL BR SELL** ENTRY price · SL · qty · risk · lev · venue`), "exit" (`✅/🛑 ... EXIT why ≈ price · R (USDT) ·
  total`), "warn" (order FAILED / UNCONFIRMED, manage FAILED, account read failed, order gone) or "info" (order sent,
  skips, waits, stop moves, rules, started). `config.COINDCX_LIVE_DISCORD` (`VICTUS_COINDCX_LIVE_DISCORD`): "trades"
  (default) posts entries and exits, "warnings" adds the warn lines and the hourly bot STOPPED message, "all" = every
  line as before. `post` drops the rest; every line still prints to the run log. Old events with no kind count as info.
  `tests/test_live_discord_trades_only.py`; the older live tests pin "all".
- **Live bot trades 1D crypto fibs too (2026-11-24, lakky: "no demo go with real account", journal v210 Signals setup).**
  `COINDCX_LIVE_FIB` (`VICTUS_COINDCX_LIVE_FIB=0` = off): fib alerts at `COINDCX_LIVE_FIB_LEVELS` (L2, L4) only while BTC is
  flat (`btc_move_at`: last closed Bitunix 15m close at the alert within 1.5% of the 00:00 UTC open, the journal's "BTC flat"),
  SL = last daily body 1%+ past the alert's entry (`body_stop`), limit 0.05% early (rounded toward the early side),
  2R + Trail TP (+1R step, 1R behind, never under 2R), SL shift +1R -> +0.25R (per-order `rules`, `apply_best`), market
  exit 20 days after the fill ("Time exit"). TL breaks keep the demo exits. Replay (`research/journal_v210_fib_backtest.py`,
  part `journal-v210`, news fills out): Jan 2025 - Nov 2026 306 trades +0.11R / +0.80%, max DD 13.9R; Sep 1 - now 43 trades
  +0.10R; the demo exits with the same filter did better (+0.14R). `tests/test_live_fib_v210.py`.
- **Live bot adds the 1D TL "with the BTC trend" setup (2026-12-04, lakky: journal v12-04.223 screen, "i want both to run").**
  Next to the breaks + fib rules: a 1D TL touch or break on `COINDCX_LIVE_TREND_COINS` (journal Top 30) whose side goes with
  the journal's BTC day (`coindcx_live.btc_bias`: 00:00 UTC, closed daily candles, 0.75 ATR14 from a sloped EMA20) trades with
  touch limit 0.2% early, wick/body SL 0.75% past the alert's entry, 1.5R + Trail TP 0.5R / 0.5R behind, SL shift +1R -> +0.5R,
  no time exit (`order["setup"] = "trend"`, `trend_rules`). A break that fails the filter keeps the old exits; a touch that
  fails is skipped; one trade per coin across both. `VICTUS_COINDCX_LIVE_TREND_TL=0` = off. Replay
  (`research/tl_with_trend_backtest.py`, part `tl-with-trend`): journal's alerts Jun-Dec +0.19R, Sep 1-now +0.16R, Jan 2025-now
  +0.00R / +0.11% a trade - lakky's call. `tests/test_live_trend_tl.py`.
- **With-trend setup reads BTC's 4h trend (2026-12-05, lakky: "go with 4h").** `coindcx_live.btc_trend_at`: the BTC day's
  calc (EMA20, ATR14, 5-candle slope, 0.75 ATR) on Bitunix BTC 4h candles closed by the alert (`btc_trend`), not the day
  fixed at 00:00 UTC; `order["btc_tf"]` says which. The day label was audited correct but slow (bear ~6 days after a 10%
  top, bull ~11 after a bottom). Replay (`research/btc_trend_audit.py`, part `btc-trend`): Jan 2025 - now 4h +0.16R vs
  day +0.00R a trade, 8 of 8 quarters up. `VICTUS_COINDCX_LIVE_TREND_TF=1d` = the day. The journal's BTC day filter is unchanged.
- **Delta down = CoinDCX only (2026-11-25, Delta: API keys take India IPs only).** Delta removed the runner's
  IP (52.64.195.76, Australia) from both keys, so every tick's account read failed (HTTP 401
  `ip_not_whitelisted_for_api_key`) and the bot traded nothing, CoinDCX included. Now `coindcx_live.drop_dead_delta`
  probes Delta each tick: when it fails and no pending/open trade is on Delta, the tick runs on CoinDCX alone
  (`DELTA_DOWN`, Delta-listed coins go to CoinDCX) with one warn line; with a Delta trade live it still fails loudly.
  The fix is a runner on an India IP (AWS Mumbai ap-south-1 with a static IP, added to both Delta keys and CoinDCX).
  `tests/test_live_delta_down.py`.
- **First-reach alerts retry (weekly audit, 2026-11-29).** A "touched since the last check" level whose send failed
  (Discord down, backoff, market held) was lost: `first_reach` marked its candle at once and the next pass no longer saw
  it as fresh, so no alert and no record for the bot. Now the reach waits under `__reached_pending__` until `mark_sent`
  (sent, seeded or recorded at night) settles it; a new candle ends it; a reach while the line is still in the band
  settles silently. `alert_miss_check.py` also names coins it could not replay (it said "0 missed" with Bitunix down).
  `tests/test_weekly_audit_2026_11_29.py`.
- **Workflows install wheels only when they can (2026-11-30).** lxml 6.2.1 (a yfinance dependency) went up as a source
  package minutes before its wheels; at 23:36 IST on 29 Nov the fib/TL scan, entry confirm and 30m scanner all tried to
  build it and failed ("libxml2 and libxslt development packages"). Every `pip install` now has `--prefer-binary`, which
  takes the newest version that has a wheel. Same in trading-journal's bot workflows. `coindcx_live.py --self-test SYMBOL`
  (trading-journal `coindcx-self-test.yml`, AWS runner) does one real smallest-size CoinDCX round trip: buy, stop 5%,
  stop 3%, exit; it reads the stop back from the position (`stop_loss_trigger`) - CoinDCX never lists TP/SL orders as open.
- **BTC trend unknown (weekly audit, 2026-12-06).** In the with-trend setup, a BTC 4h fetch that raised (Bitunix down)
  escaped `place`, and the tick booked the alert as "alert unreadable" - top-30 TL breaks were lost too. An unknown
  trend also skipped a touch for good. Now a fetch error reads as unknown: a break trades on the old break exits, and a
  touch is not stored and is asked again next tick while the alert is fresh (`COINDCX_LIVE_MAX_ALERT_AGE`).
  `tests/test_weekly_audit_2026_12_06.py`.
- **Live bot settings from the journal (2026-12-06, lakky: "add an option in settings to change the auto trade settings
  from journal itself ... increase or decrease amount size or sometimes i want it to increase sl").** The journal's
  Settings → Auto trade writes `bot_settings.json` (`{"version", "at", "settings": {journal key: value}}`) to
  trading-journal; `coindcx-live.yml` copies it next to the state and `coindcx_live.apply_settings` puts each value over
  config.py **and the GitHub variables** for that tick. `coindcx_live.SETTINGS` = journal key -> config name + limits
  (mirrored in the journal as `BOT_LIMITS`: change both). A value outside its limits, of the wrong kind or unknown is not
  used (`state["settings"]["bad"]`, one warn line); an unreadable file stops new trades (2026-12-30); a setup's exits that do not
  fit (shift-to < shift-at < target) keep the bot's own. Exits are stored on every order when placed (TL trades too now,
  `tl_rules`, the demo's by default), so a change never touches an open trade. The state carries what the bot runs
  with (`config`), what came from the file (`settings`) and the kill switch (`kill`: down / limit / from / tripped).
  New: `COINDCX_LIVE_BREAKS` (TL breaks on/off) and `COINDCX_LIVE_KILL_FROM` (the journal's "Restart kill switch":
  only trades closed since then count). `tests/test_live_journal_settings.py`.
- **A position closed outside the bot is booked at its price (2026-12-06).** All 11 with-trend shorts closed together
  on 5 Dec 18:53 IST, each in profit (+0.06R to +0.62R, ~+6.45 USDT); the bot booked each as its full stop (-1R,
  -20.14 USDT), the kill switch tripped (23.77 of 15) and every alert after was skipped. Now `closed_outside` reads
  Bitunix 1m candles since the last check: stop traded = the stop as before; not = the last close, exit
  "closed outside the bot"; Bitunix down = asked again for up to 30 min, then the stop. The 5 Dec bookings stay
  in the state; the journal's Restart kill switch clears their effect.
- **First stop already passed = market exit (2026-12-06, Gemini audit check).** A fill whose stop price traded before
  the next tick got "Trigger price ..." from the exchange on its first stop; `manage` raised every tick and the position
  sat with no stop (only a warn line, not posted by default). Now the first stop's refusal, or an open trade with no
  stop whose last 1m close is past the SL, closes at market like a passed moved stop; the ENTRY line goes out before
  the stop is sent. `tests/test_coindcx_live.py::FirstStopPassed`.
- **Closed trades are booked at the exchange's own fills (2026-12-06, lakky: "Fix that -23usd").** The bot's realized
  read -23.77 USDT while the exchange fills (journal's CoinDCX import) gave about +7.70: 14 of 18 CoinDCX trades closed
  above their stop. Now a gone position is booked at the average price of its closing fills (`closing_price`:
  `CoinDCX.fills` = `/exchange/v1/derivatives/futures/trades`, `Delta.fills` = `/v2/fills`; at least half the qty,
  opposite side, from the fill on), then Bitunix 1m as before. `rebook_closed` (every `REBOOK_EVERY_SECONDS`, up to
  `REBOOK_TRIES` per trade, 60 days back) re-books closed trades not yet booked from fills, moves `realized` by the
  difference, keeps the old booking in `booked_was` and posts nothing (one 🔁 run-log line). The kill switch's restart
  (`killFrom`) keeps trades closed before it out either way. **Risk per strategy**: `COINDCX_LIVE_TL_RISK` /
  `_FIB_RISK` / `_TREND_RISK` (journal `tlRisk` / `fibRisk` / `trendRisk`, 0 = `COINDCX_LIVE_RISK`) size each order by
  its setup (`setup_of`, `setup_risk`); the kill switch limit stays killR x `COINDCX_LIVE_RISK`.
  `tests/test_live_real_exits.py`. The repo is public: never put real fills in a test, a research input or a log
  (`research/live_stop_audit.py` takes its orders from a file kept outside the repo).
- **Smallest order value with 20% spare (2026-12-06, lakky: "check it does it missed something").** On 5 Dec 05:39 IST six
  TL break orders (1000PEPE x2, AERO, ARB, ONDO x2) were refused "Minimum order value should be 636.0 INR": sized at about
  the instrument's `min_notional` (6 USDT), checked by CoinDCX in INR on the INR-margined wallet at the price when the order
  lands. `quantity` now sizes up to `min_notional` x `MIN_NOTIONAL_SPARE` (1.2, as the self-test already did), still within
  `COINDCX_LIVE_MIN_ORDER_MAX_X` x the risk. XMR x2 the same minute: "Insufficient funds" (11 trades open, wallet full).
- **Strategies added in the journal (2026-12-11, lakky: "in auto trade add an option to add the new strategy from a saved
  slot and remove a current strategy", decision card "Journal + live bot").** Bot setting `custom` (`COINDCX_LIVE_CUSTOM`,
  none by default): the journal's Auto trade tab turns a Fib / Trendline Saved slot into `{id, name, kind, cfg, bot, why}`;
  the bot trades each `bot` spec (`custom_spec`: 1D only, fib levels / TL types support resistance spbr rsbr touch br,
  coins, BTC day bull bear side wtr atr on 4h or 1d, SL near / body / wick / pct / alert, early %, R target, trail step +
  gap or none, SL shift, hold days, own risk). `place` tries added strategies first (first whose filters and BTC day fit),
  then its own setups; an alert only an added strategy wanted and whose BTC day failed is skipped. No trail = market exit
  at the target ("Target"). `"bot": null` = the journal's backtest only. One bad entry and the whole list is refused.
  Removing a built-in in the journal = its `breaks` / `fib` / `trend` off. `tests/test_live_custom.py`.
  **BTC move + Max trades (same day, lakky: "its not possible to remove btc move and max trades its comes under
  startegy").** Spec `mv` (with / against / flat: `btc_move_24h`, BTC's last closed Bitunix 15m close vs 24h before,
  1.5% either way, the journal's mvAt) and `cap` / `capWin` (at most N of this strategy's alerts in a rolling 1h / 4h /
  1d by alert time, counted before the account limits, `custom_capped`). One trade per coin is the bot's own rule. A trail with no gap (`gap` 0, the journal's "SL at the TP reached") is valid: the stop moves to the target reached (refused until 11 Dec evening, so Trendline slot 2 was not traded).
  **Grade + Weekday (lakky, 2026-12-11: "work on everything").** Spec `grade` (A/B/C, trendlines only; all three = none) and
  `dow` (mon..sun; all seven = none). `custom_wants` checks the weekday of the alert's IST date (`alert_dow`, the journal's
  sigDowOf); `custom_grade_ok` the journal's sigGradePts: break +1 / touch -1, the alert's own stop <1% -1 / >=2% +1, BTC's
  trend on the spec's `btcTf` with the trade +1 / against -1 (A >= 2, B 0-1, C < 0); a BTC fetch failure passes only if every
  grade it could be is picked. The order keeps `grade`. `tests/test_live_grade_weekday.py`.
  **Skip reasons in words (lakky, 2026-12-11: "give me a proper reason", LTC 22:36 IST "not taken (Trendline slot 2:
  BTC day)").** An added strategy's BTC day miss names BTC's state and what it needed (`btc_need`: "BTC 4h sideways, it
  needs bearish (with trend for a sell)") and keeps `btc_day` / `btc_tf` on the order; when none of the bot's own setups
  wants the alert either, `builtin_why` says why (touches off, coin not in the with-trend list, fib level / off).
  **EMA, BTC volatility, ADX + Assets (lakky, 2026-12-23: "fix this", Trendline slot 1 read "Backtest only").** Spec `ema`
  ("with|coin|50", "against|btc|21", "ext|coin|50|20", "stack|coin", "cross|coin|9-21", "nochop|coin"), `vol` (BTC's ATR14%
  over its 100-day average, 1.2 = skip above 1.2x), `adx` ("gt|40" skips above, "lt|20" below) and `asset` ("crypto" leaves
  gold and silver out). `daily_filters.py` = the journal's sigEmaPass / sigVolPass / sigAdxPass on Bitunix daily candles
  closed by the alert (as far back as the longest EMA needs, `days_needed`: slot 1 reads 400 days, one request per 200, so
  an order at the daily close is not held up): change both together. `custom_daily_ok` runs them after the BTC move and before
  Max trades; the day before's candle not in = the alert waits like unknown BTC data. The order keeps what each row read
  (`filters`). A spec key the bot does not know now refuses the list (`SPEC_KEYS`): it used to be ignored, so a strategy
  from a newer journal would have traded without its filter. **A new row ships here first, then in the journal.**
  Checked against the journal's own code on CoinDCX dailies of 71 coins: 579,600 verdicts, none differ. On every 1D crypto
  trendline alert, the bot on Bitunix candles and the journal on CoinDCX's take the same side on 99.7% of the last 12
  months (2,056 alerts; `research/live_filters_check.py`, part `live-filters`).
  `tests/test_live_daily_filters.py`.
- **Partial and the Losing phase in added strategies (2026-12-25, lakky: "yes make live bot to do it").** Spec `partQ` /
  `partAt`: that % of the position closes at market once the trade is `partAt` R up (`take_part`), the rest keeps its stop and
  exits; `r` / `pnl` are the whole trade's (`whole_r`), `exit_price` the rest's, `order["part"]` what came off. CoinDCX has one
  position a coin and no reduce-only: the order is sized from the position read right before it, never sent twice within
  `PART_RETRY_SECONDS`, and one that lands after the stop (position found the other way round, `turned`) is closed at once.
  Too small to split = the whole trade runs on. Not on Delta. Spec `lp` = `losing_phase.py`, the journal's lpNorm / botLpClock /
  lpAltPatch: change both together. It counts only trades the bot took with that strategy (`state["phases"]`), so it starts
  clean. `coindcx_live.py --self-test` also closes half of a position now. `tests/test_live_losing_phase.py`.
- **Step up risk (2026-12-25, lakky: "also add setup risk in live bot").** The journal's Demo account rule on real trades: settings
  `upMode` (off / add / pct), `upStart`, `upStep`, `upAdd`, `upPct`, `upFrom` (`COINDCX_LIVE_UP_*`, off by default). Capital = START +
  the pnl of the trades closed since FROM (not the wallet: a deposit does not raise the risk). Each STEP over START the risk goes up by ADD
  or to PCT % of the step reached, down again under it, never under `COINDCX_LIVE_RISK` nor over 25 USDT (`stepped`). A strategy with its
  own risk moves by the same share (`risk_now`); the kill switch counts in the risk of the moment. `state["step"]` shows it to the journal
  (`demoUpRisk` there: change both together). `tests/test_live_step_up_risk.py`.
  **By growth (2026-12-31, lakky: "if capital increase by certain percentage then how much to increase like in number as well %").**
  `upMode` "growadd" / "growpct" with `upGrow` / `upRise` (`COINDCX_LIVE_UP_GROW` / `_RISE`): each time the capital has grown GROW %
  over the last step (compounded: 10,000, 12,500, 15,625 at 25%), the risk goes up by ADD USDT or by RISE %. Same limits, still off by default.
- **Live bot audit (weekly audit, 2026-12-13).** `coindcx_live.py`: a limit that filled and closed between two ticks
  (the order gone, no position) was booked `r=None`, so its loss reached neither `realized` nor the kill switch
  (leftover since 15 Nov). Now `round_trip` reads the exchange's fills: a fill of half its size or more = it opened
  (ENTRY line, `fill_ts` the fill's time) and it is booked like any gone position (closing fills, else the 1m
  candles / stop); no such fill or fills down = "order gone" as before. An added strategy whose BTC data was down
  (4h trend, 24h move, grade) skipped its alert for good; now the alert is asked again next tick (`can_wait`, until
  `WAIT_MARGIN_SECONDS` before `COINDCX_LIVE_MAX_ALERT_AGE`, then booked skipped), and a strategy below an undecided
  one does not take it first. A journal setting with a list / dict where a name belongs raised in `read_settings`
  and stopped the tick; it is refused now, as is a half-day `hold`. Tests: three files set `nse_scanner` globals
  without putting them back (`TIMEFRAME` "5m", `MAX_DISTANCE_PCT`), so `test_nse_delivery` passed only after
  `test_alert_format` and two tests failed in reverse order - now `patch.object`. `tests/test_weekly_audit_2026_12_13.py`.
- **Coins Delta does not list are graded on Bitunix (weekly audit, 2026-12-20).** `fib_trendline_daily_report.eval_candles`
  asked Delta for every crypto symbol; FET ICP CRV ATOM XAU XAG (not in `DELTA_LISTED_SYMBOLS`) got no candles, so their
  fib / TL / 1D+ zone alerts stayed open and unscored for good (48 alerts 10-18 Dec; the journal's Signals counted none).
  Now a symbol not in `DELTA_LISTED_SYMBOLS` reads Bitunix (`pair_for`, closed candles, five columns); Delta-listed coins keep
  Delta. The old unscored ones resolve on the next morning run. The live bot's news skip now reads "N min from a ... release"
  (it said "away" after the release too). `tests/test_weekly_audit_2026_12_20.py`.
- **History breaks are priced on their own day (2026-12-22, lakky: "Yes, fix them").** The rebuilt history (`fibtl_rebuild*`)
  entered a TL BROKEN trade at the next evaluation candle, however late. Yahoo's 1h candles start ~700 days back and miss
  months of ICICIGI, APARINDS, IIFL, LTM, CEMPRO; Bitunix's 4h ones start after its daily ones on XRP, DOGE, BCH ... in 2023.
  So 338 of 6,533 NSE 1D breaks (243 of them 1-22 Jan 2025) and ~110 crypto ones took their entry and result from weeks or
  months later, some open for good. Now `fib_trendline_data.fill_eval_gaps` lets the chart's own candle stand in for a hole
  (a holiday row Yahoo repeats the last close on does not), used by `tl_broken_alert_backtest.breaks`. Fib / TL touches need
  a fine candle to alert at all, so theirs are unchanged. `on_daily_scale` (in `nse_data`) brings 1h candles Yahoo did not
  adjust for a split to the daily price: BAJFINANCE was 5x until 13 Jun 2025. The live scanner uses only `on_daily_scale` of these (since 2026-12-24). `nse_data`
  also fills the previous session's daily row like the live scan (`fill_daily_gaps`: Yahoo leaves it out while NSE trades,
  so a rebuild can run at any hour) and asks once more for a stock yfinance lost (the 21 Dec rebuild had no LICI 4H).
  The 1h download starts "700 days back" to the minute: `from_whole_session` leaves out a first session it cut, or a
  rebuild made while NSE trades enters that day's breaks at its last hour (DIXON 14,420, the day opened at 15,200).
  **`closed` in the rebuild's meta** says up to when it has every alert (`nse|1d` touches, `nse|1d|br` breaks): the candle
  still forming is not replayed, so on 1M that is the 1st of this month. The journal (v.361) swaps live alerts for the
  rebuilt ones only up to there; before, up to `cutoff`, which hid live 1M alerts for weeks after a rebuild. Keep writing it.
  `tests/test_history_entry_prices.py`. The journal's own NSE candles get the same rule (`tools/nse-candles.mjs` there).
- **The NSE ranking holds the whole Nifty 500 (2026-12-24, lakky: "fix that indian market bug").** `NSE_MARKET_CAP_RANK`
  of 10 Sep stopped at SBI Life (the index file is alphabetical and the fetch gave out), so TCS, SBIN, SUNPHARMA, TITAN,
  WIPRO ... had no rank, sorted last and were never scanned. Re-ranked by `research/nse_market_cap_rank.py` (part
  `nse-rank`): 65 of the 300 scanned stocks changed. `load_watchlist` names unranked index stocks in the run log and
  `tests/test_nse_watchlist.py` fails on a short list. After a re-rank copy the order into the journal's `NSE_CAP_RANK`,
  then run `fibtl-rebuild-apply` + `fibtl-rebuild-2025-apply` and trading-journal's "NSE candles".
- **No history alerts across a demerger (2026-12-29, lakky: "make sure Indian market data ... no flaw in it").** Yahoo does not
  adjust old prices for a demerger, so VEDL, TRENT, TMPV and STLTECH fell 25%+ overnight in the rebuilt history: false breaks and
  full stops. `fibtl_rebuild.over_demerger` leaves out NSE alerts sent within 7 days after a jump over `DEMERGER_GAP` (25%) and
  trades open across one: 21 of 85,915, all in the 2025 file. The live scan already holds such a stock (`split_gap`).
  `tests/test_history_demergers.py`.
- **A rebuild keeps the old Indian alerts (2026-12-29).** Yahoo serves 1h candles for ~700 days, so each rebuild of the 2025 file
  lost the oldest days: three days on, 1,300 good Indian alerts of Jan - Mar 2025 were gone. `fibtl_rebuild.carry` keeps published
  Indian alerts older than `KEEP_BEFORE_DAYS` (500), and later 4H lines drawn from candles Yahoo dropped; demerger alerts still go,
  a stock rescaled by a split takes the rebuild. Input `keep_from`: a commit of `scanner-runtime-state` (default the latest), `none`
  after a rule change. After any rebuild compare ids with the published file. `tests/test_history_keeps_old_alerts.py`.
- **A split does not alert (2026-12-24, lakky: fix the Bosch alerts).** BOSCHLTD split on 23 Dec 2026: Yahoo's older 1h
  candles stayed at 4x the new price, so the live 4H chart fell through every line (8 alerts, entry 10,594 at 2,795).
  `fib_trendline_data.nse_charts` (live) now puts the 1h candles on the daily chart's scale (`on_daily_scale`, as the
  history does; `live_scale` keeps the 1h ones when it is the daily chart that jumps, TRENT) and holds a stock on every timeframe while a chart still jumps 30%+ overnight in the last 7 days
  (`split_gap`; the run log names it). The 8 alerts were taken out of the records (`research/split_scale_check.py`,
  parts `split-clean` / `split-clean-apply`). `tests/test_live_split.py`.
- **Test years, Jan 2020 - Mar 2023 (2026-12-26, lakky: "start from 2020 jan").** `research/fibtl_rebuild_2020.py` (parts
  `fibtl-rebuild-2020`, `-apply` to publish, `-faded`) replays today's 1D crypto rules on Binance's spot archive (S3 bucket;
  Bitunix starts Apr 2022) and writes `fibtl_rebuild_2020_*` for the journal's Signals > Realistic. **Never pick a setting on
  those dates**: they are the only ones no setting has seen. Jan 2020 - Mar 2023 R/trade: breaks +0.04, fibs -0.05, touches -0.48.
  75 faded coins (much traded in 2020-23, not on today's list) did no worse under the live strategy: +0.31R vs +0.27R.
- **L1 history for the journal's backtest (2026-12-30, lakky: "when i switch to l4 or l1 it shows no data").** No L1 alert is sent
  since 10 Nov, so the rebuilt histories hold none. `research/fibtl_rebuild_l1.py` (part `fibtl-rebuild-l1`, `-apply` to publish)
  replays only them under today's rules into `fibtl_rebuild_l1_*` (crypto 1D from 2020, crypto from Apr 2023, NSE from Jan 2025);
  the journal reads them only while L1 is picked in Signals. **Backtest only**: `FIB_ALERT_LEVELS` is unchanged, and neither the
  scanner nor the live bot reads them. Of the L1 alerts really sent 20 Oct - 11 Nov that can be compared it sends 155 of 173
  (L2 - L4 in the published history match about as often). It ends where it was built: run the part again for newer L1 alerts, after
  every other rebuild and rule change (there is no `carry`, so each run loses the oldest Indian days). `tests/test_history_l1.py`.
- **Research index (2026-12-22): `research/README.md`** lists the studies brought in from the open research PRs (question,
  result, workflow part) and the ones closed without files. Check it before testing an idea again. `zone_rebuild.py` runs
  again too (it stopped on `KeyError: 'band'`; its hook and its part `zone-rebuild` had stayed on PR #67). The research
  job's `run` block is 16,900 characters; GitHub refuses one with `${{ }}` in it past 21,000, so give a long part its own job.
- **A torn candle row is dropped, not the coin (weekly audit, 2026-12-27).** One Bitunix or CoinDCX (PUMP, LIT) row
  with a null / missing price or time raised in `klines` / `last_price`, so that coin's zone, fib / TL, sweep and
  live-bot candles were skipped for the pass. Now `bitunix_data._candle` / `coindcx_data._row` drop such a row; paging
  still reads the page's own length, so a full page with a bad row does not cut the history. Zero prices still go to
  `clean_candles`. `tests/test_weekly_audit_2026_12_27.py`.
- **Live bot audit (2026-12-29, lakky: "find as much as bugs you can").** `coindcx_live.py`: (1) `submit` reads the
  coin's position right before every order and skips when there is one (`position_of`): CoinDCX keeps one position a coin, so an
  order on top of one opened by hand merged with it, and the bot's stop and exit took all of it. That read failing = asked again
  next tick. A hand-opened position while the bot's limit waits with nothing filled (`untouched`) cancels the limit. (2) A
  positions / orders answer that is not a list is a failed read (it read as "no positions": open trades booked closed after a
  minute), and lists past 100 rows are paged. (3) An order is saved (`unsure`) before it goes out; after a timeout, an HTTP 5xx or a
  killed run `find_unsure` looks for it for 30 min (same coin and side, at most its size) and the bot manages it, stop
  included. A 5xx no longer goes to CoinDCX as well when Delta gave it. `tests/test_live_audit_2026_12_29.py`.
- **Live bot audit 2 (2026-12-30, lakky: "make sure there is no bug").** `coindcx_live.py`: (1) `guard_new` puts the stop on a
  market order in the tick that sent it (it waited for the next tick: 2-3 min with no stop on every trade so far). (2) An added
  strategy's size counts on at least `COINDCX_LIVE_SL_GAP_PCT` of stop distance (`quantity(..., least_gap)`): a break entered just
  short of its stop got up to 60x the size. (3) `holds` / `closed_and_reopened` / `turned`: a position opened by hand after the
  bot's stop hit is never taken for the bot's. (4) A missing position with no closing fill is looked for 30 min before it is booked
  (`unproven`). (5) Bitunix down no longer keeps a missing stop out. (6) Settings file unreadable or gone = no new trades
  (`settings_lost`), not the bot's own config with every built-in strategy on. (7) What is left of a part-filled limit is
  cancelled with its trade (`drop_rest`). (8) A price, instrument or daily candle not read = the alert is asked again next
  tick. (9) `save_state` keeps a copy at `VICTUS_COINDCX_LIVE_STATE_COPY` for a run that is cut off (trading-journal's
  coindcx-live.yml). `tests/test_live_audit_2026_12_30.py`.
- **A coin opened again by hand (2026-12-30, Victus Journal's check of the audit above).** `closed_and_reopened` took any position
  with a stop for the bot's, so a coin its stop had closed and lakky opened again the same way, with a stop of their own, before the
  next tick was taken over (stop moved, or closed at market). Now only the bot's own stop at the bot's own fill price skips the
  fills; else `went_flat` walks them. Fills not readable: looked at again next tick (`left_for_now`: 30 min with a stop, 5 min
  without, then managed as before). `tests/test_live_reopened_2026_12_30.py`.
- **A position the exchange's list leaves out (2026-12-30, lakky: "Yes, fix it").** `coindcx_live.position_of` read "nothing listed on
  this coin" as "nothing held", so when CoinDCX's (or Delta's) answer left out a held coin, or was behind a trade opened by hand a
  moment before, the bot's order joined that position and its stop and exit took all of it. `note_held` keeps the size each coin was
  last shown with (`state["held"]`, written every half hour while the size stays the same); `still_held` adds the exchange's fills since
  then (a coin not shown in the last day: the fills of the last 30 min). Something left = no order, the alert is asked again next tick
  and booked "order not sent" when it ages out. Closed by the fills = traded at once. Fills not readable: a coin shown as held in the last
  day waits, until they have been down for an hour (`FILLS_WAIT_SECONDS`); any other goes by the list as before. `CoinDCX.fills` asks from the UTC day on (it missed trades opened and closed between
  00:00 and 05:30 IST) and `Delta.positions` raises on an answer that is not a list. Costs one more request an order.
  `tests/test_live_unlisted_2026_12_30.py`.
- **CoinDCX prices for the journal (2026-12-31, lakky: "Also work on 4").** The journal's Open positions showed Delta's price
  (CoinDCX refuses web pages). `coindcx_live.note_prices` now ends each tick by writing `state["px"]` = `{at, prices: {pair:
  price}}`, CoinDCX's newest 1m close of every open trade and waiting order. Display only: nothing trades on it, one try a
  coin, the first failure ends it. `tests/test_live_note_prices.py`.
- **A second CoinDCX account (2027-01-02, lakky: "i have another account of my friend ... i want bot to trade on that account with
  another strategy").** `VICTUS_COINDCX_LIVE_ACCOUNT` = its name makes a run that account; empty = lakky's own, unchanged. trading-journal's
  `coindcx-live.yml` starts it beside its loop as a process of its own (`tick2`), with its own key (secrets `COINDCX_API_KEY_2` /
  `COINDCX_API_SECRET_2`), `bot_settings_2.json` and `coindcx_live_state_2.json`, and none of the repository variables. It trades only while
  that file says `"on": true` and has a risk (`account_off`), only the strategies the file adds (`account_setup` turns the built-ins off) and
  only alerts sent after it was turned on. Off: nothing new, unfilled orders taken back (`drop_waiting`), open trades still managed; the wallet
  is read either way (`state["wallet"]`). `tests/test_live_second_account.py`; the workflow: part 6 of trading-journal's `tools/test-live-run.sh`.
- There is an astrology component (`astrology_engine.js`, `ASTROLOGY_SETUP.md`) with its
  own agent branches.
