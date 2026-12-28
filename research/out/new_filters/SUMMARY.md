# Five new filters on the live strategy (TL Grade A with trend 2.5R)

lakky, 2026-12-28: "are these able to implement in live or in real data in trading or not and if yes then do it".

The journal's own backtest (v.445), crypto 1D, Apr 2023 - 28 Dec 2026, fees in, with one extra filter at a time. Daily candles closed by the alert only. Tiles = every alert; bot = one trade a coin, 7 a day one way, news. Newer = the last 40% of the trades, from 19 Aug 2025.

| Filter | Tiles: trades | Net R | R a trade | Max fall | Older | Newer | Bot: trades | Net R | Max fall |
|---|---|---|---|---|---|---|---|---|---|
| `none` | 794 | +389.6 | +0.49 | 22.6 | +0.51 | +0.46 | 673 | +351.5 | 18.3 |
| `vol>=1` | 552 | +246.5 | +0.45 | 27.8 | +0.40 | +0.50 | 455 | +193.6 | 26.8 |
| `vol>=1.5` | 337 | +189.6 | +0.56 | 21.7 | +0.54 | +0.59 | 297 | +162.5 | 22.7 |
| `vol>=2` | 151 | +60.4 | +0.40 | 9.2 | +0.36 | +0.45 | 143 | +56.6 | 10.2 |
| `close>=60` | 664 | +288.7 | +0.43 | 23.3 | +0.39 | +0.50 | 577 | +256.6 | 22.3 |
| `close>=70` | 529 | +183.4 | +0.35 | 26.0 | +0.31 | +0.39 | 471 | +163.6 | 25.0 |
| `close>=80` | 374 | +69.6 | +0.19 | 29.2 | +0.21 | +0.15 | 340 | +55.0 | 28.2 |
| `rs7>0` | 582 | +241.8 | +0.42 | 26.8 | +0.32 | +0.55 | 520 | +206.8 | 25.9 |
| `rs14>0` | 494 | +228.5 | +0.46 | 22.1 | +0.48 | +0.44 | 452 | +196.9 | 20.0 |
| `rs20>0` | 527 | +217.5 | +0.41 | 22.1 | +0.35 | +0.49 | 478 | +187.1 | 19.6 |
| `br20>=50` | 719 | +327.7 | +0.46 | 26.0 | +0.39 | +0.54 | 606 | +288.9 | 18.4 |
| `br20>=70` | 698 | +340.4 | +0.49 | 30.0 | +0.44 | +0.55 | 585 | +297.8 | 21.6 |
| `br50>=50` | 639 | +235.2 | +0.37 | 32.9 | +0.31 | +0.45 | 537 | +200.8 | 30.7 |
| `sq<=25` | 427 | +167.0 | +0.39 | 24.1 | +0.35 | +0.45 | 406 | +148.6 | 21.7 |
| `sq<=50` | 650 | +259.3 | +0.40 | 25.2 | +0.37 | +0.45 | 554 | +218.0 | 19.6 |
| `sq5<=20` | 488 | +170.4 | +0.35 | 28.1 | +0.31 | +0.41 | 430 | +143.3 | 23.7 |

- `vol`: Volume of the break day over its 20-day average
- `close`: Close strength, % of the day's range
- `rs`: Stronger than BTC over the last N days (weaker for a sell)
- `br`: Breadth: % of coins on the trade's side of EMA N
- `sq`: Squeeze: Bollinger width rank the day before (sq5: lowest of 5 days), % of the last 100 days

**None is worth adding.** Every one loses total R. Only `vol>=1.5` has a clearly higher R a trade (+0.56 vs +0.49), inside the luck range (-0.15 to +0.25), on 337 of 794 trades.

- Without the Losing phase (1,066 trades) no filter's kept trades beat the ones it cuts beyond luck either.
- On all 2,128 graded breaks with no filter, only the squeeze (narrowest 25%) comes close: +0.25R vs +0.06R, just at the edge of luck and one of 15 tried. On the live strategy it is gone.
- When the 7-a-day limit is hit, taking the strongest coins vs BTC first gives +356R against +351R; 40 random orders gave +325R to +366R.
- The 2020 - Mar 2023 test years were not read: there was no winner to examine.

**Live or not:** the bot could run all five from closed daily candles. Bitunix (bot) and CoinDCX (journal) candles give the same answer on 99-100% of 6,300 alerts, except volume: 93% at 1.5x (88% on the strategy's trades), as each exchange has its own volume. The volume rows above use Binance's daily volume, which gives CoinDCX's answer on 99.7%. The journal's candle files keep no volume today.

Second count: the readings worked out again with pandas from the bot's Bitunix candles; the kept and left out trades tell the same story. Volume and close strength had already failed on breaks in #108.

`research/new_filters_volume.py`, part `new-filters`, reads the daily candles with volume of both exchanges.
