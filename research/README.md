# Research index

Studies that sat in open research PRs and were brought in together on 2026-12-22. Look here before testing an idea
again. R = net of fees, per trade unless it says total. Reports are in `research/out/`; candle dumps and trade lists
(about 150 MB) stayed on the PR branches. Parts run by hand through `bitunix_research.yml` (input `parts`).

| PR | Question | Result | Part | Report |
|---|---|---|---|---|
| [#53](https://github.com/victus2034/victus-indicator-strategy/pull/53) | Fib stop on the last candle's wick / body instead of the box | Worse on crypto: 4H -0.16R vs -0.06R, 1D+ -0.57R vs +0.44R (20 trades). Mixed on NSE | `fib-candle-sl` | `fib_candle_sl/` |
| [#54](https://github.com/victus2034/victus-indicator-strategy/pull/54) | Skip fills within 15 min of CPI / PPI / FOMC | Almost no change: 7 trades skipped Sep-Oct 2026, all losers (-0.335R vs -0.344R); since Jan 2025 -0.314R both ways | `news-window`, `news-window-long` | `news_window/`, `news_window_long/` |
| [#65](https://github.com/victus2034/victus-indicator-strategy/pull/65) | Enter a broken trendline at the break candle's low / high; stop a touch only on a close through the line | Break entry about even (crypto 4H -0.03R, 1D+ +0.06R) while touches lost 0.36R / 0.56R. The close stop is worse everywhere | `tl-break`, `tl-close` | `tl_break_candle/`, `tl_close_stop/` |
| [#66](https://github.com/victus2034/victus-indicator-strategy/pull/66), [#155](https://github.com/victus2034/victus-indicator-strategy/pull/155) | Keep a fib until a wick goes more than 0.1% past its stop | Same R as any wick ending it, since June: crypto 4H -0.154R both ways, 1D+ -0.166R vs -0.160R; NSE 4H -0.180R vs -0.185R, 1D+ -0.165R vs -0.163R. 17 of 1,368 charts drew another fib on 22 Dec | `fib-kill-buffer` | `fib_kill_buffer/` |
| [#73](https://github.com/victus2034/victus-indicator-strategy/pull/73) | The live rules on NIFTY 50, 15m to 1M | Fibs and touches lose on nearly every timeframe. Breaks: 4H +0.05R (32 trades), 1D +0.15R (23) | `nifty` | `nifty_fib_tl/` |
| [#75](https://github.com/victus2034/victus-indicator-strategy/pull/75) | One fib a day from the previous day's range; fibs on 5m swings | Loses: Nifty -1.5R to -1.9R (stops smaller than the costs), crypto -0.17R | `daily-fib`, `daily-fib-break`, `daily-fib-trace`, `swing-fib` | `daily_fib/`, `daily_fib_breakout/`, `swing_fib/` |
| [#174](https://github.com/victus2034/victus-indicator-strategy/pull/174) | Buy / sell Nifty at L1-L4 of lakky's 15m day fib, SL past the next level, 1R, 60 days | Loses: finished fib 148 trades -0.12R (-0.48R after 0.03%), touch at once 266 / -0.22R (-0.63R). Stops (~20 points) too small for the costs; 1m candles agree on 2-30 Dec. 1.5R / 2R lose too, and so do the 10 biggest NSE stocks (`nifty_day_fib_stocks.py`: about -0.2R before costs, -1R after 0.1063%). 12 EMA / market trend filters: none pays with this stop; the one lead (Nifty, SL past the swing's start, against the 15m EMA20 / 50) fails on 410 other days of 1h candles. Entry only after a 15m candle closes back past the level (`nifty_day_fib_close.py`): Nifty turns, +0.16R / +0.24R after costs at 2R (98 / 111 trades, 60 days), but the 10 stocks lose about -0.4R and 410 earlier days of 1h candles -0.06R / -0.18R. **Settled on real 1m candles, Apr 2017 - Sep 2026** (`nifty_day_fib_10y.py`, public MIT data, not copied in): touch -0.51R / -0.63R after costs (5,549 / 14,149 trades), candle close at 2R -0.19R / -0.24R (3,547 / 6,248), every year below zero; the EMA20 / 50 trend does not help. The edge before costs is 1-4 points a trade, costs are ~5-7 | `nifty-day-fib` | `nifty_day_fib/` |
| [#83](https://github.com/victus2034/victus-indicator-strategy/pull/83) | Chart patterns as confirmation for fib and trendline alerts | No help on fibs. Waiting for any candle pattern takes crypto 4H touches from -0.38R to +0.04R, on 210 of 793 trades | `chart-pattern` | `chart_pattern/` |
| [#86](https://github.com/victus2034/victus-indicator-strategy/pull/86) | When is a fib broken | The live rule stays: the two-candle rule changes little, the nested one loses on 1D+ (-0.26R vs +0.03R) | `fib-broken`, `fib-nested-dump` | `fib_broken/` |
| #86 | Fib stop on a fib drawn between two levels | +0.16R vs +0.05R since Sep, no gain since June (-0.04R vs -0.01R) | `fib-inner-sl`, `fib-inner-sl-journal` | `fib_inner_sl/` |
| #86 | No alert at a level the fib's extreme candle or the next one reached | Small gain on L1, not shipped; L1 alerts were turned off instead | `fib-l1-void` | `fib_l1_void/` |
| #86 | Are the journal's fib SL numbers right | Yes, replayed offline they match the screen | `journal-sl` | `journal_sl_verify/` |
| [#91](https://github.com/victus2034/victus-indicator-strategy/pull/91) | The journal's 1D screens against the live bot's exits | Trendlines, 16 coins, Jun - 14 Nov: breaks +0.41R, touches -0.21R. In total the journal's exits +14.1R, the bot's +7.3R | `journal-screen`, `journal-tl-05`, `journal-fib-05` | `journal_screen_check/`, `bitunix/run_journal-*-05.log` |
| [#103](https://github.com/victus2034/victus-indicator-strategy/pull/103) | Fibs and trendlines on Delta's xStocks | Every setup negative: 4H -0.23R, 1D+ -0.32R | `xstock-delta` | `xstock_delta/` |
| [#104](https://github.com/victus2034/victus-indicator-strategy/pull/104) | Sideways filters that read only closed candles | None makes the 1D trendline or fib setup positive since Jan 2025 | `sideways-tl`, `sideways-fib` | `sideways_filter/` |
| [#105](https://github.com/victus2034/victus-indicator-strategy/pull/105) | 1D trendline breaks only | +0.18R (491 trades) vs +0.06R with touches since Jan 2025. Became the live rule (#107) | `tl-breaks-only`, `tl-verify` | `tl_breaks_only/`, `tl_breaks_verify/` |
| [#108](https://github.com/victus2034/victus-indicator-strategy/pull/108) | Filters for 1D breaks: strong close, volume, retest, stop cap | None beats taking every break (+25.6R in total, 82 trades since Sep). Stops up to 8% only: +0.44R vs +0.31R, on 46 | `tl-break-ideas` | `tl_break_ideas/` |
| [#122](https://github.com/victus2034/victus-indicator-strategy/pull/122) | Act on open trades when BTC's 4h trend flips | No: nothing +0.143R, close +0.082R, stop to entry when up +0.147R | `trend-flip` | `trend_flip/` |
| [#136](https://github.com/victus2034/victus-indicator-strategy/pull/136) | Which exchange has clean candles | Delta's 15m is bad (33 fake wicks and 328 flat candles per 1,000). CoinDCX, Bitunix and OKX agree. `signals-parity-2025` / `-bitunix` save the journal audit's data | `candle-compare`, `signals-parity-2025`, `signals-parity-bitunix` | `candle_compare/` |
| [#142](https://github.com/victus2034/victus-indicator-strategy/pull/142) | What funding costs | About 0.014% a trade: +87.0R becomes +85.3R on the journal's trendline setup | `funding` | `funding/` |
| [#149](https://github.com/victus2034/victus-indicator-strategy/pull/149) | Trailing exits on trendlines: EMA20 close, EMA9 low, swing | None beats the bot's exits on breaks once the top 1% of wins is out; touches lose under every exit | `tl-trail`, `ema9-switch`, `ema9-switch-long` | `tl_trail_exit/`, `tl_ema9_switch/` |
| [#150](https://github.com/victus2034/victus-indicator-strategy/pull/150) | The live bot's exits and Trendline slot 2 after the December losses | The bot's exits are the best of 8 (+0.130R, the others +0.05R to +0.11R). Slot 2: touches -0.108R (139), breaks +0.207R (637) | `loss-fix` | `loss_fix/` |
| [#157](https://github.com/victus2034/victus-indicator-strategy/pull/157) | Does the live bot pick the alerts the journal's backtest picks (Trendline slot 1, with EMA, BTC volatility and ADX) | Yes: the same answer on 99.7% of 2,056 alerts in the last 12 months, 99.3% of 5,162 since May 2024. The rest sit on a limit, where Bitunix and CoinDCX candles differ a little | `live-filters` | `live_filters/` |

Closed without bringing files in (the script and report stay on the PR):

- [#13](https://github.com/victus2034/victus-indicator-strategy/pull/13) Draw a zone only after 15 quiet candles, like the chart: no gain (crypto 4H -0.136R vs -0.141R, NSE 4H -0.278R vs -0.261R).
- [#30](https://github.com/victus2034/victus-indicator-strategy/pull/30) Chart markers against the bot's alerts: no difference on Pine v12.7.4 (9 Oct); the rules have changed since.
- [#37](https://github.com/victus2034/victus-indicator-strategy/pull/37) Alerts since 1 Sep under the 11 Oct rules: a one-off, replaced by `fibtl_rebuild.py` and `zone_rebuild.py`.
- [#74](https://github.com/victus2034/victus-indicator-strategy/pull/74) Fib 4H stop on the nearest wick: -0.63R vs -0.12R on crypto, -0.93R vs -0.19R on NSE. lakky kept "next".
- [#85](https://github.com/victus2034/victus-indicator-strategy/pull/85) The journal's Signals from 1 Jan 2026, every filter crossed: only broken resistance trendlines held up. The journal's own audit tools replaced it.
- [#118](https://github.com/victus2034/victus-indicator-strategy/pull/118) Coin list against CoinDCX volume, 4 Dec: all 44 still passed. Replaced by the top 50 audits of 9-10 Dec.

`zone-rebuild` / `zone-rebuild-apply` ([#67](https://github.com/victus2034/victus-indicator-strategy/pull/67)) redo the S/R zone history for the journal.

`fibtl-rebuild-l1`, 30 Dec 2026: every L1 fib alert under today's rules, for the journal's backtest (`fibtl_rebuild/SUMMARY_fibtl_rebuild_l1.md`).
With the scanner's own exits L1 makes nothing: crypto 1D +0.01R (2020-23) and -0.01R (since), 4H -0.13R, 1W +0.02R; NSE 1D -0.13R, 4H -0.18R.

`fill50`, 26 Dec 2026: BONK ATOM JUP CRV TIA failed and left the scanner. Good coins at each year end since 2020 (same
rules, Binance futures): 18, 70, 44, 90, 104, 39, and 43 in Nov 2026; about 41 of the 70 of 2021 later lost 90%.
`dcx-feed`: CoinDCX's own candles are as clean as Bitunix's (0.02-0.06% apart on the median candle), so they feed PUMP and
LIT, which Bitunix does not list.
