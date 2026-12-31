"""CoinDCX's own futures candles, for the scanned coins Bitunix does not list (PUMP and LIT, lakky 2026-12-26:
"if you find PUMP and LIT anywhere then take its data if possible").

`bitunix_data.klines` and `last_price` hand these coins over (config.COINDCX_CANDLE_STARTS), so every reader - zones,
fib / trendline charts, entry confirm, the live bot - gets them with the shape and rules it has on the others:
[open_ts_seconds, open, high, low, close, volume], oldest first, closed candles only.

Probed 2026-12-26 (research/coindcx_feed_probe.py): 1m to 1D served without gaps, candles open on the UTC grid, the one
still forming is in the answer (left out here, as Bitunix does), and SOL / ETHFI differ from Bitunix by 0.02-0.06% on
the median candle. LIT was another coin until Jan 2025 and its old candles are still served under the name, so each
coin has the day it starts.
"""
import math
import time

import requests

from config import COINDCX_CANDLE_STARTS

URL = "https://public.coindcx.com/market_data/candlesticks"
RESOLUTIONS = {"1m": ("1", 60), "5m": ("5", 300), "15m": ("15", 900), "1h": ("60", 3600), "4h": ("240", 14400),
               "1d": ("1D", 86400)}
# Not served by a resolution of their own: put together from a smaller one. {interval: (from, seconds, first open)};
# a week opens on Monday 00:00 UTC (the epoch was a Thursday), like Bitunix's.
BUILT = {"30m": ("15m", 1800, 0), "1w": ("1d", 604800, 4 * 86400)}
PAGE = 1000


def uses_coindcx(pair):
    return pair in COINDCX_CANDLE_STARTS


def _request(pair, resolution, start, end, attempts=3, timeout=20):
    last_error = None
    for attempt in range(attempts):
        try:
            response = requests.get(URL, params={"pair": f"B-{pair[:-4]}_USDT", "from": int(start), "to": int(end),
                                                 "resolution": resolution, "pcode": "f"}, timeout=timeout)
            response.raise_for_status()
            payload = response.json()
            rows = payload if isinstance(payload, list) else payload.get("data")
            if not isinstance(rows, list):
                raise RuntimeError(f"CoinDCX {pair} {resolution}: {str(payload)[:120]}")
            return rows
        except Exception as error:     # noqa: BLE001 - retried, then re-raised
            last_error = error
            if attempt < attempts - 1:
                time.sleep(1.5 * (attempt + 1))
    raise last_error


def _row(raw):
    """[ts, o, h, l, c, volume], or None for a row that does not read (a null price used to raise for the whole coin,
    weekly audit 2026-12-27). Zero prices pass; clean_candles drops them."""
    try:
        ts = int(raw["time"])
        prices = [float(raw[key]) for key in ("open", "high", "low", "close")]
        volume = float(raw.get("volume") or 0)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    if not all(math.isfinite(x) for x in prices):
        return None
    return [ts // 1000 if ts > 1e11 else ts, *prices, volume if math.isfinite(volume) else 0.0]


def klines(pair, interval, start, end):
    """Every closed candle opening in [start, end) (epoch seconds), oldest first, none from before the coin's start."""
    now = int(time.time())
    if interval in BUILT:
        base, size, offset = BUILT[interval]
        groups = {}
        for row in klines(pair, base, (int(start) - offset) // size * size + offset, now):
            groups.setdefault((row[0] - offset) // size * size + offset, []).append(row)
        return [[ts, g[0][1], max(r[2] for r in g), min(r[3] for r in g), g[-1][4], sum(r[5] for r in g)]
                for ts, g in sorted(groups.items()) if start <= ts < end and ts + size <= now]
    if interval not in RESOLUTIONS:
        raise ValueError(f"CoinDCX has no {interval} interval")
    resolution, step = RESOLUTIONS[interval]
    start = max(int(start), COINDCX_CANDLE_STARTS[pair])
    end = min(int(end), now)
    out = {}
    cursor = start // step * step
    while cursor < end:
        upto = min(cursor + PAGE * step, end)
        for row in filter(None, map(_row, _request(pair, resolution, cursor, upto))):
            if start <= row[0] < end and row[0] + step <= now:
                out[row[0]] = row
        cursor += PAGE * step
    return [out[ts] for ts in sorted(out)]


def last_price(pair, **request):
    """The latest trade price: the close of the newest 1m candle, the forming one included."""
    now = int(time.time())
    rows = [row for row in map(_row, _request(pair, "1", now - 600, now + 60, **request)) if row]
    if not rows:
        raise RuntimeError(f"CoinDCX returned no 1m candle for {pair}")
    price = max(rows)[4]
    if price <= 0:
        raise RuntimeError(f"CoinDCX 1m close for {pair} is {price}")
    return price
