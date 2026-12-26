"""The 1D crypto fib / trendline alerts of 1 Jan 2020 to 31 Mar 2023 (lakky, 2026-12-26: "increase the size from
3years to 6 years start from 2020 jan").

They are the journal's test years: every setting was picked on alerts from Apr 2023 on, so only these say what a
strategy makes on dates it has not seen. The journal reads them in Signals > Realistic and nowhere else.

Same replay, stops and scoring as fibtl_rebuild.py; the candles are Binance's public spot archive (its S3 bucket),
because Bitunix starts in Apr 2022 and CoinDCX in 2023. Differences from the later files: 1D only, spot prices, coins
from the day Binance listed them (XAU and XAG are not there). Trades are graded through 31 Dec 2023.

Today's watchlist did not exist in 2020, so --faded replays 75 coins that were among the most traded of 2020-23 and
are not on it: if only today's coins made money, picking the coins afterwards would be the reason. Report only.

    PYTHONPATH=research python research/fibtl_rebuild_2020.py [--faded] [--limit 3]
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import fib_trendline_backtest as fbt  # noqa: E402
import fibtl_rebuild as fr  # noqa: E402
import tl_broken_alert_backtest as tlb  # noqa: E402
from fib_trendline_data import CRYPTO, IST  # noqa: E402

BASE = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
NAME = "fibtl_rebuild_2020"
SINCE, UNTIL, LAST_MONTH = "2020-01-01", "2023-04-01", "2023-12"
SECONDS = {"1d": 86400, "4h": 4 * 3600}
FADED = """
EOS LUNA MATIC FTM VET GMT XTZ GALA YFI SAND SXP ZIL ALGO THETA NEO APE SUSHI ONT CHZ IOST ONE DASH OMG AXS CAKE
ROSE FTT MANA EGLD QTUM DYDX GRT BTT KAVA RUNE WAVES IOTA YFII BAT HBAR ICX BAND REEF 1INCH COMP ENJ CELR SRM LRC
XVS RVN REN GAL ALICE COTI KSM WIN CHR SLP HOT SNX LUNC ENS BAKE JASMY TLM ALPHA KNC OGN CELO DENT TFUEL ZRX RSR
C98
""".split()


def binance_name(base):
    """1000PEPE is 1,000 PEPE on Binance spot: the pair, and what its prices are multiplied by."""
    found = re.fullmatch(r"1000([A-Z]+)", base)
    return (found.group(1) + "USDT", 1000) if found else (base + "USDT", 1)


def fetch(url, tries=4):
    for attempt in range(tries):
        try:
            return urllib.request.urlopen(url, timeout=60).read()
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == tries - 1:
                raise
        except OSError:
            if attempt == tries - 1:
                raise
        time.sleep(2 ** attempt)


def parse(text, times, step):
    """Binance's CSV -> [open time (s), open, high, low, close]. Times are ms, us since 2025."""
    out = []
    for row in csv.reader(io.StringIO(text)):
        if not row or not row[0].isdigit():
            continue
        ts = int(row[0]) // (1_000_000 if int(row[0]) > 1e14 else 1000)
        o, h, lo, c = (float(x) * times for x in row[1:5])
        if ts % step == 0 and min(o, h, lo, c) > 0:
            out.append([ts, o, max(o, h, lo, c), min(o, h, lo, c), c])
    return out


def candles(base, res):
    pair, times = binance_name(base)
    prefix = f"data/spot/monthly/klines/{pair}/{res}/"
    listing = fetch(f"{BASE}?prefix={prefix}&max-keys=1000").decode()
    keys = [k for k, month in re.findall(r"<Key>([^<]+-(\d{4}-\d{2})\.zip)</Key>", listing) if month <= LAST_MONTH]
    rows = {}
    for key in keys:
        with zipfile.ZipFile(io.BytesIO(fetch(f"{BASE}/{key}"))) as archive:
            for row in parse(archive.read(archive.namelist()[0]).decode(), times, SECONDS[res]):
                rows[row[0]] = row
    return [rows[t] for t in sorted(rows)]


def one(base, since, until):
    """One coin's alerts; None when Binance had no candles of it before `until`."""
    daily = candles(base, "1d")
    if not daily or daily[0][0] >= until:
        return None
    evals = [c for c in candles(base, "4h") if c[0] >= since - 3 * 86400]
    if not evals:
        return None
    symbol, now = base + "USD", evals[-1][0] + SECONDS["4h"]
    got = fbt.replay(CRYPTO, symbol, "1d", daily, evals, now)
    got += tlb.breaks(CRYPTO, symbol, "1d", daily, evals, now, since, fr.BREAK_RULE)
    got = [t for t in got if t["kind"] in ("fib", "trendline", "break") and since <= t["alert_ts"] < until]
    return got, {(CRYPTO, symbol, "4h"): ([c[0] for c in evals], [c[1] for c in evals])}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--faded", action="store_true", help="the 75 faded coins instead of the watchlist")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    name = NAME + ("_faded" if args.faded else "")
    since, until = (int(pd.Timestamp(d, tz=IST).timestamp()) for d in (SINCE, UNTIL))
    fbt.TIMEFRAMES, fbt.FIB_LEVELS, fbt.EARLY_BAND = ["1d"], config.FIB_ALERT_LEVELS, True
    bases = FADED if args.faded else [s[:-3] for s in config.WATCHLIST if s not in config.COMMODITY_SYMBOLS]

    recs, results, coins = [], {}, 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        for base, done in zip(bases, pool.map(lambda b: one(b, since, until), bases[: args.limit or None])):
            if done is None:
                print(f"{base}: not on Binance before {UNTIL}")
                continue
            coins += 1
            more, scored = fr.records(*done)
            recs += more
            results.update(scored)
            print(f"{base}: {len(more)} alerts")

    fr.OUT.mkdir(parents=True, exist_ok=True)
    with (fr.OUT / f"{name}_records.jsonl").open("w", encoding="utf-8") as fh:
        for rec in sorted(recs, key=lambda r: r["sent_ts"]):
            fh.write(json.dumps(rec, sort_keys=True, default=str) + "\n")
    (fr.OUT / f"{name}_results.json").write_text(json.dumps(results, sort_keys=True, default=str), encoding="utf-8")
    built = pd.Timestamp.now(tz="UTC").floor("s").isoformat()
    meta = {"since": pd.Timestamp(since, unit="s", tz="UTC").isoformat(),
            "until": pd.Timestamp(until, unit="s", tz="UTC").isoformat(),
            "cutoff": built, "built_at": built, "rows": len(recs), "coins": coins, "source": "Binance spot"}
    (fr.OUT / f"{name}_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    text = [f"# 1D crypto fib + trendline alerts, {SINCE} to {UNTIL}: {coins} "
            + ("faded coins" if args.faded else "of today's coins"), "",
            "Binance spot candles, today's rules, net after fees. Fills within 15 min of US CPI / PPI / FOMC left out.",
            "", *fr.summary(recs, results), ""]
    (fr.OUT / f"SUMMARY_{name}.md").write_text("\n".join(text), encoding="utf-8")
    print("\n".join(text))


if __name__ == "__main__":
    main()
