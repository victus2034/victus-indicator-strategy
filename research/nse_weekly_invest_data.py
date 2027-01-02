"""Daily candles for research/nse_weekly_invest.py (part `nse-weekly-invest`): Yahoo is not reachable from the sandbox.

Every stock that was in the Nifty 50 at any time since Jan 2021, plus the Nifty itself and an index fund (NIFTYBEES).
Prices as Yahoo gives them (splits adjusted, dividends not), the dividend paid that day and the dividend-adjusted close.
"""
import sys
from pathlib import Path

import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.nse_weekly_invest import OUT, all_symbols  # noqa: E402


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    missing = []
    for symbol in all_symbols() + ["^NSEI", "NIFTYBEES.NS"]:
        frame = None
        for _turn in range(3):
            try:
                frame = yf.Ticker(symbol).history(start="2005-01-01", interval="1d", auto_adjust=False, actions=True)
            except Exception as error:     # noqa: BLE001 - asked again
                print(symbol, str(error)[:120])
            if frame is not None and len(frame):
                break
        if frame is None or not len(frame):
            missing.append(symbol)
            continue
        frame.index = frame.index.strftime("%Y-%m-%d")
        frame.index.name = "date"
        keep = [c for c in ("Open", "High", "Low", "Close", "Adj Close", "Volume", "Dividends", "Stock Splits") if c in frame]
        frame[keep].round(4).to_csv(OUT / f"{symbol.replace('^', '_')}.csv.gz")
        print(f"{symbol}: {len(frame)} days, {frame.index[0]} - {frame.index[-1]}")
    print("missing:", missing)


if __name__ == "__main__":
    main()
