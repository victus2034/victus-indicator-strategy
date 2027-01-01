"""Research only (lakky, 2026-12-31): candles for the day-fib touch strategy (research/nifty_day_fib.py).

Nifty 50 and the 10 biggest NSE stocks (nse_config.NSE_MARKET_CAP_RANK). Yahoo keeps 5m / 15m for 60 days and 1m
for 30 (7 days a request). Saved as CSV, times in IST.
"""
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fib_trendline_data as fdata  # noqa: E402
import nse_config  # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "nifty_day_fib"
SYMBOLS = ["^NSEI"] + list(nse_config.NSE_MARKET_CAP_RANK)[:10]
OUT.mkdir(parents=True, exist_ok=True)


def save(symbol, tf, rows):
    name = "nifty" if symbol == "^NSEI" else symbol.removesuffix(".NS")
    if not rows:                              # Yahoo lost SUNPHARMA 5m on 31 Dec: keep the copy we have
        print(name, tf, "NOTHING CAME, old file kept")
        return
    with open(OUT / f"{name}_{tf}.csv", "w") as f:
        f.write("ts,ist,o,h,l,c\n")
        for c in rows:
            f.write(f"{int(c[0])},{datetime.fromtimestamp(c[0], fdata.IST):%Y-%m-%d %H:%M},"
                    + ",".join(f"{x:.2f}" for x in c[1:5]) + "\n")
    print(name, tf, len(rows))


for tf in ("5m", "15m"):
    got = fdata.nse_download(SYMBOLS, tf)
    for s in SYMBOLS:
        save(s, tf, got.get(s, []))
got = fdata.nse_download(SYMBOLS, "1d", period="2y")         # for the daily trend filters
for s in SYMBOLS:
    save(s, "1d", got.get(s, []))
end = pd.Timestamp.now(tz="UTC").ceil("D")
one = {s: {} for s in SYMBOLS}
for n in range(5):
    a, b = end - pd.Timedelta(days=min(29, 7 * (n + 1))), end - pd.Timedelta(days=7 * n)
    raw = yf.download(" ".join(SYMBOLS), interval="1m", start=a.to_pydatetime(), end=b.to_pydatetime(),
                      auto_adjust=False, progress=False, group_by="ticker")
    for s in SYMBOLS:
        for c in fdata._frame_to_candles(raw[s]):
            one[s][int(c[0])] = c
for s in SYMBOLS:
    save(s, "1m", [one[s][t] for t in sorted(one[s])])
