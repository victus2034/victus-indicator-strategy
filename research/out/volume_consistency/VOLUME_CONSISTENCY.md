# CoinDCX / Delta volume consistency (M USDT a day, last 90 complete UTC days)

- Tier = highest of 100/50/25/10M where, on one venue: avg 7d, avg 30d, median 30d, median 90d all >= it, and >= 80% of the last 30 days and >= 70% of the last 90 days are >= it
- Pump/dump flags (Bitunix 1d, 90 days): a 40%+ day, a day >= 10x median value, listed < 90 days
- CoinDCX: 548 USDT futures; volume x close (median |log err| 0.04, 104 coins)
- Delta: 262 live perps; volume x close (median |log err| 0.04, 30 coins)
- Bitunix: 807 pairs

| Coin | Now | Tier M | Venue | Avg 7d | Avg 30d | Avg 90d | Med 30d | Med 90d | Min day 30d | Days >= tier 30d / 90d | DCX med30 | Delta med30 | Delta | Bitunix | Day max / spike / age | Flags |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BTC | LIVE | 100 | CoinDCX | 12997 | 13205 | 11797 | 12674 | 11663 | 2539 | 100% / 100% | 12674 | 1266 | yes | BTCUSDT | 7% / 2.1x / 400d | ok |
| ETH | LIVE | 100 | CoinDCX | 7066 | 8202 | 8289 | 7904 | 8397 | 1908 | 100% / 100% | 7904 | 637 | yes | ETHUSDT | 9% / 2.1x / 400d | ok |
| ZEC | LIVE | 100 | CoinDCX | 1429 | 1730 | 1939 | 1659 | 1810 | 801 | 100% / 100% | 1659 | 8 | yes | ZECUSDT | 20% / 9.9x / 400d | ok |
| SOL | LIVE | 100 | CoinDCX | 1391 | 1550 | 1756 | 1512 | 1702 | 488 | 100% / 100% | 1512 | 111 | yes | SOLUSDT | 11% / 2.0x / 400d | ok |
| XRP | LIVE | 100 | CoinDCX | 563 | 682 | 882 | 660 | 799 | 200 | 100% / 100% | 660 | 11 | yes | XRPUSDT | 11% / 2.5x / 400d | ok |
| HYPE | LIVE | 100 | CoinDCX | 516 | 644 | 653 | 637 | 621 | 224 | 100% / 100% | 637 | 1 | yes | HYPEUSDT | 11% / 4.8x / 400d | ok |
| NEAR | LIVE | 100 | CoinDCX | 315 | 383 | 555 | 345 | 453 | 152 | 100% / 100% | 345 | 0 | yes | NEARUSDT | 20% / 3.0x / 400d | ok |
| PEPE | LIVE | 100 | CoinDCX | 244 | 334 | 307 | 314 | 259 | 148 | 100% / 99% | 314 | 0 | yes | 1000PEPEUSDT | 19% / 5.1x / 400d | ok |
| DOGE | LIVE | 100 | CoinDCX | 238 | 292 | 404 | 289 | 343 | 118 | 100% / 100% | 289 | 2 | yes | DOGEUSDT | 14% / 4.4x / 400d | ok |
| BNB | LIVE | 100 | CoinDCX | 255 | 339 | 361 | 276 | 315 | 108 | 100% / 100% | 276 | 2 | yes | BNBUSDT | 9% / 4.4x / 400d | ok |
| UNI | LIVE | 100 | CoinDCX | 124 | 176 | 284 | 170 | 213 | 73 | 87% / 93% | 170 | 6 | yes | UNIUSDT | 18% / 5.3x / 400d | ok |
| ENA | LIVE | 100 | CoinDCX | 130 | 182 | 257 | 164 | 225 | 74 | 90% / 94% | 164 | 0 | yes | ENAUSDT | 21% / 2.9x / 400d | ok |
| SUI | LIVE | 100 | CoinDCX | 122 | 147 | 274 | 138 | 223 | 64 | 83% / 94% | 138 | 0 | yes | SUIUSDT | 18% / 4.3x / 400d | ok |
| AKE | - | 50 | CoinDCX | 100 | 244 | 190 | 133 | 89 | 52 | 100% / 72% | 133 | 21 | yes | AKEUSDT | 350% / 22.7x / 400d | day 350%, vol spike 23x |
| ADA | LIVE | 50 | CoinDCX | 116 | 130 | 176 | 127 | 158 | 48 | 97% / 99% | 127 | 0 | yes | ADAUSDT | 14% / 2.8x / 400d | ok |
| LINK | LIVE | 50 | CoinDCX | 102 | 119 | 154 | 110 | 126 | 63 | 100% / 100% | 110 | 1 | yes | LINKUSDT | 11% / 4.9x / 400d | ok |
| WLD | LIVE | 50 | CoinDCX | 84 | 111 | 209 | 102 | 174 | 44 | 97% / 99% | 102 | 0 | yes | WLDUSDT | 16% / 3.6x / 400d | ok |
| AAVE | LIVE | 50 | CoinDCX | 74 | 96 | 113 | 100 | 100 | 37 | 93% / 94% | 100 | 3 | yes | AAVEUSDT | 12% / 4.0x / 400d | ok |
| PUMP | - | 50 | CoinDCX | 71 | 97 | 184 | 96 | 152 | 31 | 97% / 99% | 96 | 0 | yes | - | - | no Bitunix |
| AVAX | LIVE | 50 | CoinDCX | 65 | 102 | 145 | 95 | 109 | 32 | 87% / 94% | 95 | 1 | yes | AVAXUSDT | 23% / 7.8x / 400d | ok |
| INJ | LIVE | 50 | CoinDCX | 66 | 87 | 84 | 81 | 75 | 33 | 90% / 78% | 81 | 0 | yes | INJUSDT | 19% / 4.3x / 400d | ok |
| TAO | LIVE | 50 | CoinDCX | 67 | 79 | 135 | 72 | 110 | 33 | 83% / 94% | 72 | 0 | yes | TAOUSDT | 22% / 3.1x / 400d | ok |
| TRUMP | - | 50 | CoinDCX | 87 | 93 | 107 | 66 | 86 | 24 | 83% / 87% | 66 | 0 | yes | TRUMPUSDT | 25% / 5.2x / 400d | ok |
| BTW | - | 25 | CoinDCX | 101 | 71 | 119 | 62 | 80 | 21 | 97% / 88% | 62 | 1 | yes | BTWUSDT | 45% / 9.1x / 174d | day 45% |
| FIL | LIVE | 25 | CoinDCX | 54 | 64 | 119 | 61 | 98 | 33 | 100% / 100% | 61 | 0 | yes | FILUSDT | 19% / 5.8x / 400d | ok |
| LIT | - | 25 | CoinDCX | 39 | 71 | 78 | 61 | 68 | 20 | 97% / 98% | 61 | 0 | yes | - | - | no Bitunix |
| BCH | - | 25 | CoinDCX | 51 | 64 | 105 | 60 | 74 | 33 | 100% / 100% | 60 | 1 | yes | BCHUSDT | 29% / 8.0x / 400d | ok |
| LTC | - | 25 | CoinDCX | 61 | 62 | 94 | 57 | 70 | 27 | 100% / 100% | 57 | 1 | yes | LTCUSDT | 16% / 12.6x / 400d | vol spike 13x |
| XMR | - | 25 | CoinDCX | 85 | 69 | 65 | 57 | 53 | 31 | 100% / 98% | 57 | 0 | yes | XMRUSDT | 13% / 6.5x / 400d | ok |
| ARB | LIVE | 25 | CoinDCX | 45 | 59 | 139 | 53 | 90 | 22 | 97% / 99% | 53 | 0 | yes | ARBUSDT | 34% / 9.5x / 400d | ok |
| QNT | - | 25 | CoinDCX | 35 | 47 | 179 | 45 | 51 | 17 | 93% / 71% | 45 | 0 | yes | QNTUSDT | 89% / 57.3x / 400d | day 89%, vol spike 57x |
| ONDO | - | 25 | CoinDCX | 32 | 49 | 107 | 44 | 72 | 22 | 87% / 96% | 44 | 0 | yes | ONDOUSDT | 27% / 9.9x / 400d | ok |
| ZRO | - | 25 | CoinDCX | 33 | 40 | 48 | 39 | 39 | 14 | 83% / 73% | 39 | 0 | yes | ZROUSDT | 18% / 4.8x / 400d | ok |
| TRX | - | 25 | CoinDCX | 37 | 55 | 49 | 39 | 39 | 22 | 90% / 90% | 39 | 0 | yes | TRXUSDT | 8% / 7.1x / 400d | ok |
| XLM | - | 25 | CoinDCX | 31 | 40 | 63 | 35 | 47 | 16 | 83% / 94% | 35 | 0 | yes | XLMUSDT | 10% / 6.8x / 400d | ok |
| DOT | - | 25 | CoinDCX | 32 | 36 | 60 | 32 | 53 | 18 | 87% / 96% | 32 | 0 | yes | DOTUSDT | 17% / 6.9x / 400d | ok |
| ASTER | - | 10 | CoinDCX | 25 | 59 | 63 | 37 | 45 | 16 | 100% / 100% | 37 | 0 | yes | ASTERUSDT | 29% / 7.3x / 400d | ok |
| VVV | - | 10 | CoinDCX | 71 | 43 | 52 | 35 | 35 | 11 | 100% / 99% | 35 | 1 | yes | VVVUSDT | 40% / 12.4x / 400d | vol spike 12x |
| PENGU | - | 10 | CoinDCX | 21 | 35 | 61 | 28 | 49 | 12 | 100% / 100% | 28 | 0 | yes | PENGUUSDT | 25% / 5.7x / 400d | ok |
| FET | - | 10 | CoinDCX | 36 | 31 | 49 | 28 | 43 | 11 | 100% / 100% | 28 | - | no | FETUSDT | 18% / 4.2x / 400d | ok |
| XPL | - | 10 | CoinDCX | 25 | 33 | 49 | 27 | 35 | 10 | 97% / 99% | 27 | 0 | yes | XPLUSDT | 23% / 9.3x / 400d | ok |
| APT | - | 10 | CoinDCX | 21 | 29 | 49 | 27 | 43 | 14 | 100% / 100% | 27 | 0 | yes | APTUSDT | 22% / 3.2x / 400d | ok |
| HBAR | - | 10 | CoinDCX | 21 | 28 | 55 | 25 | 34 | 13 | 100% / 100% | 25 | 0 | yes | HBARUSDT | 27% / 21.8x / 400d | vol spike 22x |
| WLFI | - | 10 | CoinDCX | 82 | 41 | 30 | 24 | 22 | 11 | 100% / 99% | 24 | 0 | yes | WLFIUSDT | 112% / 18.2x / 400d | day 112%, vol spike 18x |
| TIA | - | 10 | CoinDCX | 21 | 28 | 56 | 23 | 34 | 11 | 100% / 100% | 23 | 0 | yes | TIAUSDT | 27% / 14.3x / 400d | vol spike 14x |
| SHIB | - | 10 | CoinDCX | 22 | 25 | 34 | 23 | 31 | 11 | 100% / 100% | 23 | 0 | yes | 1000SHIBUSDT | 11% / 4.6x / 400d | ok |
| ETHFI | - | 10 | CoinDCX | 21 | 23 | 30 | 22 | 27 | 9 | 97% / 99% | 22 | 0 | yes | ETHFIUSDT | 16% / 6.9x / 400d | ok |
| OP | - | 10 | CoinDCX | 26 | 27 | 41 | 22 | 34 | 11 | 100% / 100% | 22 | 0 | yes | OPUSDT | 21% / 4.0x / 400d | ok |
| ICP | - | 10 | CoinDCX | 20 | 24 | 31 | 22 | 28 | 8 | 90% / 96% | 22 | - | no | ICPUSDT | 15% / 4.4x / 400d | ok |
| PONS | - | 10 | CoinDCX | 26 | 24 | 58 | 21 | 36 | 11 | 100% / 93% | 21 | - | no | PONSUSDT | 53% / 7.2x / 88d | day 53%, listed 88d |
| STRK | - | 10 | CoinDCX | 14 | 24 | 87 | 21 | 23 | 9 | 97% / 87% | 21 | 0 | yes | STRKUSDT | 53% / 67.3x / 400d | day 53%, vol spike 67x |
| DASH | - | 10 | CoinDCX | 15 | 21 | 63 | 19 | 34 | 9 | 97% / 99% | 19 | 0 | yes | DASHUSDT | 32% / 80.8x / 400d | vol spike 81x |
| CRV | - | 10 | CoinDCX | 18 | 20 | 33 | 17 | 28 | 10 | 100% / 100% | 17 | - | no | CRVUSDT | 14% / 5.9x / 400d | ok |
| FARTCOIN | - | 10 | CoinDCX | 15 | 19 | 27 | 17 | 24 | 6 | 83% / 94% | 17 | 0 | yes | FARTCOINUSDT | 18% / 3.2x / 400d | ok |
| AERO | - | 10 | CoinDCX | 13 | 18 | 26 | 17 | 23 | 7 | 90% / 92% | 17 | - | no | AEROUSDT | 22% / 3.1x / 400d | ok |
| USELESS | - | 10 | CoinDCX | 12 | 20 | 82 | 17 | 31 | 6 | 97% / 99% | 17 | - | no | USELESSUSDT | 68% / 22.8x / 400d | day 68%, vol spike 23x |
| ETC | - | 10 | CoinDCX | 17 | 18 | 30 | 16 | 21 | 8 | 87% / 96% | 16 | 0 | yes | ETCUSDT | 11% / 9.3x / 400d | ok |
| ATOM | - | 10 | CoinDCX | 17 | 15 | 24 | 15 | 19 | 7 | 90% / 96% | 15 | - | no | ATOMUSDT | 17% / 5.4x / 400d | ok |
| BONK | - | 10 | CoinDCX | 15 | 15 | 24 | 13 | 18 | 7 | 87% / 90% | 13 | 0 | yes | 1000BONKUSDT | 18% / 6.3x / 400d | ok |
