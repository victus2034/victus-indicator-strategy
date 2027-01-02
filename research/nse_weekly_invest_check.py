"""Two checks on research/nse_weekly_invest_r.py: `luck` = every trade against the other index stocks bought the same
Monday with the same SL % and target; `money` = 1 lakh, a tenth into each trade, cash idle otherwise."""
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.nse_weekly_invest import START, fall, members, yearly    # noqa: E402
from research.nse_weekly_invest_r import load, run, walk               # noqa: E402

member = lambda n, d: n in members(d)          # noqa: E731
SETS = {"new": (START, "9999", member), "old": ("2010-01-01", "2021-12-31", lambda n, d: True)}


def luck(stocks, which, kind, near, floor, targets):
    since, until, ok = SETS[which]
    rng = np.random.default_rng(1)
    for target in targets:
        rows = []
        for t in run(stocks, kind, target, ok, since, until, near, floor):
            others = []
            for s in stocks.values():
                if s.name == t["stock"] or not ok(s.name, t["sig"]):
                    continue
                b = np.searchsorted(s.first, t["buy"], side="right") - 2        # the week before the buy
                if b < 20 or s.first[b + 1] != t["buy"]:
                    continue
                x = walk(s, b, s.w.O.iloc[b + 1] * (1 - t["risk"] / 100), target, s.days)
                others.append(x["r"])
            if others:
                rows.append((t["buy"][:7], t["r"], np.mean(others)))
        d = pd.DataFrame(rows, columns=["month", "r", "o"])
        groups = [g.to_numpy() for _q, g in d.groupby(pd.PeriodIndex(d.month, freq="Q"))[["r", "o"]]]
        boot = np.array([np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])[:, :].astype(float).mean(axis=0)
                         for _ in range(3000)])
        lo, hi = np.percentile(boot[:, 0], [5, 95])
        elo, ehi = np.percentile(boot[:, 0] - boot[:, 1], [5, 95])
        print(f"{which} {kind:9s} {near} {floor} {target}R n {len(d):3d} avg {d.r.mean():+.2f}R (90% {lo:+.2f} to {hi:+.2f}) | any other stock "
              f"{d.o.mean():+.2f}R | edge {(d.r - d.o).mean():+.2f}R (90% {elo:+.2f} to {ehi:+.2f})", flush=True)


def account(stocks, nifty, trades, slots, seed):
    rnd = random.Random(seed)
    by = {}
    for t in trades:
        by.setdefault(t["buy"], []).append(t)
    cash, held, curve, used, took = 1e5, [], [], [], 0
    px = {n: s.px for n, s in stocks.items()}
    last = {}
    for d in [x for x in nifty.days if x >= START]:
        new = by.get(d, [])
        rnd.shuffle(new)
        value = cash + sum(h["u"] * last[h["stock"]] for h in held)
        for t in new:                               # bought at the open, before the day's sales
            if len(held) < slots and cash > 1:
                put = min(cash, value / slots)
                held.append({**t, "put": put, "u": put / stocks[t["stock"]].op[d]})
                cash -= put
                took += 1
        for h in [h for h in held if h["done"] and h["sell"] == d]:
            cash += h["put"] * (1 + h["ret"] / 100)
            held.remove(h)
        for n in px:
            last[n] = px[n].get(d, last.get(n))
        curve.append(cash + sum(h["u"] * last[h["stock"]] for h in held))
        used.append(1 - cash / curve[-1])
    return curve, 100 * np.mean(used), took


def main():
    stocks, nifty = load()
    what = sys.argv[1]
    if what == "money":
        for s in stocks.values():
            s.px, s.op = (s.d.Close * s.d.f).to_dict(), (s.d.Open * s.d.f).to_dict()
        days = [x for x in nifty.days if x >= START]
        for kind, near, floor in (("break", 2.0, 0.0), ("break", 2.0, 3.0), ("near", 2.0, 0.0), ("near", 3.0, 0.0), ("now", 2.0, 0.0)):
            for target in (2, 5, 6):
                t = run(stocks, kind, target, member, near=near, floor=floor)
                for slots in (5, 10):
                    got = sorted((account(stocks, nifty, t, slots, i) for i in range(5)), key=lambda x: x[0][-1])
                    c, used, took = got[2]
                    print(f"{kind} {near} {floor} {target}R slots {slots}: {got[0][0][-1]:,.0f} / {c[-1]:,.0f} / {got[-1][0][-1]:,.0f} "
                          f"{yearly(1e5, c[-1], days[0], days[-1]):+.1f}%/y fall {fall(c):.0f}% invested {used:.0f}% trades {took}", flush=True)
        return
    kind, near, floor = sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
    luck(stocks, sys.argv[2], kind, near, floor, (2, 5, 6))


if __name__ == "__main__":
    main()
