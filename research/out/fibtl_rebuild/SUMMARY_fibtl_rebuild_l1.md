# L1 fib alerts, replayed for the journal's backtest (the scanner sends none)

Today's rules with L1 on, each L1 on its own stop, 2R + BE, net after fees. Fills within 15 min of US CPI / PPI / FOMC and open trades are not counted.

## 1D crypto, 2020-01-01 to 2023-04-01 (Binance spot)

| market | kind | tf | alerts | closed trades | win % | total R | R/trade | %/trade |
|---|---|---|---|---|---|---|---|---|
| CRYPTO | fib | 1D | 778 | 671 | 17% | +9.8 | +0.01 | -0.01% |

## Crypto from 2023-04-01 (Bitunix), NSE from 2025-01-01 (Yahoo)

| market | kind | tf | alerts | closed trades | win % | total R | R/trade | %/trade |
|---|---|---|---|---|---|---|---|---|
| CRYPTO | fib | 4H | 10328 | 7902 | 15% | -1034.5 | -0.13 | -0.32% |
| CRYPTO | fib | 1D | 1813 | 1562 | 18% | -17.2 | -0.01 | +0.03% |
| CRYPTO | fib | 1W | 347 | 267 | 23% | +6.5 | +0.02 | +1.23% |
| CRYPTO | fib | 1M | 91 | 82 | 11% | -23.9 | -0.29 | -2.40% |
| NSE | fib | 4H | 11078 | 8386 | 16% | -1496.3 | -0.18 | -0.27% |
| NSE | fib | 1D | 5678 | 4502 | 16% | -570.3 | -0.13 | -0.22% |
| NSE | fib | 1W | 1632 | 1100 | 23% | -101.2 | -0.09 | -0.03% |
| NSE | fib | 1M | 374 | 299 | 21% | -4.5 | -0.01 | -0.07% |

Check against the L1 alerts really sent, 20 Oct to 11 Nov 2026 (same fib and level, within 3 days): crypto 1d 4 of 5, crypto 1w 2 of 3, nse 1M 13 of 15, nse 1d 95 of 105, nse 1w 41 of 45. Not compared: 109 on symbols no longer watched, 76 at levels reached before L1 alerts began.
