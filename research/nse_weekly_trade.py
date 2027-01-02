"""Trading weekly trendlines both ways on the Nifty 50, 2R and 2.5R (lakky, 2027-01-02: "buying and selling").

Buys as in nse_weekly_invest_r.py. Sells are the mirror on support lines: `break` opens above the line and closes under it,
SL = the line; `near` closes above it, at most 2% away, SL = that week's high; `now` SL = the high of the week before.
One trade a stock at a time; a week that gives both a buy and a sell is left out. Cost 0.25% both ways.

`crypto` / `crypto-all`: the watchlist's coins / with the 75 faded ones (weekly_trade_crypto_data.py), Monday-Sunday UTC weeks,
cost 0.13%, and buys pay 0.03% a day of funding (the usual 0.01% each 8 hours; sells are credited nothing).
"""
import bisect
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.nse_weekly_invest import COST, START, fall, members, weekly            # noqa: E402
from research.nse_weekly_invest_r import load                                # noqa: E402
from research.nse_weekly_invest_r import signals as buys                     # noqa: E402
from research.weekly_trade_crypto_data import FADED, MINE, ONLY                # noqa: E402
from trendlines import SUPPORT, build_trendlines                             # noqa: E402

member = lambda n, d: n in members(d)          # noqa: E731
SETS = {"2022-26": (START, "9999", member), "2010-21": ("2010-01-01", "2021-12-31", lambda n, d: True),
        "crypto": (START, "9999", lambda n, d: True), "crypto-all": (START, "9999", lambda n, d: True)}
CRYPTO = Path(__file__).resolve().parent / "out" / "nse_weekly_invest" / "crypto"


def sells(s, kind, near=2.0):
    out, O = {}, s.w.O.to_numpy()
    for x in build_trendlines(list(s.H), list(s.L), list(s.C), 10, 6, history=True):
        if x.kind != SUPPORT:
            continue
        if kind == "near":
            for b in range(x.created, min(v for v in (x.broken_at, x.trimmed_at, s.n - 1) if v is not None) + 1):
                y = x.price_at(b)
                if b != x.broken_at and y > 0 and 0 <= (1 - y / s.C[b]) * 100 <= near:
                    out[b] = s.H[b]
            continue
        b = x.broken_at
        if b is None or b <= x.created or not x.live_during(b):
            continue
        y = x.price_at(b)
        if kind == "now":
            out[b] = s.H[b - 1]
        elif O[b] > y:
            out[b] = min(y, out.get(b, 1e18))
    return out


def walk(s, b, side, target, sl=None, pct=None):
    if b + 1 >= s.n:
        return None
    k = bisect.bisect_left(s.days, s.first[b + 1])
    D, entry = s.arr, s.arr[bisect.bisect_left(s.days, s.first[b + 1])][0]
    sl = entry * (1 - side * pct / 100) if pct else sl
    risk = (entry - sl) * side
    if risk <= 0:
        return None
    tp, px, done, j = entry + side * target * risk, D[-1][3], False, len(D) - 1
    for i in range(k, len(D)):
        o, h, lo = D[i][:3]
        if (lo <= sl) if side > 0 else (h >= sl):
            px, done, j = (sl if i == k else min(o, sl) if side > 0 else max(o, sl)), True, i
            break
        if (h >= tp) if side > 0 else (lo <= tp):
            px, done, j = (tp if i == k else max(o, tp) if side > 0 else min(o, tp)), True, i
            break
    days = (pd.Timestamp(s.days[j]) - pd.Timestamp(s.days[k])).days
    ret = (side * (px * D[j][4] / D[k][4] / entry - 1) - (s.cost if done else s.cost / 2) / 100) * 100 - (s.funding * days if side > 0 else 0)
    return dict(stock=s.name, side=side, sig=s.last[b], buy=s.days[k], sell=s.days[j], done=done, ret=ret, risk=risk / entry * 100,
                r=ret / (risk / entry * 100), hit=done and (px - entry) * side > 0, week=bisect.bisect_right(s.first, s.days[j]) - 1,
                entry=entry, sl=sl, px=px, b=b)


def run(stocks, kind, target, which, sides=(1, -1)):
    since, until, ok = SETS[which]
    out = []
    for s in stocks.values():
        got = {side: s.both[kind][side] for side in sides}
        free = 0
        for b in sorted(set().union(*got.values())):
            side = [x for x in sides if b in got[x]]
            if not since <= s.last[b] <= until or b < free or not ok(s.name, s.last[b]) or len(side) > 1:
                continue
            t = walk(s, b, side[0], target, sl=got[side[0]][b])
            if t:
                out.append(t)
                free = t["week"] if t["done"] else s.n
    return out


def luck(stocks, trades, target, which):
    ok, rng, rows = SETS[which][2], np.random.default_rng(1), []
    for t in trades:
        o = []
        for s in stocks.values():
            b = np.searchsorted(s.first, t["buy"], side="right") - 2
            if s.name != t["stock"] and ok(s.name, t["sig"]) and b >= 20 and s.first[b + 1] == t["buy"]:
                o.append(walk(s, b, t["side"], target, pct=t["risk"])["r"])
        if o:
            rows.append((t["buy"][:7], t["r"], np.mean(o)))
    d = pd.DataFrame(rows, columns=["m", "r", "o"])
    q = [g.to_numpy() for _k, g in d.groupby(pd.PeriodIndex(d.m, freq="Q"))[["r", "o"]]]
    boot = np.array([np.concatenate([q[i] for i in rng.integers(0, len(q), len(q))]).mean(axis=0) for _ in range(2000)])
    return d.o.mean(), (d.r - d.o).mean(), *np.percentile(boot[:, 0], [5, 95]), *np.percentile(boot[:, 0] - boot[:, 1], [5, 95])


class Coin:
    cost, funding = 0.13, 0.03

    def __init__(self, name):
        d = pd.read_csv(CRYPTO / f"{name}.csv", names=["ts", "Open", "High", "Low", "Close"])
        d.index = pd.to_datetime(d.ts, unit="s").dt.strftime("%Y-%m-%d")
        d["f"] = 1.0
        if name in ONLY:
            d = d[(d.index >= ONLY[name][0]) & (d.index <= ONLY[name][1])].copy()
        self.name, self.d, self.w = name, d, weekly(d)
        w, self.n = self.w, len(self.w)
        self.H, self.L, self.C = (w[c].to_numpy() for c in "HLC")
        self.first, self.last, self.days = list(w["first"]), list(w["last"]), list(d.index)
        self.arr = d[["Open", "High", "Low", "Close", "f"]].to_numpy().tolist()


def load_crypto(faded):
    names = [n for n in dict.fromkeys(MINE + (FADED if faded else [])) if (CRYPTO / f"{n}.csv").exists()]
    coins = {n: Coin(n) for n in names}
    return {n: c for n, c in coins.items() if c.n > 30}, SimpleNamespace(days=coins["BTC"].days)


def main():
    which = sys.argv[1]
    if which.startswith("crypto"):
        stocks, nifty = load_crypto(which == "crypto-all")
        print(len(stocks), "coins")
    else:
        stocks, nifty = load()
        for s in stocks.values():
            s.cost, s.funding = COST, 0
    for s in stocks.values():
        s.both = {k: {1: buys(s, k), -1: sells(s, k)} for k in ("break", "near", "now")}
        s.px, s.op = (s.d.Close * s.d.f).to_dict(), (s.d.Open * s.d.f).to_dict()
    save = []
    for kind in ("break", "near", "now"):
        for target in (2, 2.5):
            for label, sides in (("buy", (1,)), ("sell", (-1,)), ("both", (1, -1))):
                t = run(stocks, kind, target, which, sides)
                r = np.array([x["r"] for x in t])
                o, e, lo, hi, elo, ehi = luck(stocks, t, target, which)
                seq = np.cumsum([x["r"] for x in sorted(t, key=lambda x: x["sell"])])
                dd = (seq - np.maximum.accumulate(np.maximum(seq, 0))).min()
                text = (f"{which} {kind:5s} {target}R {label:4s} n {len(t):3d} hit {sum(x['hit'] for x in t):3d} sl {sum(x['done'] and not x['hit'] for x in t):3d} "
                        f"open {sum(not x['done'] for x in t):2d} avg {r.mean():+.2f}R (90% {lo:+.2f} to {hi:+.2f}) total {r.sum():+.1f} dd {dd:.0f}R "
                        f"{np.mean([x['ret'] for x in t]):+.2f}% risk {np.median([x['risk'] for x in t]):.1f}% | other stocks {o:+.2f} edge {e:+.2f} ({elo:+.2f} to {ehi:+.2f})")
                if which != "2010-21":
                    c, used, took = short_account(stocks, nifty, t)
                    yr = pd.Series(r).groupby([x["buy"][:4] for x in t]).sum().round(1).to_dict()
                    text += f" | 1 lakh -> {c[-1]:,.0f} fall {fall(c):.0f}% in use {used:.0f}% | {yr}"
                    if label == "both":
                        save += [dict(test=kind, target_R=target, side="buy" if x["side"] > 0 else "sell", stock=x["stock"], entry_date=x["buy"],
                                      entry=x["entry"], stop_loss=x["sl"], risk_pct=x["risk"], exit_date=x["sell"], exit=x["px"],
                                      result_pct_after_costs=x["ret"], result_R=x["r"], still_open="" if x["done"] else "yes") for x in t]
                print(text, flush=True)
    if save:
        pd.DataFrame(save).round(2).to_csv(Path(__file__).resolve().parent / f"out/nse_weekly_invest/trades_buy_sell_{which}.csv", index=False)


def short_account(stocks, nifty, trades, slots=10):
    """`account` for both sides: a place holds a tenth of the account, a sell gains what the price loses."""
    by = {}
    for t in sorted(trades, key=lambda t: t["stock"]):
        by.setdefault(t["buy"], []).append(t)
    cash, held, curve, used, took, last = 1e5, [], [], [], 0, {}
    worth = lambda h: h["put"] * (1 + h["side"] * (last[h["stock"]] / h["in"] - 1))      # noqa: E731
    for d in [x for x in nifty.days if x >= START]:
        value = cash + sum(worth(h) for h in held)
        for t in by.get(d, []):
            if len(held) < slots and cash > 1:
                put = min(cash, value / slots)
                held.append({**t, "put": put, "in": stocks[t["stock"]].op[d]})
                cash -= put
                took += 1
        for h in [h for h in held if h["done"] and h["sell"] == d]:
            cash += h["put"] * (1 + h["ret"] / 100)
            held.remove(h)
        for n, s in stocks.items():
            last[n] = s.px.get(d, last.get(n))
        curve.append(cash + sum(worth(h) for h in held))
        used.append(1 - cash / curve[-1])
    return curve, 100 * np.mean(used), took


if __name__ == "__main__":
    main()
