"""CoinDCX LIVE account: 1D crypto trendline BREAK alerts as REAL futures orders.

Since 2026-11-22 (lakky, decision card "Breaks only + own SL + kill fix"; replay in
research/live_upgrade_replay.py, Jan 2025 - Nov 2026 under the account rules below):
  - TL BROKEN alerts only (+0.17R a trade); touches lost -0.22R (0.00R with the 1h confirm), so they
    are not traded and a touch still waiting for its 1h candle is called off.
    VICTUS_COINDCX_LIVE_TOUCHES=1 trades touches again, as below.
  - a break's stop stays the wick-or-body rule. VICTUS_COINDCX_LIVE_BREAK_SL=alert uses the alert's own
    SL, past the candle before the break candle: better a trade (+0.21R vs +0.18R), but its wider stops
    hold the 5 slots longer, so fewer trades (277 vs 393) and less in total (+58R vs +69R)
  - the kill switch counts from the best point: no new trade once the realized P&L is
    COINDCX_LIVE_MAX_DRAWDOWN_R (15) x COINDCX_LIVE_RISK below its peak (the replay's worst: 13.2R).
    The loss-from-start rule (10 USDT until then) is off unless VICTUS_COINDCX_LIVE_MAX_LOSS is set.

lakky, 2026-11-13 (decision card "Run this TL setup on CoinDCX for a week: real money or
demo?" -> "Real money, full setup as on screen"). His journal Signals setup:
Trendline alerts, CRYPTO 1D, all coins, type All (S / R TL touches and SP / RS TL BR),
SL "Wick or body" at least 0.75% past entry, Exit 1.5R with Trail TP (+0.25R steps, stop
0.5R behind, locked at +1.5R), SL shift +1R -> +0.75R, held till the stop, every BTC day.
The backtest (research/journal_tl_setup_backtest.py, PR #89) said about -0.07R a trade
over Jan 2025 - Nov 2026; he chose to run it for a week anyway.

OFF unless BOTH are set: the repository variable VICTUS_COINDCX_LIVE=1 and the secrets
COINDCX_API_KEY / COINDCX_API_SECRET (a futures-trading key, NO withdrawal permission,
NOT bound to an IP - GitHub's runners change IP). With the flag on and no key it runs
as a dry run: it prints the orders it would place and sends nothing to CoinDCX.

Where it runs: CoinDCX locks every API key to one IPv4 address, so not on GitHub's
runners. victus2034/trading-journal's coindcx-live.yml runs it on lakky's AWS Lightsail
server (self-hosted runner "aws", static IP, the same key the CoinDCX import uses), with
--remote (alerts read from this repo's runtime-state branch), every ~2 minutes.

What it does every tick:
  1. a new 1D crypto trendline alert (touch or break, sent in the last
     COINDCX_LIVE_MAX_ALERT_AGE seconds, inside the live window) becomes an order:
     - stop = the wick-or-body rule on Bitunix daily candles closed before the alert;
       none 0.75% away -> skipped. With BREAK_SL=alert a break uses the alert's own SL when it is at
       least COINDCX_LIVE_SL_GAP_PCT past the price, else the wick-or-body rule
     - touch: no order yet - it waits for a closed 1h candle that trades the line (at the
       line's price at that hour) and closes back on the trade's side, then enters at
       market (lakky, 2026-11-16; COINDCX_LIVE_TOUCH_ENTRY=limit is the old limit at the
       line). The wait ends when a daily candle closes through the line or after
       COINDCX_DEMO_FILL_DAYS days. break: market
     - quantity = COINDCX_LIVE_RISK / stop distance, rounded down to the instrument's
       step; under the minimum -> the minimum if that risks <= 2x the plan, else skipped
     - leverage = min(COINDCX_LIVE_MAX_LEVERAGE, the instrument's max, 70 / stop %) so the stop
       is always closer than the liquidation price
     - skipped while that coin already has a bot order or position, at
       COINDCX_LIVE_MAX_OPEN active trades (0 = no limit, the default since 2026-11-23), or once the kill switch trips (see above)
  2. a filled order gets an exchange stop-market at its stop (create_tpsl)
  3. an open trade's best move is read from Bitunix 1m candles; the journal's walk
     (coindcx_demo.apply_best) moves the stop, and the exchange stop is replaced
  4. a position that is gone is closed in the state: at the stop it had when Bitunix 1m candles show the
     stop traded, else at the last close ("closed outside the bot", 2026-12-06)
  5. a limit not filled in COINDCX_DEMO_FILL_DAYS days is cancelled
Everything that happened is posted to the CoinDCX demo channel, marked LIVE.

Settings: the journal's Settings → Auto trade writes bot_settings.json (trading-journal); each tick puts its
checked values over config.py and the GitHub variables (apply_settings, SETTINGS has the limits) and writes
what it runs with to the state ("config", "settings", "kill") for the journal to show.

  python coindcx_live.py --tick [--dry-run]
  python coindcx_live.py --report
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import math
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import bitunix_data
import coindcx_data
import coindcx_demo as demo
import config
import daily_filters
import delta_live
import losing_phase
import news_calendar
import scanner

BASE = "https://api.coindcx.com"
STATE_FILE = Path(__file__).with_name(os.getenv("VICTUS_COINDCX_LIVE_STATE_FILE", "coindcx_live_state.json"))
DAY = 86400
ACTIVE = ("pending", "open")
# A second CoinDCX account (lakky, 2027-01-02: "i want bot to trade on that account with another strategy"), a friend's.
# Set to its name, this run is that account: trading-journal's coindcx-live.yml starts it as a process of its own, with its own
# key, state file and settings file. Empty = lakky's own account, and nothing below that asks for ACCOUNT does anything.
ACCOUNT = os.getenv("VICTUS_COINDCX_LIVE_ACCOUNT", "").strip()[:40]


# ---------------------------------------------------------------- the exchange

class CoinDCX:
    """The few futures endpoints the bot needs (CoinDCX Futures API: HMAC-SHA256 of the
    compact JSON body with the secret, in X-AUTH-SIGNATURE; the key in X-AUTH-APIKEY)."""

    def __init__(self, key, secret, session=None):
        # The key is locked to the server's IPv4 address: never reach CoinDCX over IPv6.
        import socket
        import urllib3.util.connection
        urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET
        self.key, self.secret = key, secret.encode()
        self.http = session or requests.Session()

    def post(self, path, body):
        body = dict(body, timestamp=int(time.time() * 1000))
        raw = json.dumps(body, separators=(",", ":"))
        sig = hmac.new(self.secret, raw.encode(), hashlib.sha256).hexdigest()
        r = self.http.post(BASE + path, data=raw, timeout=20, headers={
            "Content-Type": "application/json", "X-AUTH-APIKEY": self.key, "X-AUTH-SIGNATURE": sig})
        if r.status_code >= 400:
            raise RuntimeError(f"CoinDCX {path}: HTTP {r.status_code} {r.text[:200]}")
        return r.json()

    def instrument(self, pair):
        r = self.http.get(BASE + "/exchange/v1/derivatives/futures/data/instrument", timeout=20,
                          params={"pair": pair, "margin_currency_short_name": config.COINDCX_LIVE_MARGIN_CCY})
        r.raise_for_status()
        return r.json().get("instrument") or {}

    def create_order(self, pair, side, order_type, qty, leverage, price=None):
        order = {"side": side, "pair": pair, "order_type": order_type, "total_quantity": qty,
                 "leverage": leverage, "notification": "no_notification",
                 "margin_currency_short_name": config.COINDCX_LIVE_MARGIN_CCY}
        if order_type == "limit_order":
            order.update(price=price, time_in_force="good_till_cancel", hidden=False, post_only=False)
        got = self.post("/exchange/v1/derivatives/futures/orders/create", {"order": order})
        return got[0] if isinstance(got, list) else got

    def cancel(self, order_id):
        return self.post("/exchange/v1/derivatives/futures/orders/cancel", {"id": order_id})

    def pages(self, path, body):
        """Every row of a list, 100 a page. Audit 2026-12-29: an answer that is not a list (an error sent as HTTP
        200) used to read as "no positions", and a minute later every open trade was booked as closed and left
        without its trailing stop; it is a failed read now. Rows past the first 100 were never seen."""
        rows = []
        for page in range(1, 21):
            got = self.post(path, dict(body, page=str(page), size="100",
                                       margin_currency_short_name=[config.COINDCX_LIVE_MARGIN_CCY]))
            if not isinstance(got, list):
                raise RuntimeError(f"CoinDCX {path}: not a list ({str(got)[:120]})")
            rows += [x for x in got if isinstance(x, dict)]
            if len(got) < 100:
                break
        return rows

    def open_orders(self):
        return self.pages("/exchange/v1/derivatives/futures/orders", {"status": "open", "side": "buy,sell"})

    def positions(self):
        out = {}
        for p in self.pages("/exchange/v1/derivatives/futures/positions", {}):
            # an empty row of a pair never hides the one that is held
            if p.get("pair") and (p["pair"] not in out or float(p.get("active_pos") or 0) != 0):
                out[p["pair"]] = p
        return out

    def wallet(self):
        """{"INR": total, "USD": total} of the futures wallets, free plus locked (the journal import's readWallets). A GET
        that carries the signed body."""
        raw = json.dumps({"timestamp": int(time.time() * 1000)}, separators=(",", ":"))
        sig = hmac.new(self.secret, raw.encode(), hashlib.sha256).hexdigest()
        r = self.http.get(BASE + "/exchange/v1/derivatives/futures/wallets", data=raw, timeout=20, headers={
            "Content-Type": "application/json", "X-AUTH-APIKEY": self.key, "X-AUTH-SIGNATURE": sig})
        if r.status_code >= 400:
            raise RuntimeError(f"CoinDCX wallets: HTTP {r.status_code} {r.text[:200]}")
        rows, out = r.json(), {}
        for x in rows if isinstance(rows, list) else []:
            name = {"INR": "INR", "USDT": "USD"}.get(str(x.get("currency_short_name", "")).upper())
            if name:
                out[name] = round(sum(float(x.get(k) or 0) for k in (
                    "balance", "locked_balance", "cross_order_margin", "cross_user_margin")), 2)
        return out

    def exit(self, position_id):
        """Close the whole position at market."""
        return self.post("/exchange/v1/derivatives/futures/positions/exit", {"id": position_id})

    def fills(self, since, until):
        """Every futures fill from `since` to `until` (epoch seconds) as {pair, side, price, qty, ts}: the
        endpoint and paging of the journal's CoinDCX import (tools/coindcx-import.mjs), 6-day windows
        (to_date is read as the start of that day, so a window ends the day after). The days read as UTC: from the IST date
        on, a trade opened and closed between 00:00 and 05:30 IST was never found (10 Dec, 2026-12-30)."""
        out, day = [], timedelta(days=1)
        start = datetime.fromtimestamp(since, timezone.utc).date()
        end = datetime.fromtimestamp(until, scanner.IST).date() + day
        while start < end:
            to = min(start + 6 * day, end)
            for page in range(1, 21):
                got = self.post("/exchange/v1/derivatives/futures/trades", {
                    "from_date": start.isoformat(), "to_date": to.isoformat(), "page": str(page), "size": "100",
                    "margin_currency_short_name": [config.COINDCX_LIVE_MARGIN_CCY]})
                rows = got if isinstance(got, list) else next(
                    (got.get(k) for k in ("trades", "data") if isinstance(got, dict) and isinstance(got.get(k), list)), [])
                for x in rows:
                    f = cdx_fill(x)
                    if f and since <= f["ts"] <= until + DAY:
                        out.append(f)
                if len(rows) < 100:
                    break
            start = to
        return out

    def set_stop(self, position_id, stop):
        try:        # 422 "No open orders found" when there is no stop yet: that used to stop the stop going in
            self.post("/exchange/v1/derivatives/futures/positions/cancel_all_open_orders_for_position", {"id": position_id})
        except RuntimeError as error:
            if "422" not in str(error):
                raise
        return self.post("/exchange/v1/derivatives/futures/positions/create_tpsl", {
            "id": position_id, "stop_loss": {"stop_price": stop, "order_type": "stop_market"}})


def cdx_fill(x):
    """One CoinDCX fill as {pair, side, price, qty, ts}, or None (the journal's cdxFill)."""
    try:
        t = x.get("timestamp", x.get("created_at"))
        ms = float(t) if not isinstance(t, str) or t.replace(".", "", 1).isdigit() else \
            datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp() * 1000
        price, qty, side = float(x["price"]), abs(float(x["quantity"])), str(x.get("side", "")).lower()
    except (AttributeError, KeyError, TypeError, ValueError):
        return None
    if ms < 1e12 or not price > 0 or not qty > 0 or side not in ("buy", "sell") or not x.get("pair"):
        return None
    return {"pair": str(x["pair"]), "side": side, "price": price, "qty": qty, "ts": int(ms / 1000)}


class Router:
    """CoinDCX and Delta as one exchange: a "DELTA:" pair (or an order id "product:order") goes to Delta."""

    def __init__(self, coindcx, delta):
        self.dcx, self.delta = coindcx, delta

    def venue(self, pair_or_id):
        return self.delta if str(pair_or_id).startswith(delta_live.PREFIX) or ":" in str(pair_or_id) else self.dcx

    def instrument(self, pair):
        return self.venue(pair).instrument(pair)

    def create_order(self, pair, *args, **kwargs):
        return self.venue(pair).create_order(pair, *args, **kwargs)

    def cancel(self, order_id):
        return self.venue(order_id).cancel(order_id)

    def open_orders(self):
        return self.dcx.open_orders() + self.delta.open_orders()

    def positions(self):
        return {**self.dcx.positions(), **self.delta.positions()}

    def set_stop(self, position_id, stop):
        return self.venue(position_id).set_stop(position_id, stop)

    def exit(self, position_id):
        return self.venue(position_id).exit(position_id)

    def fills(self, since, until):
        out = []
        for venue in (self.dcx, self.delta):
            try:
                out += venue.fills(since, until)
            except Exception as error:  # noqa: BLE001 - one venue's history down: the other still books
                print(f"coindcx live: fills unavailable ({str(error)[:120]})")
        return out


def venue_pair(symbol):
    """Where a new trade goes: Delta for a Delta-listed coin when the Delta key is set, else CoinDCX."""
    if delta_on() and symbol in config.DELTA_LISTED_SYMBOLS:
        return delta_live.pair_for(symbol)
    return demo.coindcx_pair(symbol)


DELTA_DOWN = False      # this tick: Delta refused the account read and holds no trade of ours


def delta_keys():
    return bool(os.getenv("DELTA_API_KEY") and os.getenv("DELTA_API_SECRET"))


def delta_on():
    return not DELTA_DOWN and config.LIVE_DELTA and delta_keys()


class DryRun:
    """No key: every call is printed and answered as an exchange that never fills."""

    def instrument(self, pair):
        return {}

    def create_order(self, pair, side, order_type, qty, leverage, price=None):
        print(f"coindcx live DRY RUN: {side} {qty} {pair} {order_type} {price or ''} {leverage}x")
        return {"id": f"dry-{pair}-{int(time.time())}", "status": "open"}

    def cancel(self, order_id):
        print(f"coindcx live DRY RUN: cancel {order_id}")

    def open_orders(self):
        return []

    def positions(self):
        return {}

    def set_stop(self, position_id, stop):
        print(f"coindcx live DRY RUN: stop {position_id} -> {stop}")

    def exit(self, position_id):
        print(f"coindcx live DRY RUN: exit {position_id} at market")

    def fills(self, since, until):
        return []


# ---------------------------------------------------------------- settings from the journal

# lakky, 2026-12-06: "add an option in settings to change the auto trade settings from journal itself ... i
# want it to increase or decrease amount size or sometimes i want it to increase sl". The journal's Settings →
# Auto trade writes bot_settings.json to the sync repo (trading-journal); coindcx-live.yml copies it next to the
# state before every tick and the values below are put over config.py / the GitHub variables for that tick.
#   {"version": 1, "at": "<ISO time saved>", "settings": {"risk": 2, "slGap": 1, ...}}
# Every value is checked against its limits: one outside them (or of the wrong kind, or unknown) is NOT used -
# the bot keeps its own value and says so (state["settings"]["bad"], a warn line). An unreadable file is used
# for nothing. The keys are the journal's (BOT_CFG_DEF in its index.html); the limits are mirrored there as
# BOT_LIMITS - change both together. Sizing, stops and entries apply to new trades only; exits are stored on
# each order when it is placed, so an open trade keeps the rules it went in with.
SETTINGS_FILE = STATE_FILE.with_name(os.getenv("VICTUS_COINDCX_LIVE_SETTINGS_FILE", "bot_settings.json"))
NUM, INT, BOOL, TS, LEVELS, CUSTOM = "num", "int", "bool", "ts", "levels", "custom"
SETTINGS = {
    # money
    "risk": ("COINDCX_LIVE_RISK", NUM, 0.1, 25.0),                  # USDT lost at the stop, a trade
    "maxLev": ("COINDCX_LIVE_MAX_LEVERAGE", INT, 1, 50),
    "minOrderX": ("COINDCX_LIVE_MIN_ORDER_MAX_X", NUM, 1.0, 10.0),
    "maxOpen": ("COINDCX_LIVE_MAX_OPEN", INT, 0, 50),               # 0 = no cap
    "killR": ("COINDCX_LIVE_MAX_DRAWDOWN_R", NUM, 0.0, 100.0),      # 0 = off
    "maxSidePerDay": ("COINDCX_LIVE_MAX_SIDE_PER_DAY", INT, 0, 50),  # new buys / sells a UTC day, 0 = no limit
    "maxPerHour": ("COINDCX_LIVE_MAX_PER_HOUR", INT, 0, 50),        # new trades in the last hour, 0 = no limit
    "maxPer4h": ("COINDCX_LIVE_MAX_PER_4H", INT, 0, 50),            # ... in the last 4 hours
    "maxPerDay": ("COINDCX_LIVE_MAX_PER_DAY", INT, 0, 100),         # ... in the last 24 hours
    "newsMin": ("COINDCX_LIVE_NEWS_MIN", INT, 0, 120),              # no new order within N min of CPI / PPI / FOMC, 0 = off
    "killFrom": ("COINDCX_LIVE_KILL_FROM", TS, 0, 0),
    # risk a trade per strategy (0 = "risk" above)
    "tlRisk": ("COINDCX_LIVE_TL_RISK", NUM, 0.0, 25.0),
    "fibRisk": ("COINDCX_LIVE_FIB_RISK", NUM, 0.0, 25.0),
    "trendRisk": ("COINDCX_LIVE_TREND_RISK", NUM, 0.0, 25.0),
    # Step up risk (2026-12-25): the risk grows with the capital, coindcx_live.stepped
    "upMode": ("COINDCX_LIVE_UP_MODE", ("off", "add", "pct", "growadd", "growpct")),
    "upStart": ("COINDCX_LIVE_UP_START", NUM, 0.0, 1e6),            # capital when it was turned on, USDT
    "upStep": ("COINDCX_LIVE_UP_STEP", NUM, 0.0, 1e6),
    "upAdd": ("COINDCX_LIVE_UP_ADD", NUM, 0.0, 25.0),
    "upPct": ("COINDCX_LIVE_UP_PCT", NUM, 0.0, 100.0),
    "upGrow": ("COINDCX_LIVE_UP_GROW", NUM, 0.0, 1000.0),            # growadd / growpct: % the capital grows for each step
    "upRise": ("COINDCX_LIVE_UP_RISE", NUM, 0.0, 100.0),             # growpct: % the risk goes up at each step
    "upFrom": ("COINDCX_LIVE_UP_FROM", TS, 0, 0),                   # trades closed since then count
    # setups
    "breaks": ("COINDCX_LIVE_BREAKS", BOOL),
    "touches": ("COINDCX_LIVE_TOUCHES", BOOL),
    "fib": ("COINDCX_LIVE_FIB", BOOL),
    "trend": ("COINDCX_LIVE_TREND_TL", BOOL),
    # TL stops and exits (breaks, touches)
    "brSl": ("COINDCX_LIVE_BREAK_SL", ("wick_body", "alert")),
    "slGap": ("COINDCX_LIVE_SL_GAP_PCT", NUM, 0.1, 10.0),
    "tgt": ("COINDCX_LIVE_TL_TARGET_R", NUM, 0.5, 10.0),
    "step": ("COINDCX_LIVE_TL_TRAIL_STEP_R", NUM, 0.05, 5.0),
    "gap": ("COINDCX_LIVE_TL_TRAIL_GAP_R", NUM, 0.05, 5.0),
    "shAt": ("COINDCX_LIVE_TL_SHIFT_AT_R", NUM, 0.0, 10.0),
    "shTo": ("COINDCX_LIVE_TL_SHIFT_TO_R", NUM, -0.9, 10.0),
    "fillDays": ("COINDCX_DEMO_FILL_DAYS", INT, 1, 60),
    # 1D fib
    "fibLevels": ("COINDCX_LIVE_FIB_LEVELS", LEVELS),
    "fibFlat": ("COINDCX_LIVE_FIB_BTC_FLAT_PCT", NUM, 0.1, 20.0),
    "fibSlGap": ("COINDCX_LIVE_FIB_SL_GAP_PCT", NUM, 0.1, 10.0),
    "fibEarly": ("COINDCX_LIVE_FIB_EARLY_PCT", NUM, 0.0, 2.0),
    "fibTgt": ("COINDCX_LIVE_FIB_TARGET_R", NUM, 0.5, 10.0),
    "fibStep": ("COINDCX_LIVE_FIB_TRAIL_STEP_R", NUM, 0.05, 5.0),
    "fibGap": ("COINDCX_LIVE_FIB_TRAIL_GAP_R", NUM, 0.05, 5.0),
    "fibShAt": ("COINDCX_LIVE_FIB_SHIFT_AT_R", NUM, 0.0, 10.0),
    "fibShTo": ("COINDCX_LIVE_FIB_SHIFT_TO_R", NUM, -0.9, 10.0),
    "fibHold": ("COINDCX_LIVE_FIB_HOLD_DAYS", INT, 0, 60),          # 0 = no time exit
    # TL with the BTC trend
    "trendTf": ("COINDCX_LIVE_TREND_TF", ("4h", "1d")),
    "trendEarly": ("COINDCX_LIVE_TREND_EARLY_PCT", NUM, 0.0, 2.0),
    "trendTgt": ("COINDCX_LIVE_TREND_TARGET_R", NUM, 0.5, 10.0),
    "trendStep": ("COINDCX_LIVE_TREND_TRAIL_STEP_R", NUM, 0.05, 5.0),
    "trendGap": ("COINDCX_LIVE_TREND_TRAIL_GAP_R", NUM, 0.05, 5.0),
    "trendShAt": ("COINDCX_LIVE_TREND_SHIFT_AT_R", NUM, 0.0, 10.0),
    "trendShTo": ("COINDCX_LIVE_TREND_SHIFT_TO_R", NUM, -0.9, 10.0),
    # strategies added in the journal from a Saved slot (lakky, 2026-12-11)
    "custom": ("COINDCX_LIVE_CUSTOM", CUSTOM),
}
# Each setup's exits are checked together: the SL shift goes below the level that triggers it (0 = no shift),
# and that level sits under the first target (the walk never shifts past it).
EXIT_GROUPS = (("TL", "tgt", "shAt", "shTo"), ("fib", "fibTgt", "fibShAt", "fibShTo"),
               ("with-trend", "trendTgt", "trendShAt", "trendShTo"))
FIB_LEVEL_NAMES = ("L1", "L2", "L3", "L4")


def setting_value(key, value, now):
    """(value as the bot keeps it, None) or (None, why it is not used) for one journal setting."""
    spec = SETTINGS.get(key)
    if spec is None:
        return None, f"{key}: not a bot setting"
    kind = spec[1]
    if isinstance(kind, tuple):
        return (value, None) if value in kind else (None, f"{key} {value!r}: not one of {', '.join(kind)}")
    if kind == BOOL:
        return (value, None) if isinstance(value, bool) else (None, f"{key} {value!r}: not on / off")
    if kind == CUSTOM:
        return custom_value(value)
    if kind == LEVELS:
        ok = (isinstance(value, list) and value and all(isinstance(v, str) and v in FIB_LEVEL_NAMES for v in value)
              and len(set(value)) == len(value))      # names first: a list / dict in the list raised (audit 2026-12-13)
        return (tuple(v for v in FIB_LEVEL_NAMES if v in value), None) if ok else (None, f"{key} {value!r}: not fib levels")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None, f"{key} {value!r}: not a number"
    if kind == TS:
        # a restart from a time in 2026 or later, and not more than a day ahead of the bot's clock
        if value == 0 or 1_767_225_600 <= value <= now + DAY:
            return int(value), None
        return None, f"{key} {value!r}: not a time between 2026 and now"
    low, high = spec[2], spec[3]
    if kind == INT and value != int(value):
        return None, f"{key} {value!r}: not a whole number"
    if not low <= value <= high:
        return None, f"{key} {value:g}: outside {low:g} to {high:g}"
    return (int(value) if kind == INT else float(value)), None


# ---------------------------------------------------------------- strategies added in the journal

CUSTOM_MAX = 6
CUSTOM_ID = re.compile(r"^c[0-9a-z]{4,20}$")
TL_TYPES = ("support", "resistance", "spbr", "rsbr", "touch", "br")
BTC_FILTERS = ("bull", "bear", "side", "wtr", "atr")
MV_FILTERS = ("with", "against", "flat")            # the journal's BTC move row (BTC's last 24h, 1.5% either way)
MV_PCT = 1.5
CAP_WINDOWS = {"1h": 3600, "4h": 4 * 3600, "1d": DAY}  # the journal's Max trades windows
SL_MODES = ("near", "body", "wick", "pct", "alert")
GRADES = ("A", "B", "C")                            # the journal's trendline Grade (sigGradeOf), trendlines only
DOWS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")  # the journal's Weekday row: the alert's IST date
# Everything a strategy can say. One with a key not named here comes from a newer journal: it is refused, since the bot
# would trade it without that rule (until 2026-12-23 an unknown key was passed over without a word).
SPEC_KEYS = {"id", "name", "kind", "tf", "levels", "tl", "coins", "asset", "btc", "btcTf", "mv", "grade", "dow", "ema", "vol",
             "adx", "cap", "capWin", "sl", "slGap", "slPct", "early", "target", "step", "gap", "shAt", "shTo", "hold", "risk",
             "partQ", "partAt", "lp"}


def custom_spec(b):
    """One added strategy as the bot trades it (the journal's botSpecOf), or raises ValueError with why."""
    if not isinstance(b, dict):
        raise ValueError("not a strategy")
    odd = sorted(str(k) for k in b if k not in SPEC_KEYS)
    if odd:
        raise ValueError(f"{', '.join(odd)[:80]}: a rule this bot does not know")
    num = lambda k, lo, hi: _num(b.get(k), k, lo, hi)  # noqa: E731
    spec = {"id": b.get("id"), "name": b.get("name"), "kind": b.get("kind")}
    if not isinstance(spec["id"], str) or not CUSTOM_ID.match(spec["id"]):
        raise ValueError("no id")
    if not isinstance(spec["name"], str) or not 0 < len(spec["name"]) <= 40:
        raise ValueError("no name")
    if spec["kind"] not in ("fib", "trendline") or b.get("tf", "1d") != "1d":
        raise ValueError("not a 1D fib or trendline strategy")
    lists = {"levels": FIB_LEVEL_NAMES, "tl": TL_TYPES, "btc": BTC_FILTERS, "mv": MV_FILTERS, "grade": GRADES, "dow": DOWS}
    for key, allowed in lists.items():
        v = b.get(key) or []
        if not isinstance(v, list) or any(x not in allowed for x in v):
            raise ValueError(f"{key} {v!r}")
        spec[key] = tuple(x for x in allowed if x in v)
    if spec["kind"] == "fib" and not spec["levels"]:
        raise ValueError("no fib level")
    if spec["kind"] == "fib" and spec["grade"]:
        raise ValueError("grade: trendlines only")
    if len(spec["grade"]) == len(GRADES):
        spec["grade"] = ()
    if len(spec["dow"]) == len(DOWS):
        spec["dow"] = ()
    coins = b.get("coins") or []
    if not isinstance(coins, list) or len(coins) > 200 or any(not isinstance(c, str) or not 0 < len(c) <= 20 for c in coins):
        raise ValueError("coins")
    spec["coins"] = tuple(coins)
    spec["asset"] = b.get("asset") or ""
    if spec["asset"] not in ("", "crypto"):             # the journal's Assets row: "crypto" leaves gold and silver out
        raise ValueError(f"asset {spec['asset']!r}")
    # The journal's EMA, BTC volatility and ADX rows (daily_filters, 2026-12-23); "" / 0 = off
    spec["ema"], spec["adx"], spec["vol"] = b.get("ema") or "", b.get("adx") or "", num("vol", 0.0, 5.0)
    if spec["ema"]:
        daily_filters.parse_ema(spec["ema"])
    if spec["adx"]:
        daily_filters.parse_adx(spec["adx"])
    if 0 < spec["vol"] < 1:
        raise ValueError(f"vol {spec['vol']:g}")
    spec["btcTf"] = b.get("btcTf", "4h")
    if spec["btcTf"] not in ("4h", "1d"):
        raise ValueError("btcTf")
    spec["sl"] = b.get("sl")
    if spec["sl"] not in SL_MODES:
        raise ValueError(f"sl {spec['sl']!r}")
    spec["slGap"] = num("slGap", 0.1, 10.0) if spec["sl"] in ("near", "body", "wick") else 0.0
    spec["slPct"] = num("slPct", 0.1, 50.0) if spec["sl"] == "pct" else 0.0
    spec["early"] = num("early", 0.0, 2.0)
    spec["target"] = num("target", 0.5, 10.0)
    spec["step"] = num("step", 0.0, 5.0)
    # gap 0 = the stop moves to the target reached (the journal's "SL at the TP reached")
    spec["gap"] = num("gap", 0.0, 5.0) if spec["step"] > 0 else 0.0
    if 0 < spec["step"] < 0.05:
        raise ValueError("step")
    spec["shAt"], spec["shTo"] = num("shAt", 0.0, 10.0), num("shTo", -0.9, 10.0)
    if spec["shAt"] > 0 and not spec["shTo"] < spec["shAt"] < spec["target"]:
        raise ValueError("SL shift does not fit the target")
    # Partial: partQ % of the position closed once the trade is partAt R up (lakky, 2026-12-25)
    spec["partQ"] = num("partQ", 0.0, 90.0)
    spec["partAt"] = num("partAt", 0.1, 10.0) if spec["partQ"] > 0 else 0.0
    if spec["partQ"] and spec["step"] == 0 and spec["partAt"] >= spec["target"]:
        raise ValueError("partial at or past the target")
    spec["lp"] = losing_phase.parse(b.get("lp"), spec["kind"])
    spec["hold"] = int(num("hold", 0, 60))
    if spec["hold"] != (b.get("hold") or 0):
        raise ValueError("hold: whole days")             # 2.5 used to be taken as 2 without a word
    spec["risk"] = num("risk", 0.0, 25.0)
    spec["cap"] = int(num("cap", 0, 10))
    if spec["cap"] != b.get("cap", 0):
        raise ValueError("cap: a whole number")
    spec["capWin"] = b.get("capWin", "1d")
    if not isinstance(spec["capWin"], str) or spec["capWin"] not in CAP_WINDOWS:
        raise ValueError("capWin")
    return spec


def _num(v, key, lo, hi):
    if v is None:
        v = 0
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError(f"{key} {v!r}")
    return float(v)


def custom_value(value):
    """The journal's "custom" list -> the specs the bot trades (entries with no bot version, "bot": null, are the
    journal's backtest only and are left out). One bad entry and none is used: the journal checks the same rules."""
    if not isinstance(value, list) or len(value) > CUSTOM_MAX:
        return None, f"custom: not a list of at most {CUSTOM_MAX} strategies"
    specs, ids = [], set()
    for entry in value:
        if not isinstance(entry, dict):
            return None, "custom: an entry is not a strategy"
        if entry.get("bot") is None:
            continue
        try:
            spec = custom_spec(entry["bot"])
        except ValueError as error:
            name = entry.get("name") or (entry["bot"].get("name") if isinstance(entry["bot"], dict) else None) or "?"
            return None, f"custom {str(name)[:40]!r}: {error}"
        if spec["id"] in ids:
            return None, f"custom: {spec['id']} twice"
        ids.add(spec["id"])
        specs.append(spec)
    return tuple(specs), None


def tl_line(record):
    """0 for a support line, 1 for a resistance one: from the key (tl|SYM|tf|kind|x1|x2), else the side."""
    try:
        line = int(str(record.get("key") or record.get("id") or "").split("|")[3])
    except (IndexError, ValueError):
        line = -1
    return line if line in (0, 1) else (1 if (record.get("plan") or {}).get("side") == "short" else 0)


def tl_type_ok(record, types):
    """The journal's Type row (sigTlPass): any picked type fits."""
    if not types:
        return True
    line, side, br = tl_line(record), (record.get("plan") or {}).get("side"), bool(record.get("broken"))
    want = {"support": (0, "long"), "resistance": (1, "short"), "spbr": (0, "short"), "rsbr": (1, "long")}
    return any((br if t == "br" else not br) if t in ("br", "touch") else (line, side) == want[t] for t in types)


def custom_wants(record, spec):
    """An added strategy's filters that need no prices: kind, level / line type, coin."""
    if record.get("kind") != spec["kind"]:
        return False
    if spec["kind"] == "fib" and record.get("level") not in spec["levels"]:
        return False
    if spec["kind"] == "trendline" and not tl_type_ok(record, spec["tl"]):
        return False
    if spec.get("dow") and alert_dow(record.get("sent_ts")) not in spec["dow"]:
        return False
    if spec.get("asset") == "crypto" and record.get("symbol") in config.COMMODITY_SYMBOLS:
        return False
    return not spec["coins"] or demo.coin(str(record.get("symbol", ""))) in spec["coins"]


def alert_dow(sent_ts):
    """The alert's weekday by its India date, as the journal's Weekday row (sigDowOf: the alert's IST date)."""
    try:
        return DOWS[datetime.fromtimestamp(int(float(sent_ts)), scanner.IST).weekday()]
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def grade_points(record, bias):
    """The journal's trendline Grade points (sigGradePts) without BTC's part: a break +1 / a touch -1, the alert's
    own stop under 1% -1 / 2% or wider +1. BTC's part is grade_of's."""
    plan = record.get("plan") or {}
    p = 1 if record.get("broken") else -1
    try:
        entry, sl = float(plan["entry"]), float(plan["sl"])
        pct = abs(entry - sl) / abs(entry) * 100
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        pct = None
    if pct is not None and math.isfinite(pct):
        p += -1 if pct < 1 else 1 if pct >= 2 else 0
    return p


def grade_of(points):
    return "A" if points >= 2 else "B" if points >= 0 else "C"


def custom_grade_ok(spec, record, bias):
    """The journal's Grade row: A = 2+ points, B = 0-1, C = below 0; BTC's trend +1 with the trade / -1 against
    (bull / bear only). BTC's trend unknown (candles down): passes only if every grade it could be is picked."""
    if not spec.get("grade"):
        return True
    side = (record.get("plan") or {}).get("side")
    p = grade_points(record, bias)
    if bias is None:
        return all(grade_of(p + d) in spec["grade"] for d in (-1, 0, 1))
    if bias in ("bull", "bear"):
        p += 1 if with_trend(bias, side) else -1
    return grade_of(p) in spec["grade"]


def custom_btc_ok(spec, side, bias):
    """The journal's BTC day row: any picked state fits (With / Against trend by the trade's side)."""
    if not spec["btc"]:
        return True
    against = "short" if side == "long" else "long"
    return any(bias == f if f in ("bull", "bear", "side") else with_trend(bias, side if f == "wtr" else against)
               for f in spec["btc"] if bias)


def btc_move_24h(ts):
    """The journal's BTC move (mvAt): the close of BTC's last 15m candle closed by ts against the same 24 hours
    before (a gap of up to an hour bridged), in %, or None. Bitunix 15m."""
    ts = int(ts)
    rows = demo.fetch_candles("BTCUSD", ts - DAY - 2 * 3600, ts, "15m")

    def close_at(t):
        last = (t // 900) * 900 - 900                       # the last candle closed by t
        done = [r for r in rows if last - 3 * 900 <= r[0] <= last and r[4]]
        return done[-1][4] if done else None
    p, q = close_at(ts), close_at(ts - DAY)
    return None if not p or not q else (p - q) / q * 100


def custom_mv_ok(spec, side, move):
    """The journal's BTC move row: with / against BTC's 24h move of 1.5%+, or flat; any picked fits."""
    if not spec["mv"]:
        return True
    if move is None:
        return False
    if abs(move) < MV_PCT:
        rel = "flat"
    else:
        rel = "with" if (move > 0) == (side == "long") else "against"
    return rel in spec["mv"]


def custom_daily_ok(spec, symbol, side, sent, now, history):
    """The journal's EMA, BTC volatility and ADX rows at an alert (daily_filters): (True, "", readings) = passes,
    (False, why, readings) = left out, (None, why, readings) = a daily candle it needs is not in yet (Bitunix down, or
    yesterday's not served in the first minutes after 00:00 UTC), so the filter cannot tell."""
    readings = {}
    for row, check in (("ema", daily_filters.check_ema), ("vol", daily_filters.check_volatility), ("adx", daily_filters.check_adx)):
        if not spec.get(row):
            continue
        of_btc = row == "vol" or (row == "ema" and daily_filters.parse_ema(spec["ema"])[1] == "btc")
        source = "BTCUSD" if of_btc else symbol
        name = demo.coin(source)
        try:
            candles = daily_filters.closed_by(history(source, now), sent)
        except Exception as error:  # noqa: BLE001 - Bitunix down: unknown, the filter does not pass
            print(f"coindcx live: {name} daily candles unavailable: {str(error)[:120]}")
            candles = []
        if not daily_filters.up_to_date(candles, sent):
            return None, f"{name} daily candles not in", readings
        ok, value, words = check(spec[row], side, candles, name)
        readings[row] = None if value is None else round(value, 3)
        if not ok:
            return False, words, readings
    return True, "", readings


def custom_capped(state, spec, sent):
    """The journal's Max trades: at most cap alerts of this strategy in any rolling window (by alert time)."""
    if not spec["cap"]:
        return False
    span = CAP_WINDOWS[spec["capWin"]]
    taken = [o for o in state["orders"].values() if o.get("custom_id") == spec["id"]
             and sent - span < int(o.get("sent_ts") or 0) <= sent]
    return len(taken) >= spec["cap"]


def custom_rules(spec):
    rules = {"target": spec["target"], "step": spec["step"], "gap": spec["gap"], "shift_at": spec["shAt"],
             "shift_to": spec["shTo"], "hold_days": spec["hold"], "risk": spec["risk"]}
    if spec.get("partQ"):
        rules.update(part_share=spec["partQ"] / 100, part_at=spec["partAt"])
    return rules


def tl_name(record):
    """A trendline alert's one Type of the journal's four (botLpType): support / resistance touch, SP / RS break."""
    short = (record.get("plan") or {}).get("side") == "short"
    return ("spbr" if short else "support") if tl_line(record) == 0 else ("resistance" if short else "rsbr")


def custom_phase(state, spec, record, order, now, history):
    """The strategy's Losing phase at an alert: (True, "", what the order keeps of it) = goes in, (False, why, None) = the
    phase leaves it out, (None, why, None) = a daily candle its filters need is not in yet."""
    lp = spec["lp"]
    if not lp:
        return True, "", None
    sent, done = order["sent_ts"], losing_phase.closed_trades(state["orders"].values(), spec["id"])
    clocks = state.setdefault("phases", {})
    clock = clocks[spec["id"]] = losing_phase.at(lp, clocks.get(spec["id"]) or {}, done, sent)
    on = clock["on"]
    if on:
        kind = record.get("level") if spec["kind"] == "fib" else tl_name(record)
        if lp["keep"] is not None and kind not in lp["keep"]:
            return False, f"losing phase ({on['why']}), it trades " + (" / ".join(lp["keep"]) or "nothing"), None
        for row, value in lp["tests"]:
            ok, why, _ = custom_daily_ok({row: value}, order["symbol"], order["side"], sent, now, history)
            if not ok:
                return ok, f"losing phase ({on['why']}), {why}", None
    own_stop = losing_phase.stop_rule_on(lp, clock, done, sent)
    return True, "", {"on": bool(on), "stop": own_stop, "why": on["why"] if on else ""} if on or own_stop else None


def custom_stop(order, daily, side):
    """The added strategy's SL from the alert's entry, or None."""
    spec, entry, s = order["spec"], order["plan_entry"], 1 if side == "long" else -1
    mode = spec["sl"]
    if mode == "alert":
        return order.get("alert_sl")
    if mode == "pct":
        return entry * (1 - s * spec["slPct"] / 100)
    if mode == "body":
        return body_stop(daily, order["sent_ts"], entry, side, spec["slGap"])
    if mode == "wick":
        return wick_stop(daily, order["sent_ts"], entry, side, spec["slGap"])
    return wick_body_stop(daily, order["sent_ts"], entry, side, spec["slGap"])


def read_settings(path=None, now=None):
    """The journal's settings: ({config name: value}, [why a value was not used], the file's "at").
    No file: ({}, [], None)."""
    path = path or SETTINGS_FILE
    now = int(time.time()) if now is None else int(now)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, [], None
    except OSError as error:
        return {}, [f"{path.name} unreadable ({error}): none used"], None
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as error:
        return {}, [f"{path.name} is not valid JSON ({error}): none used"], None
    if not isinstance(doc, dict) or not isinstance(doc.get("settings", {}), dict):
        return {}, [f"{path.name} has no settings: none used"], None
    at = doc.get("at") if isinstance(doc.get("at"), str) else None
    took, bad = {}, []
    for key, value in doc.get("settings", {}).items():
        try:
            got, why = setting_value(str(key), value, now)
        except Exception as error:  # noqa: BLE001 - one odd value must not stop the bot (it raised past run_tick)
            got, why = None, f"{key}: unreadable ({type(error).__name__})"
        if why:
            bad.append(why)
        else:
            took[key] = got
    # the exits of each setup together: a shift at or above what triggers it, or one past the first target,
    # is a typo the walk would act on at once - keep the bot's own exits for that setup
    for name, tgt, at_key, to_key in EXIT_GROUPS:
        if not any(k in took for k in (tgt, at_key, to_key)):
            continue
        get = lambda k: took.get(k, getattr(config, SETTINGS[k][0]))  # noqa: E731
        t, a, b = get(tgt), get(at_key), get(to_key)
        if a > 0 and not (b < a < t):
            bad.append(f"{name} exits: SL shift to +{b:g}R at +{a:g}R does not fit a {t:g}R target "
                       "(needs shift-to < shift-at < target): the bot's own kept")
            for k in (tgt, at_key, to_key):
                took.pop(k, None)
    return {SETTINGS[k][0]: v for k, v in took.items()}, bad, at


def apply_settings(state, now, path=None):
    """Put the journal's settings over config for this run and keep in the state what the bot runs with
    (state["config"], every setting by the journal's key) and what came from the file (state["settings"]).
    Returns {config name: old value} (the tests put them back)."""
    values, bad, at = read_settings(path, now)
    old = {name: getattr(config, name) for name in values}
    for name, value in values.items():
        setattr(config, name, value)
    names = {spec[0]: key for key, spec in SETTINGS.items()}
    # "own": the bot's value of each setting the file changes (config.py / the variables), for the journal's "was"
    record = {"at": at, "used": sorted(names[n] for n in values), "bad": bad,
              "own": {names[n]: fmt_value(old[n]) for n in values}}
    prev = state.get("settings") or {}
    if any(prev.get(k) != record[k] for k in ("at", "used", "bad")):
        if values or bad or prev:
            changed = [f"{names[n]} {fmt_setting(old[n], n)} → {fmt_setting(v, n)}" for n, v in values.items() if old[n] != v]
            note(state, f"⚙️ settings from the journal (saved {at}): "
                        + (", ".join(changed) if changed else "nothing different from the bot's own") if at or values
                 else "⚙️ no journal settings: the bot runs on its own config", now)
            if bad:
                note(state, "⚠️ journal settings NOT used: " + "; ".join(bad)[:600], now, "warn")
    if prev != record:
        state["settings"] = record
    snapshot = {key: fmt_value(getattr(config, spec[0])) for key, spec in SETTINGS.items()}
    if state.get("config") != snapshot:
        state["config"] = snapshot
    return old


def settings_lost(state, path=None):
    """Why the journal's settings cannot be read this tick, or "". Audit 2026-12-30: a settings file cut short, broken or
    gone put the bot on its own config, which has TL breaks, 1D fib and TL with BTC trend ON: strategies lakky had removed
    would have traded real money. No new trade goes in now until the file reads again; open trades are still managed."""
    path = path or SETTINGS_FILE
    values, bad, _ = read_settings(path)
    if not values and any(why.endswith("none used") for why in bad):
        return bad[0]
    if not path.exists() and (state.get("settings") or {}).get("at"):
        return f"{path.name} is gone: none used"
    return ""


def account_setup():
    """A second account never runs the bot's own strategies by default: only what its settings file names."""
    for name in ("COINDCX_LIVE_BREAKS", "COINDCX_LIVE_TOUCHES", "COINDCX_LIVE_FIB", "COINDCX_LIVE_TREND_TL"):
        setattr(config, name, False)


def account_off(state, now, path=None):
    """Why the second account may take no new trade this tick, or "". It trades only when its settings file says "on": true
    (the switch on the journal's Second account page; no file, or no "on" = off) and names a risk a trade. Keeps
    state["account"] = {"name", "on", "since", "why"}; since = when it was turned on: alerts sent before that are not traded.
    Off, its open trades are still managed."""
    path = path or SETTINGS_FILE
    was = state.get("account") or {}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        doc = {}
    except (OSError, ValueError):
        doc = None
    if not isinstance(doc, dict):       # not readable is not "off": settings_lost stops new trades, the switch stays as it was
        return f"{path.name} unreadable"
    on = doc.get("on") is True
    risk = (doc.get("settings") if isinstance(doc.get("settings"), dict) else {}).get("risk")
    why = "turned off" if not on else "no risk a trade set" if setting_value("risk", risk, now)[1] else ""
    since = was.get("since") if on and was.get("on") and was.get("since") else int(now) if on else None
    if was and bool(was.get("on")) != on:
        note(state, f"{ACCOUNT}: " + ("turned on, trades alerts from now on" if on else "turned off: no new trades, open ones go on"), now)
    state["account"] = {"name": ACCOUNT, "on": on, "since": since, "why": why}
    return why


def drop_waiting(state, ex, positions, open_orders, now):
    """The second account was turned off: its limit orders that have not filled at all are taken back, and alerts that wait for
    a candle are let go (a fill would be a new trade). An order counts as cancelled only on a later tick, when the exchange
    shows neither it nor a position: one that filled just as the cancel went out is managed, stop included."""
    open_ids = {o.get("id"): o for o in open_orders}
    for o in state["orders"].values():
        if o["status"] == "waiting":
            o.update(status="cancelled", exit_ts=int(now), reason="the account was turned off")
            continue
        if o["status"] != "pending" or float((positions.get(o["pair"]) or {}).get("active_pos") or 0) != 0:
            continue
        if o.get("exchange_id") in open_ids:
            if untouched(o, open_ids):
                try:
                    ex.cancel(o["exchange_id"])
                    o["off_cancel"] = int(now)
                except Exception as error:  # noqa: BLE001 - asked again next tick
                    print(f"coindcx live: {head_of(o)} order not cancelled yet: {str(error)[:120]}")
        elif o.get("off_cancel") and now - o["off_cancel"] >= config.LIVE_GONE_GRACE_SECONDS:
            o.update(status="cancelled", exit_ts=int(now), reason="the account was turned off")
            note(state, f"⏭️ **{head_of(o)}** order cancelled: {o['reason']}", now)


def note_wallet(state, ex, now):
    """state["wallet"] = {"at", "INR", "USD"} of the second account for the journal (lakky's own comes with the import).
    Written when it moved, else every half hour: each change is a commit."""
    try:
        got = getattr(ex, "dcx", ex).wallet()
    except Exception as error:  # noqa: BLE001 - only a number to look at
        print(f"coindcx live: wallet not read: {str(error)[:120]}")
        return
    was = state.get("wallet") or {}
    if got and ({k: v for k, v in was.items() if k != "at"} != got or now - int(was.get("at") or 0) >= 1800):
        state["wallet"] = dict(got, at=int(now))


def fmt_value(v):
    if isinstance(v, tuple) and v and isinstance(v[0], dict):
        return json.loads(json.dumps(v))        # lists all the way down, as the state file gives them back
    return list(v) if isinstance(v, tuple) else v


def fmt_setting(v, name=""):
    if name in ("COINDCX_LIVE_KILL_FROM", "COINDCX_LIVE_UP_FROM"):
        return f"{datetime.fromtimestamp(v, scanner.IST):%d %b %H:%M IST}" if v else "the start"
    if isinstance(v, tuple) and (not v or isinstance(v[0], dict)) and name == "COINDCX_LIVE_CUSTOM":
        return " + ".join(spec["name"] for spec in v) or "none"
    return "+".join(v) if isinstance(v, tuple) else ("on" if v is True else "off" if v is False else f"{v:g}"
                                                      if isinstance(v, (int, float)) else str(v))


# ---------------------------------------------------------------- the rules

LIQUIDATION_ROOM = 70.0     # leverage x stop % stays under this, so the stop is hit before liquidation


def wick_body_stop(daily, t0, entry, side, gap_pct=None):
    """His "Wick or body" SL: walking back from the newest daily candle closed before t0,
    the first wick (low for a buy, high for a sell) and the first body (open / close) at
    least gap_pct past the entry; the closer of the two. None when nothing is that far
    (300 candles back). daily = [[ts, o, h, l, c], ...]."""
    gap = config.COINDCX_LIVE_SL_GAP_PCT if gap_pct is None else gap_pct
    s = 1 if side == "long" else -1
    edge = entry * (1 - s * gap / 100)
    wick = body = None
    for c in reversed([c for c in daily if c[0] + DAY <= t0 and min(c[1:5]) > 0][-300:]):
        w = c[3] if s > 0 else c[2]
        b = min(c[1], c[4]) if s > 0 else max(c[1], c[4])
        if wick is None and ((w <= edge) if s > 0 else (w >= edge)):
            wick = w
        if body is None and ((b <= edge) if s > 0 else (b >= edge)):
            body = b
        if wick is not None and body is not None:
            break
    found = [x for x in (wick, body) if x is not None]
    if not found:
        return None
    return max(found) if s > 0 else min(found)


def wick_stop(daily, t0, entry, side, gap_pct):
    """The journal's "Wick" SL: the first daily wick (low for a buy, high for a sell) at least gap_pct past
    the entry, over the 300 candles closed before t0, or None."""
    s = 1 if side == "long" else -1
    edge = entry * (1 - s * gap_pct / 100)
    for c in reversed([c for c in daily if c[0] + DAY <= t0 and min(c[1:5]) > 0][-300:]):
        w = c[3] if s > 0 else c[2]
        if (w <= edge) if s > 0 else (w >= edge):
            return w
    return None


def body_stop(daily, t0, entry, side, gap_pct=None):
    """The journal's "Body" SL (v210, fib trades): walking back over the 300 daily candles closed
    before t0, the first body (open / close) at least gap_pct past the entry, or None."""
    gap = config.COINDCX_LIVE_FIB_SL_GAP_PCT if gap_pct is None else gap_pct
    s = 1 if side == "long" else -1
    edge = entry * (1 - s * gap / 100)
    for c in reversed([c for c in daily if c[0] + DAY <= t0 and min(c[1:5]) > 0][-300:]):
        b = min(c[1], c[4]) if s > 0 else max(c[1], c[4])
        if (b <= edge) if s > 0 else (b >= edge):
            return b
    return None


def wanted_kind(record):
    """A built-in setup's alert (builtin_wants) or one an added strategy wants (custom_wants)."""
    return builtin_wants(record) or any(custom_wants(record, spec) for spec in config.COINDCX_LIVE_CUSTOM)


BIAS_WORDS = {"bull": "bullish", "bear": "bearish", "side": "sideways"}


def btc_need(f, side):
    """One BTC day pick in words, for the trade's side: "bearish (with trend for a sell)"."""
    trend = {"long": "bull", "short": "bear"}.get(side)
    if f == "wtr":
        return f"{BIAS_WORDS.get(trend, trend)} (with trend for a {'sell' if side == 'short' else 'buy'})"
    if f == "atr":
        other = "bull" if trend == "bear" else "bear"
        return f"{BIAS_WORDS[other]} (against trend for a {'sell' if side == 'short' else 'buy'})"
    return BIAS_WORDS.get(f, f)


def builtin_why(record):
    """Why none of the bot's own setups takes an alert builtin_wants refuses, in words."""
    coin = demo.coin(str(record.get("symbol", "")))
    if record.get("kind") == "fib":
        if not config.COINDCX_LIVE_FIB:
            return "own setups: 1D fib is off"
        return f"own setups: 1D fib trades {'/'.join(config.COINDCX_LIVE_FIB_LEVELS)} only"
    if record.get("kind") == "trendline" and not record.get("broken"):
        parts = ["off-trend touches are off"]
        if not config.COINDCX_LIVE_TREND_TL:
            parts.append("TL with BTC trend is off")
        else:
            parts.append(f"{coin} is not one of TL with BTC trend's {len(config.COINDCX_LIVE_TREND_COINS)} coins")
        return "own setups: " + ", ".join(parts)
    return "own setups: not a 1D TL or fib alert"


def builtin_wants(record):
    """A 1D TL break, a touch (when touches or the with-trend setup are on), or a 1D fib at one of
    COINDCX_LIVE_FIB_LEVELS (when on)."""
    if record.get("kind") == "trendline":
        return (bool(record.get("broken")) or config.COINDCX_LIVE_TOUCHES
                or (config.COINDCX_LIVE_TREND_TL and record.get("symbol") in config.COINDCX_LIVE_TREND_COINS))
    if record.get("kind") == "fib":
        return config.COINDCX_LIVE_FIB and record.get("level") in config.COINDCX_LIVE_FIB_LEVELS
    return False


def eligible(record, state, now):
    if not isinstance(record, dict) or not isinstance(record.get("plan"), dict):
        return False
    try:
        sent = float(record["sent_ts"])
        entry = float(record["plan"]["entry"])          # a record with no usable entry used to crash the tick
        return (math.isfinite(sent) and math.isfinite(entry) and entry > 0
                and record.get("market") == "crypto" and wanted_kind(record)
                and str(record.get("tf", "")).lower() == "1d"
                and record.get("symbol") in config.CRYPTO_WATCHLIST
                and record["plan"].get("side") in ("long", "short")
                and bool(record.get("id")) and record["id"] not in state["orders"]
                and state["started_ts"] <= sent
                and (state.get("until_ts") is None or sent < state["until_ts"])
                and now - sent <= config.COINDCX_LIVE_MAX_ALERT_AGE)
    except (KeyError, TypeError, ValueError):
        return False


def step_round(value, step, up=False):
    if not step or step <= 0:
        return value
    n = value / step
    n = math.ceil(n - 1e-9) if up else math.floor(n + 1e-9)
    decimals = max(0, -int(math.floor(math.log10(step)))) if step < 1 else 0
    return round(n * step, decimals + 2)


def quantity(entry, sl, ins, risk=None, least_gap=0.0):
    """(qty, risk taken) or (0, reason). least_gap: the shortest stop distance the size is worked out from."""
    risk = config.COINDCX_LIVE_RISK if risk is None else risk
    cap = config.COINDCX_LIVE_MIN_ORDER_MAX_X
    per_unit = abs(entry - sl)
    step = float(ins.get("quantity_increment") or 0)
    least = float(ins.get("min_quantity") or 0)
    qty = step_round(risk / max(per_unit, least_gap), step)
    if least and qty < least:
        if least * per_unit <= cap * risk:
            qty = least
        else:
            return 0, f"min order {least:g} risks {least * per_unit:.2f} > {cap:g}x plan"
    if qty <= 0:
        return 0, "quantity rounds to 0"
    # The smallest order value, with MIN_NOTIONAL_SPARE to spare: CoinDCX checks it in INR on an INR-margined wallet,
    # at the price when the order lands. On 5 Dec 05:39 IST six TL break orders sized at ~6 USDT were refused
    # ("Minimum order value should be 636.0 INR"), as was the self-test's until it kept 20% spare.
    notional = float(ins.get("min_notional") or 0) * MIN_NOTIONAL_SPARE
    if notional and qty * entry < notional:
        qty = step_round(notional / entry, step, up=True)
        if qty * per_unit > cap * risk:
            return 0, f"min notional {notional:g} risks {qty * per_unit:.2f} > {cap:g}x plan"
    return qty, qty * per_unit


MIN_NOTIONAL_SPARE = 1.2


# ---------------------------------------------------------------- state

def new_state(now):
    return {"version": 1, "started_ts": int(now), "until_ts": int(now + config.COINDCX_LIVE_DAYS * DAY) if config.COINDCX_LIVE_DAYS > 0 else None,
            "orders": {}, "realized": 0.0, "events": []}


class StateUnreadable(RuntimeError):
    """The state file is there but cannot be read: never start over on top of it."""


def load_state(path=None):
    """The saved state, or None when there is no state file yet (the first tick).

    Weekly audit 2026-11-22: an unreadable file (cut short, a merge-conflict marker) used to
    read as "no state" - the bot started fresh and saved over it, forgetting every open
    trade: no trailing stop, the same coin traded twice, the loss so far (kill switch) at 0."""
    path = path or STATE_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as error:
        raise StateUnreadable(f"{path.name}: {error}") from error
    try:
        state = json.loads(text)
    except json.JSONDecodeError as error:
        raise StateUnreadable(f"{path.name} is not valid JSON ({error})") from error
    if not isinstance(state, dict) or not isinstance(state.get("orders"), dict):
        raise StateUnreadable(f"{path.name} has no orders")
    state.setdefault("events", [])
    state.setdefault("realized", 0.0)
    return state


def save_state(state, path=None):
    """Also to VICTUS_COINDCX_LIVE_STATE_COPY (a path outside the runner's folder) when that is set. Audit 2026-12-30: each run
    starts with an empty folder and the newest state GitHub has, so a run cut off right after an order (the server restarted
    mid-run on 12 and 25 Dec) forgot it: a position with no stop, taken for one opened by hand. coindcx-live.yml picks the
    copy up and removes it once GitHub has the state."""
    path = path or STATE_FILE
    text = json.dumps(state, indent=1, sort_keys=True)
    copy = os.getenv("VICTUS_COINDCX_LIVE_STATE_COPY", "")
    for target in (path, *([Path(copy)] if copy and path == STATE_FILE else [])):
        tmp = target.with_suffix(".tmp")
        try:
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, target)
        except OSError as error:
            if target == path:
                raise
            print(f"coindcx live: no copy of the state kept: {error}")


def note(state, text, now, kind="info"):
    """A line for Discord and the run log. kind: "entry" / "exit" (a trade opened / closed), "warn"
    (a failure that needs a look) or "info"; config.COINDCX_LIVE_DISCORD picks which kinds are posted."""
    print("coindcx live: " + text)
    state["events"].append({"ts": int(now), "text": text, "kind": kind})


DISCORD_KINDS = {"trades": {"entry", "exit"}, "warnings": {"entry", "exit", "warn"}}


def posted(event):
    """Whether an event goes to Discord (lakky, 2026-11-23: entries and exits only). Any mode not
    listed above posts everything; an event with no kind (before 23 Nov) counts as info."""
    kinds = DISCORD_KINDS.get(config.COINDCX_LIVE_DISCORD)
    return kinds is None or event.get("kind", "info") in kinds


def daily_candles(symbol, now, days=320):
    """Bitunix daily candles, bad rows dropped: a zero low used to make the wick stop 0 (weekly audit 2026-11-22)."""
    pair = bitunix_data.bitunix_pair(symbol)
    return scanner.clean_candles(bitunix_data.klines(pair, "1d", int(now - days * DAY), int(now)))


_HISTORY = {"now": None, "rows": {}}


def daily_history(symbol, now):
    """The long daily history the EMA, volatility and ADX rows read, once a tick for each coin (BTC's is read for
    every alert)."""
    if _HISTORY["now"] != int(now):
        _HISTORY.update(now=int(now), rows={})
    if symbol not in _HISTORY["rows"]:
        _HISTORY["rows"][symbol] = daily_candles(symbol, now, daily_filters.days_needed(config.COINDCX_LIVE_CUSTOM))
    return _HISTORY["rows"][symbol]


def last_price(symbol):
    return float(bitunix_data.last_price(bitunix_data.bitunix_pair(symbol)))


def btc_move_today(now):
    """BTC's % move from today's 00:00 UTC open to now (Bitunix 15m), or None."""
    day = int(now) - int(now) % DAY
    rows = demo.fetch_candles("BTCUSD", day, int(now), "15m")
    return (rows[-1][4] - rows[0][1]) / rows[0][1] * 100 if rows and rows[0][0] == day else None


def btc_move_at(ts):
    """The journal's BTC move at an alert: the close of BTC's last 15m candle closed by ts against
    its 00:00 UTC open (Bitunix 15m), in %, or None. In the first 15 minutes of a day it is 0."""
    ts = int(ts)
    day = ts - ts % DAY
    rows = [r for r in demo.fetch_candles("BTCUSD", day, ts, "15m") if r[0] >= day]
    if not rows or rows[0][0] != day or not rows[0][1]:
        return None
    done = [r for r in rows if r[0] + 900 <= ts]
    return (done[-1][4] - rows[0][1]) / rows[0][1] * 100 if done else 0.0


def head_of(o):
    """The trade's name in every line: "SUI TL BR SELL", "ETH FIB L2 BUY", "SOL TL TREND BUY", "ETH FIB L3 [Fib slot 2] BUY"."""
    what = f"FIB {o.get('level') or ''}".strip() if o.get("kind") == "fib" else ("TL BR" if o.get("broken") else "TL")
    if o.get("setup") == "trend":
        what += " TREND"
    if o.get("setup") == "custom":
        what += f" [{o.get('setup_name') or 'added'}]"
    return f"{demo.coin(o['symbol'])} {what} {'BUY' if o['side'] == 'long' else 'SELL'}"


def fib_rules():
    return {"target": config.COINDCX_LIVE_FIB_TARGET_R, "step": config.COINDCX_LIVE_FIB_TRAIL_STEP_R,
            "gap": config.COINDCX_LIVE_FIB_TRAIL_GAP_R, "shift_at": config.COINDCX_LIVE_FIB_SHIFT_AT_R,
            "shift_to": config.COINDCX_LIVE_FIB_SHIFT_TO_R, "hold_days": config.COINDCX_LIVE_FIB_HOLD_DAYS}


def tl_rules():
    """The exits of a TL trade that is not with-trend (breaks; touches when on): the demo's, or the journal's
    settings (2026-12-06). Kept on the order from 6 Dec, like fib and with-trend trades."""
    return {"target": config.COINDCX_LIVE_TL_TARGET_R, "step": config.COINDCX_LIVE_TL_TRAIL_STEP_R,
            "gap": config.COINDCX_LIVE_TL_TRAIL_GAP_R, "shift_at": config.COINDCX_LIVE_TL_SHIFT_AT_R,
            "shift_to": config.COINDCX_LIVE_TL_SHIFT_TO_R, "hold_days": 0}


def trend_rules():
    return {"target": config.COINDCX_LIVE_TREND_TARGET_R, "step": config.COINDCX_LIVE_TREND_TRAIL_STEP_R,
            "gap": config.COINDCX_LIVE_TREND_TRAIL_GAP_R, "shift_at": config.COINDCX_LIVE_TREND_SHIFT_AT_R,
            "shift_to": config.COINDCX_LIVE_TREND_SHIFT_TO_R, "hold_days": 0}


BIAS_EMA, BIAS_ATR, BIAS_SLOPE, BIAS_BAND, BIAS_WARM = 20, 14, 5, 0.75, 40


def btc_bias(daily, ts):
    """The journal's BTC day (mktTrend, v.217+) for the UTC day holding ts, read at its 00:00 UTC start from the
    daily candles closed by then: "bull" when the last close is >= 0.75 ATR14 above its EMA20 (seeded on the first
    close) and the EMA is above its value 5 days before, "bear" the mirror, else "side"; None with too few candles."""
    return btc_trend(daily, int(ts) - int(ts) % DAY, DAY)


def btc_trend(candles, ts, period):
    """btc_bias's calc (EMA20, ATR14, 5-candle slope, 0.75 ATR) on candles of `period` seconds closed by ts."""
    closed = [c for c in candles if c[0] + period <= ts and min(c[1:5]) > 0]
    if len(closed) < BIAS_WARM:
        return None
    a, ema, rows = 2 / (BIAS_EMA + 1), None, []
    for i, c in enumerate(closed):
        pc = closed[i - 1][4] if i else c[1]
        ema = c[4] if ema is None else c[4] * a + ema * (1 - a)
        rows.append((c[4], ema, max(c[2], pc) - min(c[3], pc)))
    close, e, _ = rows[-1]
    atr = sum(r[2] for r in rows[-BIAS_ATR:]) / BIAS_ATR
    if atr <= 0:
        return None
    dist, slope = (close - e) / atr, (e - rows[-1 - BIAS_SLOPE][1]) / atr
    return "bull" if dist >= BIAS_BAND and slope > 0 else "bear" if dist <= -BIAS_BAND and slope < 0 else "side"


def btc_4h_candles(now):
    """Bitunix BTC 4h candles of the last 30 days (closed ones only: Bitunix serves no forming candle)."""
    pair = bitunix_data.bitunix_pair("BTCUSD")
    return scanner.clean_candles(bitunix_data.klines(pair, "4h", int(now - 30 * DAY), int(now)))


def btc_trend_at(ts, now, daily=daily_candles, btc_4h=btc_4h_candles):
    """The with-trend setup's BTC trend at an alert: 4h candles closed by the alert (lakky, 2026-12-05, "go with
    4h"), or the BTC day (COINDCX_LIVE_TREND_TF "1d", the 4 Dec rule)."""
    if config.COINDCX_LIVE_TREND_TF == "4h":
        return btc_trend(btc_4h(now), int(ts), 4 * 3600)
    return btc_bias(daily("BTCUSD", now), ts)


def with_trend(bias, side):
    return (bias == "bull" and side == "long") or (bias == "bear" and side == "short")


def apply_best(order, ts):
    """demo.apply_best with the order's own exit rules (fib trades, v210), else the demo's (TL)."""
    rules = order.get("rules")
    if not rules:
        demo.apply_best({"unposted": []}, order, ts)
        return
    sink = {"unposted": []}
    first, best = rules["target"], order["best_r"]
    while rules["step"] > 0 and best >= order["tgt_r"] - 1e-9:
        demo.raise_stop(sink, order, max(first, order["tgt_r"] - rules["gap"]), "Trail TP", ts)
        order["tgt_r"] = round(order["tgt_r"] + rules["step"], 6)
    if rules["shift_at"] and rules["shift_at"] < first and best >= rules["shift_at"] - 1e-9:
        demo.raise_stop(sink, order, rules["shift_to"], "SL shift", ts)
    if rules.get("follow_at") and rules["follow_at"] < first and best >= rules["follow_at"] - 1e-9:
        demo.raise_stop(sink, order, best - rules["follow_gap"], "Trail SL", ts)      # the Losing phase's own stop


def minute_candles(symbol, start, end):
    return demo.fetch_candles(symbol, start, end, "1m")


# ---------------------------------------------------------------- the tick

def place(state, ex, record, now, daily=daily_candles, price_now=last_price, btc_move=btc_move_today, btc_at=btc_move_at,
          btc_4h=btc_4h_candles, btc_24h=btc_move_24h, history=daily_history):
    plan, symbol = record["plan"], record["symbol"]
    side = plan["side"]
    broken = bool(record.get("broken"))
    pair = venue_pair(symbol)
    order = {"id": record["id"], "symbol": symbol, "pair": pair, "side": side, "broken": broken,
             "sent_ts": int(float(record["sent_ts"])), "placed_ts": int(now), "status": "skipped"}
    fib = record.get("kind") == "fib"
    # Strategies added in the journal come first (lakky, 2026-12-11): the first one whose filters fit takes it.
    specs = [spec for spec in config.COINDCX_LIVE_CUSTOM if custom_wants(record, spec)]
    custom_why = []             # why each added strategy that wanted the alert passed it (for the skip reason)
    if specs:
        bias, moves, why, unknown = {}, {}, [], False
        for spec in specs:
            if unknown and can_wait(order, now):
                break                   # an earlier strategy could not be judged: it keeps its first pick
            if (spec["btc"] or spec.get("grade")) and spec["btcTf"] not in bias:
                try:
                    bias[spec["btcTf"]] = (btc_trend(btc_4h(now), order["sent_ts"], 4 * 3600) if spec["btcTf"] == "4h"
                                           else btc_bias(daily("BTCUSD", now), order["sent_ts"]))
                except Exception as error:  # noqa: BLE001 - BTC candles down: unknown, the filter does not pass
                    print(f"coindcx live: BTC {spec['btcTf']} trend unavailable: {str(error)[:120]}")
                    bias[spec["btcTf"]] = None
            if not custom_btc_ok(spec, side, bias.get(spec["btcTf"])):
                b = bias.get(spec["btcTf"])
                unknown = unknown or b is None
                order.update(btc_day=b, btc_tf=spec["btcTf"])
                why.append(f"{spec['name']}: BTC {spec['btcTf']} {BIAS_WORDS.get(b, 'unknown')}, it needs "
                           + " or ".join(btc_need(f, side) for f in spec["btc"]))
                continue
            if not custom_grade_ok(spec, record, bias.get(spec["btcTf"])):
                unknown = unknown or bias.get(spec["btcTf"]) is None
                why.append(f"{spec['name']}: grade")
                continue
            if spec["mv"] and "mv" not in moves:
                try:
                    moves["mv"] = btc_24h(order["sent_ts"])
                except Exception as error:  # noqa: BLE001 - BTC candles down: unknown, the filter does not pass
                    print(f"coindcx live: BTC 24h move unavailable: {str(error)[:120]}")
                    moves["mv"] = None
            if not custom_mv_ok(spec, side, moves.get("mv")):
                unknown = unknown or moves.get("mv") is None
                why.append(f"{spec['name']}: BTC move")
                continue
            ok, said, readings = custom_daily_ok(spec, symbol, side, order["sent_ts"], now, history)
            if not ok:
                unknown = unknown or ok is None
                why.append(f"{spec['name']}: {said}")
                continue
            if custom_capped(state, spec, order["sent_ts"]):
                why.append(f"{spec['name']}: max {spec['cap']} trades a {spec['capWin']}")
                continue
            ok, said, phase = custom_phase(state, spec, record, order, now, history)
            if not ok:
                unknown = unknown or ok is None
                why.append(f"{spec['name']}: {said}")
                continue
            if phase:
                order["phase"] = phase
            if spec["mv"]:
                order["btc_24h"] = None if moves.get("mv") is None else round(moves["mv"], 3)
            if readings:
                order["filters"] = readings         # what each row read, to hold against the journal's backtest
            return place_custom(state, ex, record, order, spec, bias.get(spec["btcTf"]), now, daily, price_now, btc_move)
        if unknown and can_wait(order, now):
            # Weekly audit 2026-12-13: BTC's candles were down (or too few), so an added strategy could not tell
            # whether it wanted the alert. It used to be skipped for good; it is asked again next tick instead.
            print(f"coindcx live: {demo.coin(symbol)} {record.get('kind')} waits: BTC or daily data unknown for "
                  + "; ".join(why) + ", asked again next tick")
            return None
        custom_why = why
        if not builtin_wants(record):
            order["reason"] = "not taken (" + "; ".join(why + [builtin_why(record)]) + ")"
            state["orders"][record["id"]] = order
            note(state, f"⏭️ {demo.coin(symbol)} {record.get('kind')} skipped: {order['reason']}", now)
            return order
    if fib:
        order.update(kind="fib", level=record.get("level"), plan_entry=float(plan["entry"]), rules=fib_rules())
    head = head_of(order)
    trend = None
    if not fib and config.COINDCX_LIVE_TREND_TL and symbol in config.COINDCX_LIVE_TREND_COINS:
        try:
            bias = btc_trend_at(order["sent_ts"], now, daily, btc_4h)
        except Exception as error:  # noqa: BLE001 - BTC candles down: read as unknown, below
            print(f"coindcx live: BTC trend unavailable for {head}: {str(error)[:120]}")
            bias = None
        if bias is None and not broken and not config.COINDCX_LIVE_TOUCHES and can_wait(order, now):
            # A touch is traded only with the trend, so an unknown trend (Bitunix down, too few candles) is
            # asked again next tick while the alert is fresh. It used to be skipped for good, and a fetch
            # error even turned a break into "alert unreadable" (weekly audit, 2026-12-06).
            print(f"coindcx live: {head} waits: BTC {config.COINDCX_LIVE_TREND_TF} trend unknown, asked again next tick")
            return None
        order["btc_day"], order["btc_tf"] = bias, config.COINDCX_LIVE_TREND_TF
        if with_trend(bias, side):
            trend = True
            order.update(setup="trend", plan_entry=float(plan["entry"]), rules=trend_rules())
            head = head_of(order)
    if broken and config.COINDCX_LIVE_BREAK_SL == "alert" and not trend:
        order["alert_sl"] = alert_sl(plan)
    if not fib and not trend:
        order["rules"] = tl_rules()
    state["orders"][record["id"]] = order
    own = None
    if broken and not trend and not config.COINDCX_LIVE_BREAKS:
        own = "TL breaks are off (journal settings)"
    elif not broken and not fib and not trend and not config.COINDCX_LIVE_TOUCHES:
        own = f"touch not with the BTC trend (BTC {order.get('btc_tf', '1d')} {order.get('btc_day') or 'unknown'})"
    if own:
        # Audit 2026-12-16: an added strategy that wanted the alert and passed it lost its reason here, so
        # HYPE's 16 Dec break read "TL breaks are off" though "Trendline slot 2" had passed it on BTC's trend.
        order["reason"] = ("not taken (" + "; ".join(custom_why + ["own setups: " + own]) + ")") if custom_why else own
        note(state, f"⏭️ {head} skipped: {order['reason']}", now)
        return order
    order["reason"] = blocked(state, order, now, btc_move)
    if order["reason"] is None:
        del order["reason"]
    if order.get("reason") is None and fib:
        move = btc_at(order["sent_ts"])
        if move is None or abs(move) >= config.COINDCX_LIVE_FIB_BTC_FLAT_PCT:
            order["reason"] = "BTC not flat at the alert" + ("" if move is None else f" ({move:+.2f}% since 05:30 IST)")
        else:
            order["btc_move"] = round(move, 3)
    if order.get("reason"):
        note(state, f"⏭️ {head} skipped: {order['reason']}", now)
        return order
    if fib or (trend and not broken):
        s = 1 if side == "long" else -1
        pct = config.COINDCX_LIVE_FIB_EARLY_PCT if fib else config.COINDCX_LIVE_TREND_EARLY_PCT
        early = order["plan_entry"] * (1 + s * pct / 100)
        return submit(state, ex, order, head, early, False, now, daily, price_now)
    line = None if broken or config.COINDCX_LIVE_TOUCH_ENTRY != "confirm_1h" else line_points(record)
    if line:
        # counts against no limit while it waits; the limits are checked when it confirms
        order.update(status="waiting", line=line, plan_entry=float(plan["entry"]),
                     checked_hour=-(-order["sent_ts"] // 3600) * 3600)
        note(state, f"⏳ {head} near the line {scanner.price_text(line_at(line, now))}: waiting for a 1h candle to hold it", now)
        return order
    return submit(state, ex, order, head, float(plan["entry"]), broken, now, daily, price_now)


WAIT_MARGIN_SECONDS = 900    # an alert waiting on BTC's candles is booked as skipped this long before it ages out


def can_wait(order, now):
    """An alert whose BTC data is unknown is asked again next tick, until it nears COINDCX_LIVE_MAX_ALERT_AGE:
    then it is booked (skipped, with the reason) so it is not dropped without a word."""
    return now - order["sent_ts"] < config.COINDCX_LIVE_MAX_ALERT_AGE - WAIT_MARGIN_SECONDS


def place_custom(state, ex, record, order, spec, bias, now, daily, price_now, btc_move):
    """An alert an added strategy takes: its own SL, early limit (touches, fibs; breaks go in at market) and exits."""
    plan, fib = record["plan"], spec["kind"] == "fib"
    order.update(setup="custom", custom_id=spec["id"], setup_name=spec["name"], spec=dict(spec, coins=()),
                 plan_entry=float(plan["entry"]), rules=custom_rules(spec))
    if order.get("phase"):
        order["rules"] = losing_phase.play(spec["lp"], order["rules"], order["phase"]["on"], order["phase"]["stop"])
    if fib:
        order.update(kind="fib", level=record.get("level"))
    if spec["btc"] or spec.get("grade"):
        order.update(btc_day=bias, btc_tf=spec["btcTf"])
    if spec.get("grade"):
        order["grade"] = grade_of(grade_points(record, bias) + (0 if bias not in ("bull", "bear") else
                                                               1 if with_trend(bias, order["side"]) else -1))
    if spec["sl"] == "alert":
        order["alert_sl"] = alert_sl(plan)
    head = head_of(order)
    state["orders"][record["id"]] = order
    order["reason"] = blocked(state, order, now, btc_move)
    if order["reason"]:
        note(state, f"⏭️ {head} skipped: {order['reason']}", now)
        return order
    del order["reason"]
    if order["broken"]:
        return submit(state, ex, order, head, order["plan_entry"], True, now, daily, price_now)
    s = 1 if order["side"] == "long" else -1
    return submit(state, ex, order, head, order["plan_entry"] * (1 + s * spec["early"] / 100), False, now, daily, price_now)


def setup_of(order):
    """Which of the bot's strategies an order belongs to: "trend" (TL with the BTC trend), "fib", "tl", or
    "custom" (added in the journal)."""
    if order.get("setup") == "custom":
        return "custom"
    return "trend" if order.get("setup") == "trend" else "fib" if order.get("kind") == "fib" else "tl"


def setup_risk(order):
    """USDT a trade of this strategy loses at its stop: its own risk from the journal, else COINDCX_LIVE_RISK."""
    if setup_of(order) == "custom":
        own = float((order.get("rules") or {}).get("risk") or 0)
        return own if own > 0 else config.COINDCX_LIVE_RISK
    own = {"trend": config.COINDCX_LIVE_TREND_RISK, "fib": config.COINDCX_LIVE_FIB_RISK,
           "tl": config.COINDCX_LIVE_TL_RISK}[setup_of(order)]
    return own if own > 0 else config.COINDCX_LIVE_RISK


RISK_MOST = SETTINGS["risk"][3]     # USDT: a stepped-up risk stops here too, as the setting does


def stepped(state):
    """(risk now, steps up, capital) under Step up risk: the journal's demoUpRisk on START + the money of the trades closed
    since FROM. Off, or a number missing: (COINDCX_LIVE_RISK, 0, None)."""
    base, mode = config.COINDCX_LIVE_RISK, config.COINDCX_LIVE_UP_MODE
    start, step, grow = config.COINDCX_LIVE_UP_START, config.COINDCX_LIVE_UP_STEP, config.COINDCX_LIVE_UP_GROW
    by_growth = mode in ("growadd", "growpct")
    if not (by_growth or mode in ("add", "pct")) or not (start > 0 and (grow >= 1 if by_growth else step > 0)):
        return base, 0, None
    capital = start + sum(o["pnl"] for o in state["orders"].values() if isinstance(o.get("pnl"), (int, float))
                          and o.get("exit_ts") and o["exit_ts"] >= (config.COINDCX_LIVE_UP_FROM or 0))
    if by_growth:       # each step is GROW % over the one before: 10,000, 12,500, 15,625 at 25%
        k = math.floor(math.log(capital / start) / math.log(1 + grow / 100) + 1e-9) if capital > start else 0
    else:
        k = max(0, math.floor((capital - start) / step + 1e-9))
    risk = base
    if k > 0:
        if mode in ("add", "growadd"):
            risk = base + k * config.COINDCX_LIVE_UP_ADD
        elif mode == "pct":
            risk = (start + k * step) * config.COINDCX_LIVE_UP_PCT / 100
        else:           # through the log, so no number of steps can overflow
            risk = base * math.exp(min(50.0, k * math.log(1 + config.COINDCX_LIVE_UP_RISE / 100)))
    return max(base, min(risk, RISK_MOST)), k, round(capital, 4)


def risk_now(state, order):
    """USDT this order may lose at its stop: its strategy's risk, up by the same share as the account's."""
    return min(setup_risk(order) * stepped(state)[0] / config.COINDCX_LIVE_RISK, max(RISK_MOST, setup_risk(order)))


def note_step(state, now):
    """The step as the journal shows it (state["step"]), and a line in the run log when the risk moves."""
    risk, k, capital = stepped(state)
    was, step = state.get("step"), None if capital is None else {"risk": round(risk, 4), "up": k, "capital": round(capital, 2)}
    if step != was:
        state["step"] = step
    if step and was and step["risk"] != was["risk"]:
        note(state, f"📶 risk a trade {was['risk']:g} → {step['risk']:g} USDT (capital {step['capital']:g})", now)


def alert_sl(plan):
    """The alert's own stop as a float, or None when the record has no usable one."""
    try:
        sl = float(plan.get("sl"))
    except (TypeError, ValueError):
        return None
    return sl if math.isfinite(sl) and sl > 0 else None


def rules_text():
    """The trading rules in one line: posted once whenever they change (22 Nov: breaks only)."""
    if config.COINDCX_LIVE_BREAKS:
        kinds = "1D TL breaks + touches" if config.COINDCX_LIVE_TOUCHES else "1D TL breaks only"
    else:
        kinds = "1D TL touches, breaks off" if config.COINDCX_LIVE_TOUCHES else "1D TL breaks off"
    sl = "alert's SL" if config.COINDCX_LIVE_BREAK_SL == "alert" else "wick/body SL"
    kill = []
    if config.COINDCX_LIVE_MAX_DRAWDOWN_R > 0:
        kill.append(f"{config.COINDCX_LIVE_MAX_DRAWDOWN_R:g}R from the best point")
    if config.COINDCX_LIVE_MAX_LOSS > 0:
        kill.append(f"{config.COINDCX_LIVE_MAX_LOSS:g} lost from the start")
    fib = (f"; 1D fib {'+'.join(config.COINDCX_LIVE_FIB_LEVELS)} when BTC flat, body {config.COINDCX_LIVE_FIB_SL_GAP_PCT:g}% SL, "
           f"{config.COINDCX_LIVE_FIB_TARGET_R:g}R + trail, {config.COINDCX_LIVE_FIB_HOLD_DAYS}d hold") if config.COINDCX_LIVE_FIB else ""
    trend = (f"; 1D TL with BTC trend, top {len(config.COINDCX_LIVE_TREND_COINS)}: touches "
             f"{config.COINDCX_LIVE_TREND_EARLY_PCT:g}% early + breaks, wick/body SL, {config.COINDCX_LIVE_TREND_TARGET_R:g}R + trail "
             f"{config.COINDCX_LIVE_TREND_TRAIL_STEP_R:g}R, SL shift +{config.COINDCX_LIVE_TREND_SHIFT_AT_R:g}R -> "
             f"+{config.COINDCX_LIVE_TREND_SHIFT_TO_R:g}R") if config.COINDCX_LIVE_TREND_TL else ""
    cap = (f"; at most {config.COINDCX_LIVE_MAX_SIDE_PER_DAY} new buys / sells a day"
           if config.COINDCX_LIVE_MAX_SIDE_PER_DAY > 0 else "")
    rate = [f"{n} per {label}" for n, label in ((config.COINDCX_LIVE_MAX_PER_HOUR, "hour"), (config.COINDCX_LIVE_MAX_PER_4H, "4 hours"),
                                                (config.COINDCX_LIVE_MAX_PER_DAY, "day")) if n > 0]
    cap += ("; at most " + ", ".join(rate) + " new trades") if rate else ""
    cap += (f"; no new trade within {config.COINDCX_LIVE_NEWS_MIN} min of CPI / PPI / FOMC"
            if config.COINDCX_LIVE_NEWS_MIN > 0 else "")
    added = ("; added: " + ", ".join(spec["name"] for spec in config.COINDCX_LIVE_CUSTOM)) if config.COINDCX_LIVE_CUSTOM else ""
    return f"{kinds}, {sl} on breaks, kill switch " + (" or ".join(kill) if kill else "off") + fib + trend + added + cap


def drawdown(state):
    """How far the realized P&L sits below its best point so far (the start counts as 0), in money:
    the path is the closed orders' pnl in exit order, the end point state["realized"]. After a restart
    (COINDCX_LIVE_KILL_FROM, the journal's "Restart kill switch") only trades closed since then count,
    from 0 at the restart."""
    since = config.COINDCX_LIVE_KILL_FROM or 0
    equity = peak = 0.0
    closed = [o for o in state["orders"].values()
              if isinstance(o.get("pnl"), (int, float)) and o.get("exit_ts") and o["exit_ts"] >= since]
    for o in sorted(closed, key=lambda o: o["exit_ts"]):
        equity += o["pnl"]
        peak = max(peak, equity)
    if since:
        return round(peak - equity, 4)
    return round(max(peak, state["realized"]) - state["realized"], 4)


def break_stop(order, entry, side):
    """(stop, reason to skip) for a break with the alert's SL. Price already past that stop: the break
    has failed, no trade (the replay drops those too). Closer than COINDCX_LIVE_SL_GAP_PCT (1 break in
    500 in the replay; a stop that close is mostly fees) or no alert SL: (None, None), and the caller
    uses the wick-or-body rule."""
    sl = order.get("alert_sl")
    if sl is None:
        return None, None
    gap = (1 if side == "long" else -1) * (entry - sl) / entry * 100
    if gap <= 0:
        return None, "price already past the alert's stop"
    return (sl, None) if gap >= config.COINDCX_LIVE_SL_GAP_PCT else (None, None)


def note_kill(state):
    """The kill switch as the journal shows it: how far the closed trades sit under their best point, the limit
    (0 = off) and the restart time, in money. Changes only when a trade closes or a setting moves."""
    limit = config.COINDCX_LIVE_MAX_DRAWDOWN_R * stepped(state)[0] if config.COINDCX_LIVE_MAX_DRAWDOWN_R > 0 else 0
    kill = {"down": round(drawdown(state), 2), "limit": round(limit, 2), "from": int(config.COINDCX_LIVE_KILL_FROM or 0)}
    kill["tripped"] = bool(limit) and kill["down"] >= limit - 1e-9
    if state.get("kill") != kill:
        state["kill"] = kill
    return kill


def blocked(state, order, now, btc_move=btc_move_today):
    """Why a new order may not go in now, or None."""
    active = [o for o in state["orders"].values() if (o["status"] in ACTIVE or o.get("unsure")) and o is not order]
    dd = drawdown(state)
    risk = stepped(state)[0]
    if config.COINDCX_LIVE_MAX_DRAWDOWN_R > 0 and dd >= config.COINDCX_LIVE_MAX_DRAWDOWN_R * risk - 1e-9:
        return (f"kill switch: {dd:.2f} down from the best point "
                f"(limit {config.COINDCX_LIVE_MAX_DRAWDOWN_R:g}R = {config.COINDCX_LIVE_MAX_DRAWDOWN_R * risk:g})")
    if config.COINDCX_LIVE_MAX_LOSS > 0 and state["realized"] <= -config.COINDCX_LIVE_MAX_LOSS:
        return f"kill switch: loss so far {state['realized']:.2f}"
    if config.COINDCX_LIVE_MAX_OPEN > 0 and len(active) >= config.COINDCX_LIVE_MAX_OPEN:
        return f"{len(active)} trades already active"
    if any(o["symbol"] == order["symbol"] for o in active):
        return "this coin already has a bot trade"
    cap = config.COINDCX_LIVE_MAX_SIDE_PER_DAY
    if cap > 0:
        today = int(now) // DAY
        sent = [o for o in state["orders"].values() if o is not order and o.get("exchange_id")
                and o.get("side") == order["side"] and int(o.get("placed_ts") or 0) // DAY == today]
        if len(sent) >= cap:
            return f"{len(sent)} new {'buys' if order['side'] == 'long' else 'sells'} already today (limit {cap} a day)"
    for cap, span, label in ((config.COINDCX_LIVE_MAX_PER_HOUR, 3600, "hour"), (config.COINDCX_LIVE_MAX_PER_4H, 4 * 3600, "4 hours"),
                              (config.COINDCX_LIVE_MAX_PER_DAY, DAY, "24 hours")):
        if cap > 0:
            sent = [o for o in state["orders"].values() if o is not order and o.get("exchange_id")
                    and now - span < int(o.get("placed_ts") or 0) <= now]
            if len(sent) >= cap:
                return f"{len(sent)} new trades in the last {label} already (limit {cap})"
    if config.COINDCX_LIVE_NEWS_MIN > 0 and news_calendar.near_news(now, config.COINDCX_LIVE_NEWS_MIN):
        gap = news_calendar.minutes_to_news(now)
        return f"news: {gap:.0f} min from a CPI / PPI / FOMC release (limit {config.COINDCX_LIVE_NEWS_MIN} min)"
    if config.COINDCX_LIVE_BTC_FILTER == "so_far":
        move = btc_move(now)
        if move is None or abs(move) > 1.5:
            return "BTC not sideways today" + ("" if move is None else f" ({move:+.2f}% since 05:30 IST)")
    return None


class AccountUnread(RuntimeError):
    """The account could not be read right before an order: nothing was sent."""


# CoinDCX keeps one position a coin, so an order on a coin its list leaves out joins what is held there: the bot's stop then
# covers all of it and its exit closes all of it (2026-12-30, lakky: "Yes, fix it"). So the size a coin was last shown with is
# kept, and the exchange's fills since then say whether it closed.

HELD_SECONDS = DAY      # a coin not shown for this long counts as flat, whatever the fills say
LOOK_SECONDS = 60       # a tick's clock is set this long, at most, before it reads the positions
FILLS_WAIT_SECONDS = 3600   # with the fills not readable for this long the position list is believed


def note_held(state, positions, now):
    """Keep what the exchange shows as held: {pair: [size, a time it had that size, last shown]}. A row that is missing or
    empty changes nothing: still_held() asks the fills. With the size unchanged it is written every half hour only (each
    change of the state is a commit), and that time stays half an hour behind, so a list that is slow to drop a closed
    position does not pass for one opened after the close."""
    held = state.setdefault("held", {})
    for pair, pos in positions.items():
        try:
            size = float(pos.get("active_pos") or 0)
        except (AttributeError, TypeError, ValueError):
            continue
        was = held.get(pair)
        if size and was and was[0] == size:
            if now - was[2] >= OUTSIDE_WAIT_SECONDS:
                held[pair] = [size, was[2], int(now)]
        elif size:
            held[pair] = [size, int(now), int(now)]
    for pair in [p for p, was in held.items() if now - was[2] > HELD_SECONDS]:
        del held[pair]


def still_held(state, venue, pair, now):
    """The size held, by the exchange's own fills, on a coin its position list shows nothing on: the size it was last shown
    with and every fill since. A coin not shown in the last day: the fills of the last half hour (opened by hand a moment
    ago, and the list is behind). A fill in the first minute may be in that size already: it is counted both ways, and flat
    either way is flat. AccountUnread when a coin that was shown cannot be checked."""
    was = (state.get("held") or {}).get(pair)
    size, since = (was[0], was[1]) if was else (0.0, int(now) - OUTSIDE_WAIT_SECONDS)
    if not hasattr(venue, "fills"):
        return 0.0
    try:
        fills = venue.fills(since, int(now) + FILL_SLACK_SECONDS)
    except Exception as error:  # noqa: BLE001
        first, last = state.get("fills_down") or (now, now)
        first = int(first if now - last < OUTSIDE_WAIT_SECONDS else now)
        state["fills_down"] = [first, int(now)]
        if was and now - first < FILLS_WAIT_SECONDS:
            raise AccountUnread(f"held when last shown, fills not read: {str(error)[:120]}") from error
        print(f"coindcx live: {pair} fills unavailable, going by the position list: {str(error)[:120]}")
        return 0.0
    state.pop("fills_down", None)
    fills = sorted((f for f in fills if f["pair"] == pair and f["ts"] >= since), key=lambda f: f["ts"])
    moves = [f["qty"] if f["side"] == "buy" else -f["qty"] for f in fills]
    left = [size + sum(moves)]
    for f, move in zip(fills, moves):
        if f["ts"] < since + LOOK_SECONDS:
            left.append(left[-1] - move)
    dust = (abs(size) + sum(abs(m) for m in moves)) * 1e-6
    return 0.0 if any(abs(x) <= dust for x in left) else left[0]


def position_of(state, ex, pair, now):
    """The position held on `pair` right now, or None. AccountUnread when the exchange does not say, or says two things."""
    venue = ex.venue(pair) if isinstance(ex, Router) else ex
    try:
        pos = venue.positions().get(pair)
    except Exception as error:  # noqa: BLE001
        raise AccountUnread(f"positions not read: {str(error)[:120]}") from error
    if pos and float(pos.get("active_pos") or 0) != 0:
        return pos
    left = still_held(state, venue, pair, now)
    if left:
        raise AccountUnread(f"the position list shows nothing on this coin, but by its fills {left:g} is still held")
    return None


UNSURE_SECONDS = 1800       # an order that got no answer is looked for on the exchange this long


def no_answer(error):
    """Whether an order may have gone in although it raised: a timeout, a dropped connection, a server error."""
    return isinstance(error, requests.RequestException) or bool(re.search(r"HTTP 5\d\d", str(error)))


SENT_KEYS = ("unsure", "entry", "tick", "sl", "qty", "risk", "leverage", "stop_pct", "best_r", "stop_r", "tgt_r", "checked_until")


def not_sent(order):
    """The exchange does not have this order: drop what was filled in before it went out."""
    for key in SENT_KEYS:
        order.pop(key, None)


def find_unsure(state, positions, open_orders, now):
    """Orders that went out with no answer (audit 2026-12-29): one that did go in sat on the exchange with no stop
    and no bot watching it. Its coin had no position when it was sent, so one there now on its side and of at
    most its size, or a working order just like it, is this order: manage() takes it from there."""
    for o in state["orders"].values():
        if o.get("status") != "error" or not o.get("unsure"):
            continue
        sign, qty = 1 if o["side"] == "long" else -1, float(o["qty"])
        size = float((positions.get(o["pair"]) or {}).get("active_pos") or 0) * sign
        same = next((x for x in open_orders if x.get("id") and x.get("pair") == o["pair"]
                     and x.get("side") == ("buy" if sign > 0 else "sell")
                     and abs(float(x.get("total_quantity") or 0) - qty) <= qty * 1e-6), None)
        if same or 0 < size <= qty * 1.0001:
            o.update(status="pending", exchange_id=same["id"] if same else "found")
            o.pop("unsure"), o.pop("reason", None)
            note(state, f"🔎 {head_of(o)} order found on the exchange after no answer: the bot manages it", now, "warn")
        elif now - o["placed_ts"] > UNSURE_SECONDS:
            not_sent(o)


SAVE = None     # run_tick: saves the state, so an order is on file before it goes out


def submit(state, ex, order, head, entry, market, now, daily=daily_candles, price_now=last_price):
    """Size and send one order: a market order at the price now, or a limit at `entry`."""
    symbol, side, pair, broken = order["symbol"], order["side"], order["pair"], market
    sending = False
    try:
        entry = price_now(symbol) if market else entry
        custom = order.get("setup") == "custom"
        sl, why = break_stop(order, entry, side) if order.get("broken") and not custom else (None, None)
        if why:
            order.update(status="skipped", reason=why)
            note(state, f"⏭️ {head} skipped: {why}", now)
            return order
        if custom:
            from_candles = order["spec"]["sl"] in ("near", "body", "wick")
            rows = daily(symbol, now) if from_candles else []
            if from_candles and can_wait(order, now) and not daily_filters.up_to_date(
                    daily_filters.closed_by(rows, order["sent_ts"]), order["sent_ts"]):
                raise AccountUnread("yesterday's daily candle is not in yet, the stop is set from it")
            sl = custom_stop(order, rows, side)
            if sl is None or (1 if side == "long" else -1) * (order["plan_entry"] - sl) <= 0:
                order.update(status="skipped", reason=f"no {order['spec']['sl']} SL past the entry")
                note(state, f"⏭️ {head} skipped: {order['reason']}", now)
                return order
            if (1 if side == "long" else -1) * (price_now(symbol) - sl) <= 0:
                order.update(status="skipped", reason="price already past the stop")
                note(state, f"⏭️ {head} skipped: {order['reason']}", now)
                return order
        elif order.get("kind") == "fib":
            sl = body_stop(daily(symbol, now), order["sent_ts"], order["plan_entry"], side)
            if sl is None:
                order.update(status="skipped", reason=f"no body {config.COINDCX_LIVE_FIB_SL_GAP_PCT:g}% past entry")
                note(state, f"⏭️ {head} skipped: {order['reason']}", now)
                return order
            if (1 if side == "long" else -1) * (price_now(symbol) - sl) <= 0:
                order.update(status="skipped", reason="price already past the stop")
                note(state, f"⏭️ {head} skipped: {order['reason']}", now)
                return order
        if order.get("setup") == "trend" and not order.get("broken"):
            # with-trend touch: the journal's SL is set from the alert's own entry, not the early limit
            sl = wick_body_stop(daily(symbol, now), order["sent_ts"], order["plan_entry"], side)
            if sl is not None and (1 if side == "long" else -1) * (price_now(symbol) - sl) <= 0:
                order.update(status="skipped", reason="price already past the stop")
                note(state, f"⏭️ {head} skipped: {order['reason']}", now)
                return order
        if sl is None:
            sl = wick_body_stop(daily(symbol, now), int(now) if order.get("line") else order["sent_ts"], entry, side)
        if sl is None:
            order.update(status="skipped", reason=f"no wick or body {config.COINDCX_LIVE_SL_GAP_PCT:g}% past entry")
            note(state, f"⏭️ {head} skipped: {order['reason']}", now)
            return order
        ins = ex.instrument(pair)
        # Audit 2026-12-30: an added strategy's stop is set from the alert's price, but a break goes in at the price now. With
        # that price just short of the stop, the size went up without end (0.05% left of a 3% stop: 60 times the usual position).
        # The size is worked out from at least COINDCX_LIVE_SL_GAP_PCT, or the planned distance when that is shorter.
        floor = min(abs(order["plan_entry"] - sl), entry * config.COINDCX_LIVE_SL_GAP_PCT / 100) if custom else 0.0
        qty, risk = quantity(entry, sl, ins, risk_now(state, order), floor)
        if not qty:
            order.update(status="skipped", reason=risk)
            note(state, f"⏭️ {head} skipped: {risk}", now)
            return order
        lev = min(config.COINDCX_LIVE_MAX_LEVERAGE, float(ins.get("max_leverage_long" if side == "long" else "max_leverage_short")
                                                           or ins.get("max_leverage") or config.COINDCX_LIVE_MAX_LEVERAGE))
        # liquidation must sit past the stop: at 20x a position is liquidated ~4.5% away, and both
        # HYPE trades of 14-15 Nov (stops 14% and 8% away) were closed by liquidation, not the stop
        lev = max(1, min(lev, int(LIQUIDATION_ROOM / (abs(entry - sl) / entry * 100))))
        tick_size = float(ins.get("price_increment") or 0)
        # a fib's early limit rounds toward the early side (up for a buy), so the step never takes it back
        early = order.get("kind") == "fib" or (order.get("setup") in ("trend", "custom") and not broken)
        price = step_round(entry, tick_size, up=early and side == "long") if tick_size else entry
        # Audit 2026-12-29: CoinDCX keeps one position a coin, so an order on top of one opened by hand merged with
        # it: the bot's stop then covered all of it and its exit closed all of it.
        if position_of(state, ex, pair, now):
            order.update(status="skipped", reason="this coin already has a position the bot did not open")
            note(state, f"⏭️ {head} skipped: {order['reason']}", now)
            return order
        stop_pct = abs(price - sl) / price * 100        # from the price sent (on the step), not the unrounded one
        order.update(status="error", unsure=True, reason="order sent, no answer yet", placed_ts=int(now),
                     entry=price, tick=tick_size, sl=sl, qty=qty, risk=round(risk, 4),
                     leverage=int(lev), stop_pct=stop_pct, best_r=0.0, stop_r=None,
                     tgt_r=order["rules"]["target"] if order.get("rules") else config.COINDCX_DEMO_TARGET_R,
                     checked_until=int(now) // 60 * 60)
        if SAVE:
            SAVE(state)
        sending = True
        got = ex.create_order(pair, "buy" if side == "long" else "sell",
                              "market_order" if broken else "limit_order", qty, int(lev), None if broken else price)
    except AccountUnread as error:
        if not order.get("line") and can_wait(order, now):
            state["orders"].pop(order["id"], None)
            print(f"coindcx live: {head} waits: {error}, asked again next tick")
            return None
        order.update(status="error", reason=str(error)[:200])
        note(state, f"⚠️ {head} order not sent: {order['reason']}", now, "warn")
        return order
    except Exception as error:  # noqa: BLE001 - one alert must not stop the rest
        if sending and no_answer(error):
            # Weekly audit 2026-11-22: the order went out and no answer came back (timeout, dropped
            # connection), so it may be on the book. It used to be sent to CoinDCX as well when Delta
            # timed out: two positions, the Delta one with no stop and no bot watching it.
            venue = "Delta" if pair.startswith(delta_live.PREFIX) else "CoinDCX"
            order.update(status="error", reason=f"no answer to the order ({str(error)[:120]}): check {venue}")
            note(state, f"⚠️ {head} order UNCONFIRMED: {order['reason']}", now, "warn")
            return order
        if not sending and not order.get("line") and can_wait(order, now):
            # Audit 2026-12-30: Bitunix or CoinDCX not answering for one tick lost the alert for good
            state["orders"].pop(order["id"], None)
            print(f"coindcx live: {head} waits: {str(error)[:120]}, asked again next tick")
            return None
        not_sent(order)
        if pair.startswith(delta_live.PREFIX):
            # Delta refused (e.g. too little margin in the Delta wallet): the trade goes to CoinDCX instead
            order["pair"] = demo.coindcx_pair(symbol)
            note(state, f"↪️ {head} Delta refused ({str(error)[:120]}), sent to CoinDCX", now)
            return submit(state, ex, order, head, entry, market, now, daily=daily, price_now=price_now)
        order.update(status="error", reason=str(error)[:200])
        note(state, f"⚠️ {head} order FAILED: {order['reason']}", now, "warn")
        return order
    if not isinstance(got, dict) or not got.get("id"):
        # an order with no id would read as "gone" next tick while it may sit on the book
        order.update(status="error", reason=f"no order id returned ({str(got)[:120]}): check CoinDCX")
        note(state, f"⚠️ {head} order UNCONFIRMED: {order['reason']}", now, "warn")
        return order
    order.pop("unsure"), order.pop("reason")
    order.update(status="pending", exchange_id=got.get("id"))
    if SAVE:
        SAVE(state)
    p = scanner.price_text
    note(state, f"📤 {head} order sent · {'market' if broken else 'limit ' + p(price)} · qty {qty:g} · SL {p(sl)} ({stop_pct:.2f}%) · "
                f"risk {risk:.2f} USDT · {int(lev)}x", now)
    return order


def venue(o):
    return "Delta" if str(o.get("pair", "")).startswith(delta_live.PREFIX) else "CoinDCX"


def entry_line(o, head):
    """The Discord line for a trade that opened (lakky, 2026-11-23: entries and exits only)."""
    p = scanner.price_text
    return (f"{'🟢' if o['side'] == 'long' else '🔴'} **{head}** ENTRY {p(o['fill_price'])} · SL {p(o['sl'])} "
            f"({float(o.get('stop_pct') or 0):.2f}%) · qty {float(o.get('qty') or 0):g} · "
            f"risk {float(o.get('risk') or 0):.2f} USDT · {int(o.get('leverage') or 0)}x · {venue(o)}")


def exit_line(o, head, realized):
    """The Discord line for a trade that closed: why, about where, R and USDT, running total."""
    p = scanner.price_text
    price = o.get("exit_price") or o.get("stop_sent")
    at = f" ≈ {p(price)}" if price else ""
    return (f"{'✅' if o['r'] > 0 else '🛑'} **{head}** EXIT {o['exit_why']}{at} · {o['r']:+.2f}R "
            f"({o['pnl']:+.2f} USDT) · total {realized:+.2f}")


def line_points(record):
    """[t1, y1, t2, y2] of a touch record's line (its `from` / `to`: price, "YYYY-MM-DD HH:MM" IST), or None."""
    try:
        out = []
        for price, stamp in (record["from"], record["to"]):
            out += [int(datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=scanner.IST).timestamp()), float(price)]
        return out if out[2] > out[0] and out[1] > 0 and out[3] > 0 else None
    except (KeyError, TypeError, ValueError):
        return None


def line_at(line, ts):
    t1, y1, t2, y2 = line
    return y1 + (y2 - y1) * (ts - t1) / (t2 - t1)


def hour_candles(symbol, start, end):
    return demo.fetch_candles(symbol, start, end, "1h")


CONFIRM_FRESH_SECONDS = 15 * 60     # a confirming candle seen later than this is not chased


def confirm_waiting(state, ex, now, hourly=hour_candles, daily=daily_candles, price_now=last_price, btc_move=btc_move_today):
    """Touch alerts waiting for their 1h candle (research/tl_lower_tf_entry_backtest.py, "confirm 1h, SL day":
    Jan 2025 - Nov 2026 touches -0.21R -> 0.00R a trade, Sep 1 - now -0.30R -> -0.19R)."""
    p = scanner.price_text
    for o in [o for o in state["orders"].values() if o["status"] == "waiting"]:
        head = f"{demo.coin(o['symbol'])} TL {'BUY' if o['side'] == 'long' else 'SELL'}"
        sign = 1 if o["side"] == "long" else -1
        try:
            if not config.COINDCX_LIVE_TOUCHES:
                o.update(status="cancelled", exit_ts=int(now), reason="touch trades are off (breaks only since 22 Nov)")
                note(state, f"⏭️ {head} wait called off: {o['reason']}", now)
                continue
            if now >= o["sent_ts"] + config.COINDCX_DEMO_FILL_DAYS * DAY:
                o.update(status="cancelled", exit_ts=int(now), reason=f"no 1h confirm in {config.COINDCX_DEMO_FILL_DAYS} days")
                note(state, f"⌛ {head} wait over: {o['reason']}", now)
                continue
            for c in hourly(o["symbol"], o["checked_hour"], now):
                end = int(c[0]) + 3600
                if c[0] < o["checked_hour"] or end > now:
                    continue
                o["checked_hour"] = end
                touched = sign * (line_at(o["line"], c[0]) - (c[3] if sign > 0 else c[2])) >= 0
                held = sign * (c[4] - line_at(o["line"], end)) > 0
                if touched and held:
                    if now - end > CONFIRM_FRESH_SECONDS:
                        o.update(status="cancelled", exit_ts=int(now), reason="1h confirm candle seen too late")
                        note(state, f"⏭️ {head} skipped: {o['reason']}", now)
                        break
                    why = blocked(state, o, now, btc_move)
                    if why:
                        o.update(status="skipped", reason=why)
                        note(state, f"⏭️ {head} confirmed but skipped: {why}", now)
                        break
                    note(state, f"🕐 {head} 1h candle held the line {p(line_at(o['line'], end))} (close {p(c[4])})", now)
                    submit(state, ex, o, head, o["plan_entry"], True, now, daily, price_now)
                    break
                day_open = end - DAY
                if end % DAY == 0 and sign * (c[4] - line_at(o["line"], day_open)) < 0:
                    o.update(status="cancelled", exit_ts=int(now), reason="daily close through the line")
                    note(state, f"⏭️ {head} wait over: {o['reason']}", now)
                    break
        except Exception as error:  # noqa: BLE001 - one coin's candles must not stop the rest
            print(f"coindcx live: {head} confirm check failed: {str(error)[:160]}")


def ensure_tick(ex, order):
    """The instrument's price step on the order (orders placed before 16 Nov have none, and an
    unrounded stop is refused by CoinDCX)."""
    if not order.get("tick"):
        order["tick"] = float(ex.instrument(order["pair"]).get("price_increment") or 0)


def stop_level(order):
    """The stop to send: on the instrument's price step, rounded away from price (a price
    off the step is refused by CoinDCX; until 16 Nov the first stop was sent unrounded)."""
    return step_round(demo.stop_price(order), order.get("tick") or 0, up=order["side"] == "short")


def rebase_on_fill(order, fill):
    """Count R from the price actually filled (a market break order fills off the alert's
    price): entry, stop % and risk follow the fill when it is on the right side of the stop."""
    sign = 1 if order["side"] == "long" else -1
    if not fill or sign * (fill - order["sl"]) <= 0 or abs(fill - order["entry"]) < 1e-12:
        return
    order.update(plan_entry=order["entry"], entry=fill, stop_pct=abs(fill - order["sl"]) / fill * 100,
                 risk=round(order["qty"] * abs(fill - order["sl"]), 4))


def round_trip(ex, order, now):
    """(fill time, average fill price, closing price or None) when the exchange's fills show a working limit
    order filled since it was placed - and, as its position is gone, closed again between two ticks. None
    when no fill covers at least half its size (cancelled, or fills unavailable)."""
    if not hasattr(ex, "fills") or not order.get("qty"):
        return None
    start = int(order.get("placed_ts") or now) - 120
    try:
        fills = ex.fills(start, int(now))
    except Exception as error:  # noqa: BLE001 - booked as "order gone", as before
        print(f"coindcx live: {head_of(order)} gone, fills unavailable: {str(error)[:120]}")
        return None
    side = "buy" if order["side"] == "long" else "sell"
    want, got, value, first = float(order["qty"]), 0.0, 0.0, None
    for f in sorted((f for f in fills if f["pair"] == order["pair"] and f["side"] == side and start <= f["ts"] <= now),
                    key=lambda f: f["ts"]):
        first = f["ts"] if first is None else first
        got, value = got + f["qty"], value + f["qty"] * f["price"]
        if got >= want * 0.999:
            break
    if got < want * 0.5:
        return None
    return int(first), round(value / got, 10), closing_price(dict(order, fill_ts=first), fills, int(now))


def seen_gone(order, now):
    """True once an order / position has been missing for LIVE_GONE_GRACE_SECONDS: a fill that the
    exchange's position list has not caught up with yet is not booked as closed."""
    since = order.setdefault("gone_since", int(now))
    return now - since >= config.LIVE_GONE_GRACE_SECONDS


EXIT_RETRY_SECONDS = 300     # a market exit is sent again only if the position is still there after this
OUTSIDE_WAIT_SECONDS = 1800  # no 1m prices for a gone trade this long: booked at its stop, as before 6 Dec


FILL_SLACK_SECONDS = 900      # a closing fill counts up to this long after the bot booked the trade
REBOOK_EVERY_SECONDS = 1800   # trades whose closing fill was not found are asked again this often
REBOOK_TRIES = 5


def closing_price(order, fills, until):
    """The price the exchange closed this trade at: the average of the closing-side fills of its pair from
    its fill to `until`, oldest first, up to its size. None when they cover less than half of it.
    After a Partial: the price the rest closed at. The first fills are the Partial's, and its own price is taken from
    them."""
    side = "buy" if order["side"] == "short" else "sell"
    start = int(order.get("fill_ts") or order.get("placed_ts") or 0) - 120
    part = order["part"] if part_booked(order) else None
    skip = float(part["qty"]) if part else 0.0
    want, got, value, early, early_value = float(order.get("qty") or 0) - skip, 0.0, 0.0, 0.0, 0.0
    if want <= 0:
        return None
    for f in sorted((f for f in fills if f["pair"] == order["pair"] and f["side"] == side and start <= f["ts"] <= until),
                    key=lambda f: f["ts"]):
        first = min(f["qty"], max(0.0, skip - early))
        early, early_value = early + first, early_value + first * f["price"]
        got, value = got + f["qty"] - first, value + (f["qty"] - first) * f["price"]
        if got >= want * 0.999:
            break
    # A Partial sent but never seen to come off: its own fills must not pass for the whole close.
    if got < want * (0.95 if not part and (order.get("part") or {}).get("sent") else 0.5):
        return None
    if part and early >= skip * 0.999:
        part["price"] = round(early_value / early, 10)
    return round(value / got, 10)


# ---- Partial (lakky, 2026-12-25): part of a position closed at a level, the rest runs on under the same rules.
# CoinDCX has one position a coin: an order on the other side takes its quantity off it, and the position's stop closes
# whatever is left, so the stop stays as it is. It has no "reduce only": an order that lands after the stop closed the
# position would open one the other way. So the position is read again right before the order, the order is sized from
# what is really there (never sent twice for the same part), and a position found the other way round is closed at once.

PART_RETRY_SECONDS = 300


def part_booked(order):
    """Whether a Partial really came off the position."""
    return bool((order.get("part") or {}).get("done"))


def whole_r(order, rest):
    """The trade's R when what was left closed at `rest` R: with the share its Partial booked."""
    if not part_booked(order):
        return rest
    part, share = order["part"], float(order["part"]["qty"]) / float(order["qty"])
    booked = demo.move_r(order, part["price"]) - config.COINDCX_DEMO_ROUND_TRIP_COST_PCT / order["stop_pct"]
    return share * booked + (1 - share) * rest


def part_size(order, ins, price):
    """(quantity a Partial takes off, "") or (0, why none can be)."""
    qty, step = float(order["qty"]), float(ins.get("quantity_increment") or 0)
    least = float(ins.get("min_quantity") or 0)
    off = step_round(qty * order["rules"]["part_share"], step)
    left = round(qty - off, 10)
    if off <= 0 or off < least - 1e-12 or left <= 0 or left < least - 1e-12:
        return 0, "the position is too small to split"
    if off * price < float(ins.get("min_notional") or 0) * MIN_NOTIONAL_SPARE:
        return 0, f"{off:g} is under the smallest order"
    return off, ""


def turned(order, pos):
    """A position found the other way round from how it was before the Partial."""
    part, size = order.get("part") or {}, float(pos.get("active_pos") or 0)
    # Only while the Partial is not settled, and no bigger than it: anything else the other way round was opened by hand
    # (audit 2026-12-30: it was closed at market as the bot's own).
    return bool(part.get("from")) and not part.get("done") and size * part["from"] < 0 and abs(size) <= part["qty"] * 1.0001


def holds(order, pos):
    """Whether this position is the order's: there, and on its side. Audit 2026-12-30: when a stop closed a trade and
    lakky opened the coin the other way before the next tick, the bot took that position for its own, put its stop on it or
    closed it at market."""
    size = float((pos or {}).get("active_pos") or 0)
    return size != 0 and (size > 0) == (order["side"] == "long")


def take_part(state, ex, order, pos, head, price, now):
    """Close the Partial's share at market once its level traded, and check on the next ticks that it came off."""
    rules, part = order.get("rules") or {}, order.get("part")
    if not rules.get("part_share") or (part and (part.get("done") or part.get("none"))):
        return
    if not part:
        if order["best_r"] < rules["part_at"] - 1e-9 or price is None:
            return
        if on_delta(order):
            off, why = 0, "no Partial on Delta"
        else:
            off, why = part_size(order, ex.instrument(order["pair"]), price)
        if not off:
            order["part"] = {"none": why}
            note(state, f"⏭️ {head} no Partial at {rules['part_at']:+g}R: {why}", now)
            return
        part = {"qty": off, "price": price}
    left = float(order["qty"]) - part["qty"]
    if part.get("sent") and abs(float(pos.get("active_pos") or 0)) <= left * 1.0001:
        part.update(done=True, ts=part["sent"])
        order["part"] = part
        note(state, f"✂️ {head} Partial: {part['qty']:g} of {order['qty']:g} closed at {rules['part_at']:+g}R ≈ "
                    f"{scanner.price_text(part['price'])}", now, "exit")
        return
    if part.get("sent") and now - part["sent"] < PART_RETRY_SECONDS:
        return
    fresh = ex.positions().get(order["pair"]) or {}
    size = float(fresh.get("active_pos") or 0)
    if not size or size * float(pos.get("active_pos") or 0) < 0:
        return                                  # closed or turned a moment ago: the next tick deals with it
    off = round(abs(size) - left, 10)
    if off <= float(order["qty"]) * 1e-6:
        part["sent"] = part.get("sent") or int(now)      # it is off already (an answer that never came)
        order["part"] = part
        return
    # Noted before it goes out: with no answer, or refused, it is checked against the position and only what is still
    # missing is sent again, a few minutes later.
    order["part"] = dict(part, sent=int(now), price=part["price"] if price is None else price, **{"from": size})
    ex.create_order(order["pair"], "sell" if order["side"] == "long" else "buy", "market_order", off,
                    int(order.get("leverage") or 1))


def why_closed(order, price):
    """"SL" when the exchange closed at (or past) the trade's stop, give or take 0.3% of slippage, else
    "closed outside the bot" (by hand, or by the exchange before the stop)."""
    stop = stop_level(order)
    past = price <= stop * 1.003 if order["side"] == "long" else price >= stop * 0.997
    return "SL" if past else "closed outside the bot"


def book_at(order, price):
    """R and money of a closed trade at `price`, fees off (as every exit the bot books)."""
    r = whole_r(order, demo.move_r(order, price) - config.COINDCX_DEMO_ROUND_TRIP_COST_PCT / order["stop_pct"])
    return round(r, 3), round(order["risk"] * r, 4)


def rebook_closed(state, ex, now):
    """Closed trades booked without the exchange's own closing price (before 6 Dec every gone position was booked
    at its full stop) get it now: R, money and the realized total move to what the exchange filled.

    lakky, 2026-12-06: "Fix that -23usd". 14 of the 18 CoinDCX trades from 14 Nov to 5 Dec had closed above
    their stop (the 11 with-trend shorts of 5 Dec all in profit), yet were booked at -1R: realized -23.77
    USDT where the exchange's fills make it about +7.7. The kill switch counts only trades closed since its
    restart, so a rebooked old trade changes no trading."""
    todo = [o for o in state["orders"].values()
            if o.get("status") == "closed" and o.get("fill_ts") and o.get("r") is not None and o.get("booked") != "fill"
            and o.get("qty") and o.get("rebook_tries", 0) < REBOOK_TRIES and now - int(o.get("exit_ts") or now) < 60 * DAY]
    if not todo or now - int(state.get("rebook_at") or 0) < REBOOK_EVERY_SECONDS:
        return 0
    state["rebook_at"] = int(now)
    try:
        fills = ex.fills(min(int(o["fill_ts"]) for o in todo) - 120, int(now))
    except Exception as error:  # noqa: BLE001 - asked again in half an hour
        print(f"coindcx live: closing fills unavailable: {str(error)[:120]}")
        return 0
    done = 0
    for o in sorted(todo, key=lambda o: o["exit_ts"]):
        price = closing_price(o, fills, int(o["exit_ts"]) + FILL_SLACK_SECONDS)
        if price is None:
            o["rebook_tries"] = o.get("rebook_tries", 0) + 1
            continue
        r, money = book_at(o, price)
        was_r, was = o["r"], float(o.get("pnl") or 0)
        state["realized"] = round(state["realized"] + money - was, 4)
        o.update(exit_price=price, r=r, pnl=money, booked="fill", booked_was=[was_r, was])
        if o.get("exit_why") in (None, "SL"):
            o["exit_why"] = why_closed(o, price)
        o.pop("rebook_tries", None)
        done += 1
        if abs(money - was) >= 0.005:
            note(state, f"🔁 {head_of(o)} re-booked at the exchange's close {scanner.price_text(price)}: "
                        f"{was_r:+.2f}R → {r:+.2f}R ({money - was:+.2f} USDT) · total {state['realized']:+.2f}", now)
    return done


def closed_outside(order, now, candles=None):
    """How a position that is gone closed, from Bitunix 1m candles since the last minute the bot checked:
    None = its stop traded (booked at the stop), a price = the stop never traded, so it was closed some other
    way (by hand, or by the exchange) at about the last close, False = prices unavailable (ask again next tick).

    lakky, 2026-12-06: 11 with-trend shorts were all closed at once on 5 Dec 18:53 IST, every one in profit
    (+0.06R to +0.62R, about +6.45 USDT), and the bot booked each as its full stop (-1R, -20.14 USDT in all):
    a gone position always read as stopped out. That tripped the kill switch and every alert after was skipped."""
    candles = candles or minute_candles
    try:
        bars = [c for c in candles(order["symbol"], int(order.get("checked_until") or order.get("fill_ts") or now - 600), now)
                if c[0] + 60 <= now]
    except Exception as error:  # noqa: BLE001 - Bitunix down: ask again, for half an hour at most
        print(f"coindcx live: {head_of(order)} gone, prices unavailable: {str(error)[:120]}")
        return False if now - order.get("gone_since", now) < OUTSIDE_WAIT_SECONDS else None
    if not bars:
        return None                      # nothing traded since the last check: the stop, as before
    stop = stop_level(order)
    hit = (min(c[3] for c in bars) <= stop) if order["side"] == "long" else (max(c[2] for c in bars) >= stop)
    return None if hit else float(bars[-1][4])


_FILLS = {"ex": None, "now": None, "rows": [], "failed": False}


def exchange_fills(ex, state, now):
    """The exchange's fills since the oldest open trade's fill, read once a tick (only when a position is gone).
    Cached on the exchange object itself, not id(ex): a new exchange can reuse a freed one's id (CI, 6 Dec)."""
    if _FILLS["ex"] is not ex or _FILLS["now"] != int(now):
        since = min((int(o["fill_ts"]) for o in state["orders"].values() if o["status"] == "open" and o.get("fill_ts")),
                    default=int(now) - DAY)
        try:
            rows, failed = ex.fills(since - 120, int(now)) if hasattr(ex, "fills") else [], False
        except Exception as error:  # noqa: BLE001 - no fills: the 1m candles / stop, as before
            print(f"coindcx live: fills unavailable: {str(error)[:120]}")
            rows, failed = [], True
        _FILLS.update(ex=ex, now=int(now), rows=rows, failed=failed)
    return _FILLS["rows"]


def untouched(order, open_orders):
    """Whether the exchange lists this working order with nothing of it filled."""
    row = open_orders.get(order.get("exchange_id")) if isinstance(open_orders, dict) else None
    try:
        return bool(row) and float(row["total_quantity"]) > 0 and float(row["remaining_quantity"]) >= float(row["total_quantity"])
    except (KeyError, TypeError, ValueError):
        return False


def unproven(ex, order, now):
    """A trade or order that is missing, with no fill on the exchange that shows it closed: looked for this long before it is
    booked as gone. Audit 2026-12-30: two position answers without its row were enough, and an open trade was booked as
    closed and left without its trailing stop."""
    return hasattr(ex, "fills") and now - order.get("gone_since", now) < OUTSIDE_WAIT_SECONDS


def same_price(a, b):
    try:
        return abs(float(a) - float(b)) <= abs(float(b)) * 1e-6
    except (TypeError, ValueError):
        return False


def went_flat(order, fills, now):
    """Whether the fills since this trade went in show its position closed down to nothing at some point. Counted fill by
    fill: what you add or take off by hand while it runs does not make it a new position. None: a market order whose own
    entry is not in the list, so the list is not whole (one venue's history did not answer)."""
    side = "buy" if order["side"] == "short" else "sell"
    start, qty = int(order.get("placed_ts") or order.get("fill_ts") or now), float(order.get("qty") or 0)
    left, entry = qty, qty                      # the entry's own fills are in the list too: not counted twice
    for f in sorted((f for f in fills if f["pair"] == order["pair"] and f["ts"] <= now
                     and f["ts"] >= start - (0 if f["side"] == side else 60)), key=lambda f: f["ts"]):
        if f["side"] == side:
            left -= f["qty"]
            if left <= qty * 1e-6:              # nothing but rounding: what is left of a trade closed in part is still the bot's
                return qty > 0
        else:
            own = min(entry, f["qty"])
            entry, left = entry - own, left + f["qty"] - own
    at_once = int(order.get("fill_ts") or 0) - start < 100
    return None if at_once and entry > qty * 0.5 else False


def closed_and_reopened(ex, state, order, pos, now):
    """Whether the position on this coin is a new one, opened by hand after the bot's trade closed: left alone (audit
    2026-12-30). The bot's own has the stop it sent and the price it went in at. With another stop, no stop or another
    price, the exchange's fills say whether the trade closed in between. Until 30 Dec any stop at all passed for the bot's,
    so a coin opened again with a stop of your own was taken over: its stop moved, or closed at market.
    None: the fills cannot be read, so it cannot be told now."""
    if order["status"] != "open" or order.get("stop_sent") is None or not hasattr(ex, "fills"):
        return False
    if same_price(pos.get("stop_loss_trigger"), order["stop_sent"]) and (
            not pos.get("avg_price") or not order.get("fill_price") or same_price(pos["avg_price"], order["fill_price"])):
        return False
    fills = exchange_fills(ex, state, now)
    return None if _FILLS["failed"] else went_flat(order, fills, now)


DOUBT_SECONDS = 300          # a position with no stop that may not be the bot's waits this long for readable fills


def left_for_now(order, pos, reopened, now):
    """Fills unreadable and a position that may not be the bot's: asked again on the next look, for up to 30 minutes when it
    has a stop. With none, 5 minutes, and only when it went in at another price than the bot's trade. After that it is
    managed as before, so a trade of the bot's is never left alone for long."""
    if reopened is not None:
        order.pop("doubt_since", None)
        return False
    wait = OUTSIDE_WAIT_SECONDS if pos.get("stop_loss_trigger") else 0 if same_price(
        pos.get("avg_price"), order.get("fill_price")) else DOUBT_SECONDS
    return now - order.setdefault("doubt_since", int(now)) < wait


def drop_rest(ex, order, open_ids):
    """Cancel what is left of the entry order of a trade that is over: a limit filled in part stayed on the book, and a
    fill of the rest later was a new position with no stop that nobody managed (audit 2026-12-30)."""
    if order["status"] == "open" and order.get("exchange_id") in open_ids:
        ex.cancel(order["exchange_id"])


def manage(state, ex, now, positions, open_ids, candles=minute_candles, only=None):
    p = scanner.price_text
    for o in [o for o in state["orders"].values() if o["status"] in ACTIVE and (only is None or o["id"] in only)]:
        head = head_of(o)
        pos = positions.get(o["pair"])
        turn = pos is not None and turned(o, pos)
        reopened = closed_and_reopened(ex, state, o, pos, now) if not turn and holds(o, pos) else False
        held = turn or holds(o, pos) and not reopened
        if held or (o["status"] == "pending" and o.get("exchange_id") in open_ids):
            o.pop("gone_since", None)
        if left_for_now(o, pos, reopened, now):
            print(f"coindcx live: {head} may be a position opened by hand and the fills are not readable: asked again next tick")
            continue
        try:
            if o["status"] == "pending":
                if pos is not None and float(pos.get("active_pos") or 0) != 0 and untouched(o, open_ids):
                    # Audit 2026-12-29: a position opened by hand while the bot's limit waited was taken for its fill
                    ex.cancel(o["exchange_id"])
                    o.update(status="cancelled", exit_ts=int(now), reason="you opened your own position on this coin")
                    note(state, f"⏭️ **{head}** order cancelled: {o['reason']}", now)
                    continue
                if held:
                    o.update(status="open", fill_ts=int(now), fill_price=float(pos.get("avg_price") or o["entry"]),
                             position_id=pos.get("id"))
                    rebase_on_fill(o, o["fill_price"])
                    ensure_tick(ex, o)
                    note(state, entry_line(o, head), now, "entry")
                    try:
                        ex.set_stop(o["position_id"], stop_level(o))
                    except RuntimeError as error:
                        if "Trigger price" not in str(error):
                            raise
                        # Gemini audit check 2026-12-06: price ran past the stop between the fill and this
                        # tick, so the exchange refuses the first stop. It used to raise here every tick and
                        # leave the position open with no stop at all: now it closes at market.
                        ex.exit(o["position_id"])
                        o.update(exit_sent=int(now), exit_price=stop_level(o), stop_why="stop passed before it went in, market exit")
                        note(state, f"🔒 **{head}** price already past the stop ({p(stop_level(o))}) at the fill: closed at market",
                             now, "warn")
                        continue
                    o["stop_sent"] = stop_level(o)
                elif o.get("exchange_id") not in open_ids and not str(o.get("exchange_id", "")).startswith("dry-"):
                    if not seen_gone(o, now):
                        continue
                    trip = round_trip(ex, o, now)
                    if trip is None and unproven(ex, o, now):
                        continue
                    if trip is None:
                        o.update(status="closed", exit_ts=int(now), r=None, exit_why="order gone (filled and closed, or cancelled)")
                        note(state, f"❔ **{head}** order no longer open and no position: check CoinDCX", now, "warn")
                        continue
                    # Weekly audit 2026-12-13: a limit that filled AND closed between two ticks was booked r=None,
                    # so its loss never reached the realized total or the kill switch. The exchange's fills
                    # show it: booked like any gone position, below.
                    fill_ts, fill_price, close = trip
                    o.update(status="open", fill_ts=fill_ts, fill_price=fill_price, checked_until=fill_ts // 60 * 60,
                             round_trip=True)
                    rebase_on_fill(o, fill_price)
                    note(state, entry_line(o, head), now, "entry")
                    if close is not None:
                        o.update(exit_price=close, booked="fill", stop_why=why_closed(o, close))
                elif now >= o["sent_ts"] + config.COINDCX_DEMO_FILL_DAYS * DAY:
                    ex.cancel(o["exchange_id"])
                    o.update(status="cancelled", exit_ts=int(now))
                    note(state, f"⌛ **{head}** cancelled, no fill in {config.COINDCX_DEMO_FILL_DAYS} days", now)
                else:
                    # still waiting to fill: the trade's best move starts from here, not from when it was
                    # placed (weekly audit 2026-11-22: a limit that filled hours later counted the run-up
                    # before its fill, and moved its stop to +0.75R / +1.5R the moment it filled)
                    o["checked_until"] = max(int(o.get("checked_until") or 0), int(now) // 60 * 60)
                if not o.get("round_trip"):
                    continue
            if not held:
                drop_rest(ex, o, open_ids)
                if not seen_gone(o, now):
                    continue
                outside = None
                filled = closing_price(o, exchange_fills(ex, state, now), now) if o.get("fill_ts") else None
                if filled is not None:           # the exchange's own closing fill: the real exit, whatever closed it
                    o.update(exit_price=filled, booked="fill", stop_why=o.get("stop_why") or why_closed(o, filled))
                elif unproven(ex, o, now):
                    continue
                if not o.get("exit_price"):
                    outside = closed_outside(o, now, candles)
                    if outside is False:
                        continue                 # no prices to tell how it closed: asked again next tick
                if o.get("exit_price"):          # closed at market past its moved stop: R at that price, fees off
                    r = demo.move_r(o, o["exit_price"]) - config.COINDCX_DEMO_ROUND_TRIP_COST_PCT / o["stop_pct"]
                elif outside:                    # closed by hand (or by the exchange) before its stop: at that price
                    r = demo.move_r(o, outside) - config.COINDCX_DEMO_ROUND_TRIP_COST_PCT / o["stop_pct"]
                    o.update(exit_price=outside, stop_why="closed outside the bot")
                else:
                    r = demo.full_stop_r(o) if o.get("stop_r") is None else demo.moved_stop_r(o, o["stop_r"])
                r = whole_r(o, r)
                money = o["risk"] * r
                state["realized"] = round(state["realized"] + money, 4)
                o.update(status="closed", exit_ts=int(now), r=round(r, 3), pnl=round(money, 4),
                         exit_why=o.get("stop_why") or "SL")
                o.pop("last_error", None)
                note(state, exit_line(o, head, state["realized"]), now, "exit")
                continue
            if o.get("exit_sent") and now - o["exit_sent"] < EXIT_RETRY_SECONDS:
                continue                    # closed at market a moment ago: the position list lags
            if turned(o, pos):
                # its stop closed the position just before the Partial landed, which then opened one the other way
                ex.exit(o.get("position_id") or pos.get("id"))
                o.update(exit_sent=int(now), part=dict(o["part"], done=False, none="its stop closed the trade first"))
                note(state, f"⚠️ **{head}** Partial landed after the stop: what it opened the other way is closed at market", now, "warn")
                continue
            before, last, unread = o.get("stop_r"), None, None
            try:
                rows = candles(o["symbol"], o["checked_until"], now)
            except Exception as error:  # noqa: BLE001 - raised again below, once the stop is seen to
                # Audit 2026-12-30: with Bitunix down, a stop missing on the exchange was not put back either
                rows, unread = [], error
            for c in rows:
                if c[0] + 60 > now:
                    break
                o["checked_until"] = int(c[0]) + 60
                o["best_r"] = max(o["best_r"], demo.move_r(o, c[2] if o["side"] == "long" else c[3]))
                last = c[4]
            apply_best(o, now)
            rules = o.get("rules") or {}
            if rules.get("step") == 0 and rules.get("target") and o["best_r"] >= rules["target"] - 1e-9 and last is not None:
                # an added strategy with no trail exits at its target (the bot sends no take-profit order)
                ex.exit(o.get("position_id") or pos.get("id"))
                o.update(exit_sent=int(now), exit_price=last, stop_why="Target")
                note(state, f"🎯 **{head}** +{rules['target']:g}R reached: closed at market ≈ {p(last)}", now)
                continue
            hold = rules.get("hold_days")
            if hold and o.get("fill_ts") and now >= o["fill_ts"] + hold * DAY and last is not None:
                # Hold 20 candles (journal v210): closed at market after 20 days, whatever the stop
                ex.exit(o.get("position_id") or pos.get("id"))
                o.update(exit_sent=int(now), exit_price=last, stop_why="Time exit")
                note(state, f"⌛ **{head}** {hold} days since the fill: closed at market ≈ {p(last)}", now)
                continue
            ensure_tick(ex, o)
            want = stop_level(o)
            on_exchange = pos.get("stop_loss_trigger")
            if o.get("stop_sent") is None and on_exchange:
                o["stop_sent"] = float(on_exchange)          # orders from before 21 Nov: read what is there
            if want != o.get("stop_sent") or not on_exchange:
                # a move that failed (SUI 18-21 Nov: 422 off the price step) is sent again every tick until taken
                pid = o.get("position_id") or pos.get("id")
                sign = 1 if o["side"] == "long" else -1
                crossed = last is not None and sign * (last - want) <= 0
                try:
                    if crossed:
                        raise RuntimeError("Trigger price already passed by the last close")
                    ex.set_stop(pid, want)
                except RuntimeError as error:
                    if "Trigger price" not in str(error):
                        raise
                    # price is already past the moved stop: the trail / shift stop is hit, so the trade
                    # exits at market (SUI 21 Nov: +1.5R stop refused, price back above it)
                    ex.exit(pid)
                    o.update(exit_sent=int(now), exit_price=last if last is not None else want,
                             stop_why=f"{o.get('stop_why') or 'stop'} passed, market exit")
                    which = f"{o['stop_r']:+.2f}R stop" if o.get("stop_r") is not None else "stop"
                    note(state, f"🔒 **{head}** price already past the {which} ({p(want)}): closed at market", now, "warn")
                    continue
                o["stop_sent"] = want
                if o.pop("exit_sent", None):
                    # the market exit sent earlier did not close it and the stop went in after all
                    o.pop("exit_price", None)
                    o["stop_why"] = str(o.get("stop_why") or "").replace(" passed, market exit", "") or None
                if o.get("stop_r") != before or o.get("last_error"):
                    note(state, f"🔒 **{head}** stop moved to {o['stop_r']:+.2f}R ({p(want)})" if o.get("stop_r") is not None
                          else f"🔒 **{head}** stop set at {p(want)}", now)
                else:
                    note(state, f"🔁 **{head}** stop re-placed at {p(want)}", now)
            if unread:
                raise unread
            take_part(state, ex, o, pos, head, last, now)
        except Exception as error:  # noqa: BLE001
            text = str(error)[:160]
            if o.get("last_error") != text:                # once per error, not every tick
                note(state, f"⚠️ **{head}** manage FAILED: {text}", now, "warn")
            else:
                print(f"coindcx live: {head} manage still failing: {text}")
            o["last_error"] = text
        else:
            o.pop("last_error", None)


STOP_LOOKS = (2, 3, 5, 5)     # seconds before each look for the fill of a market order sent this tick


def guard_new(state, ex, now, wait=time.sleep, candles=minute_candles):
    """Put the stop on a market order in the tick that sent it. Audit 2026-12-30: the stop waited for the next tick, so every
    trade of the records ran its first 2 to 3 minutes with no stop on the exchange, and for good if the run died there."""
    new = {o["id"] for o in state["orders"].values() if o.get("placed_ts") == int(now) and not o.get("fill_ts")
           and (o.get("broken") or o.get("line")) and (o["status"] == "pending" or o.get("unsure"))}
    for seconds in STOP_LOOKS:
        if not new:
            return
        wait(seconds)
        try:
            positions, open_orders = ex.positions(), ex.open_orders()
        except Exception as error:  # noqa: BLE001 - looked for again, and by the next tick
            print(f"coindcx live: account not read after the order: {str(error)[:120]}")
            continue
        find_unsure(state, positions, open_orders, now)
        # only the ones that are there: a position list that lags is no reason to start counting an order as gone
        there = {o["id"] for o in state["orders"].values()
                 if o["id"] in new and o["status"] == "pending" and holds(o, positions.get(o["pair"]))}
        if there:
            manage(state, ex, now, positions, {o.get("id"): o for o in open_orders}, candles, only=there)
            new -= there
            if SAVE:
                SAVE(state)


def tick(state, ex, records, now, place_new=True, **hooks):
    manage_hooks = {k: v for k, v in hooks.items() if k == "candles"}
    place_hooks = {k: v for k, v in hooks.items() if k in ("daily", "price_now", "btc_move", "btc_at", "btc_4h", "btc_24h", "history")}
    confirm_hooks = {k: v for k, v in hooks.items() if k in ("hourly", "daily", "price_now", "btc_move")}
    try:
        positions = ex.positions()
        open_orders = ex.open_orders()
        open_ids = {o.get("id"): o for o in open_orders}
    except Exception as error:  # noqa: BLE001 - no view of the account: place nothing new either
        text = str(error)[:160]
        if state.get("account_error") != text:     # once per error, not every tick (weekly audit 2026-11-22)
            note(state, f"⚠️ account read FAILED, nothing done: {text}", now, "warn")
        else:
            print(f"coindcx live: account read still failing: {text}")
        state["account_error"] = text
        return state
    if state.pop("account_error", None):
        note(state, "✅ account read working again", now, "warn")
    note_held(state, positions, now)
    find_unsure(state, positions, open_orders, now)
    if hooks.get("off"):
        drop_waiting(state, ex, positions, open_orders, now)
    manage(state, ex, now, positions, open_ids, **manage_hooks)
    if not place_new:
        return state
    confirm_waiting(state, ex, now, **confirm_hooks)
    fresh = {}
    for r in records:
        if eligible(r, state, now):
            fresh.setdefault(r["id"], r)
    for record in sorted(fresh.values(), key=lambda r: float(r["sent_ts"])):
        try:
            place(state, ex, record, now, **place_hooks)
        except Exception as error:  # noqa: BLE001 - nothing was sent yet (submit catches its own): one bad
            # record must not stop the tick, or the state of every open trade goes unsaved for hours
            o = state["orders"].setdefault(record["id"], {"id": record["id"], "symbol": record.get("symbol"),
                                                          "side": record["plan"].get("side"), "placed_ts": int(now)})
            o.update(status="error", reason=f"alert unreadable: {str(error)[:160]}")
            note(state, f"⚠️ {demo.coin(str(record.get('symbol')))} {'FIB' if record.get('kind') == 'fib' else 'TL'} alert skipped: {o['reason']}", now, "warn")
    return state


POST_HEADER = ("**CoinDCX LIVE · 1D TL breaks + TL with BTC trend + fibs · REAL orders**" if not ACCOUNT
               else f"**CoinDCX LIVE · {ACCOUNT} · REAL orders**")
MAX_EVENTS = 200            # Discord down for days: keep the newest lines, not an ever-growing state


def post(state):
    """Post the events a Discord message at a time; a message's events are dropped once Discord
    takes it. Weekly audit 2026-11-22: the whole list was one text that demo.send split, and a
    failure on the second part kept every event, so the first part was posted again each tick."""
    events = state["events"]
    events[:] = [e for e in events if posted(e)]       # the rest is in the run log only
    if len(events) > MAX_EVENTS:
        dropped = len(events) - MAX_EVENTS
        events[:] = [{"ts": events[-MAX_EVENTS]["ts"], "text": f"({dropped} older lines not posted)"}] + events[-MAX_EVENTS:]
    while events:
        part, size = [], len(POST_HEADER) + 1
        for e in events:
            line = str(e.get("text", ""))[:1500]
            if part and size + len(line) + 1 > demo.DISCORD_LIMIT:
                break
            part.append(line)
            size += len(line) + 1
        result = demo.send(POST_HEADER + "\n" + "\n".join(part))
        if result is False:
            return False
        del events[:len(part)]
        if result is None:          # no channel set up: nowhere to post
            events.clear()
    return True


RECORDS_URL = ("https://raw.githubusercontent.com/victus2034/victus-indicator-strategy/"
               "scanner-runtime-state/fib_trendline_alert_records.jsonl")


def remote_records(url=RECORDS_URL):
    """The alert records from the runtime-state branch, for a machine that is not the
    GitHub runner (CoinDCX keys need a fixed IP). GITHUB_TOKEN is sent when set (a
    private repo); a failed read gives [] - nothing new is placed, open trades still managed."""
    headers = {"Authorization": f"token {os.environ['GITHUB_TOKEN']}"} if os.getenv("GITHUB_TOKEN") else {}
    try:
        r = requests.get(url, headers=headers, timeout=30)
        r.raise_for_status()
    except requests.RequestException as error:
        print(f"coindcx live: alert records unavailable: {str(error)[:120]}")
        return []
    out = []
    for line in r.text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def drop_dry_orders(state):
    """Orders a keyless run saved ("dry-" ids) never existed on CoinDCX: forget them."""
    gone = [k for k, o in state["orders"].items() if str(o.get("exchange_id", "")).startswith("dry-")]
    for k in gone:
        del state["orders"][k]
    return gone


def on_delta(order):
    pair, oid = str(order.get("pair", "")), str(order.get("id", ""))
    return pair.startswith(delta_live.PREFIX) or ":" in oid


def drop_dead_delta(state, ex, now):
    """Delta down (2026-11-25: its keys took India IPs only and the runner's IP was removed) used to
    fail every tick's account read, so CoinDCX traded nothing either. With no live trade on Delta the
    tick runs on CoinDCX alone (Delta-listed coins go there); with one, the failure stays loud."""
    global DELTA_DOWN
    DELTA_DOWN = False
    if not isinstance(ex, Router):
        return ex
    delta_live_trade = any(o.get("status") in ACTIVE and on_delta(o) for o in state["orders"].values())
    if not config.LIVE_DELTA and not delta_live_trade:
        state.pop("delta_down", None)       # CoinDCX only on purpose (2026-12-10): Delta not even asked
        return ex.dcx
    try:
        ex.delta.positions()
    except Exception as error:      # noqa: BLE001 - any Delta failure
        if delta_live_trade:
            return ex
        DELTA_DOWN = True
        reason = str(error)[:160]
        if not state.get("delta_down"):
            note(state, f"Delta unreachable ({reason}): trading on CoinDCX only until it answers", now, "warn")
        state["delta_down"] = reason
        return ex.dcx
    if state.pop("delta_down", None):
        note(state, "Delta answers again: Delta-listed coins trade on Delta", now, "warn")
    return ex


def note_prices(state, now, read=coindcx_data.last_price):
    """state["px"] = {"at", "prices": {pair: price}}: CoinDCX's own price of every open trade and waiting order, for the
    journal's Open positions (lakky, 2026-12-31: a web page may not ask CoinDCX itself, so it showed Delta's). Only shown:
    nothing here trades on it. Read last, one try a coin, and the first failure ends it, so it cannot hold the bot up."""
    pairs = sorted({o["pair"] for o in state["orders"].values()
                    if o.get("status") in ACTIVE and str(o.get("pair", "")).startswith("B-") and str(o["pair"]).endswith("_USDT")})
    prices = {}
    try:
        for pair in pairs[:20]:
            prices[pair] = read(pair[2:].replace("_", ""), attempts=1, timeout=5)
    except Exception as error:      # noqa: BLE001 - only a price to look at
        print(f"coindcx live: no CoinDCX price for the journal: {str(error)[:120]}")
    if prices:
        state["px"] = {"at": int(now), "prices": prices}
    elif not pairs:
        state.pop("px", None)


def run_tick(now=None, dry_run=False, remote=False):
    now = int(time.time()) if now is None else int(now)
    if not config.COINDCX_LIVE_ENABLED:
        print("coindcx live is off (repository variable VICTUS_COINDCX_LIVE)")
        return None
    key, secret = os.getenv("COINDCX_API_KEY", ""), os.getenv("COINDCX_API_SECRET", "")
    if not (key and secret):
        dry_run = True      # no key: dry-run orders saved as pending blocked their coins for 20 days
        print("coindcx live: COINDCX_API_KEY / COINDCX_API_SECRET not set - dry run, nothing saved or posted")
    ex = CoinDCX(key, secret) if not dry_run else DryRun()
    if not dry_run and delta_keys():      # also with LIVE_DELTA off: a trade left open on Delta is still managed
        ex = Router(ex, delta_live.Delta(os.environ["DELTA_API_KEY"], os.environ["DELTA_API_SECRET"]))
    try:
        state = load_state()
    except StateUnreadable as error:
        print(f"coindcx live: STOPPED - state file unreadable, nothing done or saved: {error}")
        if not dry_run and now % 3600 < 180 and posted({"kind": "warn"}):   # about once an hour, not every tick
            demo.send(f"{POST_HEADER}\n⛔ bot STOPPED: state file unreadable ({str(error)[:150]}). "
                      "Open trades keep their exchange stops but are not trailed. Fix coindcx_live_state.json.")
        return None
    if state is not None and not dry_run:
        drop_dry_orders(state)
    fresh_state = state is None
    if fresh_state:
        state = new_state(now)
    off = ""
    if ACCOUNT:
        account_setup()
        off = account_off(state, now)
    lost = settings_lost(state)
    if lost:
        kept = state.setdefault("settings", {"at": None, "used": [], "bad": [], "own": {}})
        if kept.get("bad") != [lost]:
            note(state, f"⚠️ journal settings not readable ({lost}): no new trades until they are, open trades go on", now, "warn")
            kept["bad"] = [lost]
    else:
        apply_settings(state, now)      # the journal's Settings → Auto trade, over config.py (2026-12-06)
    if fresh_state:
        until = state.get("until_ts")
        note(state, f"started: trades {rules_text()} "
                    + (f"until {datetime.fromtimestamp(until, scanner.IST):%d %b %H:%M IST}, " if until else "with no end date, ")
                    + f"risk {config.COINDCX_LIVE_RISK:g} USDT a trade"
                    + ("" if not dry_run else " (DRY RUN: no API key)"), now)
    if not lost and state.get("rules") != rules_text():
        if state.get("rules") is not None or state["orders"]:
            note(state, f"⚙️ rules now: {rules_text()} (realized {state['realized']:+.2f}, "
                        f"{drawdown(state):.2f} below the best point)", now)
        state["rules"] = rules_text()
    if config.COINDCX_LIVE_DAYS <= 0 and state.get("until_ts") is not None:
        state["until_ts"] = None                         # the test week's end date lifted (lakky, 21 Nov)
        note(state, "trading on with no end date (kill switch still on, "
                    f"{state['realized']:+.2f} so far)", now)
    ex = drop_dead_delta(state, ex, now)
    global SAVE
    SAVE = None if dry_run else save_state
    try:
        records = [] if lost or off else remote_records() if remote else demo.load_records()
        if ACCOUNT:
            since = (state.get("account") or {}).get("since") or 0
            records = [r for r in records if isinstance(r.get("sent_ts"), (int, float)) and r["sent_ts"] >= since]
        tick(state, ex, records, now, place_new=not (lost or off), **({"off": True} if off == "turned off" else {}))
        if not dry_run:
            guard_new(state, ex, now)
    finally:
        SAVE = None
    rebook_closed(state, ex, now)       # past trades at the exchange's own closing price (2026-12-06)
    if not lost:
        note_kill(state)
        note_step(state, now)
    if ACCOUNT and not dry_run:
        note_wallet(state, ex, now)
    if not dry_run:
        save_state(state)               # before Discord: a failure there must not cost the state of this tick
        post(state)
        save_state(state)
        note_prices(state, time.time())     # after everything that matters
        save_state(state)
    return state


def self_test(symbol, ex=None, wait=5, price=None):
    """One real round trip on CoinDCX at the smallest size, the calls the bot makes (lakky, 2026-11-29:
    "make sure it works fine and to test it do a quick test"): market buy, stop 5% below, stop moved
    to 3% below, half of it sold (a Partial, 2026-12-25), market exit, nothing left open. Costs only fees and spread."""
    ex = ex or CoinDCX(os.environ["COINDCX_API_KEY"], os.environ["COINDCX_API_SECRET"])
    pair = demo.coindcx_pair(symbol)
    ok = True

    def step(name, good, detail=""):
        nonlocal ok
        ok = ok and bool(good)
        print(f"{'PASS' if good else 'FAIL'}  {name}  {str(detail)[:300]}")

    def held():
        pos = ex.positions().get(pair)
        return pos if pos and float(pos.get("active_pos") or 0) != 0 else None

    def wait_for(want, tries=12):
        for _ in range(tries):
            pos = held()
            if bool(pos) == want:
                return pos
            time.sleep(wait)
        return held()

    def stops():
        """The position's stop as CoinDCX reads it back (a TP/SL order is "untriggered", not "open",
        so the open-orders list never shows it - the first run on 29 Nov failed on that)."""
        pos = held() or {}
        got = [{"id": "position", "stop_price": pos.get("stop_loss_trigger"), "order_type": "stop_loss_trigger"}]
        return got if pos.get("stop_loss_trigger") else []

    ins = ex.instrument(pair)
    least, tick = float(ins.get("min_quantity") or 0), float(ins.get("price_increment") or 0)
    notional, qstep = float(ins.get("min_notional") or 0), float(ins.get("quantity_increment") or least)
    if notional:                       # the smallest order CoinDCX takes, with 20% to spare
        price = price or bitunix_data.last_price(bitunix_data.pair_for(symbol, scanner.delta_contract(symbol)))
        least = max(least, step_round(notional * MIN_NOTIONAL_SPARE / price, qstep, up=True))
    step("instrument", least > 0 and tick > 0, f"{pair} qty {least:g} tick {tick:g} min notional {notional:g}")
    if held():
        step("no position before the test", False, "a position is already open - test not run")
        return False
    pos = None
    try:
        whole = step_round(least * 2, qstep, up=True)
        got = ex.create_order(pair, "buy", "market_order", whole, 2)
        step(f"market buy {whole:g} at 2x", got.get("id"), got.get("id"))
        pos = wait_for(True)
        step("position shows up", pos, pos and {k: pos.get(k) for k in ("id", "active_pos", "avg_price")})
        if not pos:
            return False
        fill = float(pos.get("avg_price") or 0)
        for name, pct in (("stop placed 5% below", 0.95), ("stop moved to 3% below", 0.97)):
            want = step_round(fill * pct, tick)
            ex.set_stop(pos["id"], want)
            time.sleep(wait)
            left = stops()
            step(name, len(left) == 1 and abs(float(left[0].get("stop_price") or 0) - want) <= tick,
                 f"wanted {want:g}, position reads {held()}")
        ex.create_order(pair, "sell", "market_order", least, 2)
        time.sleep(wait)
        pos = held() or {}
        step("partial: half sold, the rest and its stop stay", abs(abs(float(pos.get("active_pos") or 0)) - (whole - least)) < qstep / 2
             and pos.get("stop_loss_trigger"), {k: pos.get(k) for k in ("active_pos", "stop_loss_trigger")})
    finally:
        pos = held()
        if pos:
            ex.exit(pos["id"])
        step("closed, flat", not wait_for(False))
        time.sleep(wait)
        left = [o for o in ex.open_orders() if o.get("pair") == pair]
        for o in left:
            ex.cancel(o["id"])
        step("no order left behind", not left, len(left))
    print("SELF-TEST " + ("PASSED" if ok else "FAILED"))
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tick", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--remote", action="store_true",
                    help="read the alerts from GitHub (a PC or server with the key's fixed IP)")
    ap.add_argument("--self-test", metavar="SYMBOL", help="one real smallest-size CoinDCX round trip")
    a = ap.parse_args(argv)
    if a.self_test:
        return 0 if self_test(a.self_test) else 1
    if a.tick:
        run_tick(dry_run=a.dry_run, remote=a.remote)
    if a.report:
        state = load_state()
        print(json.dumps(state, indent=1) if state else "coindcx live: no state yet")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
