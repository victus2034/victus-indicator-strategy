"""Research only: the one lead of nifty_day_fib_filters.py (Nifty, finished fib, SL past the swing's start, only against
the 15m EMA20 / EMA50 trend) on ~460 days of 1h candles it was not picked on. The fib is then drawn on 1h candles, so
it is a rough copy: the 60 days both have show how alike. 15m EMA20 / 50 span 5 / 12.5 hours = 1h EMA5 / EMA13.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nifty_day_fib_backtest as bt  # noqa: E402
import nifty_day_fib_filters as f  # noqa: E402
import nifty_day_fib_stocks as sx  # noqa: E402

H = bt.load("nifty_1h.csv")
W = bt.walked(H)
rows = [(d, b) for d, bars in H.items() for b in bars]
c = [b[4] for _, b in rows]
PAIRS = {"EMA5 vs EMA13": (5, 13), "EMA20 vs EMA50": (20, 50)}
E = {n: f.ema(c, n) for n in (5, 13, 20, 50)}
at = {}
for i, (d, b) in enumerate(rows):
    at.setdefault(d, []).append((int(b[0][:2]) * 60 + int(b[0][3:]) + 60, i))


def trend(t, pair):
    m = int(t["fill"][:2]) * 60 + int(t["fill"][3:5])
    i = [i for k, i in at[t["day"]] if k <= m]
    return f.sign(E[pair[0]][i[-1]], E[pair[1]][i[-1]]) if i else None


new = set(bt.FINE)
for tp in (1, 1.5, 2):
    tr = bt.backtest(1, "start", tp, fine=W, b15s=H, size=60)
    for name, pair in PAIRS.items():
        for side in ("against", "with"):
            x = [t for t in tr if (g := trend(t, pair)) and (g == (1 if t["side"] == "buy" else -1)) == (side == "with")]
            old = [t for t in x if t["day"] not in new]
            print(f"{tp}R 1h {name} {side:7s} unseen days {f.line(old)} on {len({t['day'] for t in old})} days, 90% range before costs "
                  f"{sx.luck(old, 1000)} | the 60 known days {f.line([t for t in x if t['day'] in new])}")
    print(f"{tp}R no filter, unseen days", f.line([t for t in tr if t["day"] not in new]))
print("days", len(H), "unseen", len(set(H) - new), min(H), max(H))
