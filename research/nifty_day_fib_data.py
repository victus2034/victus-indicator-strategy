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
