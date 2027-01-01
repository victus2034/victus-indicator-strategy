"""Research only (lakky, 2026-12-31, "i dont have paid plan"): the day-fib strategy on real Nifty 1m candles, 3 Apr 2017 on.

Candles: github.com/technovusin/nifty50-historical-data (MIT, public), cloned next to this repo and not copied in here:
    git clone --depth 1 https://github.com/technovusin/nifty50-historical-data
    python research/nifty_day_fib_10y.py PATH/nifty50-historical-data
15m candles are built from the 1m ones. Checked against Yahoo's in `check`. The 60 days every setting was looked at on
start 2026-10-01; everything before is unseen.
"""
import csv
import glob
import sys
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nifty_day_fib_backtest as bt  # noqa: E402
import nifty_day_fib_close as nc  # noqa: E402
import nifty_day_fib_stocks as sx  # noqa: E402

SEEN = "2026-10-01"


def minutes(root):
    days = {}
    for f in sorted(glob.glob(f"{root}/1min/*/*.csv")):
        for r in csv.DictReader(open(f)):
            t = r["Timestamp"]
            if "09:15" <= t[11:16] < "15:30":
                days.setdefault(t[:10], {})[t[11:16]] = [t[11:16]] + [float(r[k]) for k in ("Open", "High", "Low", "Close")]
    return OrderedDict((d, [days[d][t] for t in sorted(days[d])]) for d in sorted(days))


def grouped(days, size):
    out = OrderedDict()
    for d, bars in days.items():
        g = OrderedDict()
        for t, o, h, l, c in bars:
            m = (nc.mins(t) - 555) // size * size + 555
            k = f"{m // 60:02d}:{m % 60:02d}"
            x = g.setdefault(k, [k, o, h, l, c])
            x[2], x[3], x[4] = max(x[2], h), min(x[3], l), c
        out[d] = list(g.values())
    return out


def check(b15):
    n = far = 0
    gap = []
    for d, bars in bt.D.items():
        mine = {x[0]: x for x in b15.get(d, [])}
        for x in bars:
            if x[0] in mine:
                g = max(abs(a - b) for a, b in zip(x[1:], mine[x[0]][1:]))
                n, far = n + 1, far + (g > 3)
                gap.append(g)
    print(f"15m candles both have since {next(iter(bt.D))}: {n}, off by over 3 points: {far}, median gap {sorted(gap)[len(gap) // 2]:.2f}")


def emas(b15, *spans):
    """EMA of the 15m closes after each candle, and of the daily closes after each day."""
    e15, eday, a, b = {}, {}, {}, {}
    for d, bars in b15.items():
        for x in bars:
            for s in spans:
                a[s] = x[4] if s not in a else a[s] + 2 / (s + 1) * (x[4] - a[s])
            e15[d, x[0]] = dict(a)
        for s in spans:
            b[s] = bars[-1][4] if s not in b else b[s] + 2 / (s + 1) * (bars[-1][4] - b[s])
        eday[d] = dict(b, c=bars[-1][4])
    return e15, eday


def job(a):
    kind, way, stop, tp = a
    if kind == "touch":
        return a, bt.backtest(way, stop, tp, fine=WALK, b15s=B15)
    return a, nc.closes(way, stop, tp, WALK, B15, bt.COST, kind == "colour")


def line(tr):
    return nc.line(tr) + (f" {sum(t['net'] for t in tr):+8.0f}" if tr else "")


if __name__ == "__main__":
    ONE = minutes(sys.argv[1])
    B15 = grouped(ONE, 15)
    WALK = bt.walked(ONE)
    print(len(ONE), "days", next(iter(ONE)), "to", next(reversed(ONE)), "| short days", sum(len(x) < 370 for x in ONE.values()))
    check(B15)
    e15, eday = emas(B15, 20, 50)
    order = list(B15)
    before = dict(zip(order[1:], order))
    jobs = [(k, w, s, tp) for k in ("touch", "close", "colour") for s in ("next", "wick", "start") for w in (1, 2) for tp in (1, 1.5, 2)
            if not (k == "touch" and s == "wick")]
    with ProcessPoolExecutor(4) as ex:
        got = dict(ex.map(job, jobs))
    print("\nn, won, R before costs, R after costs, points after costs: BEFORE 1 Oct 2026 (unseen) | since")
    for a, tr in got.items():
        old = [t for t in tr if t["day"] < SEEN]
        print(f"{a[0]:6s} way {a[1]} SL {a[2]:5s} {a[3]}R ", line(old), "|", line([t for t in tr if t["day"] >= SEEN]), "| 90% before costs", sx.luck(old, 300))
    for a in (("touch", 1, "next", 1.5), ("touch", 2, "next", 1.5), ("close", 1, "next", 2), ("close", 2, "next", 2), ("close", 2, "start", 2)):
        tr = got[a]
        print("\n", a, "by year")
        for y in range(2017, 2027):
            print("  ", y, line([t for t in tr if t["day"][:4] == str(y)]))
        print("   levels", [(k, nc.line([t for t in tr if t["level"] == k])) for k in (1, 2, 3, 4)])
    print("\nEMA20 against EMA50 at the fill, unseen days: 15m chart with / against, daily chart with / against")
    for a, tr in got.items():
        if a[0] == "colour" or a[3] == 1 or a[2] == "wick":
            continue
        cut = [[], [], [], []]
        for t in tr:
            d, m = t["day"], (nc.mins(t["fill"]) - 555) // 15 * 15 + 540
            if d >= SEEN or d not in before:
                continue
            e, s = e15.get((d, f"{m // 60:02d}:{m % 60:02d}")), t["side"] == "buy"
            if e:
                cut[0 if (e[20] > e[50]) == s else 1].append(t)
            cut[2 if (eday[before[d]][20] > eday[before[d]][50]) == s else 3].append(t)
        print(a, " / ".join(nc.line(x) for x in cut))
