from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timedelta, time as datetime_time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yfinance as yf

import nse_scanner
import scanner as crypto_scanner
from config import ACCOUNT_BUDGET, ACCOUNT_LEVERAGE, OTHER_WATCHLIST, ZONE_ALERT_TIMEFRAMES, zone_timeframe_enabled
from xstock_hybrid_rating import XSTOCK_UNDERLYINGS, is_xstock


IST = ZoneInfo("Asia/Kolkata")
WEBHOOK_ENV = "DISCORD_DAILY_BACKTEST_WEBHOOK_URL"
CRYPTO_LEVEL_REPEAT_COOLDOWN = pd.Timedelta(hours=6)
TIMEFRAME_SETTINGS = {
    "30m": {
        "nse_records": Path(__file__).with_name("nse_alert_records_30m.jsonl"),
        "crypto_records": Path(__file__).with_name("crypto_alert_records_30m.jsonl"),
        "source_interval": "15m",
        # Entry detection can only start on the bar after the alert, since
        # within a bar there is no way to tell a touch before the alert from
        # one after it. On 30m bars that blind spot swallowed most fills -
        # real fills land a median 3 minutes after the alert - so evaluation
        # runs on 5m candles, cutting the blind spot to ~5 minutes and
        # matching the granularity paper_trading already uses.
        "eval_interval": "5m",
        "source_period": "60d",
    },
    "4h": {
        "nse_records": Path(__file__).with_name("nse_alert_records.jsonl"),
        "crypto_records": Path(__file__).with_name("crypto_alert_records.jsonl"),
        "source_interval": "1h",
        # 5m here too: a 1h evaluation candle leaves an hour-wide blind
        # spot after the alert, the same fault that hid most 30m fills.
        "eval_interval": "5m",
        # 60d, not the 700d left over from evaluating on 1h candles.
        # Yahoo serves 5m for 60 days only and fails the whole request
        # beyond that, so every 4h symbol came back empty and the report
        # counted all of them as data issues.
        "source_period": "60d",
    },
}
ALERT_BAR_DURATION = {"30m": pd.Timedelta(minutes=30), "4h": pd.Timedelta(hours=4)}

# ~33 NSE sessions of 5-minute candles, so a multi-day backtest is not
# silently truncated. Evaluation only - see configure_nse_data.
EVALUATION_OHLCV_LIMIT = 2500

ENTRY_WAIT_BARS = 3
NSE_BACKTEST_CLOSE_CUTOFF = datetime_time(15, 10)
NSE_TRADE_START = datetime_time(9, 15)
CRYPTO_EVALUATION_HOURS = 6
# Where one crypto "report day" ends and the next begins. Was 16:30, chosen
# for no reason tied to the scanner's own clock - it sat in the middle of
# the 08:00-01:00 IST alert window, so every report day was two stitched-
# together halves of two different sessions rather than one clean session,
# and reconciliation (pending trades left over from "yesterday") had to
# paper over a seam that didn't need to exist.
#
# 04:00 sits in the middle of the scanner's own 01:00-08:00 IST dark gap
# (config.CRYPTO_ALERT_START/END), where no alert can ever fire - so this
# boundary now marks a genuine gap, not an arbitrary clock time, and a
# report day maps onto exactly one full alert session. Any time in that
# gap produces identical bucketing; centered so scan-loop timing jitter
# near 01:00 or 08:00 can never land on the wrong side of it.
CRYPTO_REPORT_BOUNDARY = datetime_time(4, 0)
FIXED_STOP_PCT = 0.5
SL_BUFFER_PCT = 0.10
# Dhan NSE equity intraday, both legs, derived from a real contract note and
# reconciled component by component: brokerage 0.03% x2, STT 0.025% on the
# sell, exchange ~0.00307% x2, SEBI Rs10/cr x2, stamp 0.003% on the buy, and
# 18% GST on brokerage + exchange + SEBI. Constant at any size below the
# ~Rs66,667 where the Rs20 brokerage cap starts to bite and the rate falls.
ROUND_TRIP_COST_PCT = 0.1063
# Trades are taken on Delta India (since 2026-10-04), whose published
# futures schedule is 0.02% maker / 0.05% taker plus 18% GST on the fee. Entry here is a resting limit (maker); most exits are
# stops, which fill as taker. So one round trip is (0.02 + 0.05) x 1.18 =
# 0.0826%. A +2R target exit is a limit too and pays less (0.047%), so this
# slightly overstates costs there - on purpose, rather than per-exit rates.
# Not yet reconciled against a Delta fee statement; do that when one is
# available.
#
# Override with VICTUS_CRYPTO_ROUND_TRIP_COST_PCT if the fee tier changes.
CRYPTO_ROUND_TRIP_COST_PCT = float(
    os.getenv("VICTUS_CRYPTO_ROUND_TRIP_COST_PCT", "0.0826")
)
# Where the stop goes once +0.5R trades. Entry alone is not breakeven - the
# round trip has already been paid - so the stop sits far enough past entry
# to clear costs with a little room to spare.
BREAK_EVEN_OFFSET_PCT = 0.120
# The same rule off NSE. Entry is not breakeven anywhere charges are paid,
# so once crypto carries a cost the stop has to clear it too - otherwise
# every "breakeven" exit books a loss the size of the round trip, which on
# these stops is close to half of R. Sized at the ratio chosen for NSE,
# 0.120 against a 0.1063 cost, so it tracks whatever rate is configured.
CRYPTO_BREAK_EVEN_OFFSET_PCT = round(CRYPTO_ROUND_TRIP_COST_PCT * 1.129, 4)
# Set False to hold the original stop the whole way and never move it up.
# Kept switchable so the rule can be measured against real outcomes rather
# than argued about - paper_trading reads the same flag so the two cannot
# drift apart.
BREAK_EVEN_ENABLED = True
# A resting SL is a stop order, not a limit order - once triggered it fills
# at whatever price is next available, not necessarily the exact trigger
# price, especially since the same fast move that triggered it is often
# still running. Crediting every SL as landing at exactly -1.0R is
# frictionless and overstates results. This is a conservative, clearly
# labeled assumption (not derived from real fills) rather than a measured
# figure - revisit if real execution data becomes available.
SL_FILL_SLIPPAGE_PCT = 0.05
# A trade whose round-trip charges alone would eat more than this much of R
# is not a trade worth taking: the stop is so thin that fees and slippage,
# which are a fixed share of price, turn a full stop into -2R or -3R. Fees,
# buffer and slippage stay exactly as they were; these alerts are simply
# scored "stop_too_tight" (not taken) instead of being left to distort
# every total. 0.5R is a stop of about 0.20% at the crypto fee rate.
MAX_COST_R = 0.5
# Shadow score, not the trade rule (Lakky, 2026-10-04). Every filled trade is
# also scored as if the stop trailed TRAIL_DISTANCE_R behind the best price
# once +TRAIL_START_R had traded - the best of 119 exit rules replayed in
# research/out/RESULTS.md. It rides along as trail_net_r and one report line
# so it can be watched on live trades before anyone decides to trade it.
# Scored conservatively: the stop counts on the fill candle, the trail moves
# only from the next one, a candle touching both counts as the stop, and
# every stop exit pays SL_FILL_SLIPPAGE_PCT.
TRAIL_START_R = 0.5
TRAIL_DISTANCE_R = 0.25
TARGET_1_R = 1.0
TARGET_2_R = 2.0
HALF_R = 0.5
DATA_QUALITY_AMBIGUOUS = "data_quality_ambiguous"
# A grade that only says the candles could not be read. It never replaces a
# stored row; a stored one is retried on the next run.
DATA_FAILURE_OUTCOMES = {"data_missing", "alert_before_data"}
# Reaching +0.5R moves the stop to entry rather than closing the trade, so
# giving it back exits flat. This is a real outcome, distinct from both a
# full stop and a win.
BREAK_EVEN = "BE"
FINAL_RESULT_R = {
    "SL": -1.0,
    DATA_QUALITY_AMBIGUOUS: float("nan"),
    BREAK_EVEN: 0.0,
    "+0.5R": 0.5,
    "+1R": 1.0,
    "+2R": 2.0,
    "Neither": 0.0,
}
OUTCOME_ORDER = ["SL", DATA_QUALITY_AMBIGUOUS, BREAK_EVEN, "+0.5R", "+1R", "+2R", "Neither"]
# The internal name for an unresolved same-candle conflict is not a phrase
# anyone should read in a report.
OUTCOME_LABELS = {DATA_QUALITY_AMBIGUOUS: "Ambiguous"}
MARKET_NSE = "NSE"
MARKET_CRYPTO = "CRYPTO"
MARKET_XSTOCK = "XSTOCK"
MARKET_OTHER = "OTHER"
SENT_REPORTS_PATH = Path(__file__).with_name("daily_backtest_reports_sent.json")
FINALIZED_RECORDS_PATH = Path(__file__).with_name("daily_backtest_finalized_records.jsonl")
PENDING_RECORDS_PATH = Path(__file__).with_name("daily_backtest_pending_records.jsonl")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Post a clean daily delivered-alert backtest summary."
    )
    parser.add_argument(
        "--market",
        choices=["nse", "crypto", "xstock", "other"],
        default="nse",
        help="Market to summarize.",
    )
    parser.add_argument(
        "--timeframe",
        choices=sorted(TIMEFRAME_SETTINGS),
        default="30m",
        help="Alert timeframe to summarize.",
    )
    parser.add_argument("--date", help="IST date to summarize, YYYY-MM-DD.")
    parser.add_argument("--records", type=Path, help="Override alert-record JSONL path.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true", help="Send even if this report key was already sent.")
    parser.add_argument(
        "--regrade",
        action="store_true",
        help="Overwrite grades already stored for this day (after a scoring-rule change).",
    )
    return parser.parse_args(argv)


def configure_nse_data(timeframe: str) -> Path:
    settings = TIMEFRAME_SETTINGS[timeframe]
    # Evaluation runs on finer candles than the alert timeframe rather than
    # resampling up to it. Coarse candles hurt twice: a 4h bar spans well
    # past the 15:10 cut-off and would smuggle in price action never traded
    # on, and the bar containing the alert has to be skipped entirely for
    # entry detection, which on 30m bars hid most real fills. Zone levels
    # still come from the alert record itself, built live off the real
    # timeframe; only touch/target/SL detection uses the finer candles.
    interval = settings["eval_interval"]
    nse_scanner.TIMEFRAME = interval
    nse_scanner.SOURCE_INTERVAL = interval
    nse_scanner.SOURCE_PERIOD = settings["source_period"]
    # The scanner keeps 500 bars, which is ~38 sessions of 30m candles but
    # under 7 of 5m ones - short enough that a multi-day backtest silently
    # loses its earliest sessions. Raise it for evaluation only; the live
    # scanner keeps its own limit, since more bars there just slows the
    # per-scan zone rebuild without adding anything.
    nse_scanner.OHLCV_LIMIT = EVALUATION_OHLCV_LIMIT
    return settings["nse_records"]


def configure_crypto_data(timeframe: str) -> Path:
    # Same fine evaluation candles as NSE (see configure_nse_data). This used
    # to set the alert's own timeframe, so crypto was graded on 30m and 4h
    # bars: every fill landed on :00 or :30, and a 4h fill bar could carry a
    # target printed hours before the fill. Zone levels still come from the
    # alert record; only touch/target/SL detection uses these candles.
    settings = TIMEFRAME_SETTINGS[timeframe]
    crypto_scanner.TIMEFRAME = settings["eval_interval"]
    # 1500 5m candles is ~5 days; keep a pending trade's whole window in reach.
    crypto_scanner.OHLCV_LIMIT = EVALUATION_OHLCV_LIMIT
    return settings["crypto_records"]


def load_records(path: Path, timeframe_filter: str, keep_repeats: bool = False) -> pd.DataFrame:
    """One row per zone trade. With keep_repeats the dropped repeat deliveries
    come back too, each with `repeat_of` naming the delivery it repeats, so a
    re-alert after an unfilled first alert can be graded (promote_repeats)."""
    if not path.exists():
        return pd.DataFrame()

    rows: list[dict] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            timeframe = raw.get("timeframe", timeframe_filter)
            if timeframe != timeframe_filter:
                continue
            event_time = pd.Timestamp(raw["delivered_at_utc"])
            if event_time.tzinfo is None:
                event_time = event_time.tz_localize("UTC")
            event_time = event_time.tz_convert("UTC")
            zone_bottom = float(raw["zone_bottom"])
            zone_top = float(raw["zone_top"])
            if zone_bottom > zone_top:
                zone_bottom, zone_top = zone_top, zone_bottom
            side = str(raw["side"]).lower()
            if side not in {"long", "short"}:
                continue
            symbol = str(raw["symbol"])
            row = {
                    "event_time": event_time,
                    "event_time_ist": event_time.tz_convert(IST),
                    "timeframe": timeframe,
                    "symbol": symbol,
                    "side": side,
                    "distance_pct": float(raw["distance_pct"]),
                    "alert_price": float(raw["alert_price"]),
                    "level": float(raw["level"]),
                    "zone_bottom": zone_bottom,
                    "zone_top": zone_top,
                    "body_entry": parse_optional_float(raw.get("body_entry")),
                    "planned_entry": parse_optional_float(raw.get("planned_entry")),
                    "stop_price": parse_optional_float(raw.get("stop_price")),
                    "stop_distance_pct": parse_optional_float(raw.get("stop_distance_pct")),
                    "rating": parse_rating(raw.get("score")),
                    # Carried through so the finalized records can be scored
                    # against them. The scanners logged some of these all
                    # along, but they stopped here and never reached the
                    # analysis, which is why no filter could be tested.
                    "wick_to_body": parse_optional_float(raw.get("wick_to_body")),
                    "wick_atr": parse_optional_float(raw.get("wick_atr")),
                    "departure_atr": parse_optional_float(raw.get("departure_atr")),
                    "touch_count": parse_optional_float(raw.get("touch_count")),
                    "zone_age_candles": parse_optional_float(raw.get("zone_age_candles")),
                    "market_class": market_class(symbol),
                    "zone_id": (
                        f"{raw['symbol']}|{side}|{zone_bottom:.8f}|{zone_top:.8f}"
                    ),
                    "source_line": line_number,
                }
            row["trade_id"] = raw.get("trade_id") or stable_trade_id(row)
            rows.append(row)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            print(f"Skipping bad alert record line {line_number}: {error}")

    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows)
    frame = frame.sort_values(["event_time", "symbol"]).reset_index(drop=True)

    # One zone, one trade. The scanner re-alerts a live zone on every scan
    # and its edges drift in the far decimals as ATR moves, so an exact
    # match on zone_bottom/zone_top never caught the repeats and each one
    # was evaluated as a separate trade. Across eight days of NSE records,
    # 44% of deliveries were the same zone alerted again.
    #
    # An EXACT match (originally six significant figures) still missed a
    # real class of repeat: crypto's fetch_symbol_ohlcv() falls back from
    # its first venue to others when it's slow or fails, so the same real zone can come back priced from a different
    # venue scan to scan - measured on the real 30m alert log, 290 same
    # symbol/side pairs inside the crypto cooldown window were within 1% of
    # each other (plausibly the same zone) but NOT an exact match, so each
    # one was still counted as its own trade. _same_zone() below is
    # tolerance-based instead - generous against that 0.02-0.72% drift,
    # tight against test_a_genuinely_different_zone_survives's 1.3% gap.
    #
    # NSE keeps the session/day boundary; crypto-style markets use a rolling
    # six-hour repeat budget so a level repeated across midnight is still one
    # trade. The first delivery wins, which is the one the user would have
    # acted on, and its own edges are what later repeats are compared against
    # - not a running average - so drift can't creep past tolerance one
    # small hop at a time.
    day = pd.to_datetime(frame["event_time"], utc=True, errors="coerce").dt.tz_convert(IST).dt.date
    keep = []
    repeat_of: list[str | None] = []
    crypto_anchors: dict[tuple[str, str], list[dict]] = {}
    nse_anchors: dict[tuple[object, str, str], list[dict]] = {}
    for index, row in frame.iterrows():
        symbol = str(row["symbol"])
        side = str(row["side"])
        bottom = float(row["zone_bottom"])
        top = float(row["zone_top"])
        if row.get("market_class") in {MARKET_CRYPTO, MARKET_XSTOCK, MARKET_OTHER}:
            event_time = pd.Timestamp(row["event_time"]).tz_convert(IST)
            key = (symbol, side)
            anchors = crypto_anchors.setdefault(key, [])
            anchors[:] = [
                anchor
                for anchor in anchors
                if event_time - anchor["last_time"] < CRYPTO_LEVEL_REPEAT_COOLDOWN
            ]
            match = next(
                (a for a in anchors if _same_zone(a["bottom"], a["top"], bottom, top)),
                None,
            )
            if match is not None:
                match["last_time"] = event_time
                keep.append(False)
                repeat_of.append(match["trade_id"])
                continue
            anchors.append({"bottom": bottom, "top": top, "last_time": event_time, "trade_id": row["trade_id"]})
            keep.append(True)
            repeat_of.append(None)
            continue

        nse_key = (day.iat[index], symbol, side)
        anchors = nse_anchors.setdefault(nse_key, [])
        match = next(
            (a for a in anchors if _same_zone(a["bottom"], a["top"], bottom, top)),
            None,
        )
        keep.append(match is None)
        repeat_of.append(None if match is None else match["trade_id"])
        if match is None:
            anchors.append({"bottom": bottom, "top": top, "trade_id": row["trade_id"]})
    if keep_repeats:
        frame["repeat_of"] = repeat_of
        return frame
    return frame[pd.Series(keep, index=frame.index)].reset_index(drop=True)


# See load_records()'s dedup comment for why this replaced an exact
# zone_bottom/zone_top match.
ZONE_DEDUP_TOLERANCE_PCT = 1.0


def _same_zone(a_bottom: float, a_top: float, b_bottom: float, b_top: float) -> bool:
    if a_bottom <= 0 or a_top <= 0:
        return False
    bottom_diff = abs(a_bottom - b_bottom) / a_bottom * 100.0
    top_diff = abs(a_top - b_top) / a_top * 100.0
    return bottom_diff <= ZONE_DEDUP_TOLERANCE_PCT and top_diff <= ZONE_DEDUP_TOLERANCE_PCT


def parse_optional_float(value) -> float:
    if value is None or value == "":
        return float("nan")
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


parse_rating = parse_optional_float


def read_jsonl(path: Path | None) -> list[dict]:
    """Every JSON object in a JSONL file; blank or unreadable lines skipped.

    The one reader for the lifecycle files, shared by the weekly report,
    the rating report and paper trading, which each kept their own copy.
    """
    if path is None or not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def json_optional_float(value):
    parsed = parse_optional_float(value)
    return None if pd.isna(parsed) else float(parsed)


def format_optional_timestamp(value) -> str | None:
    if value is None or value == "":
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return pd.Timestamp(value).isoformat()
    except (TypeError, ValueError):
        return None


def assign_report_dates(records: pd.DataFrame, market: str) -> pd.DataFrame:
    if records.empty:
        return records
    frame = records.copy()
    if market in {"crypto", "xstock", "other"}:
        frame["report_date"] = frame["event_time_ist"].apply(crypto_report_date)
    else:
        frame["report_date"] = frame["event_time_ist"].dt.date
    return frame


def normalized_report_date(value):
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return pd.Timestamp(value).date()
    except (TypeError, ValueError):
        return None


def report_results_for_current_day(
    results: pd.DataFrame,
    current_day_records: pd.DataFrame,
    target_date,
) -> pd.DataFrame:
    """Return result rows for the report without silently dropping valid results."""
    if results.empty:
        return results.copy()
    if current_day_records.empty:
        return results.iloc[0:0].copy()

    target = pd.Timestamp(target_date).date()

    if "trade_id" in results:
        current_ids = set(
            current_day_records.get("trade_id", pd.Series(dtype=str)).dropna().astype(str)
        )
        if current_ids:
            id_matched = results[results["trade_id"].astype(str).isin(current_ids)].copy()
            if not id_matched.empty:
                # A trade_id can land in today's alert list even when the trade
                # itself first appeared on an earlier day: stable_trade_id is
                # keyed on the zone, not the delivery time, so a still-open
                # zone that alerts again is "the same trade" re-delivered, not
                # a new one. Graded, it is persisted under the day it actually
                # belongs to (load_pending_records carries that report_date
                # through), and paper_trading's own comparison reads exactly
                # that date - so this report must agree, or a re-delivered,
                # still-running trade from yesterday silently double-counts
                # as a brand new entry in today's Alerts/Entries/win rate.
                if "report_date" in id_matched:
                    same_day = id_matched[
                        id_matched["report_date"].apply(normalized_report_date) == target
                    ]
                    if not same_day.empty:
                        return same_day
                else:
                    return id_matched

    # Trade IDs are derived from evolving alert fields. If old runtime rows were
    # produced before an ID-shape change, fall back to the already-assigned
    # report_date so the summary does not show fake zero execution.
    if "report_date" in results:
        result_dates = results["report_date"].apply(normalized_report_date)
        matched = results[result_dates == target].copy()
        if not matched.empty:
            return matched

    return results.iloc[0:0].copy()


def _delivery_key(zone_id, moment) -> tuple[str, str]:
    try:
        stamp = pd.Timestamp(moment).tz_convert(IST).isoformat()[:26]
    except (TypeError, ValueError):
        stamp = str(moment)[:26]
    return str(zone_id), stamp


def same_delivery_as_pending(records: pd.DataFrame, pending: pd.DataFrame) -> pd.Series:
    """True for each record that is the same delivery as a pending row,
    whatever id either side carries."""
    if records.empty or pending.empty or "zone_id" not in pending:
        return pd.Series(False, index=records.index)
    keys = {
        _delivery_key(row.get("zone_id"), row.get("alert_time") or row.get("event_time_ist"))
        for row in pending.to_dict("records")
    }
    return pd.Series(
        [_delivery_key(z, t) in keys for z, t in zip(records["zone_id"], records["event_time_ist"])],
        index=records.index,
    )


def settled_from_earlier_days(results: pd.DataFrame, pending: pd.DataFrame, target_date) -> pd.DataFrame:
    """Rows from an earlier day's pending list that this run graded to a final result."""
    if results.empty or pending.empty or "trade_id" not in pending:
        return results.iloc[0:0]
    target = pd.Timestamp(target_date).date()
    earlier_ids = {
        str(row["trade_id"])
        for row in pending.to_dict("records")
        if normalized_report_date(row.get("report_date")) not in (None, target)
    }
    done = results["final_result"].isin(set(OUTCOME_ORDER) - {DATA_QUALITY_AMBIGUOUS})
    return results[done & (results["filled"] == True) & results["trade_id"].astype(str).isin(earlier_ids)]  # noqa: E712


def crypto_report_date(event_time_ist) -> object:
    timestamp = pd.Timestamp(event_time_ist).tz_convert(IST)
    if timestamp.time() > CRYPTO_REPORT_BOUNDARY:
        return (timestamp + pd.Timedelta(days=1)).date()
    return timestamp.date()


def select_target_date(
    records: pd.DataFrame,
    requested: str | None,
    market: str = "nse",
    timeframe: str = "30m",
    now=None,
):
    if requested:
        return pd.Timestamp(requested).date()
    if records.empty:
        return (now if now is not None else pd.Timestamp.now(tz=IST)).date()
    if "report_date" in records:
        if market in {"crypto", "xstock", "other"}:
            completed_dates = [
                date for date in records["report_date"].dropna().unique()
                if crypto_report_bucket_ready(date, timeframe, now)
            ]
            if completed_dates:
                return max(completed_dates)
            return None
        return records["report_date"].max()
    return records["event_time_ist"].dt.date.max()


def crypto_report_bucket_ready(report_date, timeframe: str, now=None) -> bool:
    """Whether a crypto day is closed enough to report on.

    Takes the current time as an argument so a caller - a test, in
    practice - can ask about a fixed moment. Reading the clock
    directly made the answer depend on when the suite happened to run.
    """
    report_day = pd.Timestamp(report_date).date()
    report_time = pd.Timestamp(
        datetime.combine(report_day, CRYPTO_REPORT_BOUNDARY),
        tz=IST,
    )
    now = now if now is not None else pd.Timestamp.now(tz=IST)
    return now >= report_time


def fetch_frames(symbols: list[str]) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    frames: dict[str, pd.DataFrame] = {}
    failures: dict[str, str] = {}
    for symbol in symbols:
        try:
            raw = nse_scanner.fetch_stock_ohlcv(symbol)
            frames[symbol] = normalize_frame(raw)
        except Exception as error:
            failures[symbol] = str(error)
    return frames, failures


def fetch_crypto_frames(symbols: list[str]) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    frames: dict[str, pd.DataFrame] = {}
    failures: dict[str, str] = {}
    for symbol in symbols:
        try:
            frames[symbol] = normalize_crypto_frame(crypto_fetch_ohlcv(symbol))
        except Exception as error:
            failures[symbol] = str(error)
    return frames, failures


def normalize_yfinance_frame(raw: pd.DataFrame) -> pd.DataFrame:
    """Normalize yfinance output, including single-ticker MultiIndex frames."""
    frame = raw.copy()
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = [str(column[0]) for column in frame.columns]
    columns = {str(column).lower(): column for column in frame.columns}
    required = {name: columns.get(name) for name in ("open", "high", "low", "close", "volume")}
    if any(value is None for value in required.values()):
        raise ValueError("fine-resolution data missing OHLCV columns")
    frame = frame[[required[name] for name in required]].copy()
    frame.columns = list(required)
    index = pd.DatetimeIndex(pd.to_datetime(frame.index))
    if index.tz is None:
        index = index.tz_localize(IST)
    else:
        index = index.tz_convert(IST)
    frame.index = index.floor("s")
    return frame.dropna().sort_index()


def _as_ist_timestamp(value) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)
    return timestamp.tz_localize(IST) if timestamp.tzinfo is None else timestamp.tz_convert(IST)


def delta_fetch_window(symbol: str, resolution: str, start, end):
    """Candles for [start, end) straight from Delta India, or None if the
    symbol is not a Delta contract.

    Delta is where the trades are actually taken - see crypto_fetch_ohlcv().
    """
    contract = crypto_scanner.delta_contract(symbol)
    if contract is None:
        return None
    start_s = int(_as_ist_timestamp(start).tz_convert("UTC").timestamp())
    end_s = int(_as_ist_timestamp(end).tz_convert("UTC").timestamp())
    response = requests.get(
        f"{crypto_scanner.DELTA_API_BASE_URL}/v2/history/candles",
        params={"symbol": contract, "resolution": resolution, "start": start_s, "end": end_s},
        timeout=20,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        raise RuntimeError(payload)
    candles = sorted(payload.get("result", []), key=lambda candle: candle["time"])
    return [
        [
            int(candle["time"]) * 1000,
            float(candle["open"]),
            float(candle["high"]),
            float(candle["low"]),
            float(candle["close"]),
            float(candle.get("volume") or 0),
        ]
        for candle in candles
        if start_s <= int(candle["time"]) < end_s
    ]


def crypto_fetch_resolution_ohlcv(symbol: str, start=None, end=None):
    """Fetch only the 1-minute window needed to resolve an ambiguous candle."""
    # Same venue as the candle being resolved (see crypto_fetch_ohlcv). A
    # tie-break read off OKX or MEXC prices against a different book from the
    # stop and target it is deciding between.
    try:
        window_end = end if end is not None else pd.Timestamp.now(tz=IST)
        window_start = start if start is not None else window_end - pd.Timedelta(minutes=1000)
        delta_rows = delta_fetch_window(symbol, "1m", window_start, window_end)
        if delta_rows:
            return delta_rows
    except Exception as error:
        if CRYPTO_FETCH_DEBUG:
            print(f"[backtest-exchange-debug] {symbol} delta 1m failed: {error}", file=sys.stderr)
    fallback = crypto_scanner.fallback_symbol(symbol)
    last_error = None
    exchanges = []
    primary = crypto_scanner.EXCHANGES_BY_ID.get(crypto_scanner.PRIMARY_EXCHANGE_ID)
    if primary is not None:
        exchanges.append(primary)
    exchanges.extend(exchange for exchange in crypto_scanner.EXCHANGES if exchange not in exchanges)
    for exchange in exchanges:
        for candidate in crypto_scanner.exchange_symbol_candidates(fallback):
            try:
                if start is None or end is None:
                    return exchange.fetch_ohlcv(candidate, timeframe="1m", limit=1000)

                start_ms = int(_as_ist_timestamp(start).tz_convert("UTC").timestamp() * 1000)
                end_ms = int(_as_ist_timestamp(end).tz_convert("UTC").timestamp() * 1000)
                cursor = start_ms
                rows = []
                while cursor < end_ms:
                    batch = exchange.fetch_ohlcv(
                        candidate,
                        timeframe="1m",
                        since=cursor,
                        limit=min(1000, max(2, int((end_ms - cursor) / 60000) + 2)),
                    )
                    if not batch:
                        break
                    rows.extend(row for row in batch if int(row[0]) < end_ms)
                    next_cursor = int(batch[-1][0]) + 60000
                    if next_cursor <= cursor:
                        break
                    cursor = next_cursor
                    if len(batch) < 1000:
                        break
                if rows:
                    return rows
                raise RuntimeError("no 1-minute candles in requested resolution window")
            except Exception as error:
                last_error = error
    raise RuntimeError(f"all crypto 1m exchanges failed for {symbol}: {last_error}")


def fetch_resolution_frames(
    symbols: list[str],
    market: str,
    windows: dict[str, tuple[pd.Timestamp, pd.Timestamp]] | None = None,
) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Fetch fine candles only for coarse-candle conflicts."""
    frames: dict[str, pd.DataFrame] = {}
    failures: dict[str, str] = {}
    for symbol in symbols:
        try:
            if market == "nse":
                start, end = (windows or {}).get(symbol, (None, None))
                download_kwargs = {
                    "interval": "1m",
                    "auto_adjust": False,
                    "progress": False,
                    "threads": False,
                }
                if start is not None and end is not None:
                    download_kwargs.update({
                        "start": _as_ist_timestamp(start).to_pydatetime(),
                        "end": _as_ist_timestamp(end).to_pydatetime(),
                    })
                else:
                    download_kwargs["period"] = "7d"
                raw = yf.download(
                    symbol,
                    **download_kwargs,
                )
                frames[symbol] = normalize_yfinance_frame(raw)
            elif market in {"crypto", "xstock", "other"}:
                # xStocks used to be skipped here ("timing is TBD") because no
                # exchange the 1m fetch tried carries them - so every
                # same-candle stop/target conflict on an xStock stayed
                # Ambiguous for good. Delta carries them, and the 1m fetch now
                # asks Delta first, so they can be resolved like any coin.
                start, end = (windows or {}).get(symbol, (None, None))
                frames[symbol] = normalize_crypto_frame(
                    crypto_fetch_resolution_ohlcv(symbol, start=start, end=end)
                )
            else:
                failures[symbol] = f"no fine-resolution source for market {market}"
        except Exception as error:
            failures[symbol] = str(error)
    return frames, failures


CRYPTO_FETCH_DEBUG = os.getenv("VICTUS_BACKTEST_DEBUG_EXCHANGE", "").strip().lower() in {"1", "true", "yes"}
CRYPTO_FETCH_SOURCE_COUNTS: dict[str, int] = {}


def _log_crypto_fetch_source(symbol: str, source: str, ohlcv) -> None:
    CRYPTO_FETCH_SOURCE_COUNTS[source] = CRYPTO_FETCH_SOURCE_COUNTS.get(source, 0) + 1
    if not CRYPTO_FETCH_DEBUG:
        return
    try:
        first_ts = pd.Timestamp(ohlcv[0][0], unit="ms", tz="UTC") if ohlcv else None
        last_ts = pd.Timestamp(ohlcv[-1][0], unit="ms", tz="UTC") if ohlcv else None
    except Exception:
        first_ts = last_ts = None
    print(
        f"[backtest-exchange-debug] {symbol} <- {source} "
        f"candles={len(ohlcv) if ohlcv else 0} range={first_ts}..{last_ts}",
        file=sys.stderr,
    )


def crypto_fetch_ohlcv(symbol: str):
    last_error = None
    symbol_for_fallback = crypto_scanner.fallback_symbol(symbol)

    # Delta first. Trades are taken on Delta India (entry_confirm tags every
    # ping "Delta"), and its book is the one the zones are built from and the
    # one on the chart being watched. The old order - Binance (geo-blocked on
    # GitHub runners), then OKX/MEXC/etc. - graded every trade against a
    # different venue's candles: real CI logs showed OKX and MEXC, never Delta, and measured against Delta those
    # venues' closes differ by a median 0.04-0.25% on the alts (95th
    # percentile up to 0.9%) - the same size as the 0.20% alert distance and
    # a large share of a 0.1-0.6% stop. A fill or stop that only exists on
    # another exchange is a wrong grade.
    try:
        delta_rows = crypto_scanner.fetch_delta_ohlcv(symbol)
        if delta_rows is not None:  # None = not a Delta contract, go on to the rest
            ohlcv = crypto_scanner.require_fresh_ohlcv(delta_rows, "delta_india")
            _log_crypto_fetch_source(symbol, "delta_india", ohlcv)
            return ohlcv
    except Exception as error:
        last_error = error
        if CRYPTO_FETCH_DEBUG:
            print(f"[backtest-exchange-debug] {symbol} delta_india failed: {error}", file=sys.stderr)

    primary_exchange = crypto_scanner.EXCHANGES_BY_ID.get(crypto_scanner.PRIMARY_EXCHANGE_ID)
    if primary_exchange is not None:
        try:
            ohlcv = crypto_scanner.require_fresh_ohlcv(
                crypto_scanner.fetch_exchange_ohlcv(primary_exchange, symbol_for_fallback),
                primary_exchange.id,
            )
            _log_crypto_fetch_source(symbol, primary_exchange.id, ohlcv)
            return ohlcv
        except Exception as error:
            last_error = error
            if CRYPTO_FETCH_DEBUG:
                print(f"[backtest-exchange-debug] {symbol} primary({primary_exchange.id}) failed: {error}", file=sys.stderr)

    for exchange in crypto_scanner.EXCHANGES:
        if exchange.id == crypto_scanner.PRIMARY_EXCHANGE_ID:
            continue
        try:
            ohlcv = crypto_scanner.require_fresh_ohlcv(
                crypto_scanner.fetch_exchange_ohlcv(exchange, symbol_for_fallback),
                exchange.id,
            )
            _log_crypto_fetch_source(symbol, exchange.id, ohlcv)
            return ohlcv
        except Exception as error:
            last_error = error
            if CRYPTO_FETCH_DEBUG:
                print(f"[backtest-exchange-debug] {symbol} fallback({exchange.id}) failed: {error}", file=sys.stderr)

    raise RuntimeError(f"all crypto exchanges failed for {symbol}: {last_error}")


def normalize_frame(raw: pd.DataFrame) -> pd.DataFrame:
    frame = raw.copy()
    if "Datetime" in frame.columns:
        timestamps = pd.to_datetime(frame.pop("Datetime"))
        frame.index = timestamps
    if frame.index.tz is None:
        frame.index = frame.index.tz_localize(IST)
    else:
        frame.index = frame.index.tz_convert(IST)
    frame.index = pd.DatetimeIndex(frame.index).floor("s")
    return frame[["open", "high", "low", "close", "volume"]].sort_index()


def normalize_crypto_frame(raw) -> pd.DataFrame:
    frame = pd.DataFrame(raw, columns=["time", "open", "high", "low", "close", "volume"])
    frame["time"] = pd.to_datetime(frame["time"], unit="ms", utc=True).dt.tz_convert(IST)
    frame = frame.set_index("time")
    frame.index = pd.DatetimeIndex(frame.index).floor("s")
    return frame[["open", "high", "low", "close", "volume"]].sort_index()


def run_backtest(
    alerts: pd.DataFrame,
    frames: dict[str, pd.DataFrame],
    market: str = "nse",
    resolution_frames: dict[str, pd.DataFrame] | None = None,
) -> tuple[pd.DataFrame, int]:
    rows = simulate_alerts(alerts, frames, market, resolution_frames)
    results = pd.DataFrame(rows)
    return apply_same_day_zone_cooldown(results, market)


def rerun_ambiguous(
    alerts: pd.DataFrame,
    rows: list[dict],
    frames: dict[str, pd.DataFrame],
    market: str,
    resolution_frames: dict[str, pd.DataFrame],
) -> list[dict]:
    """Re-simulate only the ambiguous rows, now with fine candles.

    The second pass used to re-simulate every alert. A row that was not
    ambiguous never consulted the fine candles (they are read only to order
    a stop and a target inside one bar), so its result cannot change - the
    full re-run repeated all of that work for the same answer.
    """
    rows = list(rows)
    records = alerts.to_dict("records")
    for index, row in enumerate(rows):
        if row.get("final_result") != DATA_QUALITY_AMBIGUOUS:
            continue
        rows[index] = simulate_alerts(
            pd.DataFrame([records[index]]), frames, market, resolution_frames
        )[0]
    return rows


def simulate_alerts(
    alerts: pd.DataFrame,
    frames: dict[str, pd.DataFrame],
    market: str = "nse",
    resolution_frames: dict[str, pd.DataFrame] | None = None,
) -> list[dict]:
    """One result row per alert, in alert order, before the duplicate cooldown."""
    rows = []
    resolution_frames = resolution_frames or {}
    for alert in alerts.to_dict("records"):
        frame = frames.get(alert["symbol"])
        if frame is None or frame.empty:
            rows.append(unfilled(alert, "data_missing"))
            continue

        event_time = pd.Timestamp(alert["event_time_ist"]).floor("s")
        event_index = int(frame.index.searchsorted(event_time, side="right") - 1)
        if event_index < 0:
            rows.append(unfilled(alert, "alert_before_data"))
            continue

        if market == "crypto":
            tracking_end_index, window_mature = crypto_tracking_end(frame, event_time, alert.get("timeframe"))
        elif market == "xstock":
            # Same six-hour horizon as crypto: same venues, same clock,
            # same alert cadence. Tracking every available bar instead
            # let a trade run for days before it resolved.
            tracking_end_index, window_mature = crypto_tracking_end(frame, event_time, alert.get("timeframe"))
        elif market == "other":
            tracking_end_index, window_mature = crypto_tracking_end(frame, event_time, alert.get("timeframe"))
        else:
            # NSE is traded intraday - a position is squared off same-day
            # on any timeframe, never carried overnight.
            tracking_end_index, window_mature = same_day_tracking_end(frame, event_time)
        if not window_mature:
            rows.append(unfilled(alert, "immature"))
            continue
        if tracking_end_index is None or tracking_end_index <= event_index:
            rows.append(unfilled(alert, "zone_not_touched"))
            continue

        rows.append(
            simulate_alert(
                frame,
                alert,
                event_index,
                tracking_end_index,
                resolution_frames.get(alert["symbol"]),
                market,
            )
        )
    return rows


def same_day_tracking_end(
    frame: pd.DataFrame,
    event_time: pd.Timestamp,
) -> tuple[int | None, bool]:
    """Return the last same-day candle allowed for NSE backtest evaluation.

    Cut off at 15:10, not real market close (15:30) - the user personally
    stops trading at 15:10 because of unpredictable volume/moves in the
    last ~20 minutes of the session, so evaluation must never credit a
    touch/target/SL that only happened in that window. For 4h alerts the
    frame passed in is already raw 1h-source candles (see
    configure_nse_data), not resampled 4h bars, so this cutoff has enough
    same-day granularity to bite cleanly instead of excluding the day's
    only other candle outright.
    """
    event_time = event_time.tz_convert(IST)
    cutoff = pd.Timestamp(
        datetime.combine(event_time.date(), NSE_BACKTEST_CLOSE_CUTOFF),
        tz=IST,
    )
    now_ist = pd.Timestamp.now(tz=IST)
    if event_time.date() == now_ist.date() and now_ist < cutoff:
        return None, False

    same_day = frame.index.normalize() == event_time.normalize()
    before_cutoff = candle_ends(frame) <= cutoff
    positions = [
        index for index, keep in enumerate(same_day & before_cutoff)
        if keep
    ]
    if not positions:
        return None, True
    return positions[-1], True


def candle_ends(frame: pd.DataFrame) -> pd.DatetimeIndex:
    if frame.empty:
        return frame.index
    duration = infer_bar_duration(frame)
    return pd.DatetimeIndex(frame.index + duration)


def infer_bar_duration(frame: pd.DataFrame) -> pd.Timedelta:
    """Return the true single-candle duration, robust to session breaks.

    NSE only has ~2 bars/session on the 4h timeframe, split evenly between
    the short intraday gap (4h) and the long overnight/weekend gap (~20h+).
    The median of those diffs is unstable and can land on the overnight
    side, making every candle appear to "end" almost a day later than it
    really does. The minimum positive gap reliably picks the true bar
    interval instead - overnight/weekend/holiday gaps are always larger
    than the real interval, never smaller.
    """
    if len(frame.index) < 2:
        return pd.Timedelta(0)
    diffs = pd.Series(frame.index[1:] - frame.index[:-1])
    positive = diffs[diffs > pd.Timedelta(0)]
    if positive.empty:
        return pd.Timedelta(0)
    return positive.min()


def crypto_tracking_end(
    frame: pd.DataFrame,
    event_time: pd.Timestamp,
    timeframe: str | None = None,
) -> tuple[int | None, bool]:
    """Return a provisional crypto search window after alert time.

    Actual final evaluation is limited to 6 hours after entry. This provisional
    window only gives the entry finder enough future candles to locate entry,
    so it spans the whole entry window plus that evaluation. It used to stop
    at 7 hours, short of a 4h alert's 12-hour entry window: such an alert
    could never fill after hour 7, and one that never filled was "immature"
    for good because the window it waited on could never close.
    """
    event_time = event_time.tz_convert(IST)
    entry_window = ALERT_BAR_DURATION.get(str(timeframe), pd.Timedelta(0)) * ENTRY_WAIT_BARS
    provisional_expiry = event_time + max(
        timedelta(hours=CRYPTO_EVALUATION_HOURS + 1),
        entry_window + timedelta(hours=CRYPTO_EVALUATION_HOURS),
    )
    positions = [
        index for index, timestamp in enumerate(frame.index)
        if timestamp <= provisional_expiry
    ]
    if not positions:
        return None, True
    return positions[-1], True




def simulate_alert(
    frame: pd.DataFrame,
    alert: dict,
    event_index: int,
    tracking_end_index: int,
    resolution_frame: pd.DataFrame | None = None,
    market: str | None = None,
) -> dict:
    side = alert["side"]
    direction = 1.0 if side == "long" else -1.0
    entry_price = body_entry_price(frame, alert, event_index)
    entry_index = find_entry(
        frame,
        event_index,
        entry_price,
        tracking_end_index,
        alert.get("symbol", ""),
        alert.get("timeframe"),
        side,
    )
    if entry_index is None:
        if uses_six_hour_evaluation(alert.get("symbol", "")) and not entry_search_mature(
            frame,
            event_index,
            tracking_end_index,
            alert.get("timeframe"),
        ):
            return unfilled(alert, "immature")
        return unfilled(alert, "zone_not_touched")

    if stop_too_tight(entry_price, original_stop_price(alert), direction, market):
        return unfilled(alert, "stop_too_tight")

    if uses_six_hour_evaluation(alert.get("symbol", "")):
        six_hour_end_index, six_hour_window_mature = six_hour_entry_tracking_end(frame, entry_index)
        if six_hour_end_index is None or six_hour_end_index < entry_index:
            return pending_trade(alert, frame, entry_index, entry_price)
        tracking_end_index = min(tracking_end_index, six_hour_end_index)
        if not six_hour_window_mature:
            return pending_trade(alert, frame, entry_index, entry_price)

    stop = original_stop_price(alert)
    risk = direction * (entry_price - stop)
    if risk <= 0:
        risk = entry_price * FIXED_STOP_PCT / 100.0
        stop = entry_price - direction * risk
    target_half = entry_price + direction * risk * HALF_R
    target_1 = entry_price + direction * risk * TARGET_1_R
    target_2 = entry_price + direction * risk * TARGET_2_R
    # The offset exists to clear charges, so it follows whichever rate this
    # market pays rather than being an NSE-only rule.
    break_even_offset = (
        BREAK_EVEN_OFFSET_PCT if market in (None, "nse") else CRYPTO_BREAK_EVEN_OFFSET_PCT
    )
    break_even_stop = entry_price + direction * entry_price * break_even_offset / 100.0
    # On a tight stop the offset can exceed the +0.5R move itself, putting
    # the breakeven stop the wrong side of the price that triggers it. A
    # stop above the market fills instantly, so moving it there would force
    # the trade out at the offset instead of protecting it. Nobody would
    # place that order, so the stop simply stays put.
    break_even_reachable = direction * (target_half - break_even_stop) >= 0

    end_index = tracking_end_index
    half_r_hit = False
    target_1_hit = False
    target_2_hit = False
    time_to_half_r = None
    time_to_1r = None
    time_to_2r = None
    time_to_sl = None
    outcome = "Neither"
    exit_index = end_index
    max_favorable_r = 0.0
    max_adverse_r = 0.0
    ambiguous_interval_start = None
    ambiguous_interval_end = None

    for index in range(entry_index, end_index + 1):
        high = float(frame["high"].iloc[index])
        low = float(frame["low"].iloc[index])
        if index == entry_index:
            # Targets count from the candle AFTER the fill. On the fill candle
            # the target-side extreme usually came BEFORE the fill - price was
            # approaching the entry from there - and its order cannot be
            # known, so only the stop counts on it (price can only reach a
            # stop beyond the entry once the entry has filled). The one
            # exception is a candle that opens at or through the entry: it
            # fills on its first tick, so all of it comes after the fill.
            bar_open = float(frame["open"].iloc[index])
            filled_at_open = bar_open <= entry_price if side == "long" else bar_open >= entry_price
            if not filled_at_open:
                if side == "long":
                    high = min(high, entry_price)
                else:
                    low = max(low, entry_price)
        favorable = high - entry_price if side == "long" else entry_price - low
        adverse = entry_price - low if side == "long" else high - entry_price
        max_favorable_r = max(max_favorable_r, favorable / risk)
        max_adverse_r = max(max_adverse_r, adverse / risk)

        # Once +0.5R has traded the stop moves up to clear costs, which is
        # the point of the rule: leaving it at entry would still book a loss
        # the size of the round trip. The move only applies from the next
        # bar, since the ordering inside the bar that reached +0.5R is
        # unknowable.
        stop_moved = half_r_hit and BREAK_EVEN_ENABLED and break_even_reachable
        active_stop = break_even_stop if stop_moved else stop
        stop_hit = low <= active_stop if side == "long" else high >= active_stop
        half_target_hit = high >= target_half if side == "long" else low <= target_half
        first_target_hit = high >= target_1 if side == "long" else low <= target_1
        second_target_hit = high >= target_2 if side == "long" else low <= target_2

        # Only levels that would still change the outcome make the bar
        # ambiguous. Once +0.5R has traded the stop is already at entry, so
        # touching +0.5R again decides nothing - the open question is
        # whether the breakeven stop or a higher target came first.
        deciding_target_hit = (
            (half_target_hit or first_target_hit or second_target_hit)
            if not stop_moved
            else (first_target_hit or second_target_hit)
        )
        if outcome == "Neither" and stop_hit and deciding_target_hit:
            # After a target prints, the stop that is live for the rest of
            # this bar is the breakeven one - unless it cannot be placed, in
            # which case the original stop stays.
            follow_stop = (
                break_even_stop
                if stop_moved or (BREAK_EVEN_ENABLED and break_even_reachable)
                else stop
            )
            resolution = resolve_same_candle_order(
                resolution_frame,
                frame,
                index,
                side,
                active_stop,
                target_half,
                target_1,
                target_2,
                market=market,
                follow_stop=follow_stop,
            )
            if resolution == DATA_QUALITY_AMBIGUOUS:
                outcome = DATA_QUALITY_AMBIGUOUS
                exit_index = index
                ambiguous_interval_start = frame.index[index]
                bar_duration = infer_bar_duration(frame)
                ambiguous_interval_end = frame.index[index] + bar_duration
                break
            if resolution == "SL":
                outcome = BREAK_EVEN if stop_moved else "SL"
                exit_index = index
                time_to_sl = frame.index[index]
                break
            # A target printed before the stop did, then the stop traded
            # inside this same bar. Only +2R is an exit; +0.5R and +1R are
            # passed on the way and the stop that is live after them closes
            # the trade: breakeven, or the original stop when breakeven could
            # not be placed. resolve_same_candle_order keeps reading the fine
            # candles past the first target, so a +2R printed before that
            # stop is still a +2R.
            if resolution in {"+0.5R", "+1R", "+2R"}:
                half_r_hit = True
                if time_to_half_r is None:
                    time_to_half_r = frame.index[index]
                outcome = BREAK_EVEN if follow_stop == break_even_stop else "SL"
            if resolution in {"+1R", "+2R"}:
                target_1_hit = True
                if time_to_1r is None:
                    time_to_1r = frame.index[index]
            if resolution == "+2R":
                target_2_hit = True
                if time_to_2r is None:
                    time_to_2r = frame.index[index]
                outcome = "+2R"
            exit_index = index
            time_to_sl = frame.index[index]
            break
        if stop_hit:
            # Whichever stop was live has traded through, so the position is
            # closed here. Without this the loop kept running and let later
            # price action upgrade a trade that was already out - crediting,
            # say, +2R to a position flat well before the +2R print.
            # +1R is not an exit - only +2R is - so a trade that touched it
            # and came back is closed by whichever stop was live, exactly
            # like one that never got there. It used to keep the +1R label
            # and be credited a full 1R it never banked.
            outcome = BREAK_EVEN if stop_moved else "SL"
            exit_index = index
            time_to_sl = frame.index[index]
            break
        if half_target_hit:
            # +0.5R is where the stop moves, not where the trade is closed,
            # so it never becomes an outcome on its own.
            half_r_hit = True
            if time_to_half_r is None:
                time_to_half_r = frame.index[index]
        if first_target_hit:
            half_r_hit = True
            target_1_hit = True
            if time_to_half_r is None:
                time_to_half_r = frame.index[index]
            if time_to_1r is None:
                time_to_1r = frame.index[index]
            outcome = "+1R"
        if second_target_hit:
            half_r_hit = True
            target_1_hit = True
            target_2_hit = True
            if time_to_half_r is None:
                time_to_half_r = frame.index[index]
            if time_to_1r is None:
                time_to_1r = frame.index[index]
            if time_to_2r is None:
                time_to_2r = frame.index[index]
            outcome = "+2R"
            exit_index = index
            break

    if outcome == "SL":
        # Stop orders fill at the next available price, not necessarily the
        # exact trigger - assume a small adverse slip beyond the stop.
        exit_price = stop - direction * stop * SL_FILL_SLIPPAGE_PCT / 100.0
    elif outcome == DATA_QUALITY_AMBIGUOUS:
        exit_price = float("nan")
    elif outcome == BREAK_EVEN:
        # The stop had already moved past entry to clear costs by then. It is
        # still a stop order, so it pays the same slip as any other stop -
        # it used to fill at exactly its trigger while SL exits and the
        # trail shadow score both paid SL_FILL_SLIPPAGE_PCT.
        exit_price = break_even_stop - direction * break_even_stop * SL_FILL_SLIPPAGE_PCT / 100.0
    elif outcome == "+0.5R":
        exit_price = target_half
    elif outcome == "+2R":
        exit_price = target_2
    else:
        # "Neither" and "+1R" both mean the time limit closed the trade -
        # "+1R" just says it had reached +1R on the way - so both are
        # priced at the close it was squared off at.
        exit_price = float(frame["close"].iloc[exit_index])
    if outcome in {"SL", "Neither", BREAK_EVEN, "+1R"}:
        # Price off the real exit level instead of crediting a flat number -
        # a "Neither" trade that quietly drifted against (or in favor of)
        # the position without confirming SL/target must not be scored as
        # a free breakeven.
        realized_r = direction * (exit_price - entry_price) / risk
    else:
        realized_r = FINAL_RESULT_R[outcome]
    # Brokerage and statutory charges are a fixed share of turnover, so on a
    # tight stop they consume a large share of R - roughly a third at a 0.3%
    # stop. Reporting gross would overstate every outcome by that amount.
    cost_r = round_trip_cost_r(entry_price, risk, market)
    net_realized_r = realized_r - cost_r if pd.notna(realized_r) else realized_r
    trail_net_r = trail_shadow_r(
        frame, entry_index, end_index, direction, entry_price, stop, risk
    ) - cost_r
    evaluation_end_time = candle_ends(frame)[exit_index]
    final_resolution_time = resolution_time_for_outcome(
        outcome,
        evaluation_end_time,
        time_to_half_r,
        time_to_1r,
        time_to_2r,
        time_to_sl,
    )
    best_secured_time = best_secured_milestone_time(time_to_half_r, time_to_1r, time_to_2r)

    result = dict(alert)
    result.update(
        {
            "trade_id": alert_trade_id(alert),
            "filled": True,
            "entry_time": frame.index[entry_index],
            "entry_price": entry_price,
            "entry_basis": "body",
            "stop_price": stop,
            "target_1_price": target_1,
            "target_2_price": target_2,
            "exit_time": frame.index[exit_index],
            "exit_price": exit_price,
            "bars_held": exit_index - entry_index + 1,
            "half_r_hit": half_r_hit,
            "target_1_hit": target_1_hit,
            "target_2_hit": target_2_hit,
            "outcome": outcome,
            "final_result": outcome,
            "realized_r": realized_r,
            "net_realized_r": net_realized_r,
            "cost_r": cost_r,
            "trail_net_r": trail_net_r,
            "mfe_r": max_favorable_r,
            "mae_r": max_adverse_r,
            "time_to_half_r": time_to_half_r,
            "time_to_1r": time_to_1r,
            "time_to_2r": time_to_2r,
            "time_to_sl": time_to_sl,
            "final_resolution_time": final_resolution_time,
            "time_to_resolution_seconds": duration_seconds(frame.index[entry_index], final_resolution_time),
            "time_to_best_secured_milestone_seconds": duration_seconds(frame.index[entry_index], best_secured_time),
            "cooldown_blocked": False,
            "ambiguous_interval_start": ambiguous_interval_start,
            "ambiguous_interval_end": ambiguous_interval_end,
        }
    )
    return result


def trail_shadow_r(
    frame: pd.DataFrame,
    entry_index: int,
    end_index: int,
    direction: float,
    entry_price: float,
    stop: float,
    risk: float,
) -> float:
    """Gross R of the trailing-stop shadow score (see TRAIL_START_R)."""
    active = stop
    peak = 0.0
    for index in range(entry_index, end_index + 1):
        high = float(frame["high"].iloc[index])
        low = float(frame["low"].iloc[index])
        if (low <= active) if direction > 0 else (high >= active):
            exit_price = active - direction * active * SL_FILL_SLIPPAGE_PCT / 100.0
            return direction * (exit_price - entry_price) / risk
        if index == entry_index:
            continue
        peak = max(peak, ((high - entry_price) if direction > 0 else (entry_price - low)) / risk)
        if peak >= TRAIL_START_R:
            level = entry_price + direction * (peak - TRAIL_DISTANCE_R) * risk
            if direction * (level - active) > 0:
                active = level
    return direction * (float(frame["close"].iloc[end_index]) - entry_price) / risk


def resolution_time_for_outcome(
    outcome: str,
    fallback_time,
    time_to_half_r,
    time_to_1r,
    time_to_2r,
    time_to_sl,
):
    if outcome == "+2R":
        return time_to_2r
    if outcome == "+0.5R":
        return time_to_half_r
    if outcome == "SL":
        return time_to_sl
    return fallback_time


def resolve_same_candle_order(
    resolution_frame: pd.DataFrame | None,
    frame: pd.DataFrame,
    index: int,
    side: str,
    stop: float,
    target_half: float,
    target_1: float,
    target_2: float,
    market: str | None = None,
    follow_stop: float | None = None,
) -> str:
    """Use finer candles to resolve an otherwise ambiguous SL/target candle.

    Returns the furthest target reached before a stop: "SL" when the stop came
    first, "+0.5R"/"+1R" when that target came first and `follow_stop` (the
    stop live after it, from the next fine candle) then traded, "+2R" when +2R
    printed before any stop. Without `follow_stop` it stops at the first
    event, as it used to - which read +1R-then-+2R-then-stop as a breakeven.
    """
    if resolution_frame is None or resolution_frame.empty:
        return DATA_QUALITY_AMBIGUOUS

    start = pd.Timestamp(frame.index[index])
    duration = infer_bar_duration(frame)
    end = start + duration if duration > pd.Timedelta(0) else start
    fine = resolution_frame.copy()
    fine_index = pd.DatetimeIndex(fine.index)
    fine.index = fine_index.tz_localize(IST) if fine_index.tz is None else fine_index.tz_convert(IST)
    if end > start:
        fine = fine[(fine.index >= start) & (fine.index < end)]
    else:
        fine = fine[fine.index == start]
    if fine.empty:
        return DATA_QUALITY_AMBIGUOUS

    if market == "nse":
        cutoff = pd.Timestamp(
            datetime.combine(start.date(), NSE_BACKTEST_CLOSE_CUTOFF),
            tz=IST,
        )
        fine = fine[candle_ends(fine) <= cutoff]
        if fine.empty:
            return DATA_QUALITY_AMBIGUOUS

    first = None
    for _, candle in fine.iterrows():
        high = float(candle["high"])
        low = float(candle["low"])
        two_hit = high >= target_2 if side == "long" else low <= target_2
        if first is not None:
            # Past the first target: only the stop live now or +2R decide.
            stop_hit = low <= follow_stop if side == "long" else high >= follow_stop
            if stop_hit and two_hit:
                return DATA_QUALITY_AMBIGUOUS
            if two_hit:
                return "+2R"
            one_hit = high >= target_1 if side == "long" else low <= target_1
            if one_hit:
                first = "+1R"
            if stop_hit:
                return first
            continue
        stop_hit = low <= stop if side == "long" else high >= stop
        half_hit = high >= target_half if side == "long" else low <= target_half
        one_hit = high >= target_1 if side == "long" else low <= target_1
        target_hit = half_hit or one_hit or two_hit
        if stop_hit and target_hit:
            return DATA_QUALITY_AMBIGUOUS
        if stop_hit:
            return "SL"
        if two_hit:
            return "+2R"
        first = "+1R" if one_hit else "+0.5R" if half_hit else None
        if first is not None and follow_stop is None:
            return first

    # The coarse bar did trade the stop, so a target with no stop after it in
    # the fine feed is a mismatch between the two feeds; keep the first
    # target, which closes the trade on the stop as before.
    return first if first is not None else DATA_QUALITY_AMBIGUOUS


def best_secured_milestone_time(time_to_half_r, time_to_1r, time_to_2r):
    for value in (time_to_2r, time_to_1r, time_to_half_r):
        if not pd.isna(value):
            return value
    return pd.NaT


def duration_seconds(start, end) -> float | None:
    if pd.isna(start) or pd.isna(end):
        return None
    return float((pd.Timestamp(end) - pd.Timestamp(start)).total_seconds())


def six_hour_entry_tracking_end(
    frame: pd.DataFrame,
    entry_index: int,
) -> tuple[int | None, bool]:
    expiry = pd.Timestamp(frame.index[entry_index]) + timedelta(hours=CRYPTO_EVALUATION_HOURS)
    mature = pd.Timestamp.now(tz=IST) >= expiry
    ends = candle_ends(frame)
    positions = [
        index for index, timestamp in enumerate(ends)
        if entry_index <= index and timestamp <= expiry
    ]
    if not positions:
        return None, mature
    return positions[-1], mature


def uses_six_hour_evaluation(symbol: str) -> bool:
    """Which markets are judged over a fixed window after entry.

    xStocks are included. They were held as Pending indefinitely while
    a horizon was decided, which meant every xStock trade reported as
    Waiting and the market totalled 0.00R no matter what it did. They
    trade on the same venues as crypto, around the clock, and are
    alerted on the same cadence, so they are judged the same way.

    "other" (XAUT, SLVON) is included for the same reason and was missing
    it: run_backtest() already routes "other" through crypto_tracking_end()
    for its outer, provisional window, but simulate_alert() only applies
    the real six-hour maturity gate and re-scoping when this function says
    yes. Without it here, an "other" trade with no entry yet inside its
    provisional window was graded "zone_not_touched" - a finished, negative
    outcome - even if the real six-hour window hadn't elapsed; one that did
    find an entry skipped the maturity check and re-scope entirely, so it
    could be graded SL/Neither/etc. within minutes of the alert instead of
    after six real hours. SLVONUSD alerts regularly on the live watchlist,
    so this wasn't a hypothetical - it was quietly mis-grading real trades.
    """
    return market_class(symbol) in {MARKET_CRYPTO, MARKET_XSTOCK, MARKET_OTHER}


def pending_trade(
    alert: dict,
    frame: pd.DataFrame,
    entry_index: int,
    entry_price: float,
    timing_status: str = "pending",
) -> dict:
    result = unfilled(alert, "Pending")
    result.update(
        {
            "trade_id": alert_trade_id(alert),
            "filled": True,
            "entry_time": frame.index[entry_index],
            "entry_price": entry_price,
            "entry_basis": "body",
            # unfilled() blanks the stop. A pending row is re-graded from this
            # row tomorrow, and without the alert's own stop it fell back to
            # the old 0.10% rule instead of the zone stop the alert printed.
            "stop_price": original_stop_price(alert),
            "outcome": "Pending",
            "final_result": "Pending",
            "timing_status": timing_status,
            "bars_held": 0,
            "cooldown_blocked": False,
        }
    )
    return result




def is_xstock_symbol(symbol: str) -> bool:
    return is_xstock(str(symbol).upper())


# PAXG stays for old records; XAUT replaced it on the watchlist and was
# graded as crypto until 2026-10-09 because this set was never updated.
OTHER_DISPLAY_SYMBOLS = {"PAXG", "XAUT", "SLVON", "XAU", "XAG"}   # XAU / XAG: CoinDCX gold / silver (2026-12-10)


def market_class(symbol: str) -> str:
    text = str(symbol).strip().upper()
    if text.endswith(".NS"):
        return MARKET_NSE
    if is_xstock_symbol(text):
        return MARKET_XSTOCK
    if text in OTHER_WATCHLIST or display_symbol(text) in OTHER_DISPLAY_SYMBOLS:
        return MARKET_OTHER
    return MARKET_CRYPTO


def body_entry_price(frame: pd.DataFrame, alert: dict, event_index: int) -> float:
    recorded_planned_entry = pd.to_numeric(alert.get("planned_entry"), errors="coerce")
    if pd.notna(recorded_planned_entry):
        return float(recorded_planned_entry)

    recorded_body_entry = pd.to_numeric(alert.get("body_entry"), errors="coerce")
    if pd.notna(recorded_body_entry):
        return float(recorded_body_entry)

    matched_body_entry = reconstruct_body_entry(frame, alert, event_index)
    if matched_body_entry is not None:
        return matched_body_entry

    # Fallback for old records when the source zone cannot be reconstructed.
    # This remains the near edge of the recorded zone, not the wick extreme.
    return float(alert["zone_top"] if alert["side"] == "long" else alert["zone_bottom"])


def reconstruct_body_entry(frame: pd.DataFrame, alert: dict, event_index: int) -> float | None:
    history = frame.iloc[: event_index + 1].copy()
    if len(history) < nse_scanner.ATR_PERIOD + nse_scanner.SWING_LENGTH * 2:
        return None

    supply_zones, demand_zones = nse_scanner.build_zones(history)
    zone_type = "demand" if alert["side"] == "long" else "supply"
    zones = demand_zones if zone_type == "demand" else supply_zones
    candidates = [
        zone for zone in zones
        if zone["type"] == zone_type and zones_match_alert(zone, alert)
    ]
    if not candidates:
        return None
    best = min(
        candidates,
        key=lambda zone: abs(float(zone["top"]) - float(alert["zone_top"]))
        + abs(float(zone["bottom"]) - float(alert["zone_bottom"])),
    )
    return float(best["body_entry"])


def zones_match_alert(zone: dict, alert: dict) -> bool:
    top = float(zone["top"])
    bottom = float(zone["bottom"])
    alert_top = float(alert["zone_top"])
    alert_bottom = float(alert["zone_bottom"])
    tolerance = max(abs(alert_top - alert_bottom) * 0.05, abs(alert_top) * 0.00005, 0.01)
    return abs(top - alert_top) <= tolerance and abs(bottom - alert_bottom) <= tolerance


def round_trip_cost_r(entry_price: float, risk: float, market: str | None) -> float:
    """Round-trip charges expressed in R.

    Costs are a fixed share of turnover while risk is set by the stop, so
    the same charge is a much bigger fraction of R on a tight stop than a
    wide one - on these stops it runs near half of R, which is most of the
    gross edge. NSE uses the Dhan rate reconciled against a contract note;
    everything else uses the crypto rate, measured from the account's own
    filled futures trades.
    """
    if risk <= 0:
        return 0.0
    rate = ROUND_TRIP_COST_PCT if market in (None, "nse") else CRYPTO_ROUND_TRIP_COST_PCT
    if rate <= 0:
        return 0.0
    return (entry_price * rate / 100.0) / risk


def stop_too_tight(entry_price: float, stop: float, direction: float, market: str | None) -> bool:
    """True when charges alone would cost more than MAX_COST_R of the risk."""
    risk = direction * (entry_price - stop)
    if risk <= 0:
        risk = entry_price * FIXED_STOP_PCT / 100.0
    return round_trip_cost_r(entry_price, risk, market) > MAX_COST_R


def original_stop_price(alert: dict) -> float:
    """Buffered far-side zone stop used by alerts and backtest."""
    recorded_stop = pd.to_numeric(alert.get("stop_price"), errors="coerce")
    if pd.notna(recorded_stop):
        return float(recorded_stop)

    if alert["side"] == "long":
        return float(alert["zone_bottom"]) * (1 - SL_BUFFER_PCT / 100.0)
    return float(alert["zone_top"]) * (1 + SL_BUFFER_PCT / 100.0)


def entry_window_bars(frame: pd.DataFrame, timeframe: str | None) -> int:
    """ENTRY_WAIT_BARS translated into the evaluation frame's own bars.

    The wait is a duration - three bars of the alert's timeframe - but
    evaluation runs on finer candles, so counting raw bars would silently
    shrink a 90-minute window down to 15. Scale it instead.
    """
    alert_bar = ALERT_BAR_DURATION.get(str(timeframe))
    if alert_bar is None:
        return ENTRY_WAIT_BARS
    eval_bar = infer_bar_duration(frame)
    if eval_bar <= pd.Timedelta(0):
        return ENTRY_WAIT_BARS
    return max(ENTRY_WAIT_BARS, int(alert_bar * ENTRY_WAIT_BARS / eval_bar))


def find_entry(
    frame: pd.DataFrame,
    event_index: int,
    entry_price: float,
    tracking_end_index: int,
    symbol: str = "",
    timeframe: str | None = None,
    side: str = "long",
) -> int | None:
    end_index = min(event_index + entry_window_bars(frame, timeframe), tracking_end_index)
    for index in range(event_index + 1, end_index + 1):
        timestamp = pd.Timestamp(frame.index[index]).tz_convert(IST)
        if is_nse_symbol(symbol) and timestamp.time() < NSE_TRADE_START:
            continue
        # A resting limit fills whenever price reaches it, so only the side
        # price approaches from matters. Requiring the bar to straddle entry
        # missed every fill where price ran clean past the level, and those
        # skew heavily toward the trades that went on to lose.
        if side == "long":
            if float(frame["low"].iloc[index]) <= entry_price:
                return index
        elif float(frame["high"].iloc[index]) >= entry_price:
            return index
    return None


def entry_search_mature(
    frame: pd.DataFrame,
    event_index: int,
    tracking_end_index: int,
    timeframe: str | None = None,
) -> bool:
    """A no-entry result is only final after the full entry window has closed."""
    required_index = min(
        event_index + entry_window_bars(frame, timeframe), len(frame.index) - 1
    )
    if tracking_end_index < required_index:
        return False
    ends = candle_ends(frame)
    if required_index >= len(ends):
        return False
    required_end = pd.Timestamp(ends[required_index]).tz_convert(IST)
    return pd.Timestamp.now(tz=IST) >= required_end


def is_nse_symbol(symbol: str) -> bool:
    return str(symbol).upper().endswith(".NS")


def unfilled(alert: dict, outcome: str) -> dict:
    result = dict(alert)
    result.update(
        {
            "trade_id": alert_trade_id(alert),
            "filled": False,
            "entry_time": pd.NaT,
            "entry_price": float("nan"),
            # An immature row is re-graded from its stored copy, and without
            # the alert's own stop it would fall back to the old 0.10% rule.
            "stop_price": original_stop_price(alert) if outcome == "immature" else float("nan"),
            "target_1_price": float("nan"),
            "target_2_price": float("nan"),
            "exit_time": pd.NaT,
            "exit_price": float("nan"),
            "bars_held": 0,
            "half_r_hit": False,
            "target_1_hit": False,
            "target_2_hit": False,
            "outcome": outcome,
            "final_result": "",
            "realized_r": float("nan"),
            "net_realized_r": float("nan"),
            "mfe_r": float("nan"),
            "mae_r": float("nan"),
            "time_to_half_r": pd.NaT,
            "time_to_1r": pd.NaT,
            "time_to_2r": pd.NaT,
            "time_to_sl": pd.NaT,
            "final_resolution_time": pd.NaT,
            "time_to_resolution_seconds": None,
            "time_to_best_secured_milestone_seconds": None,
            "cooldown_blocked": False,
            "timing_status": "",
        }
    )
    return result


def alert_trade_id(alert: dict) -> str:
    """The id a result row carries: the scanner's own trade_id when the alert
    record has one, as load_records() assigns it.

    Results used to always take stable_trade_id(), so they never matched the
    ids on the delivered records: pending de-duplication could not find its
    rows, a same-day rerun counted trades twice, and the reconciliation check
    reported every delivered trade as missing a backtest.
    """
    trade_id = alert.get("trade_id")
    if isinstance(trade_id, str) and trade_id:
        return trade_id
    return stable_trade_id(alert)


def stable_trade_id(alert: dict) -> str:
    event_time = first_present_value(alert.get("event_time_ist"), alert.get("event_time"), "")
    if not isinstance(event_time, str):
        try:
            event_time = pd.Timestamp(event_time).isoformat()
        except (TypeError, ValueError):
            event_time = str(event_time)
    raw = "|".join(
        [
            str(alert.get("symbol", "")).upper(),
            str(alert.get("timeframe", "")),
            str(alert.get("side", "")),
            str(alert.get("zone_id", "")),
            str(event_time),
        ]
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def first_present_value(*values):
    for value in values:
        if value is None:
            continue
        try:
            if pd.isna(value):
                continue
        except (TypeError, ValueError):
            pass
        return value
    return None


def stored_trade_ids(path: Path) -> set[str]:
    return {str(row["trade_id"]) for row in read_jsonl(path) if row.get("trade_id")}


def stored_outcomes(path: Path) -> dict[str, tuple[str, object]]:
    """trade_id -> (outcome, alert time) for rows already graded."""
    out = {}
    for row in read_jsonl(path):
        if row.get("trade_id") and row.get("alert_time"):
            out[str(row["trade_id"])] = (row.get("outcome"), pd.Timestamp(row["alert_time"]))
    return out


def promote_repeats(
    rows: list[dict],
    repeats: pd.DataFrame,
    frames: dict[str, pd.DataFrame],
    market: str,
    stored_outcomes: dict[str, tuple[str, object]] | None = None,
) -> list[dict]:
    """Grade a zone's re-alert when the alert it repeats never filled.

    load_records keeps the first delivery of a zone and drops its repeats
    (6h crypto, the session NSE). When that first alert's entry window closed
    untouched, a later re-alert is a trade the user could still take, and
    paper trading took it: since 10 Oct paper had 93 trades / -18.0R against
    the backtest's 81 / -11.0R. lakky, 2026-10-18: count them. The first
    repeat delivered after the unfilled alert's window is graded; if it does
    not fill either, the next one after its own window is tried.
    """
    if repeats is None or repeats.empty:
        return rows
    outcome_of: dict[str, tuple[str, object]] = dict(stored_outcomes or {})
    for row in rows:
        outcome_of[str(row.get("trade_id"))] = (row.get("outcome"), row.get("event_time_ist"))
    by_anchor: dict[str, list[dict]] = {}
    for repeat in repeats.sort_values("event_time").to_dict("records"):
        by_anchor.setdefault(str(repeat["repeat_of"]), []).append(repeat)
    graded = {str(row.get("trade_id")) for row in rows}
    out = list(rows)
    for anchor_id, candidates in by_anchor.items():
        current_id = anchor_id
        timeframe = str(candidates[0].get("timeframe"))
        while candidates:
            outcome, event_time = outcome_of.get(current_id, (None, None))
            if outcome != "zone_not_touched" or event_time is None:
                break
            window_end = pd.Timestamp(event_time) + ALERT_BAR_DURATION.get(
                timeframe, ALERT_BAR_DURATION["30m"]
            ) * ENTRY_WAIT_BARS
            nxt = next(
                (c for c in candidates if pd.Timestamp(c["event_time_ist"]) >= window_end),
                None,
            )
            if nxt is None:
                break
            candidates = [c for c in candidates if c is not nxt]
            trade_id = str(nxt["trade_id"])
            if trade_id not in graded:
                graded_rows = simulate_alerts(pd.DataFrame([nxt]), frames, market)
                for graded_row in graded_rows:
                    graded_row["promoted_from"] = anchor_id
                out.extend(graded_rows)
                graded.add(trade_id)
                outcome_of[trade_id] = (graded_rows[0].get("outcome"), nxt["event_time_ist"])
            current_id = trade_id
    return out


def apply_same_day_zone_cooldown(
    results: pd.DataFrame,
    market: str = "nse",
) -> tuple[pd.DataFrame, int]:
    if results.empty:
        return results, 0
    frame = results.copy()
    frame["_order"] = range(len(frame))
    accepted: dict[str, list[dict]] = {}
    blocked = 0
    filled = frame[frame["filled"] == True].sort_values(["entry_time", "_order"])  # noqa: E712

    for index, row in filled.iterrows():
        symbol = str(row["symbol"])
        current = row.to_dict()
        previous_trades = accepted.get(symbol, [])
        conflict = any(
            zone_cooldown_overlap(current, previous, market)
            for previous in previous_trades
        )
        if conflict:
            replacement = unfilled(current, "zone_cooldown")
            replacement["cooldown_blocked"] = True
            for key, value in replacement.items():
                try:
                    frame.at[index, key] = value
                except (TypeError, ValueError):
                    # pandas 3 refuses to put e.g. "" into a float64 column
                    # (a group whose fills all had numeric net_realized_r).
                    # Widen just that column; the row still round-trips.
                    frame[key] = frame[key].astype(object)
                    frame.at[index, key] = value
            blocked += 1
        else:
            accepted.setdefault(symbol, []).append(current)

    return frame.sort_values("_order").drop(columns="_order"), blocked


def zone_cooldown_overlap(current: dict, previous: dict, market: str) -> bool:
    if current.get("side") != previous.get("side"):
        # A long and a short zone that happen to overlap in price are two
        # genuinely distinct trades, not duplicate deliveries of the same
        # setup - never merge them.
        return False
    # "other" trades round the clock like crypto; it used to fall through to
    # NSE's same-calendar-day rule.
    if market in {"crypto", "xstock", "other"}:
        current_time = pd.Timestamp(current["entry_time"]).tz_convert(IST)
        previous_time = pd.Timestamp(previous["entry_time"]).tz_convert(IST)
        if current_time - previous_time > timedelta(hours=12):
            return False
    else:
        current_day = pd.Timestamp(current["entry_time"]).tz_convert(IST).date()
        previous_day = pd.Timestamp(previous["entry_time"]).tz_convert(IST).date()
        if current_day != previous_day:
            return False
    return zones_overlap(current, previous)




def zones_overlap(current: dict, previous: dict) -> bool:
    return max(float(current["zone_bottom"]), float(previous["zone_bottom"])) <= min(
        float(current["zone_top"]), float(previous["zone_top"])
    )


MARKET_LABELS = {
    "nse": ("NSE", "Stocks"),
    "crypto": ("CRYPTO", "Coins"),
    "xstock": ("XSTOCK", "xStocks"),
    "other": ("OTHER", "Contracts"),
}


def build_summary(
    records: pd.DataFrame,
    target_date,
    results: pd.DataFrame,
    data_failures: dict[str, str],
    cooldown_blocked: int,
    timeframe: str,
    market: str = "nse",
    settled_earlier: pd.DataFrame | None = None,
) -> str:
    market_label, asset_label = MARKET_LABELS.get(market, (market.upper(), "Symbols"))
    header = f"{market_label} {timeframe} BACKTEST"
    date_line = pd.Timestamp(target_date).strftime("%d %b %Y").upper()
    if records.empty:
        return (
            f"{header}\n"
            f"{date_line}\n\n"
            "No alerts recorded."
        )


    filled = results[results["filled"] == True].copy() if not results.empty else pd.DataFrame()  # noqa: E712
    outcome_counts = results["outcome"].value_counts() if not results.empty else pd.Series(dtype=int)
    duplicates = int(outcome_counts.get("zone_cooldown", 0))
    entries = len(filled)
    no_touch = int(outcome_counts.get("zone_not_touched", 0))
    too_tight = int(outcome_counts.get("stop_too_tight", 0))
    waiting = int(outcome_counts.get("immature", 0))
    data_issues = int(outcome_counts.get("data_missing", 0)) + int(outcome_counts.get("alert_before_data", 0))
    finalized = filled[filled["final_result"] != "Pending"] if not filled.empty else filled
    pending_count = int((filled["final_result"] == "Pending").sum()) if not filled.empty else 0
    waiting += pending_count
    net_r = pd.to_numeric(
        finalized.get("net_realized_r", pd.Series(dtype=float)), errors="coerce"
    ).sum()
    final_counts = finalized["final_result"].value_counts() if not finalized.empty else pd.Series(dtype=int)

    decided = int(sum(final_counts.get(k, 0) for k in ("SL", "+0.5R", "+1R", "+2R")))
    wins = int(sum(final_counts.get(k, 0) for k in ("+0.5R", "+1R", "+2R")))
    win_rate = f"{wins / decided * 100:.1f}%" if decided else "N/A"

    # Three dense lines instead of four labelled blocks. Every number that
    # was in OVERVIEW/EXECUTION/RESULTS is still here; the headings and the
    # one-per-line layout were the length, not the content.
    counted = " · ".join(
        f"{OUTCOME_LABELS.get(label, label)} {int(final_counts.get(label, 0))}"
        for label in OUTCOME_ORDER
        if int(final_counts.get(label, 0))
    )
    tally = [f"Alerts {len(records)}", f"Entries {entries}", f"No Touch {no_touch}"]
    if duplicates:
        tally.append(f"Duplicates {duplicates}")
    if too_tight:
        tally.append(f"Too Tight {too_tight}")
    if waiting:
        tally.append(f"Waiting {waiting}")
    if data_issues:
        tally.append(f"Data Issues {data_issues}")

    lines = [f"{header} · {date_line}"]
    window = crypto_day_window_line(target_date, market)
    if window:
        lines.append(window)
    lines.extend(["", " · ".join(tally)])
    if counted:
        lines.append(counted)
    totals = f"Win rate {win_rate} · TOTAL {format_r(net_r)}"
    # Only trades TOTAL counts, so the two numbers compare like for like - an
    # unresolved same-candle trade has no TOTAL but did get a trail score.
    trail_r = pd.to_numeric(
        finalized.get("trail_net_r", pd.Series(dtype=float)), errors="coerce"
    ).where(pd.to_numeric(finalized.get("net_realized_r", pd.Series(dtype=float)), errors="coerce").notna())
    if trail_r.notna().any():
        # The shadow score (TRAIL_START_R), shown beside the real total.
        totals += f" · Trail test {format_r(trail_r.sum())}"
    lines.append(totals)
    if entries:
        lines.append(money_line(net_pct_sum(finalized)))
    if settled_earlier is not None and not settled_earlier.empty:
        # Trades still open when their own day was reported (a 4h crypto
        # fill waits up to 12h, then runs 6h) settle on a later run. They
        # reach the finalized records and the weekly report, but no daily
        # card ever showed them - about a fifth of crypto 4h trades.
        earlier_r = pd.to_numeric(settled_earlier["net_realized_r"], errors="coerce").sum()
        lines.append(f"Settled from earlier days {len(settled_earlier)} · {format_r(earlier_r)}")
    if data_failures:
        # Symbols whose candles could not be fetched were silently missing
        # from the report; their alerts showed up only as fewer entries.
        names = sorted({display_symbol(str(name).split(" (")[0]) for name in data_failures})
        shown = ", ".join(names[:8]) + (f" +{len(names) - 8} more" if len(names) > 8 else "")
        lines.append(f"Fetch failed {len(names)}: {shown}")

    rating_block = format_rating_table(records, results)
    if rating_block and rating_block != "None":
        lines.extend(["", "RATING", rating_block])

    hourly_lines = hourly_breakdown_lines(results)
    if hourly_lines:
        lines.extend(["", "HOURS (IST)", *hourly_lines])

    return "\n".join(lines)



def money_line(net_pct_sum: float, budget: float = ACCOUNT_BUDGET, leverage: float = ACCOUNT_LEVERAGE) -> str:
    """'10,000 at 5x: +1,234 (+12.3%)': every trade sized at budget x leverage.

    net_pct_sum is the day's net % moves added up (net R x stop % per trade),
    so the result is budget x leverage x that sum / 100.
    """
    pnl = budget * leverage * net_pct_sum / 100
    return f"{budget:,.0f} at {leverage:g}x: {pnl:+,.0f} ({pnl / budget * 100:+.1f}%)"


def net_pct_sum(frame: pd.DataFrame) -> float:
    """Sum of net R x stop % over the trades TOTAL counts."""
    if frame is None or frame.empty:
        return 0.0
    net = pd.to_numeric(frame.get("net_realized_r", pd.Series(dtype=float)), errors="coerce")
    entry = pd.to_numeric(frame.get("entry_price", pd.Series(dtype=float)), errors="coerce")
    stop = pd.to_numeric(frame.get("stop_price", pd.Series(dtype=float)), errors="coerce")
    pct = (entry - stop).abs() / entry * 100
    return float((net * pct).sum())


def crypto_day_window_line(target_date, market: str) -> str | None:
    """Which alerts a crypto-style card covers.

    A crypto day runs 04:00 to 04:00 IST and is named by the day it ends, so
    the "17 OCT" card holds the alerts of 16 Oct. Said on the card, because
    it read as alerts sent on the 17th (30m was already off by then).
    """
    if market not in {"crypto", "xstock", "other"}:
        return None
    end = pd.Timestamp(datetime.combine(pd.Timestamp(target_date).date(), CRYPTO_REPORT_BOUNDARY))
    start = end - pd.Timedelta(days=1)
    return f"Alerts {start:%d %b %H:%M} - {end:%d %b %H:%M} IST"


def best_symbol_lines(filled: pd.DataFrame, best: bool) -> str:
    if filled.empty:
        return ""
    frame = filled.copy()
    frame["_result_r"] = frame["final_result"].map(FINAL_RESULT_R)
    if best:
        frame = frame[frame["final_result"].isin(["+0.5R", "+1R", "+2R"])]
        frame = frame.sort_values(["_result_r", "rating"], ascending=[False, False])
    else:
        frame = frame[frame["final_result"] == "SL"]
        frame = frame.sort_values(["_result_r", "rating"], ascending=[True, True])
    if frame.empty:
        return ""
    lines = []
    for index, row in enumerate(frame.head(3).to_dict("records"), start=1):
        rating = int(row["rating"]) if pd.notna(row.get("rating")) else "N/A"
        lines.append(
            f"{index}. {display_symbol(row['symbol'])} - {rating}/10 - {row['final_result']}"
        )
    return "\n".join(lines)



def format_rating_table(records: pd.DataFrame, results: pd.DataFrame) -> str:
    if records.empty:
        return "None"

    record_ratings = pd.to_numeric(records.get("rating", pd.Series(dtype=float)), errors="coerce")
    records_by_rating = rating_counts(records)
    result_frame = results.copy()
    if not result_frame.empty:
        result_frame["_rating_bucket"] = pd.to_numeric(
            result_frame["rating"], errors="coerce"
        ).astype("Int64")

    rows: list[str] = []
    no_entry_ratings: list[str] = []
    for rating in range(1, 11):
        alerts = records_by_rating.get(rating, 0)
        if alerts == 0:
            continue
        rating_results = (
            result_frame[result_frame["_rating_bucket"] == rating]
            if not result_frame.empty
            else pd.DataFrame()
        )
        filled = (
            rating_results[rating_results["filled"] == True]  # noqa: E712
            if not rating_results.empty
            else pd.DataFrame()
        )
        outcomes = rating_results["outcome"].value_counts() if not rating_results.empty else pd.Series(dtype=int)
        finalized = filled[filled["final_result"] != "Pending"] if not filled.empty else filled
        final_counts = finalized["final_result"].value_counts() if not finalized.empty else pd.Series(dtype=int)
        entries = len(filled)
        half_r = int(final_counts.get("+0.5R", 0))
        one_r = int(final_counts.get("+1R", 0))
        two_r = int(final_counts.get("+2R", 0))
        stops = int(final_counts.get("SL", 0))
        ambiguous = int(final_counts.get(DATA_QUALITY_AMBIGUOUS, 0))
        neither = int(final_counts.get("Neither", 0))
        waiting = int(outcomes.get("immature", 0))
        waiting += int((filled["final_result"] == "Pending").sum()) if not filled.empty else 0
        wins = half_r + one_r + two_r
        if entries == 0:
            no_entry_ratings.append(f"{rating}/10")
            continue
        detail_parts = []
        if ambiguous:
            detail_parts.append(f"Ambiguous {ambiguous}")
        if neither:
            detail_parts.append(f"Neither {neither}")
        if waiting:
            detail_parts.append(f"Waiting {waiting}")
        outcome_parts = []
        if stops:
            outcome_parts.append(f"SL {stops}")
        if half_r:
            outcome_parts.append(f"+0.5R {half_r}")
        if one_r:
            outcome_parts.append(f"+1R {one_r}")
        if two_r:
            outcome_parts.append(f"+2R {two_r}")
        line_parts = [f"{rating}/10 - {entries} entries"]
        if outcome_parts:
            line_parts.append(" | ".join(outcome_parts))
        line_parts.append(format_win_rate(wins, stops))
        line = " | ".join(line_parts)
        if detail_parts:
            line += f" | {', '.join(detail_parts)}"
        rows.append(line)
    if no_entry_ratings:
        rows.append(f"No Entries - {', '.join(no_entry_ratings)}")

    unrated_count = int(record_ratings.isna().sum())
    if unrated_count:
        unrated_results = (
            result_frame[result_frame["_rating_bucket"].isna()]
            if not result_frame.empty and "_rating_bucket" in result_frame
            else pd.DataFrame()
        )
        unrated_filled = unrated_results[unrated_results["filled"] == True] if not unrated_results.empty else pd.DataFrame()  # noqa: E712
        if unrated_filled.empty:
            rows.append("No Entries - Unrated/N/A")
        else:
            finalized = unrated_filled[unrated_filled["final_result"] != "Pending"]
            final_counts = finalized["final_result"].value_counts()
            half_r = int(final_counts.get("+0.5R", 0))
            one_r = int(final_counts.get("+1R", 0))
            two_r = int(final_counts.get("+2R", 0))
            stops = int(final_counts.get("SL", 0))
            wins = half_r + one_r + two_r
            outcome_parts = []
            if stops:
                outcome_parts.append(f"SL {stops}")
            if half_r:
                outcome_parts.append(f"+0.5R {half_r}")
            if one_r:
                outcome_parts.append(f"+1R {one_r}")
            if two_r:
                outcome_parts.append(f"+2R {two_r}")
            line_parts = [f"Unrated/N/A - {len(unrated_filled)} entries"]
            if outcome_parts:
                line_parts.append(" | ".join(outcome_parts))
            line_parts.append(format_win_rate(wins, stops))
            rows.append(" | ".join(line_parts))
    return "\n".join(rows) if rows else "None"


def format_outcome_lines(counts: pd.Series) -> list[str]:
    labels = OUTCOME_LABELS
    lines: list[str] = []
    for outcome in OUTCOME_ORDER:
        count = int(counts.get(outcome, 0))
        if count:
            lines.append(metric(labels.get(outcome, outcome), count))
    return lines


def display_symbol(symbol: str) -> str:
    raw = str(symbol).strip().upper()
    mapping = XSTOCK_UNDERLYINGS.get(raw)
    if mapping:
        return str(mapping["ticker"]).upper()

    text = raw
    for separator in (":", "/", "-", "."):
        if separator in text:
            text = text.split(separator, 1)[0]
    for suffix in ("USDT", "BUSD", "USD", "INR"):
        if text.endswith(suffix) and len(text) > len(suffix):
            return text[: -len(suffix)]
    return text


def metric(label: str, value) -> str:
    return f"{label} - {value}"


def hourly_breakdown_lines(results: pd.DataFrame) -> list[str]:
    """Per-hour (IST, by alert time) alert/entry/outcome/rating breakdown."""
    if results.empty or "event_time_ist" not in results.columns:
        return []

    frame = results.copy()
    # Records come from several scanners and some carry a UTC offset
    # while others carry IST, so pandas refuses to build one column
    # out of them. Parse through UTC, then put the whole column back
    # into IST - the hours in this report are IST by definition.
    frame["hour"] = (
        pd.to_datetime(frame["event_time_ist"], utc=True, errors="coerce")
        .dt.tz_convert(IST)
        .dt.floor("h")
    )

    lines = []
    for hour in sorted(frame["hour"].dropna().unique()):
        group = frame[frame["hour"] == hour]
        parts = [f"Alerts {len(group)}"]

        filled_group = group[group["filled"] == True]  # noqa: E712
        # An hour that produced no entry is a line saying nothing happened.
        # On a quiet session that was most of the block.
        if not len(filled_group):
            continue
        if len(filled_group):
            parts.append(f"Entries {len(filled_group)}")
            finalized_group = filled_group[filled_group["final_result"] != "Pending"]
            outcome_counts = finalized_group["final_result"].value_counts()
            for label in ["+0.5R", "+1R", "+2R", "SL"]:
                count = int(outcome_counts.get(label, 0))
                if count:
                    parts.append(f"{label} {count}")
            wins = sum(int(outcome_counts.get(label, 0)) for label in ["+0.5R", "+1R", "+2R"])
            stops = int(outcome_counts.get("SL", 0))
            if wins + stops:
                parts.append(format_win_rate(wins, stops))

        hour_label = pd.Timestamp(hour).strftime("%H:%M")
        lines.append(f"{hour_label} - " + " | ".join(parts))
    return lines


def rating_counts(records: pd.DataFrame) -> dict[int, int]:
    ratings = pd.to_numeric(records["rating"], errors="coerce").dropna()
    if ratings.empty:
        return {}
    counts = ratings.astype(int).value_counts()
    return {int(score): int(count) for score, count in counts.items() if 1 <= int(score) <= 10}


def format_win_rate(wins: int, stops: int) -> str:
    decided = wins + stops
    if decided == 0:
        return "N/A"
    return f"{wins / decided * 100:.1f}%"


def format_r(value: float) -> str:
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2f}R"


def _post_with_retry(post, label: str) -> None:
    """Post to the report webhook, honouring Discord 429s, and require a message id."""
    for attempt in range(6):
        response = post()
        if response.status_code != 429:
            response.raise_for_status()
            message_id = discord_message_id(response)
            if not message_id:
                raise RuntimeError("Discord webhook accepted the request but did not return a message id")
            print(f"{label} posted: {message_id}")
            return
        try:
            retry_after = float(response.json().get("retry_after", 1.0))
        except (TypeError, ValueError, requests.JSONDecodeError):
            retry_after = 1.0
        if attempt == 5:
            response.raise_for_status()
        time.sleep(max(0.25, min(retry_after, 30.0)))


def _report_webhook_url() -> str:
    webhook_url = os.getenv(WEBHOOK_ENV, "").strip()
    if not webhook_url:
        raise RuntimeError(f"{WEBHOOK_ENV} is not configured")
    return discord_wait_url(webhook_url)


def backtest_cards_on() -> bool:
    """config.DISCORD_BACKTEST_CARDS: off since 2026-10-31 - grading and storage go on, the post is skipped."""
    import config
    if config.DISCORD_BACKTEST_CARDS:
        return True
    print("Backtest card not posted: Discord backtest cards are off (config.DISCORD_BACKTEST_CARDS).")
    return False


def send_discord_message(message: str) -> None:
    if not backtest_cards_on():
        return
    webhook_url = _report_webhook_url()
    payload = discord_payload(message)
    _post_with_retry(
        lambda: requests.post(webhook_url, json=payload, timeout=15),
        "Discord daily backtest message",
    )


def send_discord_message_with_attachment(message: str, filename: str, file_bytes: bytes) -> None:
    if not backtest_cards_on():
        return
    webhook_url = _report_webhook_url()
    payload = discord_payload(message)

    def post():
        files = {
            "file": (
                filename,
                file_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        }
        data = {"payload_json": json.dumps(payload)}
        return requests.post(webhook_url, data=data, files=files, timeout=30)

    _post_with_retry(post, "Discord message with attachment")


def discord_wait_url(webhook_url: str) -> str:
    parts = urlsplit(webhook_url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["wait"] = "true"
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def discord_message_id(response: requests.Response) -> str | None:
    try:
        body = response.json()
    except requests.JSONDecodeError:
        return None
    message_id = body.get("id") if isinstance(body, dict) else None
    return str(message_id) if message_id else None


def discord_payload(message: str) -> dict:
    chunks = split_discord_embed_descriptions(message)
    if chunks:
        return {
            "embeds": [
                {"description": chunk, "color": 3447003}
                for chunk in chunks[:10]
            ]
        }
    return {"content": message[:2000]}


def split_discord_embed_descriptions(message: str, limit: int = 4096) -> list[str]:
    if not message:
        return []
    chunks: list[str] = []
    current = ""
    for line in message.splitlines():
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) <= limit:
            current = candidate
            continue
        if current:
            chunks.append(current)
        current = line
        while len(current) > limit:
            chunks.append(current[:limit])
            current = current[limit:]
    if current:
        chunks.append(current)
    return chunks


def market_traded_today(market: str, records: pd.DataFrame, now=None) -> bool:
    """Whether this market was open today, so silence is worth breaking.

    Crypto never closes. NSE closes at weekends and on public holidays,
    and a note saying nothing new happened is noise on a day nothing could
    have happened - a Saturday quiet note went out for exactly this reason.

    Holidays are read from the data rather than a calendar that would need
    maintaining: the scanner delivers 58 to 75 NSE alerts on a normal
    session, so a weekday with none is a closed market, not a quiet one.
    """
    if market != "nse":
        return True
    now = now or pd.Timestamp.now(tz=IST)
    if now.weekday() >= 5:
        return False
    if records is None or records.empty or "report_date" not in records:
        return False
    return (records["report_date"] == now.date()).any()


def nse_alerted_today_on_any_timeframe(market: str, now=None) -> bool:
    """Whether NSE delivered any alert today, on 30m or 4h.

    market_traded_today() reads only the report's own timeframe, and the 4h
    timeframe can go a whole open session without an alert - so its quiet
    note read every such day as a holiday and never posted. The 30m feed
    alerts dozens of times a session, so it settles whether NSE was open.
    """
    if market != "nse":
        return False
    now = now or pd.Timestamp.now(tz=IST)
    if now.weekday() >= 5:
        return False
    for settings in TIMEFRAME_SETTINGS.values():
        path = settings["nse_records"]
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            try:
                delivered = pd.Timestamp(json.loads(line)["delivered_at_utc"])
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                continue
            if delivered.tzinfo is None:
                delivered = delivered.tz_localize("UTC")
            if delivered.tz_convert(IST).date() == now.date():
                return True
    return False


def quiet_day_line(target_date, timeframe: str, market: str) -> str:
    """One line for a timeframe that produced nothing new today.

    The 4h timeframes fire a handful of alerts a week, so most days the
    duplicate guard holds their report back and the channel simply goes
    quiet - which reads the same as the job being broken. It has been
    broken and looked exactly like this, so silence is worth breaking.
    """
    reported = pd.Timestamp(target_date).date().strftime("%d %b %Y").upper()
    return (
        f"{market.upper()} {timeframe} - no new alerts since {reported}"
    )


def quiet_day_key(timeframe: str, market: str, today=None) -> str:
    """Keyed by today, not by the reported date.

    The reported date can sit still for days while the timeframe stays
    quiet; keying on it would post the note once and never again.
    """
    today = today or datetime.now(tz=IST).date()
    return f"{market.upper()}|{timeframe}|{today.isoformat()}|quiet"


def report_key(target_date, timeframe: str, market: str = "nse") -> str:
    return f"{market.upper()}|{timeframe}|{pd.Timestamp(target_date).date().isoformat()}"


def load_sent_reports(path: Path = SENT_REPORTS_PATH) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def mark_sent_report(key: str, path: Path = SENT_REPORTS_PATH) -> None:
    data = load_sent_reports(path)
    data[key] = datetime.now(tz=IST).isoformat()
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def persist_finalized_records(
    target_date,
    timeframe: str,
    results: pd.DataFrame,
    market: str = "nse",
    path: Path = FINALIZED_RECORDS_PATH,
    regrade: bool = False,
) -> None:
    pending_path = path.with_name(PENDING_RECORDS_PATH.name) if path == FINALIZED_RECORDS_PATH else None
    lifecycle_rows = load_lifecycle_rows(path, pending_path)
    settled_ids = {
        str(row["trade_id"])
        for row in read_jsonl(path)
        if row.get("trade_id") and row.get("outcome") not in DATA_FAILURE_OUTCOMES
    }
    for row in results.to_dict("records") if not results.empty else []:
        payload = lifecycle_payload(row, target_date, timeframe, market)
        trade_id = payload["trade_id"]
        existing = lifecycle_rows.get(trade_id)
        if existing is not None and not regrade:
            # The run re-grades the latest reported day every morning, and
            # on a quiet day that is yesterday's. A grade already stored is
            # kept: re-fetched candles can come from a fallback venue or a
            # short page, and on 2026-10-18 that turned W's +2R on 16 Oct
            # into "alert_before_data". A failed fetch never replaces a row,
            # and a settled row stays as it is unless --regrade asks.
            if payload.get("outcome") in DATA_FAILURE_OUTCOMES:
                continue
            if trade_id in settled_ids:
                continue
        lifecycle_rows[trade_id] = payload
    write_lifecycle_rows(lifecycle_rows, path, pending_path)


def lifecycle_payload(row: dict, target_date, timeframe: str, market: str) -> dict:
    alert_time = first_present_value(row.get("event_time_ist"), row.get("event_time"))
    row_date = row.get("report_date") or row.get("date") or target_date
    payload = {
        "market": market.upper(),
        "timeframe": timeframe,
        "date": pd.Timestamp(row_date).date().isoformat(),
        "symbol": str(row.get("symbol", "")),
        "display_symbol": display_symbol(row.get("symbol", "")),
        "side": row.get("side", ""),
        "rating": json_optional_float(row.get("rating")),
        # Raw score_wick_zone inputs, carried through so a future validation
        # pass can decompose which criterion actually predicts outcomes
        # instead of only seeing the capped 4-10 total.
        "wick_to_body": json_optional_float(row.get("wick_to_body")),
        "wick_atr": json_optional_float(row.get("wick_atr")),
        "departure_atr": json_optional_float(row.get("departure_atr")),
        "touch_count": json_optional_float(row.get("touch_count")),
        "zone_age_candles": json_optional_float(row.get("zone_age_candles")),
        "trade_id": row.get("trade_id") or stable_trade_id(row),
        "alert_time": format_optional_timestamp(alert_time),
        "entry_time": format_optional_timestamp(row.get("entry_time")),
        "entry_price": json_optional_float(row.get("entry_price")),
        "planned_entry": json_optional_float(row.get("planned_entry")),
        "stop_price": json_optional_float(row.get("stop_price")),
        "zone_bottom": json_optional_float(row.get("zone_bottom")),
        "zone_top": json_optional_float(row.get("zone_top")),
        "alert_price": json_optional_float(row.get("alert_price")),
        "filled": bool(row.get("filled", False)),
        "outcome": row.get("outcome", ""),
        "final_result": row.get("final_result", ""),
        # NaN when a row came through a DataFrame without one; json.dumps
        # wrote it as a bare NaN, which is not JSON to anything but Python.
        "timing_status": row.get("timing_status") if isinstance(row.get("timing_status"), str) else "",
        "final_resolution_time": format_optional_timestamp(row.get("final_resolution_time")),
        "time_to_half_r": format_optional_timestamp(row.get("time_to_half_r")),
        "time_to_1r": format_optional_timestamp(row.get("time_to_1r")),
        "time_to_2r": format_optional_timestamp(row.get("time_to_2r")),
        "time_to_sl": format_optional_timestamp(row.get("time_to_sl")),
        "time_to_resolution_seconds": json_optional_float(row.get("time_to_resolution_seconds")),
        "time_to_best_secured_milestone_seconds": json_optional_float(row.get("time_to_best_secured_milestone_seconds")),
        "realized_r": json_optional_float(row.get("realized_r")),
        "net_realized_r": json_optional_float(row.get("net_realized_r")),
        "trail_net_r": json_optional_float(row.get("trail_net_r")),
        "cooldown_blocked": bool(row.get("cooldown_blocked", False)),
        "ambiguous_interval_start": format_optional_timestamp(row.get("ambiguous_interval_start")),
        "ambiguous_interval_end": format_optional_timestamp(row.get("ambiguous_interval_end")),
        "zone_id": row.get("zone_id", ""),
        "source_line": int(row.get("source_line", 0) or 0),
    }
    return payload


def load_lifecycle_rows(finalized_path: Path, pending_path: Path | None) -> dict[str, dict]:
    rows: dict[str, dict] = {}
    for path in (finalized_path, pending_path):
        for row in read_jsonl(path):
            trade_id = row.get("trade_id")
            if trade_id:
                rows[str(trade_id)] = row
    return rows


def write_lifecycle_rows(rows: dict[str, dict], finalized_path: Path, pending_path: Path | None) -> None:
    finalized = []
    pending = []
    for row in rows.values():
        if (
            row.get("final_result") in {"Pending", DATA_QUALITY_AMBIGUOUS}
            # An alert whose entry window had not closed when the report ran
            # (a 4h alert waits 12 hours for its fill). It used to be written
            # here as final and never looked at again, so every one of them
            # was silently dropped - including the ones that went on to fill.
            or row.get("outcome") == "immature"
            or str(row.get("timing_status", "")).endswith("_tbd")
        ):
            pending.append(row)
        else:
            finalized.append(row)
    finalized_path.write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in finalized) + ("\n" if finalized else ""),
        encoding="utf-8",
    )
    if pending_path is not None:
        pending_path.write_text(
            "\n".join(json.dumps(row, sort_keys=True) for row in pending) + ("\n" if pending else ""),
            encoding="utf-8",
        )


def load_pending_records(path: Path = PENDING_RECORDS_PATH, timeframe: str | None = None, market: str | None = None) -> pd.DataFrame:
    rows = []
    for row in read_jsonl(path):
        if timeframe and row.get("timeframe") != timeframe:
            continue
        if market and row.get("market") != market.upper():
            continue
        row["event_time_ist"] = row.get("alert_time")
        row["event_time"] = row.get("alert_time")
        row["market_class"] = row.get("market", "")
        row["report_date"] = pd.Timestamp(row.get("date")).date() if row.get("date") else None
        rows.append(row)
    return pd.DataFrame(rows)


def resolution_windows(results: pd.DataFrame) -> dict[str, tuple[pd.Timestamp, pd.Timestamp]]:
    """Return exact fine-data windows for unresolved same-candle conflicts."""
    if results.empty or "final_result" not in results:
        return {}
    ambiguous = results[results["final_result"] == DATA_QUALITY_AMBIGUOUS].copy()
    if ambiguous.empty:
        return {}
    windows: dict[str, tuple[pd.Timestamp, pd.Timestamp]] = {}
    for _, row in ambiguous.iterrows():
        symbol = str(row.get("symbol", ""))
        start = row.get("ambiguous_interval_start")
        end = row.get("ambiguous_interval_end")
        if not symbol or pd.isna(start) or pd.isna(end):
            continue
        start_ts = _as_ist_timestamp(start)
        end_ts = _as_ist_timestamp(end)
        if symbol not in windows:
            windows[symbol] = (start_ts, end_ts)
        else:
            current_start, current_end = windows[symbol]
            windows[symbol] = (min(current_start, start_ts), max(current_end, end_ts))
    return windows


def reconciliation_diagnostics(
    delivered: pd.DataFrame,
    backtested: pd.DataFrame,
    finalized_path: Path = FINALIZED_RECORDS_PATH,
) -> dict[str, object]:
    """Check delivered -> backtested -> finalized lifecycle continuity."""
    delivered_ids = (
        set(delivered.get("trade_id", pd.Series(dtype=str)).dropna().astype(str))
        if not delivered.empty else set()
    )
    backtested_ids = (
        set(backtested.get("trade_id", pd.Series(dtype=str)).dropna().astype(str))
        if not backtested.empty else set()
    )
    finalized_rows = []
    raw_id_counts: dict[str, int] = {}
    if finalized_path.exists():
        for line in finalized_path.read_text(encoding="utf-8-sig").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            trade_id = str(row.get("trade_id", ""))
            if not trade_id:
                continue
            raw_id_counts[trade_id] = raw_id_counts.get(trade_id, 0) + 1
            finalized_rows.append(row)
    finalized_ids = {str(row["trade_id"]) for row in finalized_rows}
    completed_ids = {
        str(row.get("trade_id"))
        for row in backtested.to_dict("records") if not backtested.empty
        if row.get("final_result") in OUTCOME_ORDER and row.get("final_result") != DATA_QUALITY_AMBIGUOUS
    }
    duplicate_finalization = sorted(
        trade_id for trade_id, count in raw_id_counts.items() if count > 1
    )
    issues = []
    if delivered_ids - backtested_ids:
        issues.append(f"delivered_without_backtest={len(delivered_ids - backtested_ids)}")
    if completed_ids - finalized_ids:
        issues.append(f"backtest_without_finalized={len(completed_ids - finalized_ids)}")
    if duplicate_finalization:
        issues.append(f"duplicate_finalization={len(duplicate_finalization)}")
    cohort_keys = {}
    cross_cohort = set()
    for row in finalized_rows:
        trade_id = str(row.get("trade_id", ""))
        cohort = (row.get("market"), row.get("timeframe"), row.get("date"))
        previous = cohort_keys.setdefault(trade_id, cohort)
        if previous != cohort:
            cross_cohort.add(trade_id)
    if cross_cohort:
        issues.append(f"cross_cohort={len(cross_cohort)}")
    return {
        "delivered": len(delivered_ids),
        "backtested": len(backtested_ids),
        "finalized": len(finalized_ids),
        "issues": issues,
    }


def main() -> None:
    args = parse_args()
    default_records = (
        configure_crypto_data(args.timeframe)
        if args.market in {"crypto", "xstock", "other"}
        else configure_nse_data(args.timeframe)
    )
    records = load_records(args.records or default_records, args.timeframe, keep_repeats=True)
    wanted_market = {
        "nse": MARKET_NSE,
        "crypto": MARKET_CRYPTO,
        "xstock": MARKET_XSTOCK,
        "other": MARKET_OTHER,
    }[args.market]
    if not records.empty:
        records = records[records["market_class"] == wanted_market].copy()
    records = assign_report_dates(records, args.market)
    repeats = records.iloc[0:0]
    if not records.empty and "repeat_of" in records:
        repeats = records[records["repeat_of"].notna()].copy()
        records = records[records["repeat_of"].isna()].copy()
    pending = load_pending_records(
        PENDING_RECORDS_PATH,
        timeframe=args.timeframe,
        market=wanted_market,
    )
    if not pending.empty:
        pending = pending[pending["market_class"] == wanted_market].copy()
        pending_ids = set(pending.get("trade_id", pd.Series(dtype=str)).astype(str))
        if not records.empty and "trade_id" in records:
            # Rows graded before 2026-09-17 carry the backtest's own stable
            # id, while load_records now prefers the scanner's trade_id, so
            # the id alone missed them and the same trade was evaluated twice.
            # Match on the zone and delivery moment too, and keep the pending
            # row's id so it updates in place.
            records = records[
                ~records["trade_id"].astype(str).isin(pending_ids)
                & ~same_delivery_as_pending(records, pending)
            ].copy()
    target_date = select_target_date(records, args.date, args.market, args.timeframe)
    if target_date is None and not pending.empty and not args.date:
        # A pending-only run is a reconciliation run.  It must continue even
        # when the current crypto report bucket is not complete yet.
        target_date = max(pending["report_date"].dropna())
    if target_date is None:
        print(f"CRYPTO {args.timeframe} BACKTEST\n\nNo completed crypto report bucket yet.")
        return
    day_records = (
        records[records["report_date"] == target_date].copy()
        if not records.empty
        else records
    )

    current_day_records = day_records.copy()
    evaluation_records = pd.concat([day_records, pending], ignore_index=True) if not pending.empty else day_records
    if not evaluation_records.empty and "trade_id" in evaluation_records:
        evaluation_records = evaluation_records.drop_duplicates("trade_id", keep="last")

    frames: dict[str, pd.DataFrame] = {}
    data_failures: dict[str, str] = {}
    cooldown_blocked = 0
    results = pd.DataFrame()
    if not evaluation_records.empty:
        if args.market in {"crypto", "xstock", "other"}:
            frames, data_failures = fetch_crypto_frames(sorted(evaluation_records["symbol"].unique()))
        else:
            frames, data_failures = fetch_frames(sorted(evaluation_records["symbol"].unique()))
        rows = simulate_alerts(evaluation_records, frames, args.market)
        if not repeats.empty:
            # Re-alerts of a zone whose earlier alert never filled, from this
            # report day; the earlier alert may have been graded on a past run.
            day_repeats = repeats[repeats["report_date"] == target_date]
            day_repeats = day_repeats[
                ~day_repeats["trade_id"].astype(str).isin(stored_trade_ids(FINALIZED_RECORDS_PATH))
            ]
            if not day_repeats.empty:
                missing = sorted(set(day_repeats["symbol"]) - set(frames) - set(data_failures))
                if missing:
                    extra, extra_failures = (
                        fetch_crypto_frames(missing)
                        if args.market in {"crypto", "xstock", "other"}
                        else fetch_frames(missing)
                    )
                    frames.update(extra)
                    data_failures.update(extra_failures)
                rows = promote_repeats(
                    rows, day_repeats, frames, args.market,
                    stored_outcomes=stored_outcomes(FINALIZED_RECORDS_PATH),
                )
                promoted = [str(r["trade_id"]) for r in rows if r.get("promoted_from")]
                if promoted:
                    current_day_records = pd.concat(
                        [current_day_records, day_repeats[day_repeats["trade_id"].astype(str).isin(promoted)]],
                        ignore_index=True,
                    )
        ambiguous_rows = pd.DataFrame(
            [row for row in rows if row.get("final_result") == DATA_QUALITY_AMBIGUOUS]
        )
        if not ambiguous_rows.empty:
            ambiguous_symbols = sorted(ambiguous_rows["symbol"].dropna().astype(str).unique())
            fine_frames, fine_failures = fetch_resolution_frames(
                ambiguous_symbols,
                args.market,
                windows=resolution_windows(ambiguous_rows),
            )
            data_failures.update({f"{symbol} (fine)": error for symbol, error in fine_failures.items()})
            rows = rerun_ambiguous(evaluation_records, rows, frames, args.market, fine_frames)
        results, cooldown_blocked = apply_same_day_zone_cooldown(pd.DataFrame(rows), args.market)

    if CRYPTO_FETCH_SOURCE_COUNTS:
        print(f"[backtest-exchange-summary] {CRYPTO_FETCH_SOURCE_COUNTS}", file=sys.stderr)

    # The Discord report represents only today's newly delivered alerts. Pending
    # rows are reconciled in storage, but must not inflate today's alert counts.
    report_results = report_results_for_current_day(results, current_day_records, target_date)
    settled_earlier = settled_from_earlier_days(results, pending, target_date)

    message = build_summary(
        current_day_records,
        target_date,
        report_results,
        data_failures,
        cooldown_blocked,
        args.timeframe,
        args.market,
        settled_earlier=settled_earlier,
    )
    print(message)
    if not args.dry_run:
        # Persist before duplicate-report gating so a rerun can still reconcile
        # a pending trade even when the Discord report was already sent.
        persist_finalized_records(
            target_date, args.timeframe, results, args.market, regrade=args.regrade
        )
        diagnostics = reconciliation_diagnostics(
            evaluation_records,
            results,
            FINALIZED_RECORDS_PATH,
        )
        if diagnostics["issues"]:
            print("RECONCILIATION ISSUES: " + "; ".join(diagnostics["issues"]))
        key = report_key(target_date, args.timeframe, args.market)
        if not args.force and key in load_sent_reports():
            print(f"Skipped duplicate report: {key}")
            quiet_key = quiet_day_key(args.timeframe, args.market)
            if not (
                market_traded_today(args.market, records)
                or nse_alerted_today_on_any_timeframe(args.market)
            ):
                print(f"{args.market.upper()} was closed today; staying quiet.")
                return
            if not zone_timeframe_enabled(args.timeframe):
                # 30m zone alerts are off (2026-10-16): "no new alerts" every
                # morning for a timeframe that cannot alert is noise.
                print(f"{args.timeframe} zone alerts are off; no quiet line.")
                return
            if quiet_key not in load_sent_reports():
                send_discord_message(
                    quiet_day_line(target_date, args.timeframe, args.market)
                )
                mark_sent_report(quiet_key)
            return
        send_discord_message(message)
        mark_sent_report(key)

    if not evaluation_records.empty:
        # DATA_QUALITY_AMBIGUOUS rows are unresolved (write_lifecycle_rows
        # routes them to the pending file, weekly_readiness treats them as
        # unresolved too) - counting them as "finalized" here misled anyone
        # reading this diagnostic line into thinking unresolved same-candle
        # conflicts were done.
        finalized_outcomes = set(OUTCOME_ORDER) - {DATA_QUALITY_AMBIGUOUS}
        finalized_count = int(
            (results.get("final_result", pd.Series(dtype=str)).isin(finalized_outcomes)).sum()
        ) if not results.empty else 0
        pending_count = int(
            (results.get("final_result", pd.Series(dtype=str)) == "Pending").sum()
        ) if not results.empty else 0
        print(
            f"RECONCILIATION delivered={len(evaluation_records)} "
            f"backtested={len(results)} finalized={finalized_count} pending={pending_count}"
        )


if __name__ == "__main__":
    main()
