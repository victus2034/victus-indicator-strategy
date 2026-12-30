"""Research only (lakky, 2026-12-31): Nifty 50 candles for the day-fib touch strategy (research/nifty_day_fib.py).

Yahoo keeps 5m / 15m for 60 days and 1h for ~700. Saved as CSV, times in IST.
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fib_trendline_data as fdata  # noqa: E402

fdata.YF_INTERVAL.setdefault("15m", "15m")
fdata.YF_PERIOD.setdefault("15m", "60d")
OUT = Path(__file__).resolve().parent / "out" / "nifty_day_fib"
OUT.mkdir(parents=True, exist_ok=True)
for tf in ("5m", "15m", "1h"):
    rows = fdata.nse_download(["^NSEI"], tf).get("^NSEI", [])
    with open(OUT / f"nifty_{tf}.csv", "w") as f:
        f.write("ts,ist,o,h,l,c\n")
        for c in rows:
            f.write(f"{int(c[0])},{datetime.fromtimestamp(c[0], fdata.IST):%Y-%m-%d %H:%M},"
                    + ",".join(f"{x:.2f}" for x in c[1:5]) + "\n")
    print(tf, len(rows), rows[:1], rows[-1:])

# 1m: 30 days back at most, 7 days a request. Settles which of SL / TP came first inside a 5m candle.
import pandas as pd  # noqa: E402
import yfinance as yf  # noqa: E402

seen, end = {}, pd.Timestamp.now(tz="UTC").ceil("D")
for n in range(5):
    a, b = end - pd.Timedelta(days=min(29, 7 * (n + 1))), end - pd.Timedelta(days=7 * n)
    raw = yf.download("^NSEI", interval="1m", start=a.to_pydatetime(), end=b.to_pydatetime(), auto_adjust=False,
                      progress=False, group_by="ticker")
    raw = raw["^NSEI"] if isinstance(raw.columns, pd.MultiIndex) else raw
    for c in fdata._frame_to_candles(raw):
        seen[int(c[0])] = c
with open(OUT / "nifty_1m.csv", "w") as f:
    f.write("ts,ist,o,h,l,c\n")
    for ts in sorted(seen):
        f.write(f"{ts},{datetime.fromtimestamp(ts, fdata.IST):%Y-%m-%d %H:%M}," + ",".join(f"{x:.2f}" for x in seen[ts][1:5]) + "\n")
print("1m", len(seen))
