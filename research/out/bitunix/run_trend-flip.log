# BTC 4h trend flips against an open with-trend trade

Trades: the 1D TL with-trend setup as live since PR 121 (top 30, touch + break, BTC 4h trend with the trade at the
alert, journal exits: 1.5R + Trail TP 0.5R / 0.5R behind, SL shift +1R -> +0.5R), from research/out/tl_with_trend
(replay of 2026-12-04; fills within 15 min of US CPI / PPI / FOMC left out there), cut to PR 120's limit of 5 new
trades a side per UTC day and one trade per coin at a time. Each trade is walked again on Bitunix 15m candles; at
every 4h close the BTC 4h trend (EMA20, ATR14, 5-candle slope, 0.75 ATR, closed candles only) is read and:
  none      today: nothing happens
  close     opposite trend (a buy on bear / a sell on bull): out at market (the next 15m open)
  close-any trend no longer with the trade (sideways too): out at market
  be        opposite trend: stop to entry (0R) if the trade is up, else out at market
  be-profit opposite trend: stop to entry if the trade is up, else nothing
  tight     opposite trend: stop to 0.5R behind the price then (never lower than it is)

## 2025-01 -> now

648 trades (104 skipped by the 5 a side a day cap), 0 failed to load; re-walk with no rule = stored result on 647 of 647 closed trades; 140 trades met an opposite flip while open.

| Rule | Closed | Won | Total R | R/trade | %/trade | Max DD |
|---|---|---|---|---|---|---|
| none | 648 | 58% | +92.5R | +0.143R | +0.88% | -21.4R |
| close | 648 | 52% | +52.9R | +0.082R | +0.46% | -22.5R |
| close-any | 648 | 46% | +38.3R | +0.059R | +0.25% | -19.0R |
| be | 648 | 50% | +60.7R | +0.094R | +0.56% | -22.7R |
| be-profit | 648 | 57% | +95.4R | +0.147R | +0.92% | -19.4R |
| tight | 648 | 57% | +90.9R | +0.140R | +0.81% | -19.6R |

Trades a flip touched (close rule), no rule vs close:
```
2025-02-25 05:30 ETHUSD       BR    short none SL shift  +0.49R  close +0.92R  be SL shift +0.49R
2025-02-25 05:30 1000PEPEUSD  BR    short none SL shift  +0.49R  close +0.01R  be flip BE -0.01R
2025-02-25 05:30 DOGEUSD      BR    short none Trail TP  +1.49R  close -0.02R  be flip exit -0.02R
2025-02-25 05:30 LINKUSD      BR    short none SL        -1.01R  close -0.01R  be flip exit -0.01R
2025-03-03 05:30 ADAUSD       BR    long  none SL        -1.00R  close -0.71R  be flip exit -0.71R
2025-04-03 04:45 AAVEUSD      touch long  none SL        -1.01R  close +0.04R  be flip BE -0.04R
2025-04-07 05:30 ETHUSD       BR    short none SL        -1.01R  close -0.40R  be flip exit -0.40R
2025-04-07 05:30 DOGEUSD      BR    short none SL        -1.01R  close -0.57R  be flip exit -0.57R
2025-05-11 05:30 LINKUSD      BR    long  none SL        -1.02R  close -0.88R  be flip exit -0.88R
2025-05-11 05:30 OPUSD        BR    long  none SL        -1.01R  close -0.98R  be flip exit -0.98R
2025-05-23 05:30 ZECUSD       BR    long  none SL shift  +0.49R  close -0.35R  be flip exit -0.35R
2025-05-23 05:30 WLDUSD       BR    long  none SL        -1.01R  close -0.50R  be flip exit -0.50R
2025-05-24 05:30 XRPUSD       BR    short none SL shift  +0.48R  close -0.41R  be flip exit -0.41R
2025-05-31 05:30 NEARUSD      BR    short none Trail TP  +1.49R  close -0.42R  be flip exit -0.42R
2025-05-31 05:30 ARBUSD       BR    short none SL        -1.01R  close -0.56R  be flip exit -0.56R
2025-05-31 05:30 ETCUSD       BR    short none SL        -1.02R  close -0.62R  be flip exit -0.62R
2025-06-06 05:30 BNBUSD       BR    short none SL        -1.03R  close -0.61R  be flip exit -0.61R
2025-06-11 05:30 ETHUSD       BR    long  none SL        -1.03R  close -0.66R  be flip exit -0.66R
2025-06-11 05:30 UNIUSD       BR    long  none SL        -1.01R  close -0.49R  be flip exit -0.49R
2025-06-13 05:30 TRXUSD       BR    short none SL        -1.05R  close -0.12R  be flip exit -0.12R
2025-06-18 05:30 BTCUSD       BR    short none Trail TP  +1.44R  close -0.70R  be flip exit -0.70R
2025-06-18 05:30 1000PEPEUSD  BR    short none SL shift  +0.47R  close -0.59R  be flip exit -0.59R
2025-06-18 05:30 LINKUSD      BR    short none SL shift  +0.47R  close -0.29R  be flip exit -0.29R
2025-06-20 21:15 ONDOUSD      touch long  none SL        -1.04R  close -0.16R  be flip exit -0.16R
2025-07-02 08:45 TRXUSD       touch short none SL        -1.04R  close +0.04R  be flip BE -0.09R
2025-07-03 05:30 SUIUSD       BR    long  none Trail TP  +1.48R  close -0.31R  be flip exit -0.31R
2025-07-03 05:30 FILUSD       BR    long  none Trail TP  +1.48R  close -0.80R  be flip exit -0.80R
2025-07-04 05:30 ETCUSD       BR    long  none Trail TP  +1.48R  close -0.82R  be flip exit -0.82R
2025-07-11 05:30 INJUSD       BR    long  none Trail TP  +1.48R  close +0.42R  be Trail TP +1.48R
2025-07-11 05:30 ARBUSD       BR    long  none Trail TP  +1.49R  close +0.41R  be Trail TP +1.49R
2025-07-15 05:30 SUIUSD       BR    long  none SL shift  +0.49R  close +0.16R  be flip BE -0.01R
2025-08-02 05:30 ETHFIUSD     BR    short none SL        -1.01R  close -0.71R  be flip exit -0.71R
2025-08-14 05:30 ARBUSD       BR    long  none SL        -1.01R  close -0.59R  be flip exit -0.59R
2025-08-23 05:30 AVAXUSD      BR    long  none SL        -1.01R  close +0.20R  be flip BE -0.01R
2025-08-23 05:30 AAVEUSD      BR    long  none SL        -1.01R  close +0.16R  be flip BE -0.01R
2025-08-26 05:30 DOGEUSD      BR    short none SL        -1.01R  close -0.66R  be flip exit -0.66R
2025-08-26 05:30 UNIUSD       BR    short none Trail TP  +1.49R  close -0.29R  be flip exit -0.29R
2025-08-26 05:30 INJUSD       BR    short none SL        -1.01R  close -0.57R  be flip exit -0.57R
2025-08-26 05:30 FILUSD       BR    short none SL        -1.01R  close -0.60R  be flip exit -0.60R
2025-08-26 05:30 TAOUSD       BR    short none SL        -1.01R  close -0.39R  be flip exit -0.39R
2025-09-23 05:30 AAVEUSD      BR    short none SL        -1.02R  close -0.22R  be flip exit -0.22R
2025-09-23 05:30 TRUMPUSD     BR    short none Trail TP  +1.49R  close +0.02R  be flip BE -0.01R
2025-09-26 05:30 BTCUSD       BR    short none SL        -1.03R  close -0.77R  be flip exit -0.77R
2025-09-26 05:30 SOLUSD       BR    short none SL        -1.01R  close -0.97R  be flip exit -0.97R
2025-09-26 05:30 FILUSD       BR    short none SL        -1.03R  close -0.91R  be flip exit -0.91R
2025-10-03 05:30 TRXUSD       BR    long  none SL        -1.05R  close -0.59R  be flip exit -0.59R
2025-10-03 05:30 ETHFIUSD     BR    long  none SL        -1.01R  close +0.10R  be flip BE -0.01R
2025-10-11 05:30 ETHUSD       BR    short none SL shift  +0.49R  close -0.39R  be flip exit -0.39R
2025-10-11 05:30 SOLUSD       BR    short none SL shift  +0.49R  close -0.11R  be flip exit -0.11R
2025-10-11 05:30 HYPEUSD      BR    short none SL        -1.01R  close -0.09R  be flip exit -0.09R
2025-10-11 05:30 NEARUSD      BR    short none SL shift  +0.49R  close +0.15R  be flip BE -0.01R
2025-10-11 05:30 1000PEPEUSD  BR    short none SL shift  +0.50R  close -0.19R  be flip exit -0.19R
2025-10-19 16:45 ENAUSD       touch short none SL shift  +0.46R  close +0.27R  be SL shift +0.46R
2025-10-31 05:30 ADAUSD       BR    short none Trail TP  +1.48R  close -0.35R  be flip exit -0.35R
2025-11-04 05:30 AVAXUSD      BR    short none Trail TP  +1.49R  close -0.58R  be flip exit -0.58R
2025-11-04 05:30 ONDOUSD      BR    short none SL        -1.01R  close -0.76R  be flip exit -0.76R
2025-11-05 05:30 BTCUSD       BR    short none SL        -1.03R  close -0.68R  be flip exit -0.68R
2025-11-11 05:30 XRPUSD       BR    long  none SL        -1.02R  close -0.86R  be flip exit -0.86R
2025-11-11 05:30 UNIUSD       BR    long  none SL        -1.00R  close -0.40R  be flip exit -0.40R
2025-11-11 05:30 TRUMPUSD     BR    long  none SL        -1.01R  close -0.85R  be flip exit -0.85R
2025-11-22 05:30 TRXUSD       BR    short none Trail TP  +1.41R  close -0.05R  be flip BE -0.09R
2025-12-03 05:30 INJUSD       BR    long  none SL        -1.01R  close -0.27R  be flip exit -0.27R
2025-12-10 05:30 ETHUSD       BR    long  none SL        -1.02R  close -0.63R  be flip exit -0.63R
2025-12-18 05:30 OPUSD        BR    short none SL shift  +0.48R  close -0.08R  be flip exit -0.08R
2025-12-22 05:30 TRXUSD       BR    long  none SL        -1.06R  close -0.75R  be flip exit -0.75R
2026-01-03 05:30 DOGEUSD      BR    long  none SL        -1.01R  close +0.30R  be flip BE -0.01R
2026-01-06 05:30 XRPUSD       BR    long  none SL        -1.01R  close -0.61R  be flip exit -0.61R
2026-01-14 05:30 AAVEUSD      BR    long  none SL        -1.02R  close -0.72R  be flip exit -0.72R
2026-01-21 05:30 BTCUSD       BR    short none Trail TP  +1.47R  close -0.42R  be flip exit -0.42R
2026-01-21 05:30 ETHUSD       BR    short none Trail TP  +1.99R  close -0.42R  be flip exit -0.42R
2026-01-21 05:30 AAVEUSD      BR    short none Trail TP  +1.48R  close -0.92R  be flip exit -0.92R
2026-01-26 05:30 LINKUSD      BR    short none Trail TP  +1.48R  close -0.78R  be flip exit -0.78R
2026-02-06 05:30 1000PEPEUSD  BR    short none SL        -1.01R  close -0.45R  be flip exit -0.45R
2026-02-06 05:30 BNBUSD       BR    short none SL        -1.01R  close -0.13R  be flip exit -0.13R
2026-02-06 05:30 DOGEUSD      BR    short none SL        -1.01R  close -0.54R  be flip exit -0.54R
2026-02-06 05:30 ADAUSD       BR    short none SL        -1.01R  close -0.68R  be flip exit -0.68R
2026-02-06 05:30 LINKUSD      BR    short none SL        -1.01R  close -0.64R  be flip exit -0.64R
2026-02-14 05:30 ONDOUSD      BR    long  none SL        -1.03R  close +0.09R  be flip BE -0.03R
2026-02-26 05:30 NEARUSD      BR    long  none SL shift  +0.49R  close -0.42R  be flip exit -0.42R
2026-02-26 05:30 UNIUSD       BR    long  none SL        -1.01R  close -0.45R  be flip exit -0.45R
2026-03-24 05:30 SOLUSD       BR    long  none SL        -1.02R  close -0.77R  be flip exit -0.77R
2026-03-28 05:30 BTCUSD       BR    short none SL        -1.04R  close -0.81R  be flip exit -0.81R
2026-03-28 05:30 ETHFIUSD     BR    short none SL shift  +0.49R  close -0.31R  be flip exit -0.31R
2026-04-08 05:30 BTCUSD       BR    long  none SL shift  +0.47R  close -0.37R  be flip exit -0.37R
2026-04-08 05:30 AVAXUSD      BR    long  none SL shift  +0.48R  close -0.90R  be flip exit -0.90R
2026-04-08 05:30 PENGUUSD     BR    long  none Trail TP  +1.48R  close -0.65R  be flip exit -0.65R
2026-04-11 05:30 HYPEUSD      BR    long  none Trail TP  +1.47R  close -0.39R  be flip exit -0.39R
2026-04-14 05:30 SOLUSD       BR    long  none SL        -1.02R  close -0.64R  be flip exit -0.64R
2026-04-13 14:15 TRXUSD       touch short none SL        -1.03R  close -0.06R  be flip BE -0.08R
2026-04-29 05:30 HYPEUSD      BR    short none SL        -1.04R  close -0.39R  be flip exit -0.39R
2026-05-04 05:30 TRXUSD       BR    long  none Trail TP  +1.45R  close +1.00R  be Trail TP +1.45R
2026-05-06 05:30 ADAUSD       BR    long  none Trail TP  +1.47R  close -0.04R  be flip exit -0.04R
2026-05-07 05:30 SOLUSD       BR    long  none Trail TP  +1.46R  close -0.37R  be flip exit -0.37R
2026-05-07 05:30 ENAUSD       BR    long  none Trail TP  +1.49R  close -0.14R  be flip exit -0.14R
2026-05-07 05:30 FILUSD       BR    long  none SL shift  +0.49R  close -0.17R  be flip exit -0.17R
2026-05-07 05:30 TAOUSD       BR    long  none SL shift  +0.48R  close -0.42R  be flip exit -0.42R
2026-05-07 05:30 OPUSD        BR    long  none Trail TP  +1.49R  close +0.46R  be Trail TP +1.49R
2026-05-17 05:30 ETHFIUSD     BR    short none Trail TP  +1.48R  close -0.13R  be flip exit -0.13R
2026-06-06 05:30 ASTERUSD     BR    short none SL        -1.02R  close -0.37R  be flip exit -0.37R
2026-06-26 05:30 1000PEPEUSD  BR    short none SL        -1.02R  close -0.22R  be flip exit -0.22R
2026-07-01 05:30 TRXUSD       BR    short none SL        -1.07R  close -0.27R  be flip exit -0.27R
2026-07-01 19:30 SOLUSD       touch short none SL        -1.02R  close -0.50R  be flip exit -0.50R
2026-07-04 05:30 1000PEPEUSD  BR    long  none SL shift  +0.49R  close -0.61R  be flip exit -0.61R
2026-07-11 05:30 ENAUSD       BR    long  none SL shift  +0.48R  close -0.65R  be flip exit -0.65R
2026-07-14 05:30 HYPEUSD      BR    short none SL        -1.02R  close -0.48R  be flip exit -0.48R
2026-07-14 05:30 TAOUSD       BR    short none SL shift  +0.47R  close -0.36R  be flip exit -0.36R
2026-07-16 05:30 ONDOUSD      BR    long  none SL shift  +0.49R  close +0.04R  be flip BE -0.01R
2026-07-22 11:45 ETCUSD       touch long  none SL        -1.09R  close -0.49R  be flip exit -0.49R
2026-07-25 05:30 ADAUSD       BR    short none Trail TP  +1.45R  close -0.49R  be flip exit -0.49R
2026-07-25 21:45 TRXUSD       touch short none Trail TP  +0.88R  close -0.14R  be Trail TP +0.88R
2026-07-27 05:30 AAVEUSD      BR    long  none SL        -1.01R  close -0.38R  be flip exit -0.38R
2026-07-28 05:30 XRPUSD       BR    short none SL shift  +0.47R  close -0.31R  be flip exit -0.31R
2026-07-28 05:30 FILUSD       BR    short none Trail TP  +1.48R  close -0.41R  be flip exit -0.41R
2026-08-04 20:00 ETHFIUSD     touch long  none Trail TP  +1.92R  close +0.64R  be Trail TP +1.92R
2026-08-13 05:30 ARBUSD       BR    short none SL        -1.02R  close -0.23R  be flip exit -0.23R
2026-08-15 05:30 UNIUSD       BR    short none SL        -1.02R  close -0.36R  be flip exit -0.36R
2026-08-20 05:30 ETHUSD       BR    long  none SL shift  +0.49R  close +0.53R  be SL shift +0.49R
2026-08-22 05:30 ZECUSD       BR    long  none Trail TP  +1.49R  close +0.37R  be Trail TP +1.49R
2026-08-22 05:30 1000PEPEUSD  BR    long  none SL        -1.01R  close -0.50R  be flip exit -0.50R
2026-08-22 05:30 DOGEUSD      BR    long  none SL        -1.01R  close -0.63R  be flip exit -0.63R
2026-09-02 05:30 TRXUSD       BR    short none SL        -1.04R  close -0.97R  be flip exit -0.97R
2026-09-07 05:30 LINKUSD      BR    long  none SL        -1.01R  close -0.32R  be flip exit -0.32R
2026-09-07 05:30 ONDOUSD      BR    long  none SL        -1.03R  close -0.57R  be flip exit -0.57R
2026-09-19 05:30 SOLUSD       BR    long  none SL shift  +0.49R  close +0.04R  be SL shift +0.49R
2026-09-20 05:30 ENAUSD       BR    long  none Trail TP  +1.49R  close -0.01R  be flip exit -0.01R
2026-09-22 05:30 BTCUSD       BR    long  none SL        -1.02R  close -0.60R  be flip exit -0.60R
2026-09-22 05:30 1000PEPEUSD  BR    long  none SL        -1.01R  close -0.64R  be flip exit -0.64R
2026-09-22 05:30 DOGEUSD      BR    long  none SL        -1.01R  close -0.58R  be flip exit -0.58R
2026-09-22 05:30 TAOUSD       BR    long  none SL        -1.01R  close -0.66R  be flip exit -0.66R
2026-09-23 05:30 PENGUUSD     BR    long  none SL        -1.01R  close -0.26R  be flip exit -0.26R
2026-10-09 05:30 SOLUSD       BR    short none SL shift  +0.48R  close -0.38R  be flip exit -0.38R
2026-10-09 05:30 DOGEUSD      BR    short none SL shift  +0.48R  close -0.66R  be flip exit -0.66R
2026-10-23 05:30 ADAUSD       BR    short none SL shift  +0.48R  close +0.36R  be SL shift +0.48R
2026-10-23 05:30 FILUSD       BR    short none Trail TP  +1.48R  close +0.85R  be Trail TP +1.48R
2026-10-23 05:30 OPUSD        BR    short none Trail TP  +1.49R  close +0.40R  be Trail TP +1.49R
2026-10-29 07:45 AVAXUSD      touch long  none SL shift  +0.40R  close +0.08R  be SL shift +0.40R
2026-10-30 05:30 BNBUSD       BR    short none Trail TP  +1.49R  close -0.09R  be flip exit -0.09R
2026-10-30 05:30 ENAUSD       BR    short none Trail TP  +1.49R  close -0.24R  be flip exit -0.24R
2026-10-30 05:30 WLDUSD       BR    short none Trail TP  +1.49R  close -0.10R  be flip exit -0.10R
2026-10-30 05:30 ADAUSD       BR    short none SL shift  +0.48R  close -0.09R  be flip exit -0.09R
```

## 2026-09 -> now

87 trades (19 skipped by the 5 a side a day cap), 0 failed to load; re-walk with no rule = stored result on 86 of 86 closed trades; 19 trades met an opposite flip while open.

| Rule | Closed | Won | Total R | R/trade | %/trade | Max DD |
|---|---|---|---|---|---|---|
| none | 87 | 62% | +20.3R | +0.233R | +2.08% | -11.3R |
| close | 87 | 54% | +11.9R | +0.137R | +0.89% | -13.4R |
| close-any | 87 | 37% | -2.3R | -0.027R | -0.23% | -17.9R |
| be | 87 | 54% | +14.5R | +0.167R | +1.14% | -11.3R |
| be-profit | 87 | 62% | +20.3R | +0.233R | +2.08% | -11.3R |
| tight | 87 | 61% | +19.7R | +0.226R | +2.04% | -11.0R |

Trades a flip touched (close rule), no rule vs close:
```
2026-09-02 05:30 TRXUSD       BR    short none SL        -1.04R  close -0.97R  be flip exit -0.97R
2026-09-07 05:30 LINKUSD      BR    long  none SL        -1.01R  close -0.32R  be flip exit -0.32R
2026-09-07 05:30 ONDOUSD      BR    long  none SL        -1.03R  close -0.57R  be flip exit -0.57R
2026-09-19 05:30 SOLUSD       BR    long  none SL shift  +0.49R  close +0.04R  be SL shift +0.49R
2026-09-20 05:30 ENAUSD       BR    long  none Trail TP  +1.49R  close -0.01R  be flip exit -0.01R
2026-09-22 05:30 BTCUSD       BR    long  none SL        -1.02R  close -0.60R  be flip exit -0.60R
2026-09-22 05:30 1000PEPEUSD  BR    long  none SL        -1.01R  close -0.64R  be flip exit -0.64R
2026-09-22 05:30 DOGEUSD      BR    long  none SL        -1.01R  close -0.58R  be flip exit -0.58R
2026-09-23 05:30 PENGUUSD     BR    long  none SL        -1.01R  close -0.26R  be flip exit -0.26R
2026-10-09 05:30 SOLUSD       BR    short none SL shift  +0.48R  close -0.38R  be flip exit -0.38R
2026-10-09 05:30 DOGEUSD      BR    short none SL shift  +0.48R  close -0.66R  be flip exit -0.66R
2026-10-23 05:30 ADAUSD       BR    short none SL shift  +0.48R  close +0.36R  be SL shift +0.48R
2026-10-23 05:30 FILUSD       BR    short none Trail TP  +1.48R  close +0.85R  be Trail TP +1.48R
2026-10-23 05:30 OPUSD        BR    short none Trail TP  +1.49R  close +0.40R  be Trail TP +1.49R
2026-10-29 07:45 AVAXUSD      touch long  none SL shift  +0.40R  close +0.08R  be SL shift +0.40R
2026-10-30 05:30 BNBUSD       BR    short none Trail TP  +1.49R  close -0.09R  be flip exit -0.09R
2026-10-30 05:30 ENAUSD       BR    short none Trail TP  +1.49R  close -0.24R  be flip exit -0.24R
2026-10-30 05:30 WLDUSD       BR    short none Trail TP  +1.49R  close -0.10R  be flip exit -0.10R
2026-10-30 05:30 ADAUSD       BR    short none SL shift  +0.48R  close -0.09R  be flip exit -0.09R
```

