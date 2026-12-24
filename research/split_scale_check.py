"""BOSCHLTD's split of 23 Dec 2026: 8 impossible 4H alerts (lakky, 2026-12-24: fix them).

1. Reads Yahoo for the whole NSE watchlist like the live scan and names every stock whose raw 1h candles are off its
   daily chart, and every one the live scan would hold now (fib_trendline_data.split_gap).
2. Takes the 8 alerts out of the records, results and scanner state in --state. Only --apply writes, with a copy of
   what it took out. Workflow parts split-clean (dry run) / split-clean-apply.
"""
import argparse
import json
import pathlib
import sys
import time
from datetime import datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import fib_trendline_data as ftd  # noqa: E402
import nse_scanner  # noqa: E402

SYMBOL, TF, DAY = "BOSCHLTD.NS", "4h", "2026-12-23"
OUT = pathlib.Path("research/out/split")


def ist(ts):
    return datetime.fromtimestamp(ts, ftd.IST)


def is_wrong(record):
    return (record.get("symbol"), record.get("tf"), record.get("kind")) == (SYMBOL, TF, "trendline") \
        and ist(record["sent_ts"]).date().isoformat() == DAY


def clean(state_dir, apply):
    records = state_dir / "fib_trendline_alert_records.jsonl"
    lines = records.read_text(encoding="utf-8").splitlines()
    keep, gone = [], []
    for line in lines:
        try:
            wrong = is_wrong(json.loads(line))
        except (ValueError, KeyError, TypeError, AttributeError):
            wrong = False                      # an unreadable line is not ours to touch
        (gone if wrong else keep).append(line)
    ids = {json.loads(line)["id"] for line in gone}
    results_file, state_file = state_dir / "fib_trendline_results.json", state_dir / "fib_trendline_state.json"
    results, state = (json.loads(p.read_text(encoding="utf-8")) for p in (results_file, state_file))
    old_results = {k: results.pop(k) for k in ids if k in results}
    mine = [k for k in state if f"|{SYMBOL}|{TF}|" in k and k.startswith(("tl|", "tlbreak|"))]
    reached = state.get("__reached__") or {}
    marks = [k for k in reached if f"|{SYMBOL}|{TF}|" in k and k.startswith("tl|")]
    print(f"records {len(lines)} -> {len(keep)} ({len(gone)} out), results out {len(old_results)}, "
          f"state keys out {len(mine)} + {len(marks)} reached")
    for line in gone:
        r = json.loads(line)
        print(" ", ist(r["sent_ts"]).strftime("%d %b %H:%M"), r["price"], r["plan"]["entry"], r["plan"]["sl"])
    if not apply or not gone:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "removed.json").write_text(json.dumps({"records": [json.loads(x) for x in gone], "results": old_results},
                                                 indent=1), encoding="utf-8")
    for k in mine:
        del state[k]
    for k in marks:
        del reached[k]
    records.write_text("\n".join(keep) + "\n", encoding="utf-8")
    results_file.write_text(json.dumps(results, indent=1, sort_keys=True), encoding="utf-8")
    state_file.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")


def feed():
    symbols = nse_scanner.load_watchlist()
    hourly, daily = ftd.nse_download(symbols, "1h"), ftd.nse_download(symbols, "1d")
    off = 0
    for s in symbols:
        raw = hourly.get(s, [])
        moved = [(a[0], a[4], b[4]) for a, b in zip(raw, ftd.on_daily_scale(raw, daily.get(s, [])))
                 if abs(b[4] / a[4] - 1) > 0.05]
        if moved:
            off += 1
            print(f"  {s}: {len(moved)} 1h candles off the daily chart, {ist(moved[0][0]):%d %b %Y} - "
                  f"{ist(moved[-1][0]):%d %b %Y}, e.g. {moved[-1][1]:g} -> {moved[-1][2]:g}")
    print(f"{len(symbols)} stocks, 1h for {len(hourly)}, daily for {len(daily)}; {off} with 1h candles off the daily chart")
    charts = ftd.nse_charts(symbols, ["4h", "1d", "1w", "1M"])            # prints each stock it holds
    print("stocks with no 4H chart after the check:", [s for s in symbols if not charts[s]["4h"]])
    for c in charts[SYMBOL]["4h"][-8:]:
        print(" ", SYMBOL, ist(c[0]).strftime("%d %b %H:%M"), c[1:])
    for s in symbols:                                                    # every overnight jump left in the 4H charts
        for a, b in zip(charts[s]["4h"], charts[s]["4h"][1:]):
            if not 0.75 < b[1] / a[4] < 1.33:
                print("  jump left:", s, ist(b[0]).strftime("%d %b %Y"), a[4], "->", b[1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=pathlib.Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--no-feed", action="store_true")
    args = parser.parse_args()
    started = time.time()
    clean(args.state, args.apply)
    if not args.no_feed:
        feed()
    print(f"{time.time() - started:.0f}s")
