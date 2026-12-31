"""Research only (lakky, 2026-12-31, "try with strong level only like l3 and l4"): the day-fib entries at L3 / L4 only.

A trade at L3 / L4 is the same trade with or without L1 / L2 (each level is counted on its own; a candle that took back
several is booked at the deepest), so this cuts the runs of nifty_day_fib_stocks_10y.py by level. Run that one first:
it leaves the stocks' trades in /tmp/stocks_10y.pkl.

    python research/nifty_day_fib_strong.py PATH/nifty50-historical-data
"""
import pickle
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nifty_day_fib_10y as ten  # noqa: E402
import nifty_day_fib_backtest as bt  # noqa: E402
import nifty_day_fib_stocks as sx  # noqa: E402
import nifty_day_fib_stocks_10y as st  # noqa: E402
import nifty_day_fib_trail as tr  # noqa: E402

NAME = [tr.name(x) for x in tr.RULES]
SHOW = [NAME.index(x) for x in ("TP 2R", "trail SL from +0.5R, 1.5R behind", "trail TP 3R, step 0.25R, 0.25R behind", "no target")]


def luck(day, net, reps=1000):
    d, i = np.unique(day, return_inverse=True)
    s, n, rnd = np.bincount(i, net), np.bincount(i), np.random.default_rng(3)
    k = rnd.integers(0, len(d), (reps, len(d)))
    return np.percentile(s[k].sum(1) / n[k].sum(1), (5, 95)).round(3)


def report(title, got, cost):
    print(f"\n===== {title}, after {cost}% costs. n | won at 2R | R a trade: 2R, trail SL, trail TP, no target | "
          "exits above zero in both halves of 125 | best on 2017-21 (stocks 2015-21): then, after")
    for e in st.ENTRIES:
        r = np.concatenate([got[n][e][0] for n in got])
        m = [x for n in got for x in got[n][e][1]]
        day, unit = np.array([x[0] for x in m]), np.array([x[1] for x in m])
        own, lev = np.array([x[2] for x in m]), np.array([x[4] for x in m])
        net = r - unit[:, None] * cost
        old, late = day < tr.HALF, (day >= tr.HALF) & (day < ten.SEEN)
        print(f"{e[0]} way {e[1]} SL {e[2]}")
        for lab, k in (("L1-L4", lev > 0), ("L1+L2", lev < 3), ("L3+L4", lev > 2), ("L3", lev == 3), ("L4", lev == 4),
                       ("L3+L4 with daily EMA", (lev > 2) & (own > 0)), ("L3+L4 against daily EMA", (lev > 2) & (own < 0))):
            q = k & (old | late)
            a, b = net[k & old].mean(0), net[k & late].mean(0)
            j = a.argmax()
            print(f"  {lab:24s}{q.sum():7d} {100 * (r[q, SHOW[0]] > 0).mean():3.0f}% " + " ".join(f"{net[q, x].mean():+.3f}" for x in SHOW)
                  + f" | {((a > 0) & (b > 0)).sum():3d} | {NAME[j]}: {a[j]:+.3f} {b[j]:+.3f} range {luck(day[q], net[q, j])}")


if __name__ == "__main__":
    mins = ten.minutes(sys.argv[1])
    st.minutes = lambda root, n: mins
    sx.RAW["NIFTY"] = {"15m": bt.D}
    _, out, note = st.one_stock(("", "NIFTY", st.trend(ten.grouped(mins, 15))))
    print(note)
    pickle.dump({"NIFTY": out}, open("/tmp/nifty_10y.pkl", "wb"))
    report("NIFTY Apr 2017 - Sep 2026", {"NIFTY": out}, bt.COST)
    report("10 STOCKS Feb 2015 - Sep 2026", pickle.load(open("/tmp/stocks_10y.pkl", "rb")), sx.STOCK_COST)
