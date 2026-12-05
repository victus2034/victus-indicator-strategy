# Open-risk / same-direction cap - live bot TL trades

Source `research/out/tl_with_trend/trades_2025-01-01.json`: with-trend touches + breaks (top 30) and every other 1D break, trend exits, fees + stop slip, news fills left out. 1R = the bot's fixed risk, so N open trades = N R at risk.
When several trades fill at the same minute the order is by symbol (the bot's order differs).

## Sep 1 - now

| Rule | Trades | Skipped | Win | Total R | R/trade | %/trade | Max DD | Worst day | Most open one side |
|---|---|---|---|---|---|---|---|---|---|
| Live now (one per coin, no cap) | 169 | 33 | 60% | +32.8R | +0.194R | +0.81% | -11.7R | -4.2R (2026-09-23) | 21 |
| At most 5 open | 107 | 95 | 60% | +18.0R | +0.169R | +0.47% | -8.5R | -3.1R (2026-09-08) | 5 |
| At most 8 open | 135 | 67 | 61% | +31.9R | +0.236R | +1.06% | -8.6R | -3.1R (2026-10-12) | 8 |
| At most 10 open | 144 | 58 | 63% | +37.7R | +0.262R | +1.34% | -8.6R | -3.1R (2026-10-12) | 10 |
| At most 3 open one side | 82 | 120 | 57% | +13.0R | +0.159R | +0.51% | -7.1R | -2.1R (2026-09-08) | 3 |
| At most 5 open one side | 111 | 91 | 59% | +15.8R | +0.142R | +0.21% | -9.2R | -3.1R (2026-09-08) | 5 |
| At most 8 open one side | 136 | 66 | 61% | +30.9R | +0.227R | +1.00% | -9.6R | -3.1R (2026-10-12) | 8 |
| At most 2 new one side a day | 98 | 104 | 58% | +13.8R | +0.141R | +0.13% | -8.0R | -2.1R (2026-09-08) | 8 |
| At most 3 new one side a day | 118 | 84 | 57% | +16.2R | +0.138R | -0.16% | -9.9R | -4.1R (2026-10-12) | 11 |
| At most 5 new one side a day | 140 | 62 | 58% | +25.7R | +0.184R | +0.32% | -9.7R | -4.1R (2026-10-12) | 14 |

## Jan 2025 - now

| Rule | Trades | Skipped | Win | Total R | R/trade | %/trade | Max DD | Worst day | Most open one side |
|---|---|---|---|---|---|---|---|---|---|
| Live now (one per coin, no cap) | 1282 | 351 | 55% | +127.1R | +0.099R | +1.10% | -50.3R | -10.5R (2025-10-10) | 33 |
| At most 5 open | 756 | 877 | 54% | +50.6R | +0.067R | +0.62% | -33.4R | -5.3R (2025-10-10) | 5 |
| At most 8 open | 1008 | 625 | 54% | +71.1R | +0.071R | +0.63% | -45.9R | -10.5R (2025-10-10) | 8 |
| At most 10 open | 1108 | 525 | 54% | +95.4R | +0.086R | +0.81% | -49.0R | -10.5R (2025-10-10) | 10 |
| At most 3 open one side | 660 | 973 | 53% | +33.2R | +0.050R | +0.51% | -30.4R | -4.5R (2025-10-10) | 3 |
| At most 5 open one side | 899 | 734 | 54% | +68.9R | +0.077R | +0.55% | -38.5R | -8.5R (2025-10-10) | 5 |
| At most 8 open one side | 1112 | 521 | 55% | +101.4R | +0.091R | +0.75% | -41.1R | -10.5R (2025-10-10) | 8 |
| At most 2 new one side a day | 812 | 821 | 55% | +63.8R | +0.079R | +0.45% | -15.2R | -4.1R (2026-08-19) | 8 |
| At most 3 new one side a day | 983 | 650 | 55% | +80.5R | +0.082R | +0.37% | -17.1R | -4.2R (2026-03-23) | 10 |
| At most 5 new one side a day | 1150 | 483 | 55% | +102.2R | +0.089R | +0.52% | -25.7R | -7.3R (2025-04-09) | 13 |
