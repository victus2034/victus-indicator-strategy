"""Research only: top 50 cryptos on CoinDCX by volume AND by market cap (lakky, 2026-12-09).

"tell me top 50 cryptos in coindcx with market cap and also with volume and those coins who
matches both condition added directly and those who did not i will select it ... make sure
volume is continues and also market cap ... not some new coin 1 or 2 month old ... make sure
pump and dump strategy does not follow"

- Volume rank: average daily traded value on CoinDCX USDT futures, last 30 complete UTC days.
- Market-cap rank: CoinGecko (top 500 by cap), CoinDCX-listed coins only; stablecoins and
  wrapped / staked / bridged tokens left out.
- Steady volume: volume_consistency_audit.stats (median day >= 10M over 30 and 90 days, >= 80% of
  the last 30 / 70% of the last 90 days at that level).
- Not new: Bitunix daily history of at least MIN_AGE days (180).
- No pump/dump: coin_list_review.chart_check rule (no 40%+ day, no 10x volume day, 90 days).
- Needs a Bitunix perp (alerts run on Bitunix). Delta listing is shown; a coin Delta does not list
  needs NOT_DELTA_LISTED_CRYPTO.

Writes research/out/top50/TOP50.md and top50.json. Posts nothing, touches no state.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config                                                          # noqa: E402
from coin_list_review import COMMODITIES, chart_check, delta_descriptions, is_xstock, pct   # noqa: E402
from coindcx_volume_probe import bitunix_pairs                         # noqa: E402
from volume_7d_30d_probe import delta, get, norm_base                  # noqa: E402
from volume_consistency_audit import coindcx_daily, stats              # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "top50"
STABLES = {"USDC", "FDUSD", "TUSD", "DAI", "USDE", "USD1", "PYUSD", "BUSD", "USDP", "EUR", "EURC", "USDT",
           "USDS", "USDD", "USDG", "RLUSD", "BUIDL", "USDY", "XAUT", "PAXG"}
SKIP_WORDS = ("wrapped", "staked", "bridged", "restaked", "liquid staking")
TOP = 50
MIN_AGE = 180
MAX_DAY, MAX_SPIKE = 40.0, 10.0
CG = "https://api.coingecko.com/api/v3/coins/markets"


def market_caps():
    """{base: (rank, cap)} from CoinGecko, highest cap per symbol, stables / wrapped left out."""
    out = {}
    for page in (1, 2):
        rows = get(CG, {"vs_currency": "usd", "order": "market_cap_desc", "per_page": 250, "page": page})
        for r in rows:
            sym = str(r.get("symbol") or "").upper()
            name = str(r.get("name") or "").lower()
            if not sym or sym in STABLES or any(w in name for w in SKIP_WORDS):
                continue
            cap = float(r.get("market_cap") or 0)
            if cap > out.get(sym, (0, 0))[1]:
                out[sym] = (r.get("market_cap_rank"), cap)
    return out


def cap_of(base, caps):
    for key in (base, base[4:] if base.startswith("1000") else None, base[7:] if base.startswith("1000000") else None):
        if key and key in caps:
            return caps[key]
    return None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    lim_day = math.log(1 + MAX_DAY / 100)
    dcx, dcx_note = coindcx_daily()
    dl, dl_note = delta()
    desc = delta_descriptions()
    bx = bitunix_pairs()
    caps = market_caps()
    scanned = {norm_base(s.removesuffix("USD")) for s in config.CRYPTO_WATCHLIST}

    rows = []
    for nb, daily in dcx.items():
        if nb in COMMODITIES or nb in STABLES or is_xstock(nb, desc.get(nb, "")):
            continue
        st = stats(daily)
        capr = cap_of(nb, caps)
        rows.append({"base": nb, "st": st, "avg30": st["avg30"] / 1e6, "avg7": st["avg7"] / 1e6,
                     "cap_rank": capr[0] if capr else None, "cap": capr[1] / 1e9 if capr else None,
                     "delta": nb in dl, "scanned": nb in scanned,
                     "bitunix": next((p for p in (nb + "USDT", "1000" + nb + "USDT") if p in bx), None)})
    by_vol = sorted(rows, key=lambda r: -r["avg30"])
    for i, r in enumerate(by_vol):
        r["vol_rank"] = i + 1
    by_cap = sorted([r for r in rows if r["cap"]], key=lambda r: -r["cap"])
    for i, r in enumerate(by_cap):
        r["cap_rank_dcx"] = i + 1
    vol50 = {r["base"] for r in by_vol[:TOP]}
    cap50 = {r["base"] for r in by_cap[:TOP]}

    for r in rows:
        r["in_vol"], r["in_cap"] = r["base"] in vol50, r["base"] in cap50
        r["flags"], r["chart"] = [], None
        if not (r["in_vol"] or r["in_cap"]):
            continue
        if not r["bitunix"]:
            r["flags"].append("no Bitunix perp")
        else:
            try:
                ch = chart_check(r["bitunix"])
            except Exception as exc:                  # one bad pair must not stop the audit
                ch = None
                r["flags"].append("chart error: " + str(exc)[:40])
            r["chart"] = ch
            if ch:
                if ch["age"] < MIN_AGE:
                    r["flags"].append(f"new: {ch['age']}d old")
                if ch["day"] >= lim_day:
                    r["flags"].append(f"pump/dump: {pct(ch['day']):.0f}% day")
                if ch["spike"] >= MAX_SPIKE:
                    r["flags"].append(f"pump/dump: {ch['spike']:.0f}x volume day")
            elif not any(f.startswith("chart error") for f in r["flags"]):
                r["flags"].append("no candles")
        if r["st"]["tier"] < 10:
            r["flags"].append("volume not steady")
        if not r["cap"]:
            r["flags"].append("no market cap")
    json.dump(rows, open(OUT / "top50.json", "w"), indent=1, default=str)

    def line(r, rank_key):
        return (f"| {r[rank_key]} | {r['base']} | {r['avg30']:.1f} | {r['st']['med90'] / 1e6:.1f} | {r['st']['tier'] or '-'} | "
                f"{('#%d' % r['cap_rank']) if r['cap_rank'] else '-'} | {('%.1f' % r['cap']) if r['cap'] else '-'} | "
                f"{'yes' if r['delta'] else 'no'} | {'yes' if r['scanned'] else '-'} | {', '.join(r['flags']) or 'clean'} |")

    head = ["| # | Coin | Vol 30d (M/day) | Median 90d | Steady tier (M) | Mkt cap rank | Cap (B USD) | On Delta | Scanned | Checks |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    both = [r for r in by_vol if r["in_vol"] and r["in_cap"]]
    auto = [r for r in both if not r["flags"]]
    both_flagged = [r for r in both if r["flags"]]
    only_vol = [r for r in by_vol if r["in_vol"] and not r["in_cap"]]
    only_cap = [r for r in by_cap if r["in_cap"] and not r["in_vol"]]
    text = "\n".join([
        f"# CoinDCX top {TOP} by volume and by market cap (audit, 9 Dec 2026)", "",
        f"- {dcx_note}", f"- {dl_note}", f"- CoinGecko: {len(caps)} coins by market cap (stables / wrapped left out)",
        f"- Checks: steady volume (tier >= 10M median day over 30 and 90 days), at least {MIN_AGE} days of Bitunix history,"
        f" no {MAX_DAY:.0f}%+ day or {MAX_SPIKE:.0f}x volume day in 90 days, a Bitunix perp", "",
        "## Summary", "",
        f"- In both top {TOP} lists: {len(both)}; **clean, add directly: {len(auto)}** ({', '.join(r['base'] for r in auto)})",
        f"- In both but failed a check: {', '.join(r['base'] + ' (' + '; '.join(r['flags']) + ')' for r in both_flagged) or 'none'}",
        f"- Volume top {TOP} only: {len(only_vol)}; market-cap top {TOP} only: {len(only_cap)} (your pick)",
        f"- Scanned today but in neither list: {', '.join(sorted(scanned - vol50 - cap50)) or 'none'}", "",
        "## In both lists", ""] + head + [line(r, "vol_rank") for r in both]
        + ["", f"## Volume top {TOP} only (not in the market-cap top {TOP})", ""] + head + [line(r, "vol_rank") for r in only_vol]
        + ["", f"## Market-cap top {TOP} only (not in the volume top {TOP})", ""] + head + [line(r, "cap_rank_dcx") for r in only_cap]
        + [""])
    (OUT / "TOP50.md").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
