# Fib stop kill with a small buffer (2026-06-01 to 2026-12-22 15:43 IST)

Live fib rules otherwise (live levels, 2R + BE), net after fees, R and % per trade and in total. Crypto on Bitunix, NSE on Yahoo, the same candles in every row. Fills within 15 min of US CPI/PPI/FOMC left out.

| market   | tf   | rule                       |   alerts |   trades |   win_% |   R_total |   R_per_trade |   %_total |   %_per_trade |
|:---------|:-----|:---------------------------|---------:|---------:|--------:|----------:|--------------:|----------:|--------------:|
| crypto   | 4H   | any wick past the stop     |     3861 |     2805 |      45 |    -432.7 |        -0.154 |    -845.7 |        -0.302 |
| crypto   | 4H   | wick > 0.1% past the stop  |     3741 |     2753 |      44 |    -423.9 |        -0.154 |    -851.7 |        -0.309 |
| crypto   | 4H   | wick > 0.25% past the stop |     3620 |     2667 |      44 |    -405.6 |        -0.152 |    -844   |        -0.316 |
| crypto   | 1D   | any wick past the stop     |      574 |      497 |      42 |     -74.4 |        -0.15  |    -309.4 |        -0.623 |
| crypto   | 1D   | wick > 0.1% past the stop  |      553 |      478 |      41 |     -74.5 |        -0.156 |    -319.6 |        -0.669 |
| crypto   | 1D   | wick > 0.25% past the stop |      553 |      478 |      41 |     -74.5 |        -0.156 |    -319.6 |        -0.669 |
| crypto   | 1W   | any wick past the stop     |       47 |       45 |      36 |     -11.7 |        -0.261 |     -84.6 |        -1.88  |
| crypto   | 1W   | wick > 0.1% past the stop  |       47 |       45 |      36 |     -11.7 |        -0.261 |     -84.6 |        -1.88  |
| crypto   | 1W   | wick > 0.25% past the stop |       47 |       45 |      36 |     -11.7 |        -0.261 |     -84.6 |        -1.88  |
| crypto   | 1M   | any wick past the stop     |        9 |        9 |      60 |      -2   |        -0.226 |     -32.6 |        -3.621 |
| crypto   | 1M   | wick > 0.1% past the stop  |        9 |        9 |      60 |      -2   |        -0.226 |     -32.6 |        -3.621 |
| crypto   | 1M   | wick > 0.25% past the stop |        9 |        9 |      60 |      -2   |        -0.226 |     -32.6 |        -3.621 |
| crypto   | 1D+  | any wick past the stop     |      630 |      551 |      42 |     -88.1 |        -0.16  |    -426.6 |        -0.774 |
| crypto   | 1D+  | wick > 0.1% past the stop  |      609 |      532 |      41 |     -88.3 |        -0.166 |    -436.8 |        -0.821 |
| crypto   | 1D+  | wick > 0.25% past the stop |      609 |      532 |      41 |     -88.3 |        -0.166 |    -436.8 |        -0.821 |
| nse      | 4H   | any wick past the stop     |     5912 |     4429 |      42 |    -817.8 |        -0.185 |   -1123   |        -0.254 |
| nse      | 4H   | wick > 0.1% past the stop  |     5718 |     4292 |      42 |    -774.3 |        -0.18  |   -1078.7 |        -0.251 |
| nse      | 4H   | wick > 0.25% past the stop |     5397 |     4040 |      43 |    -705.4 |        -0.175 |   -1037.1 |        -0.257 |
| nse      | 1D   | any wick past the stop     |     3113 |     2464 |      43 |    -389.8 |        -0.158 |    -769.4 |        -0.312 |
| nse      | 1D   | wick > 0.1% past the stop  |     3076 |     2439 |      43 |    -390.9 |        -0.16  |    -772.8 |        -0.317 |
| nse      | 1D   | wick > 0.25% past the stop |     2939 |     2332 |      43 |    -382.3 |        -0.164 |    -773.2 |        -0.332 |
| nse      | 1W   | any wick past the stop     |      690 |      468 |      40 |     -86.1 |        -0.184 |    -183.1 |        -0.391 |
| nse      | 1W   | wick > 0.1% past the stop  |      687 |      465 |      41 |     -82.6 |        -0.178 |    -179   |        -0.385 |
| nse      | 1W   | wick > 0.25% past the stop |      675 |      456 |      41 |     -81.6 |        -0.179 |    -183.7 |        -0.403 |
| nse      | 1M   | any wick past the stop     |      177 |      128 |      45 |     -24.3 |        -0.19  |     -51.1 |        -0.399 |
| nse      | 1M   | wick > 0.1% past the stop  |      176 |      127 |      44 |     -26.2 |        -0.206 |     -55.6 |        -0.438 |
| nse      | 1M   | wick > 0.25% past the stop |      176 |      127 |      44 |     -26.2 |        -0.206 |     -55.6 |        -0.438 |
| nse      | 1D+  | any wick past the stop     |     3980 |     3060 |      43 |    -500.1 |        -0.163 |   -1003.7 |        -0.328 |
| nse      | 1D+  | wick > 0.1% past the stop  |     3939 |     3031 |      43 |    -499.8 |        -0.165 |   -1007.4 |        -0.332 |
| nse      | 1D+  | wick > 0.25% past the stop |     3790 |     2915 |      42 |    -490.1 |        -0.168 |   -1012.5 |        -0.347 |

## Fibs drawn right now that change with the 0.1% buffer: 17 of 1368 charts

- crypto INJUSD 4h: SELL 6.334 -> 4.408 becomes SELL 6.466 -> 4.408
- crypto XMRUSD 1d: SELL 529.52 -> 238.16 becomes SELL 686.65 -> 238.16
- nse JSWSTEEL.NS 4h: BUY 1182 -> 1369 becomes BUY 1163.3 -> 1369
- nse COALINDIA.NS 4h: SELL 408.95 -> 380.8 becomes BUY 380.7 -> 408.95
- nse PIDILITIND.NS 4h: SELL 1652.9 -> 1570 becomes BUY 1533.1 -> 1652.9
- nse MUTHOOTFIN.NS 1d: BUY 2305 -> 2953.8 becomes SELL 3246.5 -> 2305
- nse LUPIN.NS 4h: BUY 1946.7 -> 2275 becomes BUY 1893.6 -> 2275
- nse ICICIGI.NS 4h: SELL 1780 -> 1534.3 becomes BUY 1423.3 -> 1780
- nse JSL.NS 4h: SELL 743.5 -> 679.3 becomes SELL 794 -> 665.9
- nse ALKEM.NS 4h: SELL 5473.5 -> 5057 becomes BUY 4870 -> 5473.5
- nse COCHINSHIP.NS 1w: SELL 2979.45 -> 1071.1 becomes BUY 205.2 -> 2979.45
- nse JUBLFOOD.NS 4h: BUY 397.6 -> 439.25 becomes SELL 458 -> 397.6
- nse JUBLFOOD.NS 1d: BUY 397.3 -> 439.25 becomes SELL 458 -> 397.3
- nse LICHSGFIN.NS 1M: SELL 826.75 -> 458.9 becomes BUY 291.75 -> 826.75
- nse AMBER.NS 1d: BUY 5855.5 -> 7195 becomes SELL 7794 -> 5855.5
- nse CAPLIPOINT.NS 1w: SELL 2990 -> 1965 becomes BUY 1500.3 -> 2990
- nse CAPLIPOINT.NS 1M: SELL 2990 -> 1965 becomes BUY 1500.3 -> 2990
