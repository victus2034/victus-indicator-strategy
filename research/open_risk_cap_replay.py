"""Cap on open risk / same-direction trades for the live bot (lakky, 2026-12-05: "Yes do it").

5 Dec the bot opened 11 shorts off one daily candle; if BTC bounces they all stop together.
Replays the live bot's TL trades with extra account caps and compares total R, R / % a trade,
max drawdown and the worst single day.

Offline. Source: research/out/tl_with_trend/trades_2025-01-01.json (tl_with_trend_backtest.py,
Bitunix candles, trend exits 1.5R + trail 0.5R, SL shift +1R -> +0.5R, fees + stop slip, fills
within 15 min of CPI / PPI / FOMC left out). Live mix = with-BTC-trend touches + breaks on the
top 30, plus every other 1D break (the old setup; scored here on the same trend exits, an
approximation). Fib L2/L4 trades are rare (BTC flat only) and not in the file. One trade per coin.

    python research/open_risk_cap_replay.py   # -> research/out/open_risk_cap/SUMMARY.md
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "research/out/tl_with_trend/trades_2025-01-01.json"
OUT = ROOT / "research/out/open_risk_cap"
DAY = 86400
TOP30 = tuple(s + "USD" for s in (
    "BTC ETH ZEC SOL HYPE XRP NEAR 1000PEPE BNB DOGE ENA WLD UNI SUI ADA LINK AVAX INJ FIL AAVE TAO "
    "ARB TRX BCH XMR ONDO ZRO XLM DOT ASTER").split())


def load(path=SOURCE):
    rows = json.loads(path.read_text())
    live = []
    for t in rows:
        if t.get("r") is None or t.get("news") or t.get("outcome") in ("no stop", "no fill"):
            continue
        trend = t["rel"] == "with" and t["symbol"] in TOP30
        if trend or t["level"] == "BR":
            live.append(t)
    return live


def account(trades, max_open=0, max_side=0, max_side_day=0, window_h=0, window_n=0):
    """The bot's rules (one trade per coin) plus the caps: total open, open per side, new per side per UTC day,
    and (lakky 2026-12-05) at most window_n new trades one side per window_h-hour block (the count resets each block)."""
    taken, active, skipped, peak_side = [], [], 0, 0
    new_today = defaultdict(int)
    for t in sorted(trades, key=lambda t: (t["fill_ts"], t["alert_ts"], t["symbol"])):
        now = t["fill_ts"]
        active = [o for o in active if o["exit_ts"] > now]
        side = [o for o in active if o["side"] == t["side"]]
        key = (now // DAY, t["side"])
        wkey = (now // (window_h * 3600), t["side"]) if window_h else None
        if (any(o["symbol"] == t["symbol"] for o in active)
                or (max_open and len(active) >= max_open)
                or (max_side and len(side) >= max_side)
                or (max_side_day and new_today[key] >= max_side_day)
                or (window_h and new_today[wkey] >= window_n)):
            skipped += 1
            continue
        active.append(t)
        taken.append(t)
        new_today[key] += 1
        if wkey:
            new_today[wkey] += 1
        peak_side = max(peak_side, len(side) + 1)
    return taken, skipped, peak_side


def stats(taken):
    n = len(taken)
    if not n:
        return None
    eq = peak = dd = 0.0
    for t in sorted(taken, key=lambda t: t["exit_ts"]):
        eq += t["r"]
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    days = defaultdict(float)
    for t in taken:
        days[t["exit_ts"] // DAY] += t["r"]
    worst = min(days.items(), key=lambda kv: kv[1])
    return {"n": n, "tot": sum(t["r"] for t in taken), "avg": sum(t["r"] for t in taken) / n,
            "pct": sum(t["r"] * t["risk_pct"] for t in taken) / n,
            "win": sum(t["r"] > 0 for t in taken) / n * 100, "dd": dd,
            "worst_day": worst[1], "worst_date": datetime.fromtimestamp(worst[0] * DAY, timezone.utc).strftime("%Y-%m-%d")}


HEAD = ("| Rule | Trades | Skipped | Win | Total R | R/trade | %/trade | Max DD | Worst day | Most open one side |\n"
        "|---|---|---|---|---|---|---|---|---|---|")


def row(name, trades, **caps):
    taken, skipped, peak_side = account(trades, **caps)
    s = stats(taken)
    return (f"| {name} | {s['n']} | {skipped} | {s['win']:.0f}% | {s['tot']:+.1f}R | {s['avg']:+.3f}R | {s['pct']:+.2f}% | "
            f"-{s['dd']:.1f}R | {s['worst_day']:+.1f}R ({s['worst_date']}) | {peak_side} |")


RULES = [("Live now (one per coin, no cap)", {}),
         ("At most 5 open", {"max_open": 5}),
         ("At most 8 open", {"max_open": 8}),
         ("At most 10 open", {"max_open": 10}),
         ("At most 3 open one side", {"max_side": 3}),
         ("At most 5 open one side", {"max_side": 5}),
         ("At most 8 open one side", {"max_side": 8}),
         ("At most 2 new one side a day", {"max_side_day": 2}),
         ("At most 3 new one side a day", {"max_side_day": 3}),
         ("At most 5 new one side a day", {"max_side_day": 5})] + [
            (f"At most {n} new one side per {h}h (resets each {h}h)", {"window_h": h, "window_n": n})
            for h in (1, 4, 12) for n in (2, 3, 5)]


def main():
    trades = load()
    lines = ["# Open-risk / same-direction cap - live bot TL trades", "",
             f"Source `{SOURCE.relative_to(ROOT)}`: with-trend touches + breaks (top 30) and every other 1D break, "
             "trend exits, fees + stop slip, news fills left out. 1R = the bot's fixed risk, so N open trades = N R at risk.",
             "When several trades fill at the same minute the order is by symbol (the bot's order differs)."]
    for title, since in (("Sep 1 - now", "2026-09-01"), ("Jan 2025 - now", "2025-01-01")):
        t0 = datetime.fromisoformat(since).replace(tzinfo=timezone.utc).timestamp()
        part = [t for t in trades if t["fill_ts"] >= t0]
        lines += ["", f"## {title}", "", HEAD] + [row(name, part, **caps) for name, caps in RULES]
    OUT.mkdir(parents=True, exist_ok=True)
    text = "\n".join(lines) + "\n"
    (OUT / "SUMMARY.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
