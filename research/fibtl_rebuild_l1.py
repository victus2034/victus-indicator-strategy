"""L1 fib alerts for the journal's backtest, under today's rules (lakky, 2026-12-30: "when i switch to l4 or l1 it
shows no data").

The scanner has sent no L1 alert since 2026-11-10 (lakky: "ignore l1 and include l2-l4", config.FIB_ALERT_LEVELS), so
the rebuilt histories (fibtl_rebuild.py) hold none and the journal had nothing to show for L1. This replays only them:
every L1 alert the scanner would have sent with L1 on, by the very same replay, stops and scoring. It is one replay of
each fib from its birth, so a fib that turned at L1 and never came to L2 is in it too; working L1 out from the L2 - L4
alerts would leave those out, and they are L1's winners.

Backtest only. Nothing here turns L1 alerts on: config.FIB_ALERT_LEVELS is not touched, and neither the scanner nor the
live bot reads these files. The journal reads them apart from the other histories, when L1 is picked in Signals.

  - 1 Jan 2020 to 31 Mar 2023: crypto 1D on Binance spot (the journal's test years, fibtl_rebuild_2020.py)
  - from 1 Apr 2023: crypto 4H to 1M on Bitunix; from 1 Jan 2025: NSE 4H to 1M on Yahoo (as the other histories)

Writes OUT/fibtl_rebuild_l1_records.jsonl, _results.json, _meta.json (the shapes of fibtl_rebuild.py) and
SUMMARY_fibtl_rebuild_l1.md. Part fibtl-rebuild-l1; "-apply" also puts the three files on scanner-runtime-state.

    PYTHONPATH=research python research/fibtl_rebuild_l1.py --state /tmp/rt
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import fib_trendline_backtest as fbt  # noqa: E402
import fibtl_rebuild as fr  # noqa: E402
import fibtl_rebuild_2020 as y20  # noqa: E402
import tl_broken_alert_backtest as tlb  # noqa: E402
from fib_trendline_data import CRYPTO, IST, NSE  # noqa: E402

NAME = "fibtl_rebuild_l1"
SINCE = {CRYPTO: "2023-04-01", NSE: "2025-01-01"}      # where the journal's other histories start


def ts(day):
    return int(pd.Timestamp(day, tz=IST).timestamp())


def iso(t):
    return pd.Timestamp(t, unit="s", tz="UTC").isoformat()


@contextmanager
def only_l1():
    """The replay with L1 as the one fib level, and without trendlines and their breaks (they are in the other files)."""
    was = fbt.TIMEFRAMES, fbt.FIB_LEVELS, fbt.EARLY_BAND, fbt.build_trendlines, tlb.breaks
    fbt.TIMEFRAMES, fbt.EARLY_BAND = fr.TIMEFRAMES, True
    fbt.FIB_LEVELS = {tf: ("L1",) for tf in fr.TIMEFRAMES}
    fbt.build_trendlines = lambda *a, **k: []
    tlb.breaks = lambda *a, **k: []
    try:
        yield
    finally:
        fbt.TIMEFRAMES, fbt.FIB_LEVELS, fbt.EARLY_BAND, fbt.build_trendlines, tlb.breaks = was


def years_2020(limit):
    """The 1D crypto L1 alerts of the journal's test years: (records, results)."""
    since, until = ts(y20.SINCE), ts(y20.UNTIL)
    bases = [s[:-3] for s in config.WATCHLIST if s not in config.COMMODITY_SYMBOLS][: limit or None]
    recs, results = [], {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for base, done in zip(bases, pool.map(lambda b: y20.one(b, since, until), bases)):
            if done is None:
                continue
            more, scored = fr.records(*done)
            recs += more
            results.update(scored)
            print(f"2020-23 {base}: {len(more)} alerts")
    return recs, results


def live_check(state, recs):
    """How many of the L1 alerts really sent (21 Oct to 11 Nov 2026) the replay sends too: same level, within 3 days."""
    path = Path(state) / "fib_trendline_alert_records.jsonl"
    if not state or not path.exists():
        return []
    replay = {}
    for r in recs:
        replay.setdefault(r["key"], []).append(r["sent_ts"])
    hit, total = Counter(), Counter()
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("kind") != "fib" or not str(r.get("key", "")).endswith("|L1"):
            continue
        group = f"{r['market']} {r['tf']}"
        total[group] += 1
        hit[group] += any(abs(float(r["sent_ts"]) - x) <= 3 * 86400 for x in replay.get(r["key"], []))
    return ["", "Check: the L1 alerts really sent, 20 Oct to 11 Nov 2026, that the replay sends too (same fib and level, "
            "within 3 days): " + ", ".join(f"{g} {hit[g]}/{total[g]}" for g in sorted(total))]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", default="", help="a copy of scanner-runtime-state, for the check against real alerts")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--only-2020", action="store_true", help="the 2020-23 part alone (Binance only)")
    args = parser.parse_args()
    now = int(time.time())
    with only_l1():
        recs, results = years_2020(args.limit)
        covered = {}
        if not args.only_2020:
            got, opens, covered, _ = fr.replay_all(ts(SINCE[CRYPTO]), now, args.limit)
            more, scored = fr.records([t for t in got if t["alert_ts"] >= ts(SINCE[t["market"]])], opens)
            recs += more
            results.update(scored)
    assert all(r["kind"] == "fib" and r["level"] == "L1" for r in recs)

    fr.OUT.mkdir(parents=True, exist_ok=True)
    with (fr.OUT / f"{NAME}_records.jsonl").open("w", encoding="utf-8") as fh:
        for r in sorted(recs, key=lambda r: r["sent_ts"]):
            fh.write(json.dumps(r, sort_keys=True, default=str) + "\n")
    (fr.OUT / f"{NAME}_results.json").write_text(json.dumps(results, sort_keys=True, default=str), encoding="utf-8")
    meta = {"since": iso(ts(y20.SINCE)), "cutoff": iso(now), "built_at": iso(now),
            "closed": {k: iso(v) for k, v in sorted(covered.items()) if not k.endswith("|br")},
            "rows": len(recs), "levels": ["L1"]}
    (fr.OUT / f"{NAME}_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")

    split = ts(y20.UNTIL)
    text = ["# L1 fib alerts, replayed for the journal's backtest (the scanner sends none)", "",
            "Today's rules with L1 on, each L1 on its own stop, 2R + BE, net after fees. Fills within 15 min of US CPI / "
            "PPI / FOMC and open trades are not counted.", "",
            f"## 1D crypto, {y20.SINCE} to {y20.UNTIL} (Binance spot)", "",
            *fr.summary([r for r in recs if r["sent_ts"] < split], results), "",
            f"## Crypto from {SINCE[CRYPTO]} (Bitunix), NSE from {SINCE[NSE]} (Yahoo)", "",
            *fr.summary([r for r in recs if r["sent_ts"] >= split], results), *live_check(args.state, recs), ""]
    (fr.OUT / f"SUMMARY_{NAME}.md").write_text("\n".join(text), encoding="utf-8")
    print("\n".join(text))


if __name__ == "__main__":
    main()
