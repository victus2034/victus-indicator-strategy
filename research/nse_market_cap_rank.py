"""Rank every Nifty 500 company by market cap for nse_config.NSE_MARKET_CAP_RANK (part `nse-rank`).

The list of 10 Sep 2026 stopped at SBI Life: the index file is alphabetical by company name, the fetch gave out
part way, and nothing said so. TCS, SBIN, TITAN, SUNPHARMA ... had no rank, sorted last and were never scanned
(found 2026-12-24). So this one asks again for whatever is missing, reads the cap a second way (Yahoo's quote,
beside shares x price), and fails when a company still has none.

Writes research/out/nse_rank/rank.csv: symbol, company, cap (INR), cap2 (second source), in rank order.
"""
import csv
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nse_config import NSE_INDEX_CSV_URL  # noqa: E402

# niftyindices.com refuses some GitHub runners (403); NSE's archive serves the same file.
SOURCES = [NSE_INDEX_CSV_URL, "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"]
OUT = Path(__file__).resolve().parent / "out" / "nse_rank" / "rank.csv"
ROUNDS = 5


def constituents():
    for url in SOURCES:
        try:
            response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
            response.raise_for_status()
            rows = pd.read_csv(StringIO(response.text)).dropna(subset=["Symbol"])
            print(f"{len(rows)} companies from {url}")
            return rows
        except Exception as error:     # noqa: BLE001 - the next source is asked
            print(f"{url}: {str(error)[:120]}")
    sys.exit("no source gave the Nifty 500 list")


def number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def ask(symbols, read, what):
    def one(symbol):
        try:
            return number(read(yf.Ticker(symbol)))
        except Exception as error:     # noqa: BLE001 - asked again next round
            print(f"{what} {symbol}: {str(error)[:80]}")
            return None

    got = {}
    for turn in range(ROUNDS):
        left = [s for s in symbols if s not in got]
        if not left:
            break
        if turn:
            print(f"{what}: {len(left)} missing, asking again")
            time.sleep(30 * turn)
        with ThreadPoolExecutor(4) as pool:
            got.update((s, cap) for s, cap in zip(left, pool.map(one, left)) if cap)
    return got


def main():
    rows = constituents()
    names = {f"{str(r['Symbol']).strip().upper()}.NS": str(r["Company Name"]).strip() for _, r in rows.iterrows()}
    names = {s: n for s, n in names.items() if not s.startswith("DUMMY")}      # index placeholders for demergers
    caps = ask(names, lambda t: t.fast_info["marketCap"], "shares x price")
    second = ask(names, lambda t: t.info.get("marketCap"), "quote")
    order = sorted(names, key=lambda s: -(caps.get(s) or second.get(s) or 0))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["symbol", "company", "cap", "cap2"])
        for s in order:
            writer.writerow([s, names[s], round(caps.get(s) or 0), round(second.get(s) or 0)])
    missing = [s for s in names if s not in caps and s not in second]
    print(f"{len(names)} companies, {len(caps)} / {len(second)} caps, missing: {missing}")
    if len(names) < 490 or missing:
        sys.exit("the ranking is not complete - do not use it")


if __name__ == "__main__":
    main()
