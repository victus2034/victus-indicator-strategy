# BTC day audit + hourly trend test (2026-12-05 09:25 IST)

Bitunix BTC 1d 1693 candles, 4h 4578, 1h 17595; Delta BTCUSD 1d 1072.

## 1. Audit: is the BTC day label computed right?

Days checked: 704 (1 Jan 2025 - today, UTC days).

| Check vs live code | Days that differ |
|---|---|
| research port | 0 |
| independent pandas | 0 |
| bot's 320-day window | 0 |
| Delta BTC daily (journal) | 1 (2025-07-22) |

Label mix: bull 179, bear 197, sideways 328 days; 137 changes (5.8 a month).

Day by day, last 30 days (UTC day: label = from the candle that closed at its 00:00):

| Day | BTC close before | EMA20 | ATR14 | Dist (ATR) | EMA slope 5d (ATR) | Label | Delta label |
|---|---|---|---|---|---|---|---|
| 2026-11-06 | 76,050 | 79,540 | 2,343 | -1.49 | -0.48 | **bear** | bear |
| 2026-11-07 | 75,810 | 79,184 | 2,343 | -1.44 | -0.54 | **bear** | bear |
| 2026-11-08 | 75,836 | 78,865 | 2,249 | -1.35 | -0.55 | **bear** | bear |
| 2026-11-09 | 74,824 | 78,481 | 2,366 | -1.55 | -0.58 | **bear** | bear |
| 2026-11-10 | 75,327 | 78,180 | 2,392 | -1.19 | -0.72 | **bear** | bear |
| 2026-11-11 | 73,763 | 77,759 | 2,457 | -1.63 | -0.72 | **bear** | bear |
| 2026-11-12 | 73,980 | 77,400 | 2,467 | -1.39 | -0.72 | **bear** | bear |
| 2026-11-13 | 71,427 | 76,831 | 2,398 | -2.25 | -0.85 | **bear** | bear |
| 2026-11-14 | 68,273 | 76,016 | 2,507 | -3.09 | -0.98 | **bear** | bear |
| 2026-11-15 | 64,124 | 74,883 | 2,826 | -3.81 | -1.17 | **bear** | bear |
| 2026-11-16 | 65,310 | 73,971 | 3,054 | -2.84 | -1.24 | **bear** | bear |
| 2026-11-17 | 64,856 | 73,103 | 3,027 | -2.72 | -1.42 | **bear** | bear |
| 2026-11-18 | 64,921 | 72,324 | 3,059 | -2.42 | -1.47 | **bear** | bear |
| 2026-11-19 | 63,037 | 71,440 | 2,877 | -2.92 | -1.59 | **bear** | bear |
| 2026-11-20 | 61,959 | 70,537 | 2,659 | -3.23 | -1.63 | **bear** | bear |
| 2026-11-21 | 58,915 | 69,430 | 2,897 | -3.63 | -1.57 | **bear** | bear |
| 2026-11-22 | 60,191 | 68,550 | 3,265 | -2.56 | -1.39 | **bear** | bear |
| 2026-11-23 | 61,237 | 67,853 | 3,270 | -2.02 | -1.37 | **bear** | bear |
| 2026-11-24 | 61,240 | 67,224 | 3,439 | -1.74 | -1.23 | **bear** | bear |
| 2026-11-25 | 59,801 | 66,517 | 3,416 | -1.97 | -1.18 | **bear** | bear |
| 2026-11-26 | 60,430 | 65,937 | 3,538 | -1.56 | -0.99 | **bear** | bear |
| 2026-11-27 | 60,544 | 65,423 | 3,439 | -1.42 | -0.91 | **bear** | bear |
| 2026-11-28 | 59,893 | 64,897 | 3,397 | -1.47 | -0.87 | **bear** | bear |
| 2026-11-29 | 59,341 | 64,368 | 3,125 | -1.61 | -0.91 | **bear** | bear |
| 2026-11-30 | 59,984 | 63,950 | 3,028 | -1.31 | -0.85 | **bear** | bear |
| 2026-12-01 | 59,587 | 63,535 | 3,098 | -1.27 | -0.78 | **bear** | bear |
| 2026-12-02 | 59,673 | 63,167 | 3,107 | -1.12 | -0.73 | **bear** | bear |
| 2026-12-03 | 58,900 | 62,760 | 3,037 | -1.27 | -0.70 | **bear** | bear |
| 2026-12-04 | 52,825 | 61,814 | 3,475 | -2.59 | -0.73 | **bear** | bear |
| 2026-12-05 | 45,474 | 60,258 | 3,975 | -3.72 | -0.93 | **bear** | bear |

## 2. Does each label follow BTC's trend?

Hourly from 1 Jan 2025. Turn lag: after each 10%+ BTC swing top (bottom), hours until the label first reads bear (bull), and how much of the move was gone by then.

| Label | Bull / bear / side (% of hours) | Changes a month | BTC next 24h on bull hours | on bear hours | Turn lag after tops | after bottoms | Move gone by then |
|---|---|---|---|---|---|---|---|
| daily (live) | 25 / 28 / 47 | 5.8 | +0.04% | -0.15% | 5.9 d (1 missed) | 11.2 d (9 missed) | 41% |
| daily+1h refresh | 25 / 27 / 47 | 30.6 | +0.09% | -0.09% | 4.8 d (1 missed) | 10.0 d (7 missed) | 44% |
| 4h | 26 / 26 / 48 | 38.6 | -0.05% | -0.08% | 1.8 d (0 missed) | 2.7 d (2 missed) | 35% |
| 1h | 26 / 26 / 48 | 153.6 | -0.04% | -0.08% | 0.5 d (0 missed) | 0.4 d (0 missed) | 22% |

Swings found (10% zigzag, 1h closes): 34.

```
2025-01-13 18:30 bottom 90,714
2025-01-20 14:30 top    108,332
2025-02-28 14:30 bottom 78,956
2025-03-03 02:30 top    94,279
2025-03-04 19:30 bottom 82,780
2025-03-06 11:30 top    92,705
2025-03-11 00:30 bottom 77,612
2025-03-24 23:30 top    88,413
2025-04-07 12:30 bottom 74,773
2025-05-22 09:30 top    111,750
2025-06-23 01:30 bottom 98,830
2025-08-14 06:30 top    123,871
2025-09-01 10:30 bottom 107,369
2025-10-07 00:30 top    125,986
2025-10-17 15:30 bottom 104,488
2025-10-27 12:30 top    116,009
2025-11-21 15:30 bottom 82,189
2025-12-09 22:30 top    94,147
2025-12-19 01:30 bottom 84,447
2026-01-15 02:30 top    97,606
2026-02-06 05:30 bottom 62,879
2026-02-08 19:30 top    71,473
2026-02-24 19:30 bottom 62,877
2026-03-05 00:30 top    73,651
2026-03-09 05:30 bottom 65,934
2026-03-17 07:30 top    75,585
2026-03-27 23:30 bottom 65,604
2026-05-06 17:30 top    82,485
2026-06-06 00:30 bottom 59,363
2026-06-15 21:30 top    67,255
2026-06-25 19:30 bottom 58,260
2026-09-23 10:30 top    87,115
2026-11-21 11:30 bottom 55,775
2026-11-23 19:30 top    63,847
```

### Around the 4 Dec crash (label at each hour, IST)

```
2026-12-01 11:30 BTC    60,429  daily:bear  daily+1h:bear  4h:side  1h:bull
2026-12-01 14:30 BTC    60,876  daily:bear  daily+1h:bear  4h:side  1h:bull
2026-12-01 17:30 BTC    61,198  daily:bear  daily+1h:side  4h:bull  1h:bull
2026-12-01 20:30 BTC    61,054  daily:bear  daily+1h:side  4h:bull  1h:bull
2026-12-01 23:30 BTC    60,480  daily:bear  daily+1h:bear  4h:bull  1h:side
2026-12-02 02:30 BTC    60,465  daily:bear  daily+1h:bear  4h:side  1h:side
2026-12-02 05:30 BTC    59,673  daily:bear  daily+1h:bear  4h:side  1h:bear
2026-12-02 08:30 BTC    59,766  daily:bear  daily+1h:bear  4h:side  1h:bear
2026-12-02 11:30 BTC    59,894  daily:bear  daily+1h:bear  4h:side  1h:side
2026-12-02 14:30 BTC    60,065  daily:bear  daily+1h:bear  4h:side  1h:side
2026-12-02 17:30 BTC    60,008  daily:bear  daily+1h:bear  4h:side  1h:side
2026-12-02 20:30 BTC    59,574  daily:bear  daily+1h:bear  4h:side  1h:bear
2026-12-02 23:30 BTC    59,544  daily:bear  daily+1h:bear  4h:side  1h:side
2026-12-03 02:30 BTC    59,632  daily:bear  daily+1h:bear  4h:side  1h:side
2026-12-03 05:30 BTC    58,900  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-03 08:30 BTC    59,291  daily:bear  daily+1h:bear  4h:bear  1h:side
2026-12-03 11:30 BTC    56,797  daily:bear  daily+1h:bear  4h:side  1h:bear
2026-12-03 14:30 BTC    55,879  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-03 17:30 BTC    52,488  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-03 20:30 BTC    52,790  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-03 23:30 BTC    52,788  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-04 02:30 BTC    52,528  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-04 05:30 BTC    52,825  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-04 08:30 BTC    51,988  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-04 11:30 BTC    51,504  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-04 14:30 BTC    51,157  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-04 17:30 BTC    51,100  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-04 20:30 BTC    51,466  daily:bear  daily+1h:bear  4h:bear  1h:side
2026-12-04 23:30 BTC    50,166  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-05 02:30 BTC    48,776  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-05 05:30 BTC    45,474  daily:bear  daily+1h:bear  4h:bear  1h:bear
2026-12-05 08:30 BTC    44,001  daily:bear  daily+1h:bear  4h:bear  1h:bear
```

## 3. 1D TL with-trend setup, each label

Top 30, TL touch + break, journal exits (1.5R, trail 0.5R, SL shift +1R -> +0.5R), Bitunix replay of 2026-12-04. Fills within 15 min of US CPI / PPI / FOMC left out. Label read from candles closed by the alert.

| Period | Label | Trades | Won | Total R | R/trade | %/trade | Max DD |
|---|---|---|---|---|---|---|---|
| 2025-01 -> now | daily (live) | 771 | 51% | +1.3R | +0.002R | +0.11% | -64.4R |
| 2025-01 -> now | daily+1h refresh | 671 | 53% | +22.3R | +0.033R | +0.20% | -42.4R |
| 2025-01 -> now | 4h | 832 | 58% | +132.0R | +0.159R | +1.54% | -29.6R |
| 2025-01 -> now | 1h | 633 | 59% | +114.0R | +0.180R | +1.78% | -25.2R |
| 2025-01 -> now | agree (daily and daily+1h) | 665 | 54% | +27.3R | +0.041R | +0.21% | -40.2R |
| 2025-01 -> now | all days (no filter) | 2505 | 51% | -149.3R | -0.060R | +0.12% | -172.7R |
| 2025-01 -> now | daily (live), older 60% | 462 | 46% | -48.2R | -0.104R | -0.80% | -64.4R |
| 2025-01 -> now | daily (live), newest 40% | 309 | 60% | +49.6R | +0.160R | +1.47% | -16.1R |
| 2025-01 -> now | 4h, older 60% | 499 | 56% | +62.7R | +0.126R | +1.49% | -29.6R |
| 2025-01 -> now | 4h, newest 40% | 333 | 62% | +69.3R | +0.208R | +1.61% | -16.6R |
| 2025-01 -> now | 1h, older 60% | 379 | 56% | +55.4R | +0.146R | +1.63% | -25.2R |
| 2025-01 -> now | 1h, newest 40% | 254 | 62% | +58.6R | +0.231R | +1.99% | -13.8R |
| 2025-01 -> now | breaks, all days (no filter) | 948 | 56% | +120.0R | +0.127R | +1.06% | -29.5R |
| 2025-01 -> now | daily+1h refresh, touches | 138 | 49% | -16.9R | -0.123R | -0.01% | -24.3R |
| 2025-01 -> now | daily+1h refresh, breaks | 533 | 54% | +39.2R | +0.073R | +0.25% | -32.6R |
| 2025-01 -> now | 4h, touches | 123 | 54% | -0.8R | -0.007R | +0.21% | -16.5R |
| 2025-01 -> now | 4h, breaks | 709 | 59% | +132.9R | +0.187R | +1.77% | -26.8R |
| 2025-01 -> now | 1h, touches | 55 | 51% | -3.7R | -0.067R | -0.09% | -8.2R |
| 2025-01 -> now | 1h, breaks | 578 | 59% | +117.7R | +0.204R | +1.95% | -21.4R |
| 2025-01 -> now | daily (live), touches | 238 | 45% | -37.8R | -0.159R | -0.19% | -47.8R |
| 2025-01 -> now | daily (live), breaks | 533 | 54% | +39.2R | +0.073R | +0.25% | -32.6R |
| 2026-09 -> now | daily (live) | 98 | 58% | +15.2R | +0.155R | +1.46% | -14.0R |
| 2026-09 -> now | daily+1h refresh | 96 | 58% | +15.9R | +0.166R | +1.46% | -13.3R |
| 2026-09 -> now | 4h | 114 | 61% | +24.3R | +0.213R | +1.57% | -14.1R |
| 2026-09 -> now | 1h | 87 | 63% | +21.6R | +0.249R | +2.04% | -5.1R |
| 2026-09 -> now | agree (daily and daily+1h) | 94 | 60% | +18.1R | +0.192R | +1.54% | -12.1R |
| 2026-09 -> now | all days (no filter) | 330 | 52% | -24.6R | -0.075R | +0.12% | -33.8R |
| 2026-09 -> now | daily (live), older 60% | 58 | 48% | -0.7R | -0.013R | +1.12% | -14.0R |
| 2026-09 -> now | daily (live), newest 40% | 40 | 72% | +16.0R | +0.399R | +1.95% | -3.2R |
| 2026-09 -> now | 4h, older 60% | 68 | 57% | +6.4R | +0.094R | +1.11% | -14.1R |
| 2026-09 -> now | 4h, newest 40% | 46 | 67% | +18.0R | +0.390R | +2.25% | -7.2R |
| 2026-09 -> now | 1h, older 60% | 52 | 62% | +13.1R | +0.253R | +2.49% | -5.1R |
| 2026-09 -> now | 1h, newest 40% | 35 | 66% | +8.5R | +0.242R | +1.37% | -4.5R |
| 2026-09 -> now | breaks, all days (no filter) | 120 | 58% | +18.8R | +0.156R | +1.26% | -13.8R |
| 2026-09 -> now | daily+1h refresh, touches | 14 | 57% | +1.8R | +0.131R | +0.33% | -4.9R |
| 2026-09 -> now | daily+1h refresh, breaks | 82 | 59% | +14.1R | +0.172R | +1.66% | -12.1R |
| 2026-09 -> now | 4h, touches | 24 | 62% | +4.9R | +0.205R | +0.66% | -5.2R |
| 2026-09 -> now | 4h, breaks | 90 | 61% | +19.4R | +0.216R | +1.82% | -12.8R |
| 2026-09 -> now | 1h, touches | 14 | 50% | -3.9R | -0.278R | -0.10% | -4.5R |
| 2026-09 -> now | 1h, breaks | 73 | 66% | +25.5R | +0.350R | +2.45% | -5.3R |
| 2026-09 -> now | daily (live), touches | 16 | 56% | +1.1R | +0.071R | +0.46% | -6.0R |
| 2026-09 -> now | daily (live), breaks | 82 | 59% | +14.1R | +0.172R | +1.66% | -12.1R |

By quarter, R/trade (trades), Jan 2025 -> now:

| Quarter | daily (live) | 4h | 1h |
|---|---|---|---|
| 2025Q1 | -0.31R (78) | +0.14R (83) | +0.14R (65) |
| 2025Q2 | +0.06R (101) | +0.10R (113) | +0.08R (96) |
| 2025Q3 | -0.01R (105) | +0.10R (109) | +0.03R (87) |
| 2025Q4 | -0.25R (120) | +0.18R (108) | +0.36R (84) |
| 2026Q1 | -0.06R (74) | +0.11R (95) | +0.06R (75) |
| 2026Q2 | +0.30R (130) | +0.24R (119) | +0.37R (70) |
| 2026Q3 | -0.04R (108) | +0.09R (128) | +0.13R (95) |
| 2026Q4 | +0.34R (55) | +0.36R (77) | +0.34R (61) |

Check: the live label matches the 4 Dec replay's with/not on 2899 of 2899 trades.
