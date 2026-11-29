"""Research only: is a coin's volume CONSISTENT, not one spike week (lakky, 2026-11-29).

"i want to increase the cryptos number so do a audit for coindcx with million volume
and give me a proper list and also make sure constant volume is present"

For every CoinDCX USDT future (and Delta perp), 90 complete UTC days of daily traded
value (USDT; unit calibrated against the 24h ticker like volume_7d_30d_probe):
  avg7 / avg30 / avg90   averages (missing days count as zero)
  med30 / med90          median day
  min30                  the weakest day of the last 30
  share>=T (30d / 90d)   % of days at or above each threshold T
A coin is CONSISTENT at T when, on one venue: avg7 >= T, avg30 >= T, med30 >= T,
med90 >= T and >= 80% of the last 30 days and >= 70% of the last 90 days are >= T.
The tier is the highest T it is consistent at (100M / 50M / 25M / 10M).
Plus a Bitunix perp (alerts run on Bitunix), Delta listing, and the 2026-11-08
pump/dump chart check (coin_list_review.chart_check). Posts nothing, touches no state.
"""
import json
import math
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config                                                         # noqa: E402
from coindcx_volume_probe import bitunix_pairs                        # noqa: E402
from volume_7d_30d_probe import (COINDCX_CANDLES, COINDCX_RT, DAY, day_of, get,   # noqa: E402
                                 norm_base, pick_multiplier, window)
from coin_list_review import COMMODITIES, chart_check, delta_descriptions, is_xstock, pct  # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "volume_consistency"
TIERS = (100e6, 50e6, 25e6, 10e6)
DAYS = 90


def coindcx_daily():
    j = get(COINDCX_RT)
    prices = j.get("prices", j)
    tick = {}
    for key, rec in prices.items():
        if isinstance(rec, dict) and key.endswith("_USDT"):
            try:
                tick[key] = float(rec.get("v") or 0)
            except (TypeError, ValueError):
                tick[key] = 0.0
    start, end = window(DAYS + 1)
    raw = {}
    for key in tick:
        rows = []
        # two pages of ~46 days each, in case the API caps a request
        for a, b in ((start, start + 46 * DAY), (start + 46 * DAY, end + DAY)):
            p = get(COINDCX_CANDLES, {"pair": key, "from": a, "to": b, "resolution": "1D", "pcode": "f"})
            rr = p if isinstance(p, list) else (p.get("data") or [])
            rows += [(day_of(r["time"]), float(r.get("volume") or 0), float(r["close"]))
                     for r in rr if isinstance(r, dict) and "time" in r]
            time.sleep(0.05)
        raw[key] = sorted(set(rows))
    samples = []
    for key, rows in raw.items():
        done = [r for r in rows if r[0] < end]
        if done and tick[key] > 1e7:
            samples.append((tick[key], done[-1][1], done[-1][2]))
    best = pick_multiplier(samples)
    out = {}
    for key, rows in raw.items():
        base = key.removeprefix("B-").removesuffix("_USDT")
        out[norm_base(base)] = {t: best[2](v, c) for t, v, c in rows}
    return out, f"CoinDCX: {len(tick)} USDT futures; volume {best[0]} (median |log err| {best[1]:.2f}, {len(samples)} coins)"


def delta_daily():
    prods = get(config.DELTA_API_BASE_URL + "/v2/products",
                {"contract_types": "perpetual_futures", "page_size": 1000}).get("result") or []
    tick = {t["symbol"]: float(t.get("turnover_usd") or 0)
            for t in get(config.DELTA_API_BASE_URL + "/v2/tickers",
                         {"contract_types": "perpetual_futures"}).get("result") or []}
    start, end = window(DAYS + 1)
    raw, bases = {}, {}
    for p in prods:
        if p.get("contract_type") != "perpetual_futures" or p.get("state") != "live":
            continue
        sym = p["symbol"]
        cv = float(p.get("contract_value") or 1)
        r = get(config.DELTA_API_BASE_URL + "/v2/history/candles",
                {"symbol": sym, "resolution": "1d", "start": start, "end": end + DAY})
        raw[sym] = [(day_of(c["time"]), float(c.get("volume") or 0) * cv, float(c["close"]))
                    for c in (r.get("result") or [])]
        bases[sym] = (p.get("underlying_asset") or {}).get("symbol") or sym.removesuffix("USD")
        time.sleep(0.05)
    samples = []
    for sym, rows in raw.items():
        done = sorted(r for r in rows if r[0] < end)
        if done and tick.get(sym, 0) > 1e6:
            samples.append((tick[sym], done[-1][1], done[-1][2]))
    best = pick_multiplier(samples)
    out, syms = {}, {}
    for sym, rows in raw.items():
        nb = norm_base(bases[sym])
        out[nb] = {t: best[2](v, c) for t, v, c in rows}
        syms[nb] = sym
    return out, syms, f"Delta: {len(raw)} live perps; volume {best[0]} (median |log err| {best[1]:.2f}, {len(samples)} coins)"


def stats(daily):
    """daily {day: usdt} -> stats over complete days; missing days = 0."""
    _, end = window(0)
    series = [daily.get(end - i * DAY, 0.0) for i in range(DAYS, 0, -1)]   # oldest first
    s7, s30 = series[-7:], series[-30:]
    st = {"avg7": sum(s7) / 7, "avg30": sum(s30) / 30, "avg90": sum(series) / DAYS,
          "med30": statistics.median(s30), "med90": statistics.median(series), "min30": min(s30),
          "listed_days": sum(1 for v in series if v > 0)}
    for t in TIERS:
        st[f"sh30_{int(t / 1e6)}"] = sum(v >= t for v in s30) / 30
        st[f"sh90_{int(t / 1e6)}"] = sum(v >= t for v in series) / DAYS
    st["tier"] = next((int(t / 1e6) for t in TIERS if consistent(st, t)), 0)
    return st


def consistent(st, t):
    k = int(t / 1e6)
    return (st["avg7"] >= t and st["avg30"] >= t and st["med30"] >= t and st["med90"] >= t
            and st[f"sh30_{k}"] >= 0.8 and st[f"sh90_{k}"] >= 0.7)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cd, cd_note = coindcx_daily()
    dl, dl_syms, dl_note = delta_daily()
    desc = delta_descriptions()
    bx = bitunix_pairs()
    live = {norm_base(s.removesuffix("USD")) for s in config.CRYPTO_WATCHLIST}

    rows = []
    for nb in sorted(set(cd) | set(dl)):
        if nb in COMMODITIES or is_xstock(nb, desc.get(dl_syms.get(nb, ""), "")):
            continue
        c = stats(cd[nb]) if nb in cd else None
        d = stats(dl[nb]) if nb in dl else None
        best = max((x for x in (c, d) if x), key=lambda x: (x["tier"], x["med30"]))
        pair = next((p for p in (nb + "USDT", "1000" + nb + "USDT") if p in bx), None)
        rows.append({"base": nb, "live": nb in live, "dcx": c, "delta": d, "best": best,
                     "venue": "CoinDCX" if best is c else "Delta", "delta_symbol": dl_syms.get(nb),
                     "bitunix": pair})
    for nb in live - {r["base"] for r in rows}:
        rows.append({"base": nb, "live": True, "dcx": None, "delta": None,
                     "best": stats({}), "venue": "-", "delta_symbol": None, "bitunix": nb + "USDT"})

    lim_day = math.log(1.40)
    for r in rows:
        r["chart"], r["flags"] = None, []
        if r["best"]["tier"] < 10 and not r["live"]:
            continue
        if not r["bitunix"]:
            r["flags"].append("no Bitunix")
            continue
        try:
            ch = chart_check(r["bitunix"])
        except Exception as exc:
            r["flags"].append(f"chart error {exc}")
            continue
        r["chart"] = ch
        if not ch:
            r["flags"].append("no candles")
        else:
            if ch["day"] >= lim_day:
                r["flags"].append(f"day {pct(ch['day']):.0f}%")
            if ch["spike"] >= 10:
                r["flags"].append(f"vol spike {ch['spike']:.0f}x")
            if ch["age"] < 90:
                r["flags"].append(f"listed {ch['age']}d")
    (OUT / "volume_consistency.json").write_text(json.dumps(rows, indent=1, default=str))

    def m(x):
        return f"{x / 1e6:.0f}"

    def chart_txt(ch):
        return f"{pct(ch['day']):.0f}% / {ch['spike']:.1f}x / {ch['age']}d" if ch else "-"

    def line(r):
        b, ch = r["best"], r["chart"] or {}
        k = b["tier"] or 10
        return (f"| {r['base']} | {'LIVE' if r['live'] else '-'} | {b['tier'] or '<10'} | {r['venue']} | "
                f"{m(b['avg7'])} | {m(b['avg30'])} | {m(b['avg90'])} | {m(b['med30'])} | {m(b['med90'])} | "
                f"{m(b['min30'])} | {b[f'sh30_{k}']:.0%} / {b[f'sh90_{k}']:.0%} | "
                f"{m(r['dcx']['med30']) if r['dcx'] else '-'} | {m(r['delta']['med30']) if r['delta'] else '-'} | "
                f"{'yes' if r['delta_symbol'] else 'no'} | {r['bitunix'] or '-'} | "
                f"{chart_txt(ch)} | "
                f"{', '.join(r['flags']) or 'ok'} |")

    head = ["| Coin | Now | Tier M | Venue | Avg 7d | Avg 30d | Avg 90d | Med 30d | Med 90d | Min day 30d | "
            "Days >= tier 30d / 90d | DCX med30 | Delta med30 | Delta | Bitunix | Day max / spike / age | Flags |",
            "|" + "---|" * 17]
    sel = sorted((r for r in rows if r["best"]["tier"] >= 10 or r["live"]),
                 key=lambda r: (-r["best"]["tier"], -r["best"]["med30"]))
    text = "\n".join([
        "# CoinDCX / Delta volume consistency (M USDT a day, last 90 complete UTC days)", "",
        "- Tier = highest of 100/50/25/10M where, on one venue: avg 7d, avg 30d, median 30d, median 90d all >= it, "
        "and >= 80% of the last 30 days and >= 70% of the last 90 days are >= it",
        "- Pump/dump flags (Bitunix 1d, 90 days): a 40%+ day, a day >= 10x median value, listed < 90 days",
        f"- {cd_note}", f"- {dl_note}", f"- Bitunix: {len(bx)} pairs", ""] + head + [line(r) for r in sel])
    (OUT / "VOLUME_CONSISTENCY.md").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
