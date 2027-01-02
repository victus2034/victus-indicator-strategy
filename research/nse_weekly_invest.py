"""Investing on weekly trendline breaks, Nifty 50, cash buys only (lakky, 2027-01-02)."""
from pathlib import Path

OUT = Path(__file__).resolve().parent / "out" / "nse_weekly_invest"

NOW = """ADANIENT ADANIPORTS APOLLOHOSP ASIANPAINT AXISBANK BAJAJ-AUTO BAJFINANCE BAJAJFINSV BEL BHARTIARTL BSE CIPLA
COALINDIA DRREDDY EICHERMOT ETERNAL GRASIM HCLTECH HDFCBANK HDFCLIFE HINDALCO HINDUNILVR ICICIBANK INDIGO INFY ITC
JIOFIN JSWSTEEL KOTAKBANK LT M&M MARUTI MAXHEALTH NESTLEIND NTPC ONGC POWERGRID RELIANCE SBILIFE SHRIRAMFIN SBIN
SUNPHARMA TCS TATACONSUM TMPV TATASTEEL TECHM TITAN TRENT ULTRACEMCO""".split()
# (first day in the new index, out, in): Wikipedia's table to 2025, NSE's releases of Feb and Aug 2026 after it
CHANGES = [("2022-03-31", ["IOC"], ["APOLLOHOSP"]), ("2022-09-30", ["SHREECEM"], ["ADANIENT"]),
           ("2023-07-13", ["HDFC"], ["LTM"]), ("2024-03-28", ["UPL"], ["SHRIRAMFIN"]),
           ("2024-09-30", ["DIVISLAB", "LTM"], ["BEL", "TRENT"]), ("2025-03-28", ["BPCL", "BRITANNIA"], ["JIOFIN", "ETERNAL"]),
           ("2025-09-30", ["HEROMOTOCO", "INDUSINDBK"], ["INDIGO", "MAXHEALTH"]), ("2026-09-30", ["WIPRO"], ["BSE"])]


def members(day):
    """The Nifty 50 on a day from 2021-04-01 on, walked back from today's list."""
    held = set(NOW)
    for when, out, came in reversed(CHANGES):
        if day < when:
            held = (held - set(came)) | set(out)
    return held


def all_symbols():
    names = set(NOW)
    for _when, out, came in CHANGES:
        names |= set(out) | set(came)
    return sorted(f"{n}.NS" for n in names)


# ---------------------------------------------------------------- the backtest
import random    # noqa: E402
import sys       # noqa: E402

import numpy as np    # noqa: E402
import pandas as pd   # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trendlines import RESISTANCE, SUPPORT, build_trendlines   # noqa: E402

START, COST = "2022-01-01", 0.25      # % for a buy and a sell together: STT 0.1% each side, stamp, exchange, GST, DP
# Old prices Yahoo left on the wrong scale: (stock, first day of the new scale, factor). TMPV: the demerger of Tata Motors'
# trucks (None = the gap at that open). TRENT: its 1:2 bonus of 4 Jun 2026 is only taken out of the prices since 1 Jan 2026.
# RELIANCE (Jio), ITC (Hotels) and HINDUNILVR (Kwality) are already on one scale.
RESCALE = {"TMPV": ("2025-10-14", None), "TRENT": ("2026-01-01", 2 / 3)}


def daily(name):
    d = pd.read_csv(OUT / f"{name}.csv.gz", index_col="date")
    d = d.dropna(subset=["Open", "High", "Low", "Close"])
    flat = (d.Volume == 0) & (d.High == d.Low)
    d = d[~flat & (d[["Open", "High", "Low", "Close"]] > 0).all(axis=1)].copy()
    d["f"] = d["Adj Close"] / d["Close"]
    return d


def rescaled(d, name):
    if name not in RESCALE:
        return d
    day, factor = RESCALE[name]
    i = d.index.get_loc(day)
    d.loc[d.index[:i], ["Open", "High", "Low", "Close"]] *= factor or d.Open.iloc[i] / d.Close.iloc[i - 1]
    return d


def weekly(d):
    """Monday-Friday candles; AO / AC = first open and last close with dividends put back in."""
    w = pd.PeriodIndex(pd.to_datetime(d.index), freq="W-SUN")
    g = d.assign(AO=d.Open * d.f, AC=d.Close * d.f, day=d.index).groupby(w)
    return pd.DataFrame({"O": g.Open.first(), "H": g.High.max(), "L": g.Low.min(), "C": g.Close.last(),
                         "AO": g.AO.first(), "AC": g.AC.last(), "first": g.day.first(), "last": g.day.last()})


class Stock:
    def __init__(self, name):
        self.name, self.d = name, rescaled(daily(name + ".NS"), name)
        w = self.w = weekly(self.d)
        self.n = len(w)
        self.H, self.L, self.C, self.AO, self.AC = (w[c].to_numpy() for c in ("H", "L", "C", "AO", "AC"))
        self.first, self.last = list(w["first"]), list(w["last"])
        lines = build_trendlines(list(self.H), list(self.L), list(self.C), 10, 6, history=True)
        ok = [x for x in lines if x.broken_at is not None and x.broken_at > x.created and x.live_during(x.broken_at)]
        self.up = sorted({x.broken_at for x in ok if x.kind == RESISTANCE})
        self.down = {x.broken_at for x in ok if x.kind == SUPPORT}
        self.ma = pd.Series(self.C).rolling(40).mean().to_numpy()
        self.lines = ok


def exit_bar(s, b, rule):
    """The week whose close says sell (the sale is at the next week's open), or None. b = the break week."""
    top, above, e = s.C[b], False, b + 1
    for k in range(b + 1, s.n):
        c, top = s.C[k], max(top, s.C[k])
        above = above or c > s.ma[k] or s.C[b] > s.ma[b]
        if rule == "line" and k in s.down:
            return k
        if rule == "ma40" and above and c < s.ma[k]:
            return k
        if rule == "trail20" and c < top * 0.8:
            return k
        if rule == "year" and k - e >= 51:
            return k
        if rule == "t30s15" and not 0.85 < c / s.w.O.iloc[e] < 1.30:
            return k
    return None


RULES = [("hold", "Never sell"), ("year", "Sell after 1 year"), ("ma40", "Sell when a week closes under the 40-week average"),
         ("trail20", "Sell when a week closes 20% under its highest close"), ("line", "Sell when a week closes under a support trendline"),
         ("t30s15", "Sell at +30% or -15% (weekly close)")]


def trade(s, b, rule):
    """Bought at the open of the week after b. None when that week is not there yet."""
    e = b + 1
    if e >= s.n:
        return None
    x = exit_bar(s, b, rule)
    if x is not None and x + 1 < s.n:
        out, day, done = s.AO[x + 1], s.first[x + 1], True
    else:
        out, day, done = s.AC[-1], s.last[-1], False
    gross = out / s.AO[e]
    return dict(stock=s.name, sig=s.last[b], buy=s.first[e], sell=day, done=done,
                ret=(gross * (1 - (COST if done else COST / 2) / 100) - 1) * 100, xb=(x + 1 if done else s.n), b=b)


def run(stocks, rule, allowed, since=START, signals=None, until="9999"):
    """One holding a stock at a time: a break while it is held is not bought again."""
    out = []
    for s in stocks.values():
        free = 0
        for b in (signals(s) if signals else s.up):
            if s.last[b] < since or s.last[b] > until or b < free or not allowed(s.name, s.last[b]):
                continue
            t = trade(s, b, rule)
            if t:
                out.append(t)
                free = t["xb"]
    return sorted(out, key=lambda t: (t["buy"], t["stock"]))


class Nifty:
    """The Nifty with dividends: NIFTYBEES closes (a growth fund); its opens are bad on Yahoo, so the index gives the open."""
    def __init__(self):
        i, f = daily("_NSEI"), daily("NIFTYBEES.NS")
        d = i[["Open", "Close"]].join(f[["Close"]].rename(columns={"Close": "fund"})).dropna()
        self.open, self.close = (d.Open / d.Close * d.fund).to_dict(), d.fund.to_dict()
        self.days = list(d.index)

    def at(self, day, table):
        k = np.searchsorted(self.days, day, side="right") - 1
        return table[self.days[k]]

    def ret(self, t):
        sell = self.at(t["sell"], self.open if t["done"] else self.close)
        return (sell / self.at(t["buy"], self.open) - 1) * 100


def xirr(flows):
    """Yearly % of dated cash flows (day, amount)."""
    t0 = pd.Timestamp(min(d for d, _a in flows))
    ys = [((pd.Timestamp(d) - t0).days / 365.25, a) for d, a in flows]
    lo, hi = -0.95, 5.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if sum(a / (1 + mid) ** y for y, a in ys) > 0:
            lo = mid
        else:
            hi = mid
    return lo * 100


def money(trades, rets, each=10_000):
    flows = [(t["buy"], -each) for t in trades] + [(t["sell"], each * (1 + r / 100)) for t, r in zip(trades, rets)]
    return sum(a for _d, a in flows), xirr(flows)


def summary(trades, nifty):
    r = [t["ret"] for t in trades]
    m = [nifty.ret(t) for t in trades]
    days = [(pd.Timestamp(t["sell"]) - pd.Timestamp(t["buy"])).days for t in trades]
    gain, pa = money(trades, r)
    ngain, npa = money(trades, m)
    top5 = sum(sorted(r)[-5:]) * 100
    return dict(n=len(r), open=sum(not t["done"] for t in trades), win=100 * np.mean([x > 0 for x in r]), avg=np.mean(r),
                med=np.median(r), best=max(r), worst=min(r), months=np.mean(days) / 30.44, gain=gain, pa=pa, ngain=ngain, npa=npa,
                beat=100 * np.mean([a > b for a, b in zip(r, m)]), top5=100 * top5 / gain if gain > 0 else float("nan"))


def portfolio(stocks, trades, nifty, slots=10, seed=0, start=100_000, since=START):
    """One account: a tenth of it into each break while a place is free, cash idle otherwise. Value at every week's close."""
    rnd = random.Random(seed)
    by_buy = {}
    for t in trades:
        by_buy.setdefault(t["buy"], []).append(t)
    days = [d for d in nifty.days if d >= since]
    px = {n: (s.d.Close * s.d.f).to_dict() for n, s in stocks.items()}
    opn = {n: (s.d.Open * s.d.f).to_dict() for n, s in stocks.items()}
    cash, held, curve, last, used = float(start), [], [], {}, []
    for d in days:
        for t in [t for t in held if t["done"] and t["sell"] <= d]:
            cash += t["units"] * opn[t["stock"]][t["sell"]] * (1 - COST / 200)
            held.remove(t)
        new = by_buy.get(d, [])
        rnd.shuffle(new)
        value = cash + sum(t["units"] * last[t["stock"]] for t in held)
        for t in new:
            if len(held) < slots and cash > 1:
                put = min(cash, value / slots)
                held.append({**t, "units": put * (1 - COST / 200) / opn[t["stock"]][d]})
                cash -= put
        for n in px:
            if d in px[n]:
                last[n] = px[n][d]
        curve.append(cash + sum(t["units"] * last[t["stock"]] for t in held))
        used.append(1 - cash / curve[-1])
    return days, curve, float(np.mean(used))


def fall(curve):
    c = np.array(curve)
    return float(((c / np.maximum.accumulate(c)) - 1).min() * 100)


def yearly(a, b, d0, d1):
    return ((b / a) ** (365.25 / (pd.Timestamp(d1) - pd.Timestamp(d0)).days) - 1) * 100


def edge(stocks, nifty, allowed, since, until="9999", weeks=(13, 26, 52)):
    """After a break, against the average of every index stock bought that same Monday and held as long."""
    rows = {}
    for w in weeks:
        table = {}
        for s in stocks.values():
            for b in range(60, s.n - 1 - w):
                if since <= s.last[b] <= until and allowed(s.name, s.last[b]):
                    monday = str(pd.Timestamp(s.last[b]).to_period("W-SUN"))
                    table.setdefault(monday, {})[s.name] = (s.AO[b + 1 + w] / s.AO[b + 1] - 1) * 100
        got = []
        for s in stocks.values():
            for b in s.up:
                monday = str(pd.Timestamp(s.last[b]).to_period("W-SUN"))
                if s.name in table.get(monday, {}):
                    others = [v for k, v in table[monday].items() if k != s.name]
                    got.append((monday[:7], table[monday][s.name], np.mean(others), table[monday][s.name] > np.median(others)))
        diff = pd.DataFrame(got, columns=["month", "r", "o", "up"])
        if not len(diff):
            continue
        # luck range: whole quarters are redrawn, as breaks come in bunches
        q = [g for _k, g in (diff.r - diff.o).groupby(pd.PeriodIndex(diff.month, freq="Q"))]
        rng = np.random.default_rng(1)
        means = [np.concatenate([q[i].to_numpy() for i in rng.integers(0, len(q), len(q))]).mean() for _ in range(2000)]
        rows[w] = (len(diff), diff.r.mean(), diff.o.mean(), (diff.r - diff.o).mean(), *np.percentile(means, [5, 95]),
                   100 * diff.up.mean())
    return rows


def main():
    stocks = {n[:-3]: Stock(n[:-3]) for n in all_symbols() if n != "HDFC.NS"}
    nifty = Nifty()
    member = lambda n, d: n in members(d)          # noqa: E731
    today = lambda n, d: n in NOW                  # noqa: E731
    end = nifty.days[-1]
    for title, allowed in (("Nifty 50 as it was on each date", member), ("Today's Nifty 50 (knows who did well)", today)):
        print(f"\n## {title}")
        for key, label in RULES:
            t = run(stocks, key, allowed)
            r = summary(t, nifty)
            p = [portfolio(stocks, t, nifty, seed=i) for i in range(15)]
            v = sorted(c[-1] for _d, c, _u in p)
            print(f"{label:58s} n {r['n']:3d} open {r['open']:3d} win {r['win']:.0f}% avg {r['avg']:+.1f}% med {r['med']:+.1f}% "
                  f"best {r['best']:+.0f} worst {r['worst']:+.0f} mo {r['months']:.1f} | 10k each: {r['gain']:+,.0f} {r['pa']:+.1f}%/y "
                  f"vs Nifty {r['ngain']:+,.0f} {r['npa']:+.1f}%/y beat {r['beat']:.0f}% top5 {r['top5']:.0f}% | 1 lakh -> {v[7]:,.0f} "
                  f"({v[0]:,.0f}-{v[-1]:,.0f}) fall {np.median([fall(c) for _d, c, _u in p]):.0f}% invested {100 * np.mean([u for *_x, u in p]):.0f}%")
    days = [d for d in nifty.days if d >= START]
    c = [nifty.close[d] for d in days]
    print(f"\nNifty 1 lakh -> {1e5 * c[-1] / nifty.open[days[0]]:,.0f}, {yearly(nifty.open[days[0]], c[-1], days[0], end):.1f}%/y, fall {fall(c):.0f}%")
    first = [s for n, s in stocks.items() if n in members(days[0])]
    for label, group in (("50 of Jan 2022 held (no HDFC)", first), ("today's 50 held", [stocks[n] for n in NOW])):
        curves = pd.DataFrame({s.name: (s.d.Close * s.d.f)[lambda x: x.index >= START] for s in group}).ffill()
        curves = curves / curves.bfill().iloc[0]
        tot = curves.fillna(1).mean(axis=1)
        print(f"{label}: 1 lakh -> {1e5 * tot.iloc[-1]:,.0f}, fall {fall(tot):.0f}%")
    print("\n## Is the break itself worth anything? against every other index stock bought the same Monday")
    for label, since, until, allowed in (("2022-26, members", START, "9999", member), ("2010-21, same 60 stocks", "2010-01-01", "2021-12-31", lambda n, d: True)):
        for w, x in edge(stocks, nifty, allowed, since, until).items():
            print(f"{label} {w:2d} weeks: {x[0]} breaks, {x[1]:+.1f}% vs others {x[2]:+.1f}%, edge {x[3]:+.1f}% (90% range {x[4]:+.1f} to {x[5]:+.1f}), beat the middle stock {x[6]:.0f}%")
    return stocks, nifty


if __name__ == "__main__":
    main()
