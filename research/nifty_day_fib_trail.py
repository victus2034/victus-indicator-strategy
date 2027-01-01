"""Research only (lakky, 2026-12-31, "try to include trail sl and trail tp"): the day-fib entries on 1m candles since
Apr 2017 (research/nifty_day_fib_10y.py) with moving stops. Everything still leaves at 15:15.

  trail SL   (a, g)      from +aR on the stop follows g R behind the best price, no target
  trail TP   (T, st, g)  at +TR the trade stays in: stop locked at +TR, and each further +st R it is g R behind, never
                         under T (the live bot's rule)
  SL shift   (at, to)    at +atR the stop goes to +toR; on its own or with a target
Pick on Apr 2017 - 2021, judge on 2022 - Sep 2026. No slippage on a moved stop, which flatters a tight trail.

    python research/nifty_day_fib_trail.py PATH/nifty50-historical-data
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nifty_day_fib_10y as ten  # noqa: E402
import nifty_day_fib_backtest as bt  # noqa: E402
import nifty_day_fib_close as nc  # noqa: E402

HALF = "2022-01-01"
SHIFTS = [None, (.5, 0), (1, 0), (1, .25), (1, .5)]
RULES = [("fixed", T, None, None, s) for T in (1, 1.5, 2, 3) for s in SHIFTS if not s or s[0] < T]
RULES += [("none", None, None, None, s) for s in SHIFTS]
RULES += [("trail SL", a, None, g, None) for a in (0, .5, 1, 1.5, 2) for g in (.25, .5, 1, 1.5) if not (a == 0 and g < 1)]
RULES += [("trail TP", T, st, g, s) for T in (1, 1.5, 2, 3) for st, g in ((.25, .25), (.25, .5), (.5, .5), (.5, 1), (1, 1))
          for s in SHIFTS if not s or s[0] < T]


def paths(walk):
    out = {}
    for d, segs in walk.items():
        cut = next((i for i, x in enumerate(segs) if x[0] >= "15:15"), None)
        pts = [v for x in segs[:cut] for v in (x[1], x[4])] + ([segs[cut][1]] if cut is not None else [])
        out[d] = np.array(pts), {x[0]: i for i, x in enumerate(segs[:cut])}
    return out


def stops(best, rule):
    kind, T, st, g, shift = rule
    s = np.full(len(best), -1.)
    if shift:
        s = np.where(best >= shift[0], np.maximum(s, shift[1]), s)
    if kind == "trail SL":
        s = np.where(best >= T, np.maximum(s, best - g), s)
    if kind == "trail TP":
        up = T + np.floor((best - T) / st + 1e-9) * st
        s = np.where(best >= T, np.maximum(T, up - g), s)
    return s


def result(p, rule):
    """p: the trade's path in R, open / end of every straight move from the fill on; last = the 15:15 price."""
    best = np.maximum.accumulate(np.maximum(p, 0))
    s = np.concatenate(([-1.], stops(best[:-1], rule)))
    hit = np.flatnonzero(p <= s)
    n = hit[0] if len(hit) else len(p)
    if rule[0] == "fixed":
        tp = np.flatnonzero(p >= rule[1])
        if len(tp) and tp[0] < n:
            return rule[1]
    if n == len(p):
        return p[-1]
    return p[n] if n % 2 == 0 else s[n]           # even = a candle's open: a gap past the stop fills there


def one(a):
    kind, way, stop = a
    tr = bt.backtest(way, stop, 2, fine=ten.WALK, b15s=ten.B15) if kind == "touch" else \
        nc.closes(way, stop, 2, ten.WALK, ten.B15, bt.COST)
    r = np.empty((len(tr), len(RULES)))
    for n, t in enumerate(tr):
        pts, at = PATH[t["day"]]
        i = 2 * at[t["fill"]]
        s = 1 if t["side"] == "buy" else -1
        p = s * (pts[i:] - t["entry"]) / abs(t["entry"] - t["sl"])
        if kind == "touch":                       # filled inside this move: only its end counts
            p[0] = 0
        r[n] = [result(p, x) for x in RULES]
    risk = np.array([abs(t["entry"] - t["sl"]) for t in tr])
    entry = np.array([t["entry"] for t in tr])
    return a, tr, r, risk, entry * bt.COST / 100


def name(x):
    kind, T, st, g, s = x
    return {"fixed": f"TP {T}R", "none": "no target", "trail SL": f"trail SL from +{T}R, {g}R behind",
            "trail TP": f"trail TP {T}R, step {st}R, {g}R behind"}[kind] + (f", SL to +{s[1]}R at +{s[0]}R" if s else "")


if __name__ == "__main__":
    mins = ten.minutes(sys.argv[1])
    ten.B15, ten.WALK = ten.grouped(mins, 15), bt.walked(mins)
    PATH = paths(ten.WALK)
    _, eday = ten.emas(ten.B15, 20, 50)
    order = list(ten.B15)
    before = dict(zip(order[1:], order))
    jobs = [(k, w, s) for k in ("touch", "close") for w in (2, 1) for s in ("next", "start")]
    print(len(RULES), "exits on", len(jobs), "entries. Per trade: n | won | R before costs | R after costs | points after costs")
    with ProcessPoolExecutor(4) as ex:
        for a, tr, r, risk, cost in ex.map(one, jobs):
            net = r - (cost / risk)[:, None]
            day = np.array([t["day"] for t in tr])
            old, late, new = day < HALF, (day >= HALF) & (day < ten.SEEN), day >= ten.SEEN
            ag = np.array([d in before and (eday[before[d]][20] > eday[before[d]][50]) != (t["side"] == "buy") for d, t in zip(day, tr)])

            def show(j, m):
                return f"{m.sum():5d} {100 * (r[m, j] > 0).mean():3.0f}% {r[m, j].mean():+.3f} {net[m, j].mean():+.3f} {(r[m, j] * risk[m] - cost[m]).sum():+7.0f}"
            print(f"\n{a[0]} way {a[1]} SL {a[2]}")
            fix = [j for j, x in enumerate(RULES) if x[0] == "fixed" and x[1] == 2 and not x[4]][0]
            print("  check: 2R differs from the first engine on", int((np.abs(r[:, fix] - [t["r"] for t in tr]) > .002).sum()), "of", len(tr))
            for lab, m in (("all days", np.ones(len(tr), bool)), ("against the daily EMA20 / 50", ag)):
                rank = np.argsort(-net[old & m].mean(0))
                w = late & m
                good = [j for j in range(len(RULES)) if net[old & m, j].mean() > 0 and net[w, j].mean() > 0]
                print(f"  {lab}: exits above zero after costs in both halves {len(good)} of {len(RULES)}, in 2022 - Sep 2026 alone {int((net[w].mean(0) > 0).sum())}")
                print(f"    {'':52s} 2017 - 2021 {'':23s}| 2022 - Sep 2026")
                for j in dict.fromkeys([fix, *rank[:3], *(next(j for j in rank if RULES[j][0] == k) for k in ("trail SL", "trail TP", "none"))]):
                    print(f"    {name(RULES[j]):52s} {show(j, old & m)} | {show(j, w)} | {show(j, new & m)}")
