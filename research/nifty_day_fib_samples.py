"""Sample photos of the day-fib touch rules for lakky to confirm (research/nifty_day_fib.py). Not a backtest."""
import csv
import sys
from collections import OrderedDict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nifty_day_fib import D, run  # noqa: E402

OUT = Path(sys.argv[1])
UP, DN, INK, MUT, BLUE = "#089981", "#F23645", "#131722", "#6A6D78", "#2962FF"
F = (.34, .45, .55, .66)
FINE = OrderedDict()
for r in csv.DictReader(open(Path(__file__).parent / "out/nifty_day_fib/nifty_5m.csv")):
    FINE.setdefault(r["ist"][:10], []).append([r["ist"][11:]] + [float(r[k]) for k in "ohlc"])
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12, "text.color": INK})


def fmt(x):
    return f"{x:,.1f}"


def mins(t):
    return int(t[:2]) * 60 + int(t[3:])


def candles(ax, b, x0=0):
    for i, (_, o, h, l, c) in enumerate(b):
        col = UP if c >= o else DN
        ax.plot([x0 + i] * 2, [l, h], color=col, lw=1.3, zorder=3)
        ax.add_patch(Rectangle((x0 + i - .33, min(o, c)), .66, max(abs(c - o), .6), color=col, zorder=4, lw=0))


def fib(ax, b, x0=0, x1=None):
    O, E, ot, et, ft = run(b, "pct", .3)
    ts = [x[0] for x in b]
    s, R = (1 if E > O else -1), abs(E - O)
    lv = [E - s * f * R for f in F]
    x1 = x0 + len(b) if x1 is None else x1
    for a, c in ((0, 1), (2, 3)):
        ax.add_patch(Rectangle((x0 - .5, min(lv[a], lv[c])), x1 - x0, abs(lv[a] - lv[c]), fc="#D4EDE9", ec="#6CC3BA", lw=1, zorder=1))
    ax.plot([x0 + ts.index(ot), x0 + ts.index(et)], [O, E], color=INK, lw=1.2, ls=(0, (5, 4)), zorder=5)
    return O, E, ts.index(et), ts.index(ft) if ft else None, s, R, lv


def trade(day, s, R, lv, k, after):
    """One level: entry at the touch, SL past the next level + 25% of a box (L4: one box past), TP 1R, out at 15:15."""
    box = .11 * R
    nxt = lv[k + 1] if k < 3 else lv[3] - s * box
    e, sl = lv[k], nxt - s * .25 * box
    tp = e + s * abs(e - sl)
    fill = None
    for t, o, h, l, c in FINE[day]:
        if mins(t) < after:
            continue
        lo, hi = (l, h) if s > 0 else (-h, -l)
        if t >= "15:15" and fill:
            return dict(e=e, sl=sl, tp=tp, fill=fill, out=t, px=o, res="closed at 15:15")
        if not fill and lo <= s * e:
            fill = t
            if lo <= s * sl:
                return dict(e=e, sl=sl, tp=tp, fill=fill, out=t, px=sl, res="SL hit")
            continue
        if fill and lo <= s * sl:
            return dict(e=e, sl=sl, tp=tp, fill=fill, out=t, px=sl, res="SL hit")
        if fill and hi >= s * tp:
            return dict(e=e, sl=sl, tp=tp, fill=fill, out=t, px=tp, res="TP hit")
    return None


def xof(t):
    return (mins(t) - 555) / 15 - .33


def axes(ax, b, step=4):
    ax.set_xticks(range(0, len(b), step), [x[0] for x in b][::step])
    ax.yaxis.tick_right()
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.tick_params(length=0, colors=MUT)
    ax.grid(color="#EEF0F3", lw=.8, zorder=0)
    for sp in ax.spines.values():
        sp.set_visible(False)


def day(ax, d, after=None, show=True):
    """after = minutes from which touches count (None = from the swing's extreme on)."""
    b = D[d]
    O, E, ei, fi, s, R, lv = fib(ax, b)
    candles(ax, b)
    side = "BUY" if s > 0 else "SELL"
    start = 555 + 15 * (ei + 1) if after is None else after
    out = []
    for k, p in enumerate(lv):
        ax.text(-.9, p, f"L{k + 1}  {fmt(p)}", ha="right", va="center", fontsize=11.5, weight="bold")
        t = trade(d, s, R, lv, k, start)
        out.append(t)
        if t:
            col = UP if s > 0 else DN
            ax.plot(xof(t["fill"]), p, marker="^" if s > 0 else "v", ms=13, color=BLUE, mec="white", mew=1.5, zorder=8)
    ax.axvline(fi + .5, color="#FB8C00", lw=1.4, ls=(0, (4, 3)), zorder=2)
    axes(ax, b)
    ax.set_xlim(-5.2, len(b) + .5)
    lo, hi = min(x[3] for x in b), max(x[2] for x in b)
    ax.set_ylim(lo - .06 * (hi - lo), hi + .10 * (hi - lo))
    ax.text(fi + .7, hi + .07 * (hi - lo), f"fib fixed at {(555 + 15 * (fi + 1)) // 60}:{(555 + 15 * (fi + 1)) % 60:02d}", color="#B25F00", fontsize=11.5, va="center")
    return side, O, E, out


def table(fig, y, side, trades, x=.695):
    fig.text(x, y, "Each level is its own trade", fontsize=14, weight="bold")
    y -= .05
    for k, t in enumerate(trades):
        fig.text(x, y, f"L{k + 1}", fontsize=14, weight="bold", color=BLUE)
        if t:
            fig.text(x + .03, y, f"{side} {fmt(t['e'])} at {t['fill']}", fontsize=13, weight="bold")
            fig.text(x + .03, y - .038, f"SL {fmt(t['sl'])}   TP {fmt(t['tp'])}", fontsize=12.5)
            col = {"TP hit": UP, "SL hit": DN}.get(t["res"], MUT)
            fig.text(x + .03, y - .076, {"TP hit": "✔ ", "SL hit": "✘ "}.get(t["res"], "■ ") + f"{t['res']}" + ("" if "15:15" in t["res"] else f" {t['out']}"), fontsize=12.5, color=col, weight="bold")
        else:
            fig.text(x + .03, y, "not touched, no trade", fontsize=13, color=MUT)
        y -= .137
    return y


def head(fig, a, b):
    fig.text(.03, .945, a, fontsize=19, weight="bold")
    fig.text(.03, .897, b, fontsize=13, color=MUT)


# 1 - the same fibs as the screenshot
days = ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28"]
fig, ax = plt.subplots(figsize=(16, 8.6), dpi=130)
fig.subplots_adjust(left=.03, right=.94, top=.85, bottom=.07)
x = 0
ticks = []
for d in days:
    b = D[d]
    O, E, ei, fi, s, R, lv = fib(ax, b, x)
    candles(ax, b, x)
    ax.axvline(x - .5, color="#9AA0AA", lw=1, ls=(0, (6, 5)))
    ticks.append((x + 12, f"{int(d[-2:])} Dec: {'up swing = BUY day' if s > 0 else 'down swing = SELL day'}"))
    for k, p in enumerate(lv):
        ax.text(x + 24.2, p, f"L{k + 1}", fontsize=10.5, weight="bold", va="center", ha="right", zorder=9,
                bbox=dict(fc="white", ec="none", alpha=.75, pad=.8))
    x += len(b)
axes(ax, D[days[0]])
ax.set_xticks([t[0] for t in ticks], [t[1] for t in ticks])
ax.tick_params(axis="x", labelsize=12.5, colors=INK)
ax.set_xlim(-1, x)
head(fig, "1. The fib I draw: same as your chart", "Nifty 50, 15 min. Dashed line = the day's swing. L1 is the level price reaches first on the way back, L4 the deepest.")
fig.savefig(OUT / "1-same-fib-as-your-chart.png")

# 2, 3 - a sell day and a buy day
for n, d, title, sub in (
        (2, "2026-12-22", "2. Down swing: SELL when price comes back up to a level", "Nifty 50, 15 min, 22 Dec 2026"),
        (3, "2026-12-28", "3. Up swing: BUY when price comes back down to a level", "Nifty 50, 15 min, 28 Dec 2026. Here the 4 touches came in the fast 12:00 candle, before the fib was fixed.")):
    fig, ax = plt.subplots(figsize=(16, 9), dpi=130)
    fig.subplots_adjust(left=.02, right=.63, top=.86, bottom=.06)
    side, O, E, tr = day(ax, d)
    print(d, tr)
    head(fig, title, sub)
    y = table(fig, .83, side, tr)
    fig.text(.695, y - .0, "My reading, tell me if wrong:", fontsize=12.5, weight="bold")
    fig.text(.695, y - .125, "SL = just past the next level (your indicator's rule)\nTP = same distance as SL (1R)\nStill open at 15:15 = closed there", fontsize=12, color=INK, linespacing=1.6)
    fig.savefig(OUT / f"{n}-{side.lower()}-day.png")

# 4 - may a touch count before the fib is fixed?
fig, axs = plt.subplots(1, 2, figsize=(16, 8.6), dpi=130)
fig.subplots_adjust(left=.01, right=.955, top=.76, bottom=.12, wspace=.12)
for ax, after, a, col in ((axs[0], 690, "Way 1: wait until the fib is fixed", INK), (axs[1], None, "Way 2: trade the touch at once", INK)):
    side, O, E, tr = day(ax, "2026-12-24", after)
    print(after, tr)
    ax.set_title(a, fontsize=15, weight="bold", loc="left", pad=12)
    t = tr[0]
    ax.text(.0, -.115, "No trade: L1 was touched at 11:15, the fib was fixed at 11:30." if not t else
            f"L1 {side} {fmt(t['e'])} at {t['fill']}, SL {fmt(t['sl'])}, TP {fmt(t['tp'])}: {t['res']} {t['out']}.", transform=ax.transAxes, fontsize=13, weight="bold")
head(fig, "4. When may a touch count?", "Nifty 50, 15 min, 24 Dec 2026. The fib is fixed only after price pulls back 0.30% from the low, so L1 is often touched first.")
fig.savefig(OUT / "4-when-does-a-touch-count.png")
