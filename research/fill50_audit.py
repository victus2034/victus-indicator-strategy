"""Research only: fill the scanner from 30 to 50 CoinDCX coins (lakky, 2026-12-10).

"for now only coindcx and i told you make a list of top 50 and we have only top 30 for
now so do some work with more effort"

CoinDCX only (Delta is not needed). Looks deeper than top50_audit: every CoinDCX USDT
future in the top 150 by 30-day volume or by market cap, and for each:
  volume   steady tier (median day over 30 and 90 days, volume_consistency_audit.stats)
  age      days of Bitunix 1d history (the alert feed)
  pump     biggest one-day move and biggest volume day / median in 90 days, and the date
           of that volume day; a volume day on a date when BTC's own volume was 3x+ its
           median is market-wide (a crash day), not a coin pump
  candles  Bitunix 4h / 1d messiness (candle_quality_audit.quality) vs the worst coin
           already scanned
Grades: CLEAN (all checks pass), OK (only a market-wide volume day of up to 20x),
NO (anything else). Picks the best CLEAN + OK coins by mean of volume rank and cap rank
until the scanner holds 50.

Writes research/out/fill50/FILL50.md and fill50.json. Posts nothing, touches no state.
"""
import json
import math
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bitunix_data                                                    # noqa: E402
import config                                                          # noqa: E402
from candle_quality_audit import METRICS, quality                     # noqa: E402
from coin_list_review import COMMODITIES, delta_descriptions, is_xstock, log_move, pct   # noqa: E402
from coindcx_volume_probe import bitunix_pairs                         # noqa: E402
from top50_audit import STABLES, cap_of, market_caps                   # noqa: E402
from volume_7d_30d_probe import norm_base                              # noqa: E402
from volume_consistency_audit import coindcx_daily, stats              # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "fill50"
DAY = 86400
WIDE = 150
GOAL = 50
MIN_AGE = 180
MAX_DAY, MAX_SPIKE, MAX_SPIKE_MARKET = 40.0, 10.0, 20.0
BTC_MARKET_DAY = 3.0


def chart(pair, end):
    rows = bitunix_data.klines(pair, "1d", end - 400 * DAY, end)
    if not rows:
        return None
    last = [r for r in rows if r[0] >= end - 90 * DAY]
    closes = [r[4] for r in rows if r[0] >= end - 97 * DAY]
    off = len(closes) - len(last)
    day = max((log_move(closes[i - 1], closes[i]) for i in range(max(1, off), len(closes))), default=0)
    vals = [(r[5] * r[4], r[0]) for r in last]
    med = statistics.median(v for v, _ in vals) if vals else 0
    top = max(vals) if vals else (0, 0)
    return {"age": (end - rows[0][0]) // DAY, "day": day, "spike": top[0] / med if med > 0 else 0,
            "spike_ts": top[1], "q1d": quality(last)}


def ratio_by_day(pair, end):
    rows = bitunix_data.klines(pair, "1d", end - 90 * DAY, end)
    med = statistics.median(r[5] * r[4] for r in rows) if rows else 0
    return {r[0]: (r[5] * r[4]) / med for r in rows} if med > 0 else {}


def q4h(pair, end):
    try:
        return quality(bitunix_data.klines(pair, "4h", end - 90 * DAY, end))
    except Exception:
        return None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    end = int(time.time()) // DAY * DAY
    lim_day = math.log(1 + MAX_DAY / 100)
    dcx, dcx_note = coindcx_daily()
    desc = delta_descriptions()
    bx = bitunix_pairs()
    caps = market_caps()
    scanned = {norm_base(s.removesuffix("USD")) for s in config.CRYPTO_WATCHLIST}
    btc_days = ratio_by_day("BTCUSDT", end)

    rows = []
    for nb, daily in dcx.items():
        if nb in COMMODITIES or nb in STABLES or is_xstock(nb, desc.get(nb, "")):
            continue
        st = stats(daily)
        capr = cap_of(nb, caps)
        rows.append({"base": nb, "st": st, "avg30": st["avg30"] / 1e6, "med90": st["med90"] / 1e6,
                     "tier": st["tier"], "cap_rank": capr[0] if capr else None,
                     "cap": capr[1] / 1e9 if capr else None, "scanned": nb in scanned,
                     "bitunix": next((p for p in (nb + "USDT", "1000" + nb + "USDT") if p in bx), None)})
    for i, r in enumerate(sorted(rows, key=lambda r: -r["avg30"])):
        r["vol_rank"] = i + 1
    for i, r in enumerate(sorted([r for r in rows if r["cap"]], key=lambda r: -r["cap"])):
        r["dcx_cap_rank"] = i + 1
    pool = [r for r in rows if r["vol_rank"] <= WIDE or (r.get("dcx_cap_rank") or 999) <= WIDE or r["scanned"]]

    for r in pool:
        r["flags"], r["notes"] = [], []
        r["ch"], r["q4h"] = None, None
        if not r["bitunix"]:
            r["flags"].append("no Bitunix perp")
        else:
            try:
                r["ch"] = chart(r["bitunix"], end)
                r["q4h"] = q4h(r["bitunix"], end)
            except Exception as exc:
                r["flags"].append("chart error: " + str(exc)[:40])
        ch = r["ch"]
        if ch:
            if ch["age"] < MIN_AGE:
                r["flags"].append(f"new: {ch['age']}d old")
            if ch["day"] >= lim_day:
                r["flags"].append(f"pump/dump: {pct(ch['day']):.0f}% day")
            if ch["spike"] >= MAX_SPIKE:
                btc = btc_days.get(ch["spike_ts"], 0)
                when = time.strftime("%d %b", time.gmtime(ch["spike_ts"]))
                if btc >= BTC_MARKET_DAY and ch["spike"] < MAX_SPIKE_MARKET:
                    r["notes"].append(f"{ch['spike']:.0f}x volume on {when}, market-wide (BTC {btc:.1f}x)")
                else:
                    r["flags"].append(f"pump/dump: {ch['spike']:.0f}x volume day {when}")
        elif r["bitunix"] and not r["flags"]:
            r["flags"].append("no candles")
        if r["tier"] < 10:
            r["flags"].append("volume not steady")
        if not r["cap"]:
            r["flags"].append("no market cap")

    # candle messiness: worse than the worst coin already scanned, on 4h or 1d
    live = [r for r in pool if r["scanned"] and r["ch"]]
    worst = {}
    for tf in ("q4h", "q1d"):
        for m in METRICS:
            vals = [(r[tf] if tf == "q4h" else r["ch"]["q1d"]) for r in live]
            vals = [v[m] for v in vals if v]
            worst[(tf, m)] = max(vals) if vals else None
    for r in pool:
        if r["scanned"] or not r["ch"]:
            continue
        bad = []
        for tf in ("q4h", "q1d"):
            q = r[tf] if tf == "q4h" else r["ch"]["q1d"]
            for m in METRICS:
                w = worst[(tf, m)]
                if q and w is not None and q[m] > w:
                    bad.append(f"{tf[1:]} {m}")
        if bad:
            r["flags"].append("messy candles: " + ", ".join(bad))

    for r in pool:
        r["grade"] = "NO" if r["flags"] else ("OK" if r["notes"] else "CLEAN")
        r["score"] = (r["vol_rank"] + (r.get("dcx_cap_rank") or 2 * WIDE)) / 2
    have = sum(1 for r in pool if r["scanned"])
    picks = sorted([r for r in pool if not r["scanned"] and r["grade"] != "NO"], key=lambda r: r["score"])
    for r in picks[:max(0, GOAL - have)]:
        r["pick"] = True

    json.dump(pool, open(OUT / "fill50.json", "w"), indent=1, default=str)

    def line(r):
        return (f"| {r['base']} | {r['vol_rank']} | {('#%d' % r['cap_rank']) if r['cap_rank'] else '-'} | "
                f"{r['avg30']:.1f} | {r['med90']:.1f} | {r['tier'] or '-'} | {r['ch']['age'] if r['ch'] else '-'} | "
                f"{r['grade']} | {'; '.join(r['flags'] + r['notes']) or '-'} |")

    head = ["| Coin | Vol rank | Cap rank | Vol 30d (M/day) | Median 90d | Steady tier | Age (d) | Grade | Notes |",
            "|---|---|---|---|---|---|---|---|---|"]
    chosen = [r for r in picks if r.get("pick")]
    spare = [r for r in picks if not r.get("pick")]
    scanned_bad = [r for r in pool if r["scanned"] and r["grade"] == "NO"]
    no = sorted([r for r in pool if not r["scanned"] and r["grade"] == "NO"], key=lambda r: r["score"])[:40]
    text = "\n".join([
        f"# Fill the scanner to {GOAL} CoinDCX coins (audit, {time.strftime('%d %b %Y', time.gmtime(end))})", "",
        f"- {dcx_note}", f"- Looked at: top {WIDE} by 30-day CoinDCX volume or market cap ({len(pool)} coins); Delta not needed",
        f"- Checks: steady volume (tier >= 10M), {MIN_AGE}+ days of Bitunix history, no {MAX_DAY:.0f}%+ day, no {MAX_SPIKE:.0f}x"
        f" volume day (up to {MAX_SPIKE_MARKET:.0f}x allowed when BTC's volume was {BTC_MARKET_DAY:.0f}x+ that day), market cap,"
        " a Bitunix perp, candles no messier than the worst scanned coin", "",
        "## Summary", "",
        f"- Scanned now: {have}; to add: {max(0, GOAL - have)}",
        f"- **Picks ({len(chosen)})**: {', '.join(r['base'] for r in chosen) or 'none'}",
        f"- Passed but not needed: {', '.join(r['base'] for r in spare) or 'none'}",
        f"- Scanned coins that fail today: {', '.join(r['base'] + ' (' + '; '.join(r['flags']) + ')' for r in scanned_bad) or 'none'}",
        "", "## Picks", ""] + head + [line(r) for r in chosen]
        + ["", "## Passed, not needed", ""] + head + [line(r) for r in spare]
        + ["", "## Scanned now", ""] + head + [line(r) for r in sorted(pool, key=lambda r: r["vol_rank"]) if r["scanned"]]
        + ["", "## Failed (best 40 by rank)", ""] + head + [line(r) for r in no] + [""])
    (OUT / "FILL50.md").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
