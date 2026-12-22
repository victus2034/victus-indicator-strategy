"""Research (lakky, ENA 4H, 2026-10-26): a fib's stop kill needs a wick a little past the stop (fib_engine.KILL_BUFFER).

ENA 4H: the SELL fib 0.22579 -> 0.18371 died on the 26 Oct 12:00 UTC candle, whose high 0.21279 passed its stop
0.21264 by 0.07%; the bot then drew BUY 0.18371 -> 0.21279. lakky's chart keeps the SELL fib. Only the stop kill
gets the buffer, the base/top kill is unchanged.

Every chart is loaded once and replayed under each buffer with the live rules, as in fibtl_rebuild.py (live levels,
3% band on 1W / 1M, crypto on Bitunix, NSE on Yahoo), so the runs differ by the buffer alone. Fills within 15 min of
US CPI / PPI / FOMC are left out. Also lists the charts whose fib right now differs with the 0.1% buffer.

    PYTHONPATH=research python research/fib_kill_buffer_backtest.py --since 2026-06-01
"""
from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import fib_engine  # noqa: E402
import fib_trendline_backtest as fbt  # noqa: E402
import fib_trendline_trades as trades  # noqa: E402
import fibtl_rebuild as rebuild  # noqa: E402
from fib_touched_before_backtest import row  # noqa: E402
from fib_trendline_data import CRYPTO, IST, NSE, TF_SECONDS, closed_candles  # noqa: E402
from zone_rebuild import news_overlap  # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "fib_kill_buffer"
GROUPS = (("4H", ("4h",)), ("1D", ("1d",)), ("1W", ("1w",)), ("1M", ("1M",)), ("1D+", ("1d", "1w", "1M")))
BUFFERS = {0: "any wick past the stop", 0.001: "wick > 0.1% past the stop", 0.0025: "wick > 0.25% past the stop"}


def load(now, since, limit):
    """(market, symbol, tf, candles, evaluation candles) of every chart the live scanner watches."""
    def crypto(symbol):
        try:
            return symbol, rebuild.crypto_data(symbol, now, since)
        except Exception as error:  # noqa: BLE001
            print(f"crypto {symbol} failed: {error}")
            return symbol, None
    with ThreadPoolExecutor(max_workers=4) as pool:
        got = [(CRYPTO, s, d) for s, d in pool.map(crypto, list(config.WATCHLIST)[: limit or None]) if d]
    import nse_scanner
    got += [(NSE, s, d) for s, d in fbt.nse_data(nse_scanner.load_watchlist()[: limit or None]).items()]
    return [(market, symbol, tf, base.get(tf, []), evals.get(trades.EVAL_RESOLUTION[market][tf], []), now)
            for market, symbol, (base, evals) in got for tf in rebuild.TIMEFRAMES]


def replay(chart):
    """{buffer: (fib alerts, the fib drawn now)}; a buffer that draws the same fibs as another shares its replay."""
    market, symbol, tf, base, evalc, now = chart
    closed, _ = closed_candles(market, base, tf, now)
    if len(closed) <= fbt.MIN_BARS or not evalc:
        return {}
    stamps, highs, lows = [str(c[0]) for c in closed], [c[2] for c in closed], [c[3] for c in closed]
    done, out = [], {}
    for buffer in BUFFERS:
        fib_engine.KILL_BUFFER = buffer
        snaps, _ = fib_engine.run(stamps, highs, lows, N=fbt.FIB_SWING_LENGTH)
        alerts = next((a for s, a in done if s == snaps), None)
        if alerts is None:
            alerts = [t for t in fbt.replay(market, symbol, tf, base, evalc, now) if t["kind"] == "fib"]
            done.append((snaps, alerts))
        s = snaps[-1]
        out[buffer] = alerts, ("BUY" if s["d"] == 1 else "SELL", s["O"], s["E"])
    return out


def counted(t, since):
    fill = t["result"].get("fill_ts") if t["result"].get("filled") else None
    secs = TF_SECONDS[trades.EVAL_RESOLUTION[t["market"]][t["tf"]]]
    return t["alert_ts"] >= since and not (fill is not None and news_overlap(fill, fill + secs))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--since", default="2026-06-01")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    fbt.TIMEFRAMES, fbt.FIB_LEVELS, fbt.EARLY_BAND = rebuild.TIMEFRAMES, config.FIB_ALERT_LEVELS, True
    since, now = int(pd.Timestamp(args.since, tz=IST).timestamp()), int(time.time())
    charts = load(now, since, args.limit)
    print(f"{len(charts)} charts loaded ({time.time() - now:.0f}s)")
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(replay, charts, chunksize=8))
    print(f"replayed ({time.time() - now:.0f}s)")

    rows = []
    for market in (CRYPTO, NSE):
        for group, tfs in GROUPS:
            for buffer, label in BUFFERS.items():
                pick = [t for chart, res in zip(charts, results) if res and chart[0] == market and chart[2] in tfs
                        for t in res[buffer][0] if counted(t, since)]
                if pick:
                    rows.append({"market": market, "tf": group, **row(label, pick)})
    table = pd.DataFrame(rows)
    drawn = [(c[0], c[1], c[2], r[0][1], r[0.001][1]) for c, r in zip(charts, results) if r]
    differ = [d for d in drawn if d[3] != d[4]]
    text = [f"# Fib stop kill with a small buffer ({args.since} to {pd.Timestamp(now, unit='s', tz=IST):%Y-%m-%d %H:%M} IST)", "",
            "Live fib rules otherwise (live levels, 2R + BE), net after fees, R and % per trade and in total. Crypto on "
            "Bitunix, NSE on Yahoo, the same candles in every row. Fills within 15 min of US CPI/PPI/FOMC left out.", "",
            table.to_markdown(index=False), "",
            f"## Fibs drawn right now that change with the 0.1% buffer: {len(differ)} of {len(drawn)} charts", ""]
    text += [f"- {market} {symbol} {tf}: {a[0]} {a[1]:g} -> {a[2]:g} becomes {b[0]} {b[1]:g} -> {b[2]:g}"
             for market, symbol, tf, a, b in differ] + [""]
    (OUT / "FIB_KILL_BUFFER.md").write_text("\n".join(text), encoding="utf-8")
    print("\n".join(text))


if __name__ == "__main__":
    main()
