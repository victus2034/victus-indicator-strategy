# Live bot (Bitunix candles) against the journal's backtest (CoinDCX candles), Trendline slot 1

`research/live_filters_check.py`, part `live-filters`. 1D crypto trendline alerts, the bot's own filter code on one side and the journal page's on the other. Before Max trades and one trade per coin.

| Same answer | Since 2024-05-31 (5,162 alerts) | Last 12 months (2,056) |
|---|---|---|
| BTC trend 4h | 99.48% | 100.00% |
| BTC 24h move | 99.90% | 100.00% |
| Grade | 99.96% | 100.00% |
| EMA | 99.83% | 99.90% |
| BTC volatility | 99.52% | 99.51% |
| ADX | 99.40% | 99.76% |
| **All of them: takes the alert** | 99.34% | 99.71% |
| Alerts taken: journal / bot / both | 1,018 / 1,030 / 1,007 | 462 / 458 / 457 |

| Reading | Median gap | 99% within | Largest |
|---|---|---|---|
| % past the coin's EMA50 | 0.007 | 0.480 | 26.448 |
| BTC volatility, x | 0.002 | 0.063 | 0.069 |
| ADX | 0.163 | 5.175 | 22.218 |
| BTC 24h move, % | 0.000 | 0.018 | 0.111 |

The 6 alerts of the last 12 months that only one side takes (BTC trend, BTC 24h move, EMA, volatility, ADX):

| Alert | Taken by | Journal | Bot |
|---|---|---|---|
| XMRUSD 2026-11-13 05:30 | journal | bear, -3.46, 3.54, 1.20, 27.00 | bear, -3.45, 3.53, 1.20, 28.44 |
| AAVEUSD 2026-11-13 05:30 | journal | bear, -3.46, 16.93, 1.20, 25.63 | bear, -3.45, 16.92, 1.20, 25.66 |
| AAVEUSD 2026-11-13 05:30 | journal | bear, -3.46, 16.93, 1.20, 25.63 | bear, -3.45, 16.92, 1.20, 25.66 |
| BNBUSD 2026-11-13 05:30 | journal | bear, -3.46, 8.27, 1.20, 28.76 | bear, -3.45, 8.27, 1.20, 28.68 |
| NEARUSD 2026-09-11 17:30 | journal | bear, -1.05, -25.40, 0.95, 28.01 | bear, -1.05, -25.39, 0.95, 42.07 |
| FETUSD 2026-01-31 05:30 | bot | bear, -0.46, 20.53, 0.89, 28.92 | bear, -0.46, 17.01, 0.89, 27.30 |
