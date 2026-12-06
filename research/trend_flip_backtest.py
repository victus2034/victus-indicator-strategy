"""What to do with an open with-trend trade when BTC's 4h trend flips against it (lakky, 2026-12-05: "if trend
changes and suppose we are in buy side and trend flip to sell then we will stuck with buy so is there any solution").

Trades: the 1D TL with-trend setup as live since PR 121 (top 30, touch + break, BTC 4h trend with the trade at the
alert, journal exits: 1.5R + Trail TP 0.5R / 0.5R behind, SL shift +1R -> +0.5R), from research/out/tl_with_trend
(replay of 2026-12-04; fills within 15 min of US CPI / PPI / FOMC left out there), cut to PR 120's limit of 5 new
trades a side per UTC day and one trade per coin at a time. Each trade is walked again on Bitunix 15m candles; at
every 4h close the BTC 4h trend (EMA20, ATR14, 5-candle slope, 0.75 ATR, closed candles only) is read and:
  none      today: nothing happens
  close     opposite trend (a buy on bear / a sell on bull): out at market (the next 15m open)
  close-any trend no longer with the trade (sideways too): out at market
  be        opposite trend: stop to entry (0R) if the trade is up, else out at market
  be-profit opposite trend: stop to entry if the trade is up, else nothing
  tight     opposite trend: stop to 0.5R behind the price then (never lower than it is)

    PYTHONPATH=research python research/trend_flip_backtest.py
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import scanner  # noqa: E402
from btc_trend_audit import at, pandas_labels, series  # noqa: E402
from fib_trendline_data import bitunix_candles  # noqa: E402
from journal_fib_setup_backtest import DAY, ist, stats  # noqa: E402
from tl_with_trend_backtest import EARLY, FEE, GAP, SHIFT_AT, SHIFT_TO, SLIP, STEP, TARGET, TOP30  # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "trend_flip"
TRADES = Path(__file__).resolve().parent / "out" / "tl_with_trend"
H4 = 4 * 3600
CAP = 5
RULES = ("none", "close", "close-any", "be", "be-profit", "tight")


def walk(t, bars, trend, rule):
    """t: a filled trade from the replay; bars [ts, o, h, l, c] 15m from its fill on. Returns (outcome, r)."""
    s = -1 if t["side"] == "short" else 1
    entry, stop0 = t["entry"], t["sl"]
    fill = entry if t["level"] == "BR" else entry * (1 + s * EARLY / 100)
    rp = abs(entry - stop0) / entry * 100
    fp = abs(fill - stop0) / fill * 100
    adv = s * (fill - entry) / entry * 100
    conv = lambda r0: (r0 * rp - adv) / (rp + adv) - FEE / fp
    mv = lambda px: s * (px - entry) / entry * 100 / rp
    hit = lambda b, lvl: (b[3] <= lvl) if s > 0 else (b[2] >= lvl)
    sl_r = -1 - (stop0 / entry) * SLIP / rp
    want = "bull" if s > 0 else "bear"
    against = "bear" if s > 0 else "bull"
    fi = next((i for i, b in enumerate(bars) if b[0] >= t["fill_ts"] - 1), None)
    if fi is None:
        return None
    f = bars[fi]
    if hit(f, stop0):
        return "SL", conv(sl_r)
    stop, why, tgt, acted = None, "", TARGET, False

    def lift(best):
        nonlocal stop, why, tgt
        while best >= tgt - 1e-9:
            lvl = max(TARGET, tgt - GAP)
            if stop is None or lvl > stop + 1e-9:
                stop, why = lvl, "Trail TP"
            tgt += STEP
        if best >= SHIFT_AT - 1e-9 and (stop is None or SHIFT_TO > stop + 1e-9):
            stop, why = SHIFT_TO, "SL shift"

    best = max(0.0, mv(f[4]))
    lift(best)
    for b in bars[fi + 1:]:
        if rule != "none" and not acted and b[0] % H4 == 0:
            lab = at(trend, b[0])
            flip = lab == against if rule != "close-any" else lab != want
            if flip:
                acted = True
                now_r = mv(b[1])                                     # this 15m candle's open
                if rule in ("close", "close-any") or (rule == "be" and now_r <= 0):
                    return "flip exit", conv(now_r - (b[1] / entry) * SLIP / rp)
                if rule in ("be", "be-profit") and now_r > 0 and (stop is None or stop < 0):
                    stop, why = 0.0, "flip BE"
                if rule == "tight":
                    lvl = now_r - 0.5
                    if lvl > (stop if stop is not None else -1):
                        if lvl >= now_r:
                            return "flip exit", conv(now_r)
                        stop, why = lvl, "flip tight"
        lvl = stop0 if stop is None else entry * (1 + s * stop * rp / 100)
        if hit(b, lvl):
            r0 = sl_r if stop is None else stop - (1 + s * stop * rp / 100) * SLIP / rp
            return ("SL" if stop is None else why), conv(r0)
        best = max(best, mv(b[2] if s > 0 else b[3]))
        lift(best)
    return None                                                     # still open


def pick(trades, trend):
    """Live-like set: with the BTC 4h trend at the alert, top 30, 5 new a side per UTC day, one per coin open."""
    rel = lambda b, side: b in ("bull", "bear") and (b == "bull") == (side != "short")
    ok = [t for t in trades if t["outcome"] not in ("no stop",) and not t.get("news") and t["symbol"] in TOP30
          and t.get("fill_ts") and rel(at(trend, t["alert_ts"]), t["side"])]
    ok.sort(key=lambda t: t["fill_ts"])
    per_day, busy, out, capped = {}, {}, [], 0
    for t in ok:
        if busy.get(t["symbol"], 0) > t["fill_ts"]:
            continue
        k = (t["fill_ts"] // DAY, t["side"])
        if per_day.get(k, 0) >= CAP:
            capped += 1
            continue
        per_day[k] = per_day.get(k, 0) + 1
        busy[t["symbol"]] = t.get("exit_ts") or 10 ** 12
        out.append(t)
    return out, capped


def main():
    now = int(time.time())
    OUT.mkdir(parents=True, exist_ok=True)
    b4 = [c for c in bitunix_candles("BTCUSD", "4h", 1735689600 - 60 * DAY, now) if c[0] + H4 <= now]
    trend = series(pandas_labels(b4, H4))
    text = ["# BTC 4h trend flips against an open with-trend trade", "",
            __doc__.split("\n\n")[1].strip(), ""]
    rows_all = {}
    for since in ("2025-01-01", "2026-09-01"):
        got = json.loads((TRADES / f"trades_{since}.json").read_text())
        chosen, capped = pick(got, trend)

        def run(t):
            try:
                end = (t.get("exit_ts") or now) + DAY
                bars = bitunix_candles(scanner.delta_contract(t["symbol"]), "15m", t["fill_ts"] - 900, min(end, now))
                bars = [b for b in bars if b[0] + 900 <= now]
                return t, {r: walk(t, bars, trend, r) for r in RULES}
            except Exception as error:  # noqa: BLE001
                print(f"{t['symbol']} failed: {error!r}")
                return t, None

        with ThreadPoolExecutor(max_workers=4) as pool:
            res = list(pool.map(run, chosen))
        failed = sum(1 for _, r in res if r is None)
        match = sum(1 for t, r in res if r and r["none"] and t.get("r") is not None and abs(r["none"][1] - t["r"]) < 0.02)
        stored = sum(1 for t, r in res if r and r["none"] and t.get("r") is not None)
        flips = sum(1 for _, r in res if r and r["close"] and r["close"][0] == "flip exit")
        text += [f"## {since[:7]} -> now", "",
                 f"{len(chosen)} trades ({capped} skipped by the 5 a side a day cap), {failed} failed to load; "
                 f"re-walk with no rule = stored result on {match} of {stored} closed trades; "
                 f"{flips} trades met an opposite flip while open.", "",
                 "| Rule | Closed | Won | Total R | R/trade | %/trade | Max DD |", "|---|---|---|---|---|---|---|"]
        for rule in RULES:
            rows = []
            for t, r in res:
                if r and r[rule]:
                    rows.append({"alert_ts": t["alert_ts"], "r": r[rule][1],
                                 "risk_pct": abs(t["entry"] - t["sl"]) / t["entry"] * 100})
            rows.sort(key=lambda x: x["alert_ts"])
            st = stats(rows)
            rows_all[(since, rule)] = st
            if st:
                text.append(f"| {rule} | {st['n']} | {st['wins'] / st['n'] * 100:.0f}% | {st['tot']:+.1f}R | {st['avg']:+.3f}R | "
                            f"{st['pct']:+.2f}% | -{st['dd']:.1f}R |")
        text += ["", "Trades a flip touched (close rule), no rule vs close:", "```"]
        for t, r in res:
            if r and r["close"] and r["close"][0] == "flip exit" and r["none"]:
                text.append(f"{ist(t['alert_ts'])} {t['symbol']:12} {t['level']:5} {t['side']:5} none {r['none'][0]:9} "
                            f"{r['none'][1]:+.2f}R  close {r['close'][1]:+.2f}R  be {r['be'][0]} {r['be'][1]:+.2f}R")
        text += ["```", ""]
    (OUT / "SUMMARY.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n".join(text))


if __name__ == "__main__":
    main()
