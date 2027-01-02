"""lakky's three entries on weekly trendlines, buy only, Nifty 50, with R targets (2027-01-02).

break   the week opens under a resistance line and closes above it; SL = the line at that week (the break point)
near    the week closes under the line, at most NEAR % away: bought before any break; SL = that week's low (or the week before's)
now     the scanner's break (previous close under, this close above); SL = the low of the week before, or the nearest wick / body
All are bought at the next week's open and walked on daily candles: SL first when a day holds both, a gap fills at the open.
"""
import bisect
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fib_trendline_trades import candle_stop                     # noqa: E402
from research.nse_weekly_invest import (COST, START, Nifty, Stock, all_symbols, members, money)   # noqa: E402
from trendlines import RESISTANCE, build_trendlines             # noqa: E402

TARGETS = (1, 2, 3, 5, 6, 10, None)


def signals(s, kind, near=2.0):
    """{week: SL price}"""
    out = {}
    O = s.w.O.to_numpy()
    lines = [x for x in build_trendlines(list(s.H), list(s.L), list(s.C), 10, 6, history=True) if x.kind == RESISTANCE]
    for x in lines:
        stop_at = min(v for v in (x.broken_at, x.trimmed_at, s.n - 1) if v is not None)
        if kind.startswith("near"):
            for b in range(x.created, stop_at + 1):
                y = x.price_at(b)
                if b != x.broken_at and y > 0 and 0 <= (y / s.C[b] - 1) * 100 <= near:
                    out[b] = s.L[b] if kind == "near" else min(s.L[b - 1], s.L[b])
            continue
        b = x.broken_at
        if b is None or b <= x.created or not x.live_during(b):
            continue
        y = x.price_at(b)
        if kind == "break":
            if O[b] < y:
                out[b] = max(y, out.get(b, 0))
        elif kind == "now":
            out[b] = s.L[b - 1]
        elif kind == "now-wick":
            out[b] = None
    return out


def walk(s, b, sl, target, days):
    """One trade bought at the open of the week after b, or None."""
    if b + 1 >= s.n:
        return None
    k = bisect.bisect_left(days, s.first[b + 1])
    D = s.arr
    entry = D[k][0]
    if sl is None:
        sl = candle_stop(True, entry, b + 1, list(s.w.O), list(s.H), list(s.L), list(s.C))
    if sl is None or sl >= entry:
        return None
    risk = entry - sl
    tp = entry + target * risk if target else float("inf")
    px, done, j = D[-1][3], False, len(days) - 1
    for i in range(k, len(days)):
        o, h, lo, _c, _f = D[i]
        if lo <= sl:
            px, done, j = (min(o, sl) if i > k else sl), True, i
            break
        if h >= tp:
            px, done, j = (max(o, tp) if i > k else tp), True, i
            break
    div = D[j][4] / D[k][4]                         # dividends kept on the way
    ret = (px * div / entry * (1 - (COST if done else COST / 2) / 100) - 1) * 100
    pct = risk / entry * 100
    return dict(stock=s.name, sig=s.last[b], buy=days[k], sell=days[j], done=done, ret=ret, r=ret / pct, risk=pct,
                week=bisect.bisect_right(s.first, days[j]) - 1, entry=entry, sl=sl, px=px)


def run(stocks, kind, target, allowed, since=START, until="9999", near=2.0, floor=0.0):
    out = []
    for s in stocks.values():
        free = 0
        for b, sl in sorted(s.sig[(kind, near)].items()):
            if s.last[b] < since or s.last[b] > until or b < free or not allowed(s.name, s.last[b]):
                continue
            if sl is not None and floor and b + 1 < s.n:
                sl = min(sl, s.w.O.iloc[b + 1] * (1 - floor / 100))
            t = walk(s, b, sl, target, s.days)
            if t:
                out.append(t)
                free = t["week"] if t["done"] else s.n
    return out


def line(t, nifty):
    r = np.array([x["r"] for x in t])
    ret = [x["ret"] for x in t]
    gain, pa = money(t, ret)
    ngain, npa = money(t, [nifty.ret(x) for x in t])
    months = np.mean([(np.datetime64(x["sell"]) - np.datetime64(x["buy"])).astype(int) for x in t]) / 30.44
    seq = np.cumsum([x["r"] for x in sorted(t, key=lambda x: x["sell"])])
    dd = (seq - np.maximum.accumulate(np.maximum(seq, 0))).min()
    top = np.sort(r)[-5:].sum()
    return (f"n {len(t):4d} open {sum(not x['done'] for x in t):2d} win {100 * np.mean(r > 0):3.0f}% avg {r.mean():+.2f}R total {r.sum():+7.1f}R "
            f"(without best 5 {r.sum() - top:+.1f}) maxDD {dd:.0f}R | risk med {np.median([x['risk'] for x in t]):4.1f}% | avg {np.mean(ret):+.1f}% "
            f"{months:4.1f} mo | 10k each {gain:+9,.0f} {pa:+5.1f}%/y vs Nifty {ngain:+9,.0f} {npa:+5.1f}%/y")


KINDS = [("break", 2.0, 0.0), ("break", 2.0, 3.0), ("near", 1.0, 0.0), ("near", 2.0, 0.0), ("near", 3.0, 0.0), ("near-prev", 2.0, 0.0),
         ("now", 2.0, 0.0), ("now-wick", 2.0, 0.0)]


def load():
    stocks = {n[:-3]: Stock(n[:-3]) for n in all_symbols() if n != "HDFC.NS"}
    for s in stocks.values():
        s.days = list(s.d.index)
        s.arr = s.d[["Open", "High", "Low", "Close", "f"]].to_numpy().tolist()
        s.sig = {(k, n): signals(s, k, n) for k, n, _f in KINDS}
    return stocks, Nifty()


def main():
    stocks, nifty = load()
    member = lambda n, d: n in members(d)          # noqa: E731
    for label, since, until, ok in (("2022-26, Nifty 50 as it was", START, "9999", member),
                                    ("2010-21, the same 60 stocks", "2010-01-01", "2021-12-31", lambda n, d: True)):
        for kind, near, floor in KINDS:
            print(f"\n## {label} | {kind} near {near} floor {floor}")
            for target in TARGETS:
                print(f"{str(target) + 'R':6s}", line(run(stocks, kind, target, ok, since, until, near, floor), nifty))


if __name__ == "__main__":
    main()
