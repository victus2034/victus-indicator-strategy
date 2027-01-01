"""Research only (lakky, 2026-12-31): "now try with some filter like ema sort of or trend of market".

Every trade of research/nifty_day_fib_backtest.py is split by a trend known before its order could fill: daily
filters read candles up to the day before, 15m filters the 15m candles closed before the fill. "with" = a buy in an up
trend or a sell in a down trend. A touch the filter refuses is used up, it is not traded later. Because many filters
are tried, the first 30 days pick and the last 30 days judge.

    python research/nifty_day_fib_filters.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nifty_day_fib_backtest as bt  # noqa: E402
import nifty_day_fib_stocks as sx  # noqa: E402

ALL = ["nifty"] + sx.NAMES
DAY = {n: [(d, b[0]) for d, b in bt.load(f"{n}_1d.csv").items()] for n in ALL}
M15 = {n: bt.load(f"{n}_15m.csv") for n in ALL}


def ema(x, n):
    out, e = [], None
    for i, v in enumerate(x):
        e = v if e is None else e + (v - e) * 2 / (n + 1)
        out.append(e if i >= n else None)          # not before n candles
    return out


def sign(a, b):
    return None if a is None or b is None or a == b else (1 if a > b else -1)


def daily(name):
    """{day: {filter: trend}} from candles closed before that day."""
    c = [b[4] for _, b in DAY[name]]
    e = {n: ema(c, n) for n in (9, 20, 21, 50, 200)}
    out = {}
    for day in M15[name]:                      # the last daily candle before each day (Yahoo is late with the newest)
        j = sum(d < day for d, _ in DAY[name]) - 1
        out[day] = {
            "daily close vs EMA20": sign(c[j], e[20][j]), "daily close vs EMA50": sign(c[j], e[50][j]),
            "daily close vs EMA200": sign(c[j], e[200][j]), "daily EMA9 vs EMA21": sign(e[9][j], e[21][j]),
            "daily EMA20 vs EMA50": sign(e[20][j], e[50][j]), "prev": c[j]}
    return out


def intraday(name):
    """{(day, first minute it is known): {filter: trend}}, one row per closed 15m candle."""
    rows = [(d, b) for d, bars in M15[name].items() for b in bars]
    c = [b[4] for _, b in rows]
    e = {n: ema(c, n) for n in (9, 20, 21, 50, 200)}
    out = {}
    for i, (d, b) in enumerate(rows):
        m = int(b[0][:2]) * 60 + int(b[0][3:]) + 15
        prev = DLY[name].get(d, {}).get("prev")
        out.setdefault(d, []).append((m, {
            "15m close vs EMA20": sign(c[i], e[20][i]), "15m close vs EMA50": sign(c[i], e[50][i]),
            "15m close vs EMA200": sign(c[i], e[200][i]), "15m EMA9 vs EMA21": sign(e[9][i], e[21][i]),
            "15m EMA20 vs EMA50": sign(e[20][i], e[50][i]), "now vs yesterday's close": sign(c[i], prev),
            "now vs today's open": sign(c[i], M15[name][d][0][1])}))
    return out


DLY = {n: daily(n) for n in ALL}
INT = {n: intraday(n) for n in ALL}


def trends(t):
    """Every filter's trend for one trade: its own chart, and Nifty for a stock."""
    n = t["symbol"] if t["symbol"] in sx.NAMES else "nifty"
    m = int(t["fill"][:2]) * 60 + int(t["fill"][3:5])
    out = {}
    for who, name in ((("own", n), ("Nifty", "nifty")) if n != "nifty" else (("own", "nifty"),)):
        got = dict(DLY[name].get(t["day"], {}))
        got.pop("prev", None)
        for k, v in got.items():
            out[f"{who} {k}"] = v
        last = [x for k, x in INT[name].get(t["day"], []) if k <= m]
        for k, v in (last[-1] if last else {}).items():
            out[f"{who} {k}"] = v
    return out


def tag(tr):
    for t in tr:
        s = 1 if t["side"] == "buy" else -1
        t["with"] = {k: (None if v is None else v == s) for k, v in trends(t).items()}
    return tr


def nifty(way, tp, sl="next", src=None):
    return tag(bt.backtest(way, sl, tp, fine=src or NW))


def stocks(way, tp, sl="next", src=None):
    return tag(sx.trades(way, tp, src or sx.FIVE, sl_rule=sl))


NW, N1 = bt.walked(bt.FINE), bt.walked(bt.ONE)


def line(tr):
    if not tr:
        return "  0"
    n = len(tr)
    return (f"{n:5d} {100 * sum(t['points'] > 0 for t in tr) / n:5.1f}% {sum(t['r'] for t in tr) / n:+.3f} "
            f"{sum(t['net_r'] for t in tr) / n:+.3f}")


def avg(tr, key="net_r"):
    return sum(t[key] for t in tr) / len(tr) if tr else 0


def pick(tr, k, side):
    return [t for t in tr if t["with"].get(k) is side]


if __name__ == "__main__":
    days = list(bt.FINE)
    half = set(days[:30])
    early = lambda tr: [t for t in tr if t["day"] in half]          # noqa: E731
    late = lambda tr: [t for t in tr if t["day"] not in half]       # noqa: E731
    SETS = {(lab, sl, way, tp): fn(way, tp, sl) for lab, fn in (("NIFTY", nifty), ("STOCKS", stocks))
            for sl in ("next", "start") for way in (1, 2) for tp in (1, 1.5, 2)}
    print("n, won, R before costs, R after costs\n\n1. Your stop (past the next level), 1.5R, every filter")
    for lab in ("NIFTY", "STOCKS"):
        for way in (1, 2):
            tr = SETS[lab, "next", way, 1.5]
            print(f"\n{lab} way {way}  none", line(tr))
            for k in tr[0]["with"]:
                print(f"   {k:32s} with {line(pick(tr, k, True))} | against {line(pick(tr, k, False))}")
    print("\n2. How many filter results are above zero after costs (25+ trades in each half)")
    for lab in ("NIFTY", "STOCKS"):
        for sl in ("next", "start"):
            tried = plus = both = 0
            for (a, b, way, tp), tr in SETS.items():
                if (a, b) != (lab, sl):
                    continue
                for k in tr[0]["with"]:
                    for side in (True, False):
                        x = pick(tr, k, side)
                        tried += 1
                        plus += avg(x) > 0
                        both += avg(early(x)) > 0 and avg(late(x)) > 0
            print("  ", lab, "SL", sl, "tried", tried, "above zero", plus, "above zero in both halves", both)
    print("\n3. Best filter of the first 30 days, judged on the last 30")
    for key, tr in SETS.items():
        floor = 15 if key[0] == "NIFTY" else 100
        c = [(avg(early(x)), k, side, x) for k in tr[0]["with"] for side in (True, False)
             for x in [pick(tr, k, side)] if len(early(x)) >= floor]
        v, k, side, x = max(c, key=lambda z: z[0])
        print("  ", key, "with" if side else "against", k, "| first", line(early(x)), "| last", line(late(x)), "| no filter last", line(late(tr)))
    print("\n4. Every NIFTY / STOCKS result above zero after costs in both halves, and the same filter on the other")
    for (lab, sl, way, tp), tr in SETS.items():
        for k in tr[0]["with"]:
            for side in (True, False):
                x = pick(tr, k, side)
                if len(x) >= 30 and avg(early(x)) > 0 and avg(late(x)) > 0:
                    o = pick(SETS["STOCKS" if lab == "NIFTY" else "NIFTY", sl, way, tp], k, side)
                    print("  ", lab, sl, "way", way, tp, "with" if side else "against", k, line(x), "days", len({t["day"] for t in x}),
                          "| first", line(early(x)), "| last", line(late(x)), "| other market", line(o))
    x1 = nifty(1, 2, "start", N1)
    print("\n5. 1m candles, 2-30 Dec: NIFTY SL start way 1 2R against 15m EMA20 vs EMA50", line(pick(x1, "own 15m EMA20 vs EMA50", False)),
          "| same days 5m", line([t for t in pick(SETS["NIFTY", "start", 1, 2], "own 15m EMA20 vs EMA50", False) if t["day"] in bt.ONE]))
