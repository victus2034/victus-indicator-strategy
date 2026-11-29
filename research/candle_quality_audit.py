"""Research only: messy-candle check for the coin list (lakky, 2026-11-29).

"Also filter out those stocks where candles are formed unnecessary"

Reads research/out/volume_consistency/volume_consistency.json (part vol-consistency)
and, for every live coin and every tier >= 10M candidate with a Bitunix perp, the
last 90 complete days of Bitunix 4h and 1d candles (the alert feed). Per timeframe:
  wicky  % candles whose body is under 20% of the range (doji / all-wick candles)
  body   median body / range
  flat   % candles with no range or no volume, or a range under 20% of the median
  gap    % candles opening more than 0.3% away from the previous close
  spike  % candles with a range over 3x the median range
Live coins are the yardstick: a candidate is MESSY on a metric when it is worse than
the worst live coin on 4h or 1d. Posts nothing, touches no state.
"""
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bitunix_data                                         # noqa: E402

DAY = 86400
SRC = Path(__file__).resolve().parent / "out" / "volume_consistency" / "volume_consistency.json"
OUT = Path(__file__).resolve().parent / "out" / "candle_quality"
METRICS = ("wicky", "flat", "gap", "spike")           # higher = messier


def quality(rows):
    rows = [r for r in rows if r[2] > 0 and r[3] > 0]
    if len(rows) < 20:
        return None
    rng = [r[2] - r[3] for r in rows]
    med = statistics.median(rng) or 1e-12
    body = [abs(r[4] - r[1]) / g if g > 0 else 0 for r, g in zip(rows, rng)]
    n = len(rows)
    gaps = sum(1 for a, b in zip(rows, rows[1:]) if a[4] > 0 and abs(b[1] / a[4] - 1) > 0.003)
    return {"n": n,
            "wicky": 100 * sum(1 for b in body if b < 0.2) / n,
            "body": 100 * statistics.median(body),
            "flat": 100 * sum(1 for r, g in zip(rows, rng) if g <= 0 or r[5] <= 0 or g < 0.2 * med) / n,
            "gap": 100 * gaps / max(1, n - 1),
            "spike": 100 * sum(1 for g in rng if g > 3 * med) / n}


def main():
    coins = [r for r in json.loads(SRC.read_text())
             if r["bitunix"] and (r["live"] or r["best"]["tier"] >= 10)]
    end = int(time.time()) // DAY * DAY
    res = []
    for r in coins:
        q = {}
        for tf in ("4h", "1d"):
            try:
                q[tf] = quality(bitunix_data.klines(r["bitunix"], tf, end - 90 * DAY, end))
            except Exception as exc:
                q[tf] = None
                print("fetch failed", r["base"], tf, exc)
        res.append({"base": r["base"], "live": r["live"], "tier": r["best"]["tier"],
                    "med30": r["best"]["med30"] / 1e6, "pump": r["flags"], **q})
    live = [x for x in res if x["live"]]
    worst = {tf: {m: max(x[tf][m] for x in live if x[tf]) for m in METRICS} for tf in ("4h", "1d")}
    for x in res:
        why = []
        for tf in ("4h", "1d"):
            if not x[tf]:
                why.append(f"{tf} no data")
                continue
            why += [f"{tf} {m} {x[tf][m]:.1f}%" for m in METRICS if x[tf][m] > worst[tf][m] + 1e-9]
        x["messy"] = why
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "candle_quality.json").write_text(json.dumps({"worst_live": worst, "coins": res}, indent=1))

    def cell(q):
        return " | ".join(f"{q[m]:.1f}" for m in ("wicky", "body", "flat", "gap", "spike")) if q else "- | - | - | - | -"

    lines = ["# Candle quality, Bitunix 4h / 1d, last 90 days (% of candles)", "",
             "- wicky: body < 20% of range; body: median body/range; flat: no range/volume or range < 20% of median;",
             "  gap: open > 0.3% from previous close; spike: range > 3x median",
             "- MESSY = worse than the worst live coin on that metric",
             "- Worst live 4h: " + ", ".join(f"{m} {v:.1f}" for m, v in worst["4h"].items()),
             "- Worst live 1d: " + ", ".join(f"{m} {v:.1f}" for m, v in worst["1d"].items()), "",
             "| Coin | Now | Tier | Med30 M | 4h wicky | 4h body | 4h flat | 4h gap | 4h spike | "
             "1d wicky | 1d body | 1d flat | 1d gap | 1d spike | Pump flags | Messy |",
             "|" + "---|" * 16]
    for x in sorted(res, key=lambda x: (not x["live"], -x["tier"], -x["med30"])):
        lines.append(f"| {x['base']} | {'LIVE' if x['live'] else '-'} | {x['tier']} | {x['med30']:.0f} | "
                     f"{cell(x['4h'])} | {cell(x['1d'])} | {', '.join(x['pump']) or 'ok'} | "
                     f"{', '.join(x['messy']) or 'clean'} |")
    text = "\n".join(lines)
    (OUT / "CANDLE_QUALITY.md").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
