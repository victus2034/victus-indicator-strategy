"""Rank every Nifty 500 company by market cap for nse_config.NSE_MARKET_CAP_RANK (part `nse-rank`).

The list of 10 Sep 2026 stopped at SBI Life: the index file is alphabetical by company name, the fetch gave out
part way, and nothing said so. TCS, SBIN, TITAN, SUNPHARMA ... had no rank, sorted last and were never scanned
(found 2026-12-24). So this one asks again for whatever is missing and fails when a company still has no cap.

Writes research/out/nse_rank/rank.csv in rank order, with price and shares to check the cap by hand.
"""
import csv
import sys
import time
from io import StringIO
from pathlib import Path

import pandas as pd
import requests
from yfinance.data import YfData

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nse_config import NSE_INDEX_CSV_URL  # noqa: E402

# niftyindices.com refuses some GitHub runners (403); NSE's archive serves the same file.
SOURCES = [NSE_INDEX_CSV_URL, "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"]
OUT = Path(__file__).resolve().parent / "out" / "nse_rank" / "rank.csv"
ROUNDS = 3
# Yahoo has no share count for these two (listed 2026): shares from their listing, x its price. Both are far under rank 300.
SHARES = {"BHARATCOAL.NS": 4_657_000_000, "CMPDI.NS": 714_000_000}
# Not on Yahoo at all, so it could not be scanned either: ranked last.
NOT_ON_YAHOO = {"BAGMANE.NS"}
QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote"


def constituents():
    for url in SOURCES:
        try:
            response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
            response.raise_for_status()
            rows = pd.read_csv(StringIO(response.text)).dropna(subset=["Symbol"])
            print(f"{len(rows)} companies from {url}")
            return rows
        except Exception as error:     # noqa: BLE001 - the next source is asked
            print(f"{url}: {str(error)[:120]}")
    sys.exit("no source gave the Nifty 500 list")


def quotes(symbols):
    """Yahoo's quotes, 50 symbols a request, asked again for whatever did not come back with a cap."""
    got = {}
    for turn in range(ROUNDS):
        left = [s for s in symbols if not got.get(s, {}).get("marketCap")]
        if not left:
            break
        if turn:
            print(f"{len(left)} without a cap, asking again: {left[:8]}")
            time.sleep(5 * turn)
        for i in range(0, len(left), 50):
            try:
                answer = YfData().get(QUOTE_URL, params={"symbols": ",".join(left[i:i + 50])}, timeout=20)
                answer.raise_for_status()
                got.update({q["symbol"]: q for q in answer.json()["quoteResponse"]["result"]})
            except Exception as error:     # noqa: BLE001 - asked again next round
                print(f"quotes {i}: {str(error)[:120]}")
    return got


def main():
    rows = constituents()
    names = {f"{str(r['Symbol']).strip().upper()}.NS": str(r["Company Name"]).strip() for _, r in rows.iterrows()}
    names = {s: n for s, n in names.items() if not s.startswith("DUMMY")}      # index placeholders for demergers
    got = quotes(list(names))
    cap = {s: got.get(s, {}).get("marketCap")
           or round(SHARES.get(s, 0) * (got.get(s, {}).get("regularMarketPrice") or 0)) for s in names}
    order = sorted(names, key=lambda s: -cap[s])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["symbol", "company", "cap", "price", "shares"])
        for s in order:
            q = got.get(s, {})
            writer.writerow([s, names[s], cap[s], q.get("regularMarketPrice"), q.get("sharesOutstanding")])
    missing = [s for s in names if not cap[s] and s not in NOT_ON_YAHOO]
    print(f"{len(names)} companies, missing: {missing}")
    if len(names) < 490 or missing:
        sys.exit("the ranking is not complete - do not use it")


if __name__ == "__main__":
    main()
