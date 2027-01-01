"""Research only (lakky, 2026-12-31, "Yes" to: wait for a candle to close back in your direction, not the touch).

A closed 15m candle that traded a level of the day fib and closed back on the trade's side is the signal; "colour"
also asks for a candle in the trade's direction (green buy, red sell). In at the next candle's open. One candle is one
trade, at the deepest level it took back; each level once per fib.
  way 1  the fib is fixed by that candle's close at the latest (known then, so no look-ahead)
  way 2  the running fib is enough
Stops: "next" past the next level (lakky's), "wick" past the signal candle's own end, "start" past the swing's start,
each + 2.75% of the swing. TP 1R / 1.5R / 2R from the real entry, out at 15:15.

    python research/nifty_day_fib_close.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nifty_day_fib_backtest as bt  # noqa: E402
import nifty_day_fib_stocks as sx  # noqa: E402


def mins(t):
    return int(t[:2]) * 60 + int(t[3:5])


def closes(way, stop, tp_r, fine, b15s, cost, colour=False, name="NIFTY", size=15):
    out = []
    for d, b15 in b15s.items():
        bars = fine.get(d)
        if not bars or b15[0][0] != "09:15":
            continue
        done = set()
        for i in range(1, len(b15)):
            t, o, h, l, c = b15[i]
            O0, E0, _ = bt.state(b15[:i])
            O, E, fixed = bt.state(b15[:i + 1])
            if (O, E) != (O0, E0) or O == E or (way == 1 and not fixed):
                continue                                   # this candle moved the swing: no pullback signal
            s, R = (1 if E > O else -1), abs(E - O)
            took = [k for k in range(4) if (k, O, E) not in done
                    and s * ((l if s > 0 else h) - (E - s * bt.F[k] * R)) <= 0 < s * (c - (E - s * bt.F[k] * R))]
            if not took or (colour and s * (c - o) <= 0):
                continue
            j = next((j for j, x in enumerate(bars) if mins(x[0]) >= mins(t) + size), None)
            if j is None or bars[j][0] >= "15:15":
                continue
            k, e = max(took), bars[j][1]
            sl = {"next": bt.plan(O, E, k, "next", 1)[2], "start": bt.plan(O, E, k, "start", 1)[2],
                  "wick": (l if s > 0 else h) - s * .0275 * R}[stop]
            done |= {(x, O, E) for x in took}
            if s * (e - sl) <= 0:
                continue
            risk = abs(e - sl)
            xt, xp, why = bt.follow(bars, j, s, e, sl, e + s * tp_r * risk)
            pts = s * (xp - e)
            out.append(dict(symbol=name, way=way, day=d, level=k + 1, side="buy" if s > 0 else "sell", fill=bars[j][0],
                            entry=e, sl=sl, out=xt, exit=xp, why=why, risk=risk, points=pts, r=pts / risk,
                            net_r=(pts - e * cost / 100) / risk, net=pts - e * cost / 100))
    return out


def nifty(way, stop, tp, colour=False, fine=None):
    return closes(way, stop, tp, fine or NW, bt.D, bt.COST, colour)


def stocks(way, stop, tp, colour=False, src=None):
    return [t for n in sx.NAMES for t in closes(way, stop, tp, (src or sx.FIVE)[n], sx.RAW[n]["15m"], sx.STOCK_COST, colour, n)]


NW, N1 = bt.walked(bt.FINE), bt.walked(bt.ONE)
H = bt.load("nifty_1h.csv")


def line(tr):
    n = len(tr)
    return "0" if not n else (f"{n:5d} {100 * sum(t['points'] > 0 for t in tr) / n:4.0f}% {sum(t['r'] for t in tr) / n:+.3f} "
                              f"{sum(t['net_r'] for t in tr) / n:+.3f}")


if __name__ == "__main__":
    days = list(bt.FINE)
    first = set(days[:30])
    print("n, won, R before costs, R after costs")
    for lab, fn, one in (("NIFTY", nifty, N1), ("STOCKS", stocks, sx.ONE)):
        for stop in ("next", "wick", "start"):
            for way in (1, 2):
                for colour in (False, True):
                    for tp in (1, 1.5, 2):
                        tr = fn(way, stop, tp, colour)
                        a, b = [t for t in tr if t["day"] in first], [t for t in tr if t["day"] not in first]
                        print(f"{lab:6s} SL {stop:5s} way {way} {'colour' if colour else 'close ':6s} {tp}R  {line(tr)} | {line(a)} | {line(b)}"
                              + f" | Dec 1m {line(fn(way, stop, tp, colour, one))}" + (f" | range {sx.luck(tr, 500)}" if tp == 1.5 else ""))
    walk, new = bt.walked(H), set(bt.FINE)
    print("\nNIFTY drawn on 1h candles (rough), 410 days before the 60 | the 60 days")
    for stop in ("next", "wick", "start"):
        for way in (1, 2):
            for tp in (1, 1.5, 2):
                tr = closes(way, stop, tp, walk, H, bt.COST, size=60)
                print(f"SL {stop:5s} way {way} {tp}R", line([t for t in tr if t["day"] not in new]), "|", line([t for t in tr if t["day"] in new]))
