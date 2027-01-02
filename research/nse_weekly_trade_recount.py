"""Separate recount of nse_weekly_trade.py: own candles, lines and walk. Sells are buys on prices turned upside down."""
import csv
import datetime as dt
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "nse_weekly_invest", "")


def signals(w):
    """w = [open, high, low, close] a week; breaks over and nears under falling lines: {week: SL} for break, near, now."""
    hi, cl, live, swings = [x[1] for x in w], [x[3] for x in w], [], []
    br, near, now = {}, {}, {}
    for b in range(len(w)):
        p, gone = b - 10, []
        if p >= 10 and all(hi[p] > hi[j] for j in range(p - 10, p + 11) if j != p):
            prev = next((s for s in reversed(swings) if hi[s] > hi[p]), None)
            if prev is not None:
                x = min(range(max(prev, b - 499), p), key=lambda k: ((hi[p] - hi[k]) / (p - k), k))
                m = (hi[p] - hi[x]) / (p - x)
                dead = any(cl[t] > hi[x] + m * (t - x) for t in range(p + 1, b))
                gone = [q for q in live if q[0] == x]
                live = [q for q in live if q[0] != x] + [[x, m, dead, b]]
                if len(live) > 6:
                    gone.append(live.pop(0))
            swings = (swings + [p])[-30:]
        for q in live + gone:
            v = hi[q[0]] + q[1] * (b - q[0])
            if q[2]:
                continue
            if cl[b] > v:
                q[2] = True
                if q[3] < b and q not in gone:       # a line replaced this same week is off the chart: no break, as the scanner
                    now[b] = w[b - 1][2]
                    if w[b][0] < v:
                        br[b] = max(br.get(b, -9e99), v)
            elif (v > 0 or cl[b] < 0) and (v - cl[b]) / abs(cl[b]) * 100 <= 2:
                if cl[b] < 0 and v >= 0:
                    continue
                near[b] = w[b][2]
    return dict(zip(("break", "near", "now"), (br, near, now)))


def walk(rows, k, sl, target, cost, funding, side):
    e = rows[k][1] * side
    if sl >= e:
        return None
    tp, px = e + target * (e - sl), None
    for i in range(k, len(rows)):
        o, h, lo, c, f = rows[i][1:]
        o, h, lo = (o, h, lo) if side > 0 else (-o, -lo, -h)
        if lo <= sl:
            px = sl if i == k else min(o, sl)
            break
        if h >= tp:
            px = tp if i == k else max(o, tp)
            break
    last = px if px is not None else rows[-1][4] * side
    gain = (abs(last) * f / rows[k][5] / abs(e) - 1) * side * 100
    held = (dt.date.fromisoformat(rows[i][0]) - dt.date.fromisoformat(rows[k][0])).days
    gain -= (cost if px is not None else cost / 2) + (funding * held if side > 0 else 0)
    return gain / ((e - sl) / abs(e) * 100), i, px is not None


def count(rows, allowed, cost, funding, tot):
    w, key = [], None
    for i, r in enumerate(rows):
        k = dt.date.fromisoformat(r[0]).isocalendar()[:2]
        if k != key:
            w.append([r[1], r[2], r[3], r[4], i, i])
            key = k
        else:
            x = w[-1]
            x[1], x[2], x[3], x[5] = max(x[1], r[2]), min(x[2], r[3]), r[4], i
    week = {i: n for n, x in enumerate(w) for i in range(x[4], x[5] + 1)}
    sig = {1: signals(w), -1: signals([[-x[0], -x[2], -x[1], -x[3]] for x in w])}
    for kind in ("break", "near", "now"):
        for sides in ((1,), (-1,), (1, -1)):
            for target in (2, 2.5):
                free = 0
                for b in sorted(set().union(*(sig[s][kind] for s in sides))):
                    on = [s for s in sides if b in sig[s][kind]]
                    day = rows[w[b][5]][0]
                    if len(on) > 1 or b < free or day < "2022-01-01" or b + 1 >= len(w) or not allowed(day):
                        continue
                    got = walk(rows, w[b + 1][4], sig[on[0]][kind][b], target, cost, funding, on[0])
                    if got:
                        tot.setdefault((kind, sides, target), []).append(got[0])
                        free = week[got[1]] if got[2] else 10 ** 9


def main():
    tot = {}
    if sys.argv[1] == "nse":
        from nse_weekly_invest_recount import load, scale
        from research.nse_weekly_invest import members
        for f in sorted(glob.glob(HERE + "*.NS.csv.gz")):
            n = os.path.basename(f)[:-10]
            if n == "NIFTYBEES":
                continue
            r = load(f)
            if n == "TMPV":
                scale(r, "2025-10-14", None)
            if n == "TRENT":
                scale(r, "2026-01-01", 2 / 3)
            count(r, lambda day, n=n: n in members(day), 0.25, 0, tot)
    else:
        from research.weekly_trade_crypto_data import FADED, MINE, ONLY
        for n in dict.fromkeys(MINE + (FADED if sys.argv[1] == "crypto-all" else [])):
            if os.path.exists(HERE + f"crypto/{n}.csv"):
                r = [[dt.datetime.fromtimestamp(int(x[0]), dt.timezone.utc).strftime("%Y-%m-%d"), *map(float, x[1:]), 1.0]
                     for x in csv.reader(open(HERE + f"crypto/{n}.csv"))]
                since, until = ONLY.get(n, ("2017", "9999"))
                r = [x for x in r if since <= x[0] <= until]
                if len(r) > 31 * 7:
                    count(r, lambda day: True, 0.13, 0.03, tot)
    for (kind, sides, target), v in sorted(tot.items(), key=str):
        print(kind, {(1,): "buy", (-1,): "sell"}.get(sides, "both"), target, len(v), round(sum(v), 1), f"{sum(v) / len(v):+.2f}")


if __name__ == "__main__":
    main()
