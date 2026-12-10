# Candle sources compared - 45 coins, built 2026-12-10 05:03 UTC

Each candle vs the median of the other sources at the same time. Bad wick = a high/low past every other
source by more than max(0.3%, half the candle's range). Per 1,000 candles. Read only.

## 1d (since 1 Jan 2025)

| Source | coins | candles | bad wicks /1000 | flat /1000 | missing % | close off median % | close off p99 % |
|---|---|---|---|---|---|---|---|
| coindcx | 45 | 29978 | 0.13 | 0.00 | 0.72 | 0.0151 | 0.096 |
| bitunix | 45 | 30118 | 0.00 | 0.00 | 0.00 | 0.0151 | 0.102 |
| binance | 0 | 0 | - | - | - | - | HTTP 451 {
  "code": 0,
  "msg": "Service unavailable from a restricted location according to 'b. El |
| okx | 44 | 28986 | 0.14 | 0.00 | 5.14 | 0.0270 | 0.118 |
| bybit | 0 | 0 | - | - | - | - | HTTP 403 {
    error:The Amazon CloudFront distribution is configured to block access from your coun |
| delta | 41 | 26791 | 0.11 | 0.00 | 6.41 | 0.1314 | 1.138 |

Coins with the most bad wicks:

- TRX okx: 4 (2026-11-22 00:00 +0.93%, 2026-10-15 00:00 -0.84%, 2025-07-08 00:00 +0.64%)
- ZRO coindcx: 1 (2025-07-24 00:00 -9.71%)
- XRP delta: 1 (2026-04-24 00:00 +1.93%)
- VVV coindcx: 1 (2025-04-16 00:00 +3.82%)
- TRX coindcx: 1 (2025-05-10 00:00 -3.4%)
- LINK delta: 1 (2025-07-21 00:00 +4.7%)
- BNB delta: 1 (2025-08-06 00:00 +9.48%)
- ASTER coindcx: 1 (2026-05-29 00:00 +2.93%)

## 15m (last 30 days)

| Source | coins | candles | bad wicks /1000 | flat /1000 | missing % | close off median % | close off p99 % |
|---|---|---|---|---|---|---|---|
| coindcx | 45 | 129600 | 0.05 | 0.00 | 0.00 | 0.0169 | 0.058 |
| bitunix | 45 | 129600 | 0.07 | 0.00 | 0.00 | 0.0161 | 0.064 |
| binance | 0 | 0 | - | - | - | - | HTTP 451 {
  "code": 0,
  "msg": "Service unavailable from a restricted location according to 'b. El |
| okx | 44 | 126720 | 0.23 | 0.00 | 0.00 | 0.0185 | 0.069 |
| bybit | 0 | 0 | - | - | - | - | HTTP 403 {
    error:The Amazon CloudFront distribution is configured to block access from your coun |
| delta | 41 | 118025 | 32.60 | 328.37 | 0.05 | 0.1405 | 1.020 |

Coins with the most bad wicks:

- 1000BONK delta: 473 (2026-12-04 23:15 -4.09%, 2026-11-29 22:45 +3.39%, 2026-11-29 22:30 +3.25%)
- APT delta: 324 (2026-12-04 23:30 -7.19%, 2026-12-04 23:15 -5.8%, 2026-11-24 23:45 +2.77%)
- OP delta: 317 (2026-12-03 22:30 -2.69%, 2026-12-03 22:15 -2.36%, 2026-12-03 22:45 -2.29%)
- ASTER delta: 312 (2026-11-30 10:00 +2.29%, 2026-12-10 01:45 +1.76%, 2026-11-30 09:45 +1.69%)
- JUP delta: 291 (2026-12-04 23:15 -5.62%, 2026-12-03 22:15 -4.28%, 2026-11-15 02:15 -3.57%)
- TIA delta: 258 (2026-12-09 23:45 -3.35%, 2026-12-10 00:00 -3.0%, 2026-11-20 22:45 -2.82%)
- XLM delta: 222 (2026-12-05 21:00 -1.69%, 2026-11-29 23:45 -1.5%, 2026-12-01 22:45 +1.27%)
- 1000SHIB delta: 201 (2026-12-05 21:15 -2.04%, 2026-11-20 23:00 -1.89%, 2026-12-05 20:30 -1.52%)
- WLD delta: 159 (2026-12-03 22:30 -2.71%, 2026-12-03 22:15 -2.46%, 2026-12-05 18:30 +2.39%)
- ARB delta: 158 (2026-12-06 02:15 +2.0%, 2026-12-05 21:45 -1.87%, 2026-12-05 22:00 -1.83%)
- ONDO delta: 151 (2026-12-03 21:30 -4.1%, 2026-12-03 21:15 -2.43%, 2026-12-03 21:00 -2.05%)
- ETC delta: 138 (2026-12-09 20:45 -1.47%, 2026-11-17 00:45 +1.4%, 2026-11-17 01:00 +1.2%)
- ZRO delta: 132 (2026-12-05 01:30 +5.72%, 2026-12-05 23:30 +4.2%, 2026-12-05 01:15 +4.0%)
- TAO delta: 105 (2026-11-12 00:45 -1.56%, 2026-11-12 00:30 -1.4%, 2026-11-11 23:45 -0.92%)
- ETHFI delta: 105 (2026-11-27 21:45 -1.73%, 2026-12-09 21:45 -1.62%, 2026-12-03 21:45 +1.44%)

## Can the journal (a web page) read it?

- coindcx: 200 ACAO=None
- bitunix: 200 ACAO=None
- binance: 451 ACAO=None
- okx: 200 ACAO=https://example.github.io
- bybit: 403 ACAO=None
- delta: 200 ACAO=*
