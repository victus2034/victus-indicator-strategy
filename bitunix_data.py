"""Bitunix public futures candles, for the crypto alerts when CRYPTO_CANDLE_SOURCE is "bitunix".

Delta India stays the venue the trades are taken on and the backtest grades on;
this only changes where the alert levels are drawn from. Shiva saw Delta's
chart print thin candles with wicks TradingView's other books did not, and
alerts fire off those wicks.

Public endpoint, no key: GET /api/v1/futures/market/kline. At most 200 candles
a request, newest first, ending at endTime; 10 requests a second per IP. Every
candle here is [open_ts_seconds, open, high, low, close, base_volume], oldest
first.

Probed 2026-10-07 (research/bitunix_window_probe.py): the endpoint never returns
the candle still forming, whatever the request, and every candle slot between
now and an endTime in the future still counts against the 200 - so a page asked
to end one candle ahead comes back with 199.

Probed 2026-10-09 (research/bitunix_page_probe.py): endTime must sit on a
candle open. There it is exclusive and the page is right; anywhere else the
page loses one candle and the next one carries the lost candle's open. Paging
back by "oldest - 1ms" hit that once per 200 candles (7 bad candles in UNI's
1500 30m, and a demand zone that did not rebuild).
"""
import math
import threading
import time

import requests

import coindcx_data
from config import (
    BITUNIX_API_BASE_URL,
    BITUNIX_MIN_REQUEST_GAP_SECONDS,
    BITUNIX_SYMBOLS,
    BITUNIX_XSTOCK_PAIRS,
    CRYPTO_CANDLE_SOURCE,
)

MAX_BARS_PER_REQUEST = 200
INTERVALS = {"1m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "3d", "1w", "1M"}
# Candles that open on a multiple of their length from the epoch (UTC).
INTERVAL_SECONDS = {"5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14400, "1d": 86400}
# The page edges klines aligns endTime to; 3d, 1w and 1M are not used here.
_PAGE_STEP = {"1m": 60, **INTERVAL_SECONDS, "6h": 21600, "8h": 28800, "12h": 43200}

# The scanner fetches every symbol from a thread pool, and fib_trendline_scanner
# from another; one gap shared by all of them keeps the process under the limit.
_rate_lock = threading.Lock()
_last_request = [0.0]


def uses_bitunix(symbol):
    """True when this watchlist symbol's alert candles should come from Bitunix."""
    return CRYPTO_CANDLE_SOURCE == "bitunix" and symbol in BITUNIX_SYMBOLS


def bitunix_pair(contract):
    """Delta contract string -> Bitunix pair: BTCUSD -> BTCUSDT, HUSD -> HUSDT."""
    if contract.endswith("USDT"):
        return contract
    if not contract.endswith("USD"):
        raise ValueError(f"no Bitunix pair for {contract}")
    return contract[:-3] + "USDT"


def pair_for(symbol, contract):
    """The Bitunix pair a watchlist symbol alerts off: its own entry in
    BITUNIX_XSTOCK_PAIRS (TSLAXUSD -> TSLAUSDT), else its Delta contract's."""
    return BITUNIX_XSTOCK_PAIRS.get(symbol) or bitunix_pair(contract)


def _throttle():
    with _rate_lock:
        wait = _last_request[0] + BITUNIX_MIN_REQUEST_GAP_SECONDS - time.time()
        if wait > 0:
            time.sleep(wait)
        _last_request[0] = time.time()


def _request(pair, interval, start_ms, end_ms, limit, attempts=3):
    last_error = None
    for attempt in range(attempts):
        try:
            _throttle()
            response = requests.get(
                f"{BITUNIX_API_BASE_URL}/api/v1/futures/market/kline",
                params={"symbol": pair, "interval": interval, "limit": limit,
                        "startTime": start_ms, "endTime": end_ms},
                timeout=20,
            )
            response.raise_for_status()
            payload = response.json()
            if str(payload.get("code")) != "0":
                raise RuntimeError(f"Bitunix {pair} {interval}: {payload}")
            return payload.get("data") or []
        except Exception as error:     # noqa: BLE001 - retried, then re-raised
            last_error = error
            if attempt < attempts - 1:
                time.sleep(1.5 * (attempt + 1))
    raise last_error


# Times a short page is asked again before it is taken as the listing reached.
SHORT_PAGE_RECHECKS = 2


def _time(row):
    """A row's open time in ms, or None when it has none that reads (weekly audit 2026-12-27)."""
    try:
        return int(row["time"])
    except (KeyError, TypeError, ValueError):
        return None


def _candle(row):
    """[ts, o, h, l, c, volume] of a row, or None for one that does not read: a null or missing price used to raise for
    the whole coin, so one torn row skipped its zone / fib / TL pass. Zero prices pass here; clean_candles drops them."""
    try:
        ts = int(row["time"]) // 1000
        prices = [float(row[key]) for key in ("open", "high", "low", "close")]
        volume = float(row.get("baseVol") or 0)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    if not all(math.isfinite(x) for x in prices):
        return None
    return [ts, *prices, volume if math.isfinite(volume) else 0.0]


def klines(pair, interval, start, end):
    """Every candle opening in [start, end) (epoch seconds), oldest first.

    Pages backwards from end: each page is the newest 200 opening before its
    endTime, a candle open, and the next page ends at the oldest candle seen.
    A short page means the listing (or start) was reached.
    A coin Bitunix does not list is read from CoinDCX (coindcx_data), same shape.
    """
    if coindcx_data.uses_coindcx(pair):
        return coindcx_data.klines(pair, interval, start, end)
    if interval not in INTERVALS:
        raise ValueError(f"Bitunix has no {interval} interval")
    step = _PAGE_STEP.get(interval)
    out = {}
    # Never past now: future slots count against the page, so the page comes
    # back short and reads as the listing reached. The zone scan asked one
    # candle ahead and got 199 of its 1500 (2026-10-05 to 10-07).
    if step:
        cursor = min(-(-int(end) // step), int(time.time()) // step) * step * 1000
    else:
        cursor = min(int(end) * 1000, int(time.time() * 1000)) - 1
    start_ms = int(start) * 1000
    while cursor > start_ms or (not step and cursor == start_ms):
        rows = _request(pair, interval, start_ms, cursor, MAX_BARS_PER_REQUEST)
        for _ in range(SHORT_PAGE_RECHECKS):
            if len(rows) >= MAX_BARS_PER_REQUEST or (
                    rows and min([t for t in map(_time, rows) if t is not None] or [cursor]) < start_ms + (step or 1) * 1000):
                break           # full, or short only because it reached start
            # A short page is read as the listing reached, so a page that comes
            # back short by mistake cuts the history there - and a fib, run from
            # the first candle, ends on another base: BNB 1M alerted 838.05 off
            # a history starting mid-2024 on 2026-10-12 instead of the chart's
            # 719.15 from 2022 (research/bnb_fib_start_trace.py). Ask again.
            again = _request(pair, interval, start_ms, cursor, MAX_BARS_PER_REQUEST)
            if len(again) <= len(rows):
                break
            rows = again
        for candle in filter(None, map(_candle, rows)):
            if start <= candle[0] < end:
                out[candle[0]] = candle
        if len(rows) < MAX_BARS_PER_REQUEST:      # the page's own length: a bad row dropped must not end the paging
            break
        times = [t for t in map(_time, rows) if t is not None]
        if not times:
            break
        oldest = min(times)
        nxt = oldest if step else oldest - 1
        if nxt >= cursor:
            break
        cursor = nxt
    return [out[k] for k in sorted(out)]


def forming_candle(pair, interval, now=None):
    """The candle still forming on `interval`, built from its finished 1m candles.

    The kline endpoint leaves it out, but the chart draws it and the zones are
    built on it, like the chart (a wick through a far edge kills a zone at once).
    None in the candle's first minute, or for an interval not in INTERVAL_SECONDS.
    """
    step = INTERVAL_SECONDS.get(interval)
    if step is None:
        return None
    now = int(time.time()) if now is None else int(now)
    opened = now // step * step
    rows = klines(pair, "1m", opened, now + 1)
    if not rows:
        return None
    return [opened, rows[0][1], max(r[2] for r in rows), min(r[3] for r in rows),
            rows[-1][4], sum(r[5] for r in rows)]


def last_price(pair):
    """The latest trade price: the close of the newest 1m candle."""
    if coindcx_data.uses_coindcx(pair):
        return coindcx_data.last_price(pair)
    now_ms = int(time.time() * 1000)
    rows = _request(pair, "1m", now_ms - 10 * 60_000, now_ms, 5)
    if not rows:
        raise RuntimeError(f"Bitunix returned no 1m candle for {pair}")
    candles = [c for c in map(_candle, rows) if c]
    if not candles:
        raise RuntimeError(f"Bitunix returned no readable 1m candle for {pair}")
    price = max(candles)[4]
    if price <= 0:
        raise RuntimeError(f"Bitunix 1m close for {pair} is {price}")
    return price
