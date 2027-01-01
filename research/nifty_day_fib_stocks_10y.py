"""Research only (lakky, 2026-12-31, "now try with top 10 nifty stocks"): the day-fib strategy on the 10 biggest Nifty
stocks, real 1m candles 2 Feb 2015 - 19 Oct 2026, every exit of research/nifty_day_fib_trail.py. Needs numba.

Candles (Zerodha Kite, public, not copied in here; they come adjusted for splits):
    git clone --depth 1 https://github.com/nathamlan2020-create/nsedata
    python research/nifty_day_fib_stocks_10y.py PATH/nsedata PATH/nifty50-historical-data
Zero prices and candles over 25% from the day's middle price are dropped. Cost 0.1063% round trip (what the bot's
NSE scoring uses); 0.03%, about a stock future, is shown beside it. Trend = EMA20 against EMA50 of the daily closes.
"""
import csv
import gzip
import pickle
import sys
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

import numpy as np
from numba import njit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nifty_day_fib_10y as ten  # noqa: E402
import nifty_day_fib_backtest as bt  # noqa: E402
import nifty_day_fib_close as nc  # noqa: E402
import nifty_day_fib_stocks as sx  # noqa: E402
import nifty_day_fib_trail as tr  # noqa: E402

KIND = {"fixed": 0, "none": 1, "trail SL": 2, "trail TP": 3}
CODE = np.array([[KIND[k], T or 0, st or 1, g or 0, s[0] if s else 1e9, s[1] if s else 0] for k, T, st, g, s in tr.RULES], float)
ENTRIES = [(k, w, s) for k in ("touch", "close") for w in (1, 2) for s in ("next", "start")]
SEEN = ten.SEEN


@njit(cache=True)
def results(p, code):
    """tr.result for every exit in one go (checked against it in one_stock)."""
    out = np.empty(len(code))
    for j in range(len(code)):
        kind, T, st, g, at, to = code[j]
        best, stop, r, done = 0., -1., 0., False
        for n in range(len(p)):
            if p[n] <= stop:
                r, done = (p[n] if n % 2 == 0 else stop), True
                break
            if kind == 0 and p[n] >= T:
                r, done = T, True
                break
            if p[n] > best:
                best = p[n]
                new = to if best >= at else -1.
                if kind == 2 and best >= T:
                    new = max(new, best - g)
                if kind == 3 and best >= T:
                    new = max(new, max(T, T + np.floor((best - T) / st + 1e-9) * st - g))
                stop = max(stop, new)
        out[j] = r if done else p[-1]
    return out


def minutes(root, n):
    days = OrderedDict()
    for r in csv.reader(gzip.open(f"{root}/intraday/stocks_1min/kite_2015-2026/{n}.csv.gz", "rt")):
        t = r[0][11:16]
        if "09:15" <= t < "15:30":
            x = [t] + [float(v) for v in r[1:5]]
            if min(x[1:]) > 0:
                days.setdefault(r[0][:10], []).append(x)
    for d, b in days.items():
        m = median(x[4] for x in b)
        days[d] = [x for x in b if .75 * m < x[3] and x[2] < 1.25 * m]
    return days


def trend(b15):
    """day -> +1 / -1: EMA20 over / under EMA50 of the daily closes, known before that day opens."""
    _, e = ten.emas(b15, 20, 50)
    d = list(b15)
    return {b: 1 if e[a][20] > e[a][50] else -1 for a, b in zip(d, d[1:])}


def one_stock(a):
    root, n, nifty = a
    mins = minutes(root, n)
    b15, walk = ten.grouped(mins, 15), bt.walked(mins)
    path, own = tr.paths(walk), trend(b15)
    same = [max(abs(x - y) / y for x, y in zip(p[1:], q[1:])) for d, bars in sx.RAW[n]["15m"].items() if d in b15
            for p, q in zip(bars, b15[d]) if p[0] == q[0]]
    out, bad = {}, 0
    for k, w, s in ENTRIES:
        L = bt.backtest(w, s, 2, fine=walk, b15s=b15) if k == "touch" else nc.closes(w, s, 2, walk, b15, bt.COST)
        r, meta = np.empty((len(L), len(CODE)), np.float32), []
        for i, t in enumerate(L):
            pts, at = path[t["day"]]
            sd, risk = (1 if t["side"] == "buy" else -1), abs(t["entry"] - t["sl"])
            p = sd * (pts[2 * at[t["fill"]]:] - t["entry"]) / risk
            if k == "touch":
                p[0] = 0
            r[i] = results(p, CODE)
            if i % 997 == 0:
                bad += sum(abs(tr.result(p, x) - y) > 1e-4 for x, y in zip(tr.RULES, r[i]))
            meta.append((t["day"], t["entry"] / risk / 100, sd * own.get(t["day"], 0), sd * nifty.get(t["day"], 0), t["level"]))
        out[k, w, s] = r, meta
    return n, out, f"{n}: {len(mins)} days, 15m candles shared with Yahoo {len(same)}, off by over 0.1% {sum(x > .001 for x in same)}, slow exits differ {bad}"


if __name__ == "__main__":
    names = sys.argv[3].split(",") if len(sys.argv) > 3 else sx.NAMES
    nifty = trend(ten.grouped(ten.minutes(sys.argv[2]), 15))
    got = {}
    with ProcessPoolExecutor(3) as ex:
        for n, out, note in ex.map(one_stock, [(sys.argv[1], n, nifty) for n in names]):
            got[n] = out
            print(note, flush=True)
    pickle.dump(got, open("/tmp/stocks_10y.pkl", "wb"))
    np.seterr(all="ignore")
    fix = next(j for j, x in enumerate(tr.RULES) if x[0] == "fixed" and x[1] == 2 and not x[4])
    print(f"\n{len(tr.RULES)} exits. Per trade: n | won | R before costs | R after 0.03% | R after {sx.STOCK_COST}%")
    for e in ENTRIES:
        r = np.concatenate([got[n][e][0] for n in names])
        m = [x for n in names for x in got[n][e][1]]
        day, unit = np.array([x[0] for x in m]), np.array([x[1] for x in m])
        own, idx = np.array([x[2] for x in m]), np.array([x[3] for x in m])
        old, late = day < tr.HALF, (day >= tr.HALF) & (day < SEEN)

        def show(j, k):
            return f"{k.sum():6d} {100 * (r[k, j] > 0).mean():3.0f}% {r[k, j].mean():+.3f} {(r[k, j] - unit[k] * .03).mean():+.3f} {(r[k, j] - unit[k] * sx.STOCK_COST).mean():+.3f}"
        print(f"\n{e[0]} way {e[1]} SL {e[2]}, median stop {1 / np.median(unit):.2f}%")
        for lab, k in (("all", np.ones(len(m), bool)), ("with own daily EMA", own > 0), ("against own daily EMA", own < 0),
                       ("with Nifty daily EMA", idx > 0), ("against Nifty daily EMA", idx < 0)):
            A, B = old & k, late & k
            na, nb = (r[A] - unit[A, None] * sx.STOCK_COST).mean(0), (r[B] - unit[B, None] * sx.STOCK_COST).mean(0)
            fa, fb = (r[A] - unit[A, None] * .03).mean(0), (r[B] - unit[B, None] * .03).mean(0)
            print(f"  {lab}: exits above zero in both halves {((na > 0) & (nb > 0)).sum()} ({((fa > 0) & (fb > 0)).sum()} at 0.03%) of {len(CODE)}")
            rank = np.argsort(-na)
            for j in dict.fromkeys([fix, rank[0], *(next(j for j in rank if tr.RULES[j][0] == x) for x in ("trail SL", "trail TP", "none"))]):
                print(f"    {tr.name(tr.RULES[j]):50s} {show(j, A)} | {show(j, B)}")
