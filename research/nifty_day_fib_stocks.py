"""Research only (lakky, 2026-12-31): "if we go with 1.5r or 2r and try it with top 10 stocks".

The rules of research/nifty_day_fib_backtest.py on the 10 biggest NSE stocks, TP 1R / 1.5R / 2R, same 0.30% pullback.
Cost: 0.1063% a round trip, what the live NSE scoring uses; also shown at 0.03% (futures).

    python research/nifty_day_fib_stocks.py
"""
import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nifty_day_fib_backtest as bt  # noqa: E402

NAMES = "RELIANCE HDFCBANK BHARTIARTL ICICIBANK SBIN TCS BAJFINANCE LT SUNPHARMA KOTAKBANK".split()
STOCK_COST = .1063
RAW = {n: {tf: bt.load(f"{n}_{tf}.csv") for tf in ("15m", "5m", "1m")} for n in NAMES}
FIVE = {n: bt.walked(RAW[n]["5m"]) for n in NAMES}
ONE = {n: bt.walked(RAW[n]["1m"]) for n in NAMES}


def trades(way, tp, src, names=NAMES, **kw):
    return [t for n in names for t in bt.backtest(way, tp_r=tp, fine=src[n], b15s=RAW[n]["15m"], cost=STOCK_COST, name=n, **kw)]


def st(tr):
    n = len(tr)
    gross = [100 * t["points"] / t["entry"] for t in tr]
    fut = [(g - .03) / (100 * t["risk"] / t["entry"]) for g, t in zip(gross, tr)]
    return dict(n=n, win=round(100 * sum(t["points"] > 0 for t in tr) / n, 1), avg_r=round(sum(t["r"] for t in tr) / n, 3),
                net_r=round(sum(t["net_r"] for t in tr) / n, 3), fut_r=round(sum(fut) / n, 3),
                gross_pct=round(sum(gross) / n, 4), sum_r=round(sum(t["r"] for t in tr), 1), sum_net=round(sum(t["net_r"] for t in tr), 1))


def luck(tr, reps=1500):
    by = {}
    for t in tr:
        x = by.setdefault(t["day"], [0, 0])
        x[0] += t["r"]
        x[1] += 1
    v, rnd = list(by.values()), random.Random(7)
    a = sorted(sum(x[0] for x in p) / sum(x[1] for x in p) for p in (rnd.choices(v, k=len(v)) for _ in range(reps)))
    return round(a[int(.05 * reps)], 2), round(a[int(.95 * reps)], 2)


if __name__ == "__main__":
    keep = []
    for way in (1, 2):
        for tp in (1, 1.5, 2):
            tr = trades(way, tp, FIVE)
            keep += [dict(t, tp_r=tp) for t in tr]
            dec = {d for n in NAMES for d in ONE[n]}
            print(f"\nWAY {way} TP {tp}R", st(tr), "90% range", luck(tr), "median risk %",
                  round(sorted(100 * t["risk"] / t["entry"] for t in tr)[len(tr) // 2], 3))
            print("   Dec 1m", st(trades(way, tp, ONE)), "| same days 5m", st([t for t in tr if t["day"] in dec]))
            for m in ("2026-10", "2026-11", "2026-12"):
                print("  ", m, st([t for t in tr if t["day"][:7] == m]))
            print("   levels", [(k, st([t for t in tr if t["level"] == k])["avg_r"]) for k in (1, 2, 3, 4)])
            for n in NAMES:
                x = st([t for t in tr if t["symbol"] == n])
                print("     ", n, x["n"], x["win"], x["avg_r"], x["net_r"])
    print("\nbigger pullback (stocks move more than Nifty)")
    for back in (.3, .5, .8):
        print(back, [(w, tp, st(trades(w, tp, FIVE, back=back))) for w in (1, 2) for tp in (1.5, 2)])
    with open(bt.HERE / "stock_trades.csv", "w", newline="") as f:
        w = csv.DictWriter(f, keep[0].keys())
        w.writeheader()
        w.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in t.items()} for t in keep)
