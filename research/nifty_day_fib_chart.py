"""Result chart of research/nifty_day_fib_backtest.py (trades.csv)."""
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rows = list(csv.DictReader(open(Path(__file__).parent / "out/nifty_day_fib/trades.csv")))
INK, MUT, A, B = "#131722", "#6A6D78", "#2a78d6", "#eb6834"
fig, axs = plt.subplots(1, 2, figsize=(16, 8), dpi=130, sharey=True)
fig.subplots_adjust(left=.06, right=.93, top=.78, bottom=.09, wspace=.2)
days = sorted({r["day"] for r in rows})
allday = [d for d in days]
for ax, way, name in ((axs[0], "1", "Way 1: only the finished fib"), (axs[1], "2", "Way 2: trade the touch at once")):
    tr = [r for r in rows if r["way"] == way]
    for key, col, lab in (("points", A, "before costs"), ("net", B, "after costs")):
        run, y = 0, []
        for d in allday:
            run += sum(float(r[key]) for r in tr if r["day"] == d)
            y.append(run)
        ax.plot(range(len(allday)), y, color=col, lw=2.4)
        ax.text(len(allday), y[-1], f"{lab}\n{y[-1]:+,.0f}", va="center", fontsize=12, weight="bold", color=INK)
        ax.plot(len(allday) - 1, y[-1], "o", color=col, ms=8)
    w = sum(float(r["points"]) > 0 for r in tr)
    ax.set_title(f"{name}\n{len(tr)} trades, {100 * w / len(tr):.0f}% won", loc="left", fontsize=14, weight="bold", color=INK)
    ax.axhline(0, color=MUT, lw=1)
    first = [next(i for i, d in enumerate(allday) if d[:7] == m) for m in ("2026-10", "2026-11", "2026-12")]
    ax.set_xticks(first, ["Oct", "Nov", "Dec"], fontsize=12)
    ax.tick_params(length=0, colors=MUT, labelleft=True)
    ax.grid(axis="y", color="#EEF0F3")
    for sp in ax.spines.values():
        sp.set_visible(False)
fig.text(.06, .935, "Nifty day fib touches: both ways lose", fontsize=19, weight="bold", color=INK)
fig.text(.06, .89, "Running total in Nifty points, 1 Oct to 30 Dec 2026, 15 min chart. Costs = 0.03% a round trip (about 7.5 points).", fontsize=13, color=MUT)
fig.savefig(sys.argv[1])
