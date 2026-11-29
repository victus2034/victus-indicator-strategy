"""Live bot health (lakky, 2026-11-29: "How is it possible to not even trade a single crypto past 1 week").

For every crypto coin, today's 1D chart as the scanner draws it (Bitunix, full history):
  - the live fib: side, base -> top, price and how far price is from L2 / L3 / L4
    (inside the fib's box or not: the scanner only alerts a fib while price is inside it)
  - the live 1D trendlines: nearest support / resistance and how far price is
  - 1D TL breaks and 1D fib alerts the history replay finds since --since (what the bot trades)

    PYTHONPATH=research python research/bot_health_check.py --since 2026-11-22
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bitunix_data  # noqa: E402
import config  # noqa: E402
import fib_engine  # noqa: E402
import fib_trendline_backtest as fbt  # noqa: E402
import fib_trendline_scanner as fts  # noqa: E402
import scanner  # noqa: E402
import tl_broken_alert_backtest as tlb  # noqa: E402
from fib_trendline_data import CRYPTO, HISTORY_START, bitunix_candles, candle_is_closed  # noqa: E402
from journal_tl_setup_backtest import BREAK_RULE  # noqa: E402
from trendlines import SUPPORT, build_trendlines  # noqa: E402

IST = scanner.IST


def ist(ts):
    return datetime.fromtimestamp(ts, IST).strftime("%d %b %H:%M")


def coin(symbol, since, now):
    pair = bitunix_data.pair_for(symbol, scanner.delta_contract(symbol))
    daily = scanner.clean_candles(bitunix_candles(pair, "1d", HISTORY_START, now))
    four = scanner.clean_candles(bitunix_candles(pair, "4h", HISTORY_START, now))
    price = daily[-1][4]
    closed = daily if candle_is_closed(CRYPTO, daily[-1][0], "1d", now) else daily[:-1]
    highs, lows, closes = [c[2] for c in closed], [c[3] for c in closed], [c[4] for c in closed]
    stamp = [datetime.fromtimestamp(c[0], IST).strftime("%Y-%m-%d %H:%M") for c in closed]
    live = fib_engine.run(stamp, highs, lows, N=fts.FIB_SWING_LENGTH)[0][-1]
    d, base, top = live["d"], live["O"], live["E"]
    lv = fts.fib_levels(d, base, top)
    inside = base < price < top if d == 1 else top < price < base
    away = lambda x: (price - x) / price * 100 * (1 if d == 1 else -1)    # + = price still before the level
    fib = (f"{'BUY' if d == 1 else 'SELL'} fib {base:.6g}->{top:.6g} ({stamp[live['Ot']][:10]}) "
           f"{'inside' if inside else 'OUTSIDE box'}; L2 {away(lv['L2']):+.1f}% L3 {away(lv['L3']):+.1f}% L4 {away(lv['L4']):+.1f}%")
    sup = res = None
    for line in build_trendlines(highs, lows, closes, config.TRENDLINE_SWING_LENGTH, config.TRENDLINES_KEEP):
        if not line.alive:
            continue
        lvl = line.price_at(len(closed))
        dist = abs(price - lvl) / price * 100
        if line.kind == SUPPORT and (sup is None or dist < sup):
            sup = dist
        if line.kind != SUPPORT and (res is None or dist < res):
            res = dist
    brk = [t for t in tlb.breaks(CRYPTO, symbol, "1d", daily, four, now, since, rules=BREAK_RULE) if t["alert_ts"] >= since]
    fibs = [t for t in fbt.replay(CRYPTO, symbol, "1d", daily, four, now)
            if t["kind"] == "fib" and t["alert_ts"] >= since and t.get("level") in ("L2", "L3", "L4")]
    lines = (f"S line {sup:.1f}% away" if sup is not None else "no S line") + ", " + \
            (f"R line {res:.1f}% away" if res is not None else "no R line")
    hits = [f"BREAK {t['plan']['side']} {ist(t['alert_ts'])}" for t in brk] + \
           [f"FIB {t['level']} {t['plan']['side']} {ist(t['alert_ts'])}" for t in fibs]
    return f"{symbol:13} {price:<10.6g} {fib} | {lines} | " + (", ".join(hits) or "no 1D break / fib alert")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-11-22")
    a = ap.parse_args()
    since = int(datetime.fromisoformat(a.since).replace(tzinfo=IST).timestamp())
    now = int(time.time())
    fbt.FIB_LEVELS = config.FIB_ALERT_LEVELS
    print(f"# 1D crypto charts now, alerts since {a.since} ({len(config.CRYPTO_WATCHLIST)} coins)")
    for symbol in config.CRYPTO_WATCHLIST:
        try:
            print(coin(symbol, since, now))
        except Exception as error:  # noqa: BLE001
            print(f"{symbol:13} FAILED {error!r}")


if __name__ == "__main__":
    main()
