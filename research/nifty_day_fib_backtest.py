"""Research only (lakky, 2026-12-31): buy / sell Nifty at the touch of L1-L4 of the day fib (research/nifty_day_fib.py).

Confirmed by lakky on sample photos: down swing = sell, up swing = buy; each level its own trade; SL past the next
level (+25% of a box; L4: one box past), TP 1R, whatever is open leaves at 15:15; test both ways:
  way 1  orders only once the fib is fixed (from the next candle on)
  way 2  orders rest at the running fib's levels from the first closed 15m candle on; a new extreme moves them
How orders fill: the levels known at the start of a 5m candle rest through it. A level the candle opens past is no
touch (price must come from the trade's side). Way 1: once a level a day. Way 2: once a level per swing extreme, and
never two open trades on one level. A gap past the SL fills at the open. Inside a candle: see walked().
Cost: 0.03% round trip (futures; the index itself cannot be traded). Yahoo ^NSEI, 60 days.

    python research/nifty_day_fib_backtest.py
"""
import csv
import random
import sys
from collections import OrderedDict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nifty_day_fib import D, run  # noqa: E402

HERE = Path(__file__).resolve().parent / "out" / "nifty_day_fib"
F = (.34, .45, .55, .66)
COST = .03


def load(name):
    days = OrderedDict()
    for r in csv.DictReader(open(HERE / name)):
        days.setdefault(r["ist"][:10], []).append([r["ist"][11:]] + [float(r[k]) for k in "ohlc"])
    return days


def walked(days):
    """Every candle as the three straight moves open -> nearer extreme -> other extreme -> close (TradingView's
    own guess), so SL and TP never sit in one step. Stops here are ~20 points: with whole 5m candles half the
    trades had both in one candle. Checked against real 1m candles in __main__."""
    out = OrderedDict()
    for d, bars in days.items():
        out[d] = []
        for t, o, h, l, c in bars:
            a, b = (h, l) if h - o < o - l else (l, h)
            for n, (x, y) in enumerate(((o, a), (a, b), (b, c))):
                out[d].append([t + (f".{n}" if n else ""), x, max(x, y), min(x, y), y])
    return out


FINE = load("nifty_5m.csv")
ONE = load("nifty_1m.csv")


def state(b15, back=.3):
    """The fib after these closed 15m candles: origin, extreme, fixed."""
    if len(b15) == 1:
        o, h, l, c = b15[0][1:]
        return (l, h, False) if c >= o else (h, l, False)
    O, E, _, _, ft = run(b15, "pct", back)
    return O, E, ft is not None


def plan(O, E, k, sl_rule, tp_r):
    s, R = (1 if E > O else -1), abs(E - O)
    e = E - s * F[k] * R
    if sl_rule == "next":
        nf = F[k + 1] if k < 3 else F[3] + .11
        sl = E - s * (nf + .0275) * R
    else:                                    # "start": past the swing's start
        sl = O - s * .0275 * R
    return s, e, sl, e + s * tp_r * abs(e - sl)


def follow(bars, i, s, e, sl, tp):
    """Trade filled in bars[i] -> (exit time, exit price, why)."""
    for j in range(i, len(bars)):
        t, o, h, l, c = bars[j]
        if j > i:
            if t >= "15:15":
                return t, o, "15:15"
            if s * (o - sl) <= 0:
                return t, o, "SL"
        if s * ((l if s > 0 else h) - sl) <= 0:
            return t, sl, "SL"
        if s * ((h if s > 0 else l) - tp) >= 0 and (j > i or s * (c - tp) >= 0):
            return t, tp, "TP"
    return bars[-1][0], bars[-1][4], "15:15"


def backtest(way, sl_rule="next", tp_r=1.0, fine=None, b15s=None, cost=COST, back=.3, name="NIFTY", size=15):
    out = []
    for d, bars in (fine or FINE).items():
        b15 = (b15s or D).get(d, [])
        if not b15 or b15[0][0] != "09:15":
            continue
        done, busy = set(), {}
        O = E = None
        fixed = broken = False
        slot = 0
        for i, (t, o, h, l, c) in enumerate(bars):
            m = int(t[:2]) * 60 + int(t[3:5]) - 555
            if t >= "15:15":
                break
            if m // size > slot and not fixed:         # a new 15m candle (Yahoo can leave out its first 5m one)
                slot = m // size
                O, E, fixed = state([x for x in b15 if (int(x[0][:2]) * 60 + int(x[0][3:]) - 555) // size < slot], back)
                broken = False
            if O is None or broken or O == E or (way == 1 and not fixed):
                continue
            for k in range(4):
                s, e, sl, tp = plan(O, E, k, sl_rule, tp_r)
                key = (k, O, E)
                if key in done or busy.get(k, "") >= t or s * (o - e) <= 0 or s * ((l if s > 0 else h) - e) > 0:
                    continue
                done.add(key)
                xt, xp, why = follow(bars, i, s, e, sl, tp)
                busy[k] = xt
                risk = abs(e - sl)
                pts = s * (xp - e)
                out.append(dict(symbol=name, way=way, day=d, level=k + 1, side="buy" if s > 0 else "sell", fixed=fixed, fill=t,
                                entry=round(e, 2), sl=round(sl, 2), tp=round(tp, 2), out=xt, exit=round(xp, 2), why=why,
                                risk=round(risk, 2), points=round(pts, 2), r=pts / risk, net=pts - e * cost / 100, net_pct=100 * pts / e - cost,
                                net_r=(pts - e * cost / 100) / risk))
            if not fixed:                    # the running swing moves with this candle
                s = 1 if E > O else -1
                if s * ((l if s > 0 else h) - O) < 0:
                    broken = True            # start taken out: no orders until the 15m candle closes
                E = max(E, h) if s > 0 else min(E, l)
    return out


def stat(tr):
    n = len(tr)
    if not n:
        return dict(n=0)
    w = sum(t["points"] > 0 for t in tr)
    return dict(n=n, win=round(100 * w / n, 1), r=round(sum(t["r"] for t in tr), 1), avg_r=round(sum(t["r"] for t in tr) / n, 3),
                pts=round(sum(t["points"] for t in tr)), net_r=round(sum(t["net_r"] for t in tr), 1),
                avg_net=round(sum(t["net_r"] for t in tr) / n, 3), net_pts=round(sum(t["net"] for t in tr)))


def luck(tr, n=4000):
    """90% range of the average R a trade before costs, whole days redrawn."""
    by = {d: [0, 0] for d in FINE}
    for t in tr:
        by[t["day"]][0] += t["r"]
        by[t["day"]][1] += 1
    v, rnd = list(by.values()), random.Random(7)
    a = []
    for _ in range(n):
        p = rnd.choices(v, k=len(v))
        a.append(sum(x[0] for x in p) / max(1, sum(x[1] for x in p)))
    a.sort()
    return round(a[int(.05 * n)], 2), round(a[int(.95 * n)], 2)


if __name__ == "__main__":
    walk5, walk1 = walked(FINE), walked(ONE)
    allr = []
    print("Same 20 days (2-30 Dec), how the inside of a candle is read")
    for way in (1, 2):
        for name, src in (("1m, walked", walk1), ("1m, SL first", ONE),
                          ("5m, walked", {d: walk5[d] for d in ONE}), ("5m, SL first", {d: FINE[d] for d in ONE})):
            print("  way", way, name, stat(backtest(way, fine=src)))
    for way in (1, 2):
        tr = backtest(way, fine=walk5)
        allr += tr
        print(f"\nWAY {way}, 60 days, 5m walked", stat(tr), "90% range of avg R", luck(tr), "median risk",
              sorted(t["risk"] for t in tr)[len(tr) // 2], "days with a trade", len({t["day"] for t in tr}))
        for name, f in (("level", lambda t: t["level"]), ("side", lambda t: t["side"]), ("month", lambda t: t["day"][:7]),
                        ("why", lambda t: t["why"]), ("fixed", lambda t: t["fixed"])):
            for v in sorted({f(t) for t in tr}):
                print("  ", name, v, stat([t for t in tr if f(t) == v]))
    print("\nOther stops / targets (not asked for, for scale)")
    for way in (1, 2):
        for sl in ("next", "start"):
            for tp in (1, 1.5, 2, 3):
                tr = backtest(way, sl, tp, walk5)
                print("  way", way, "SL", sl, "TP", tp, stat(tr), luck(tr, 1000))
    with open(HERE / "trades.csv", "w", newline="") as f:
        w = csv.DictWriter(f, allr[0].keys())
        w.writeheader()
        w.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in t.items()} for t in allr)
