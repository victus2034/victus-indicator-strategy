"""Research only: can CoinDCX's own candles feed the coins Bitunix does not list? (lakky, 2026-12-26)

"if you find PUMP and LIT anywhere then take its data if possible"

PUMP and LIT pass the volume and pump/dump checks but have no Bitunix perp, where the alert candles come from. This
asks CoinDCX's public futures candles for them: which resolutions it serves, how far back, whether the candle still
forming is in the answer, gaps, and - both names belonged to another coin before - where the present coin starts.
SOL and ETHFI are read from both sources to see how close CoinDCX's candles are to Bitunix's.

Writes research/out/coindcx_feed/FEED.md. Posts nothing, touches no state.
"""
import statistics
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bitunix_data                                          # noqa: E402
from candle_quality_audit import quality                     # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "coindcx_feed"
URL = "https://public.coindcx.com/market_data/candlesticks"
SEC = {"1": 60, "5": 300, "15": 900, "60": 3600, "240": 14400, "1D": 86400}
BITUNIX = {"60": "1h", "1D": "1d", "240": "4h", "1": "1m"}


def ask(pair, res, start, end):
    r = requests.get(URL, params={"pair": pair, "from": int(start), "to": int(end), "resolution": res, "pcode": "f"},
                     timeout=30)
    if r.status_code != 200:
        return f"HTTP {r.status_code}: {r.text[:80]}"
    j = r.json()
    rows = j if isinstance(j, list) else (j.get("data") or [])
    out = {}
    for k in rows:
        t = int(k["time"])
        t = t // 1000 if t > 1e11 else t
        out[t] = [t] + [float(k[x]) for x in ("open", "high", "low", "close", "volume")]
    return [out[t] for t in sorted(out)]


def day(ts):
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(ts))


def through_the_scanner():
    """The scanner's own code on the coins CoinDCX feeds: charts, price, zones and what a pass would alert."""
    import config
    import fib_trendline_data as data
    import fib_trendline_scanner as fib
    import scanner
    lines = ["## Through the scanner's own code", ""]
    coins = [s for s in config.CRYPTO_WATCHLIST if s[:-3] + "USDT" in config.COINDCX_CANDLE_STARTS]
    for symbol in coins:
        pair, now = symbol[:-3] + "USDT", time.time()
        charts = data.crypto_charts(symbol, ("4h", "1d", "1w", "1M"), now, source="bitunix")
        lines.append(f"- {symbol} charts: " + ", ".join(f"{tf} {len(c)} from {day(c[0][0])} to {day(c[-1][0])}" for tf, c in charts.items()))
        lines.append(f"- {symbol} price {bitunix_data.last_price(pair)}, forming 4h {bitunix_data.forming_candle(pair, '4h')}, "
                     f"daily trend {scanner.daily_trend(symbol)}")
        candles, venue = scanner.fetch_symbol_ohlcv(symbol)[:2]
        lines.append(f"- {symbol} zone chart: {len(candles)} candles from {venue}, newest {day(candles[-1][0] // 1000)}")
    fib.CRYPTO_WATCHLIST[:] = [s for s in fib.CRYPTO_WATCHLIST if s in coins]
    fib.scanner.active_watchlist = lambda: list(coins)
    found = fib.scan_crypto(fib.FIB_TL_TIMEFRAMES, time.time())
    lines.append(f"- one fib / trendline pass over {', '.join(coins)}: {str(found)[:900]}")
    return lines


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    lines = [f"# CoinDCX candles as an alert feed ({time.strftime('%d %b %Y %H:%M', time.gmtime())} UTC)", ""]
    for base in ("PUMP", "LIT", "SOL", "ETHFI"):
        pair = f"B-{base}_USDT"
        lines += [f"## {base}", ""]
        for res, sec in SEC.items():
            now = time.time()
            t0 = time.time()
            rows = ask(pair, res, now - 1000 * sec, now + sec)
            if isinstance(rows, str) or not rows:
                lines.append(f"- {res}: {rows or 'no rows'}")
                continue
            gaps = sum(b[0] - a[0] != sec for a, b in zip(rows, rows[1:]))
            line = (f"- {res}: asked 1000, got {len(rows)}, {day(rows[0][0])} to {day(rows[-1][0])}, steps off {gaps}, "
                    f"forming candle {'yes' if rows[-1][0] + sec > now else 'no'}, opens on the grid "
                    f"{all(r[0] % sec == 0 for r in rows)}, {time.time() - t0:.1f}s, newest {rows[-1][1:]}")
            if base in ("SOL", "ETHFI") and res in BITUNIX:
                other = {r[0]: r for r in bitunix_data.klines(f"{base}USDT", BITUNIX[res], now - 180 * sec, now)}
                both = [(r, other[r[0]]) for r in rows[:-1] if r[0] in other]
                if both:
                    diff = [max(abs(a[i] / b[i] - 1) for i in (1, 2, 3, 4)) * 100 for a, b in both]
                    line += f"; vs Bitunix on {len(both)}: median {statistics.median(diff):.3f}%, worst {max(diff):.2f}%"
            lines.append(line)
        full = []
        for start in range(1609459200, int(time.time()), 900 * 86400):
            part = ask(pair, "1D", start, min(start + 900 * 86400, time.time()))
            full += part if isinstance(part, list) else []
        full = [r for r in {r[0]: r for r in full}.values()]
        full.sort()
        traded = [r for r in full if r[5] > 0]
        breaks = [(a, b) for a, b in zip(traded, traded[1:]) if b[0] - a[0] > 2 * 86400 or not 0.5 < b[1] / a[4] < 2]
        lines.append(f"- 1D history: {len(full)} candles from {day(full[0][0]) if full else '-'}; breaks between traded days: "
                     + ("; ".join(f"{day(a[0])} close {a[4]} -> {day(b[0])} open {b[1]}" for a, b in breaks[:6]) or "none"))
        for res in ("1D", "240"):
            rows = ask(pair, res, time.time() - 90 * 86400, time.time())
            if isinstance(rows, list) and rows:
                lines.append(f"- quality {res}, 90 days: {quality(rows)}")
        last = [r for r in full if r[0] >= time.time() - 91 * 86400][:-1]
        if last:
            vals = [r[4] * r[5] for r in last]
            med = statistics.median(vals)
            top = max(range(len(vals)), key=vals.__getitem__)
            move = max(max(b[4] / a[4], a[4] / b[4]) - 1 for a, b in zip(last, last[1:])) * 100
            lines.append(f"- 90 days: median {med / 1e6:.1f}M a day, biggest volume day {vals[top] / med:.1f}x ({day(last[top][0])}), "
                         f"biggest day move {move:.0f}%, days >= 10M {sum(v >= 1e7 for v in vals)}/{len(vals)}")
        lines.append("")
    lines += through_the_scanner() + [""]
    (OUT / "FEED.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
