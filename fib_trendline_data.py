"""Candles for the fib/trendline alerts and their backtests - crypto from Delta, NSE from Yahoo.

Every candle is [open_ts, open, high, low, close], open_ts in epoch seconds. Crypto
comes from Delta India (the book Shiva charts); NSE from yfinance, the same source
nse_scanner.py uses, with 4h candles anchored to the 09:15 open the same way.
"""
import bisect
import math
import time
from datetime import datetime, timedelta, timezone
from itertools import groupby
from zoneinfo import ZoneInfo

import pandas as pd
import requests

import bitunix_data
from config import DELTA_API_BASE_URL

IST = ZoneInfo("Asia/Kolkata")
CRYPTO, NSE = "crypto", "nse"
TIMEFRAMES = ["30m", "4h", "1d", "1w", "1M"]
TF_SECONDS = {
    "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400,
    "1d": 86400, "1w": 7 * 86400, "1M": 31 * 86400,
}
TF_LABEL = {"30m": "30m", "4h": "4H", "1d": "1D", "1w": "1W", "1M": "1M"}
DELTA_MAX_BARS = 4000                  # Delta returns at most this many, the newest
# A page this long that starts inside its window may have been capped by the API.
PARTIAL_PAGE_BARS = 500
NSE_CLOSE = (15, 30)


# ----------------------------------------------------------------- crypto (Delta)

def delta_candles(contract, resolution, start, end, attempts=3):
    """All candles in [start, end], paging back in DELTA_MAX_BARS windows."""
    seconds = TF_SECONDS[resolution]
    out = {}
    window_end = int(end)
    while window_end > start:
        window_start = max(int(start), window_end - (DELTA_MAX_BARS - 1) * seconds)
        rows = _delta_request(contract, resolution, window_start, window_end, attempts)
        for row in rows:
            out[row[0]] = row
        if not rows:
            break
        if rows[0][0] > window_start and len(rows) >= PARTIAL_PAGE_BARS:
            # A long page that starts after its window start may have been
            # capped by the API below DELTA_MAX_BARS - stopping there would
            # silently cut history short, and the fib engine's state depends
            # on where history starts. Page on from the oldest candle seen;
            # if that was the listing, the next request comes back empty.
            window_end = rows[0][0] - 1
            continue
        # The first candle is well inside the window: the contract was listed
        # inside it, so there is nothing older to page back to.
        if rows[0][0] > window_start + 2 * seconds:
            break
        window_end = window_start - 1
    return [out[k] for k in sorted(out)]


def _delta_request(contract, resolution, start, end, attempts):
    last_error = None
    for attempt in range(attempts):
        try:
            response = requests.get(
                f"{DELTA_API_BASE_URL}/v2/history/candles",
                params={"symbol": contract, "resolution": resolution, "start": int(start), "end": int(end)},
                timeout=20,
            )
            response.raise_for_status()
            payload = response.json()
            if not payload.get("success"):
                raise RuntimeError(payload)
            rows = sorted(payload.get("result") or [], key=lambda c: c["time"])
            return [
                [int(c["time"]), float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"])]
                for c in rows
            ]
        except Exception as error:     # noqa: BLE001 - retried, then re-raised
            last_error = error
            time.sleep(1.5 * (attempt + 1))
    raise last_error


def monthly_from_daily(daily, tz=timezone.utc):
    """Calendar-month candles from daily ones."""
    months = []
    for ts, o, h, l, c in daily:
        day = datetime.fromtimestamp(ts, tz)
        key = (day.year, day.month)
        if months and months[-1][0] == key:
            m = months[-1][1]
            m[2], m[3], m[4] = max(m[2], h), min(m[3], l), c
        else:
            start = int(datetime(day.year, day.month, 1, tzinfo=tz).timestamp())
            months.append((key, [start, o, h, l, c]))
    return [m for _, m in months]


# Where every 4H/1D/1W/1M chart starts: a fixed date before any listing, so each
# chart runs from its own first candle. It was "2000 days ago", which slides once
# a symbol's history is longer than that (Bitunix's starts 2022-04-17, ~1640 days
# on 2026-10-12): the first partial month would change daily, and the fib with it.
HISTORY_START = 1483228800             # 2017-01-01 UTC


def bitunix_candles(contract, resolution, start, end):
    """delta_candles' shape ([open_ts, o, h, l, c]) from Bitunix's book."""
    pair = bitunix_data.bitunix_pair(contract)
    return [row[:5] for row in bitunix_data.klines(pair, resolution, int(start), int(end) + 1)]


def crypto_charts(contract, timeframes, now, intraday_bars=1500, source="delta"):
    """Live charts for one crypto contract: {tf: candles}.

    4H and up load everything Delta has, not a recent window. The fib engine is a
    state machine that runs from the first candle, and where it starts changes
    where it ends: over 12 symbols of 4H, a 1500-candle window disagreed with the
    full history on 5.7% of bars (UNI: a down fib from 4.561 instead of an up
    fib from 2.303). The chart runs from the first candle it loads, so the full
    history is what matches it - and a start fixed at the listing never slides.
    30m (off by default) keeps a window: its full history is ~12 requests a symbol.
    """
    since = HISTORY_START
    fetch = bitunix_candles if source == "bitunix" else delta_candles
    out, daily = {}, None
    for tf in timeframes:
        if tf in ("1d", "1M"):
            if daily is None:
                daily = fetch(contract, "1d", since, now)
            out[tf] = daily if tf == "1d" else monthly_from_daily(daily)
        elif tf in ("1w", "4h"):
            out[tf] = fetch(contract, tf, since, now)
        else:
            out[tf] = fetch(contract, tf, now - intraday_bars * TF_SECONDS[tf], now)
    return out


# ----------------------------------------------------------------- NSE (yfinance)

YF_INTERVAL = {"5m": "5m", "15m": "15m", "30m": "30m", "1h": "1h", "1d": "1d", "1w": "1wk", "1M": "1mo"}
# Daily and up: everything Yahoo has, for the same reason crypto_charts loads the
# full history. Intraday is capped by Yahoo itself (60 days of 5m-30m, 730 of 1h).
YF_PERIOD = {"5m": "60d", "15m": "60d", "30m": "60d", "1h": "700d", "1d": "max", "1w": "max", "1M": "max"}


def _frame_to_candles(frame):
    frame = frame.dropna(subset=["Open", "High", "Low", "Close"])
    index = frame.index
    if index.tz is None:
        index = index.tz_localize(IST)
    return [
        [int(ts.timestamp()), float(o), float(h), float(l), float(c)]
        for ts, o, h, l, c in zip(index, frame["Open"], frame["High"], frame["Low"], frame["Close"])
    ]


def _resample_4h(candles):
    if not candles:
        return []
    frame = pd.DataFrame(candles, columns=["ts", "Open", "High", "Low", "Close"])
    frame.index = pd.DatetimeIndex(pd.to_datetime(frame["ts"].to_numpy(), unit="s", utc=True)).tz_convert(IST)
    bars = frame.resample("4h", origin="start_day", offset="1h15min").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
    ).dropna()
    return _frame_to_candles(bars)


def nse_download(symbols, interval, period=None, chunk=50):
    """{symbol: candles} for one Yahoo interval ("4h" is built from 1h)."""
    import yfinance as yf

    source = "1h" if interval == "4h" else interval
    if source == "1h" and period is None:
        # Yahoo can turn an intraday period into "since listing" for newer stocks and
        # then reject it as over 730 days - nse_scanner.yfinance_time_range, same fix.
        end = pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1)
        span = {"start": (end - pd.Timedelta(days=700)).to_pydatetime(), "end": end.to_pydatetime()}
    else:
        span = {"period": period or YF_PERIOD[source]}
    out = {}
    for start in range(0, len(symbols), chunk):
        part = symbols[start:start + chunk]
        try:
            raw = yf.download(
                tickers=" ".join(part), interval=YF_INTERVAL[source],
                auto_adjust=False, progress=False, threads=True, group_by="ticker", **span,
            )
        except Exception as error:     # noqa: BLE001 - one bad chunk must not stop the rest
            print(f"yfinance {interval} chunk at {part[0]} failed: {error}")
            continue
        for symbol in part:
            try:
                frame = raw[symbol] if isinstance(raw.columns, pd.MultiIndex) else raw
                candles = _frame_to_candles(frame)
            except Exception:          # noqa: BLE001 - missing ticker in the batch
                continue
            if candles:
                out[symbol] = _resample_4h(candles) if interval == "4h" else candles
    return out


def fill_daily_gaps(daily, hourly):
    """Add the sessions Yahoo's daily rows are missing, built from its 1h candles.

    Lakky, 2026-10-10, GLENMARK 1D: during a session Yahoo's batch 1d download
    can leave out the previous session's row. The scan then saw no Oct 8
    candle on Oct 9 - the close that broke the Jun 17 -> Aug 3 support was
    never checked, the line stayed alive and alerted TL BUY again (DALBHARAT,
    ITI, JINDALSAW, JSL the same day; research/tl_after_break_audit.py).
    Rows Yahoo has are kept as they are; only a missing day is added.
    """
    if not daily or not hourly:
        return daily
    have = {datetime.fromtimestamp(c[0], IST).date() for c in daily}
    first = datetime.fromtimestamp(daily[0][0], IST).date()
    days = {}
    for ts, o, h, l, c in hourly:
        day = datetime.fromtimestamp(ts, IST).date()
        if day in have or day < first:
            continue
        if day not in days:
            start = int(datetime(day.year, day.month, day.day, tzinfo=IST).timestamp())
            days[day] = [start, o, h, l, c]
        else:
            bar = days[day]
            bar[2], bar[3], bar[4] = max(bar[2], h), min(bar[3], l), c
    if not days:
        return daily
    return sorted(daily + list(days.values()), key=lambda c: c[0])


def from_whole_session(hourly, daily):
    """The 1h candles from their first whole session on (history only).

    The download starts "700 days back" to the minute, so a rebuild made while NSE trades got only the last hours of
    its first day, and the breaks of the day before took their entry from there: DIXON at 14,420 on 22 Jan 2025, a day
    that opened at 15,200. Without those hours that day's own candle stands in (fill_eval_gaps). A stock's first day
    on the exchange is kept, whenever it opened.
    """
    if not hourly or not daily:
        return hourly
    first = datetime.fromtimestamp(hourly[0][0], IST)
    midnight = first.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    if (first.hour, first.minute) <= (9, 15) or daily[0][0] >= midnight:
        return hourly
    return [c for c in hourly if c[0] >= midnight + 86400]


def on_daily_scale(hourly, daily):
    """The 1h candles on the daily chart's price scale.

    lakky, 2026-12-22: Yahoo adjusts its daily candles for every split and bonus,
    its 1h ones not always. BAJFINANCE's 1h candles were 5x its daily price until
    13 Jun 2025, so a 1D break was entered at 3,963 when it traded at 793, and its
    4H chart fell 80% in one night. A session whose 1h candles stay over 10% away
    from the day's own range is scaled by the two closes; every other one is kept.
    """
    days = {datetime.fromtimestamp(c[0], IST).date(): c for c in daily}
    out = []
    for day, rows in groupby(hourly, key=lambda c: datetime.fromtimestamp(c[0], IST).date()):
        rows, ref = list(rows), days.get(day)
        if ref and (min(c[3] for c in rows) > ref[2] * 1.1 or max(c[2] for c in rows) < ref[3] * 0.9):
            factor = ref[4] / rows[-1][4]
            rows = [[c[0], *(price * factor for price in c[1:5])] for c in rows]
        out += rows
    return out


def fill_eval_gaps(base, evalc, seconds):
    """The evaluation candles, the chart's own candle standing in where there are none (history only).

    lakky, 2026-12-22, wrong entry prices in the Indian history: Yahoo's 1h candles
    start ~700 days back and miss months of a few stocks (ICICIGI, APARINDS, IIFL),
    Bitunix's 4h ones start later than its daily ones on some coins (2023). "The next
    candle" after a break was then one from weeks or months later: 338 NSE and ~110
    crypto breaks took their entry, and their result, from it.
    A chart candle (`seconds` long) with no finer candle inside it, or only a lone
    print with no range (Yahoo's budget sessions), is used itself. One with no range of
    its own is a holiday Yahoo repeats the last close on: it stands in for nothing.
    """
    stamps = [c[0] for c in evalc]
    out, k = [], 0
    for i, candle in enumerate(base):
        end = candle[0] + seconds
        if i + 1 < len(base):
            end = min(end, base[i + 1][0])
        start = bisect.bisect_left(stamps, candle[0], k)
        stop = bisect.bisect_left(stamps, end, start)
        inside = evalc[start:stop]
        if candle[2] > candle[3] and not any(c[2] > c[3] for c in inside):
            inside = [candle]
        out += evalc[k:start] + inside
        k = stop
    return out + evalc[k:]


SPLIT_GAP = 0.30          # an overnight move this big is a split Yahoo has not adjusted yet (a 1:2 bonus is -33%)
SPLIT_GAP_DAYS = 7        # only a fresh one holds the chart: an older one is the stock's own history (a demerger)


def live_scale(hourly, daily):
    """The 1h candles on the daily chart's scale, unless the daily chart is the one with the hole in it.

    TRENT: Yahoo adjusted its 1h candles for the 1:2 bonus but not its daily ones before 1 Jan 2026. Scaled to those,
    a sound 4H chart would fall 33% in one night. So the scaled candles are used only when they jump less overnight.
    """
    def worst(candles):
        return max((abs(math.log(b[1] / a[4])) for a, b in zip(candles, candles[1:]) if a[4] > 0 and b[1] > 0), default=0)

    scaled = on_daily_scale(hourly, daily)
    return scaled if worst(scaled) < worst(hourly) else hourly


def split_gap(candles, now):
    """The (open_ts, close before, open after) of a price jump that looks like an unadjusted split, else None."""
    for before, after in zip(candles, candles[1:]):
        if after[0] < now - SPLIT_GAP_DAYS * 86400:
            continue
        ratio = after[1] / before[4] if before[4] > 0 else 1
        if min(ratio, 1 / ratio if ratio > 0 else 0) < 1 - SPLIT_GAP:
            return after[0], before[4], after[1]
    return None


def nse_charts(symbols, timeframes):
    """Live charts for the NSE watchlist: {symbol: {tf: candles}}.

    One 1h download feeds both 4H (resampled) and the 1D gap fill.
    BOSCHLTD, 23 Dec 2026 (lakky): it split, Yahoo's older 1h candles stayed at 4x the new price, and the 4H chart
    "fell" through every line it had: 8 alerts like entry 10,594 with price at 2,795. So the 1h candles go on the
    daily chart's scale, as in the history, and a stock that still jumps overnight waits until Yahoo has adjusted it.
    """
    intraday = {"4h", "1d"} & set(timeframes)
    hourly = nse_download(symbols, "1h") if intraday else {}
    daily = nse_download(symbols, "1d") if intraday else {}
    hourly = {s: live_scale(c, daily.get(s, [])) for s, c in hourly.items()}
    by_tf = {}
    for tf in timeframes:
        if tf == "4h":
            by_tf[tf] = {s: _resample_4h(c) for s, c in hourly.items()}
        elif tf == "1d":
            by_tf[tf] = {s: fill_daily_gaps(c, hourly.get(s, [])) for s, c in daily.items()}
        else:
            by_tf[tf] = nse_download(symbols, tf)
    out, now = {}, time.time()
    for s in symbols:
        out[s] = {tf: by_tf[tf].get(s, []) for tf in timeframes}
        gaps = [gap for gap in (split_gap(c, now) for c in out[s].values()) if gap]
        if gaps:
            print(f"{s}: price jumps {gaps[0][1]:g} -> {gaps[0][2]:g} overnight, looks like a split "
                  "Yahoo has not adjusted: no alerts from it for now")
            out[s] = {tf: [] for tf in timeframes}
    return out


# ----------------------------------------------------------------- closed or forming

def candle_close_ts(market, open_ts, tf):
    """When the candle that opened at open_ts closes (epoch seconds)."""
    if market == CRYPTO:
        if tf == "1M":
            start = datetime.fromtimestamp(open_ts, timezone.utc)
            year, month = (start.year + 1, 1) if start.month == 12 else (start.year, start.month + 1)
            return datetime(year, month, 1, tzinfo=timezone.utc).timestamp()
        return open_ts + TF_SECONDS[tf]

    start = datetime.fromtimestamp(open_ts, IST)
    if tf in ("30m", "4h", "1h", "5m", "15m"):
        session_close = start.replace(hour=NSE_CLOSE[0], minute=NSE_CLOSE[1], second=0, microsecond=0)
        return min(start + timedelta(seconds=TF_SECONDS[tf]), session_close).timestamp()
    if tf == "1d":
        return start.replace(hour=NSE_CLOSE[0], minute=NSE_CLOSE[1]).timestamp()
    if tf == "1w":
        return (start + timedelta(days=4)).replace(hour=NSE_CLOSE[0], minute=NSE_CLOSE[1]).timestamp()
    year, month = (start.year + 1, 1) if start.month == 12 else (start.year, start.month + 1)
    return datetime(year, month, 1, tzinfo=IST).timestamp()


def candle_is_closed(market, open_ts, tf, now):
    return candle_close_ts(market, open_ts, tf) <= now


def closed_candles(market, candles, tf, now):
    """The chart without the candle still forming, and when the candle after its last one opens.

    That is the forming candle's own open where there is one: 1 December after November's candle, Monday after Friday's.
    """
    if not candles:
        return candles, None
    last = candles[-1][0]
    if not candle_is_closed(market, last, tf, now):
        return candles[:-1], last
    return candles, candle_close_ts(market, last, tf) if tf == "1M" else last + TF_SECONDS[tf]
