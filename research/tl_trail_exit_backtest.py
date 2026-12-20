"""Research only (lakky, 2026-12-20): three trailing exits for trendline trades, which is best?

  "20 EMA trail: exit when a candle closes below the 20 EMA
   9 EMA trail: a close below the 9 EMA doesn't exit you; you exit only if that candle's low breaks
   Swing trail: each time a new higher swing low forms, move the SL just below it"

Every TL touch and TL BROKEN alert today's scanner would have sent on 1D and 4H, crypto watchlist
(gold / silver left out), Bitunix 1d / 4h / 1h / 15m, from --since. Entry and first stop are the
alert's own (touch: limit at the line, filled within 20 days on 1D / 5 candles on 4H; break: market
at the next 15m open, stop past the candle before the break). Each filled trade is then walked on
15m candles under every exit below. The EMAs and swings are read on the alert's own timeframe
(1D alert -> daily candles, 4H alert -> 4h candles), on closed candles only; a new stop counts from
the next 15m candle. A 15m candle that reaches the stop exits at the stop (+0.05% slip).

  2R fixed     stop or a 2R target, nothing else (lakky 2026-12-20: "every backtest with 2r not with 1r")
  Bot exits    1.5R + Trail TP +0.25R steps 0.5R behind (never under 1.5R), SL shift +1R -> +0.75R
  EMA20 close  no target; out at the close of the first candle that closes below EMA20 (above for a sell)
  EMA20 armed  same, but only once a candle has closed on the trade's side of EMA20 after the fill
  EMA9 low     no target; a close below EMA9 moves the stop to that candle's low (never down)
  EMA9 armed   same, once a candle has closed on the trade's side of EMA9 after the fill
  Swing N      no target; each swing low (N candles each side, formed after the fill) moves the
               stop 0.1% under it, if that is higher than the stop (mirror for a sell). N = 2, 3, 5

Fees 0.0826% of the fill on the stop % (in R); trades filled within 15 min of US CPI / PPI / FOMC
left out. A trade still running at the end is "open" and not in the totals.

    PYTHONPATH=research python research/tl_trail_exit_backtest.py --since 2025-01-01
"""
from __future__ import annotations

import argparse
import bisect
import gzip
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bitunix_data  # noqa: E402
import config  # noqa: E402
import fib_trendline_backtest as fbt  # noqa: E402
import scanner  # noqa: E402
import tl_broken_alert_backtest as tlb  # noqa: E402
from fib_trendline_data import CRYPTO, HISTORY_START, bitunix_candles  # noqa: E402
from journal_fib_setup_backtest import DAY, IST, ist, news_overlap, stats  # noqa: E402
from journal_tl_setup_backtest import BREAK_RULE  # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "tl_trail_exit"
FEE, SLIP, SWING_BUF = 0.0826, 0.05, 0.1
TF_SECONDS = {"1d": DAY, "4h": 4 * 3600, "1h": 3600}
FILL_SECONDS = {"1d": 20 * DAY, "4h": 5 * 4 * 3600}
RULES = ("2R fixed", "Bot exits", "EMA20 close", "EMA20 armed", "EMA9 low", "EMA9 armed",
         "Swing 2", "Swing 3", "Swing 5")


def ema(closes, n):
    out, e, a = [], None, 2 / (n + 1)
    for c in closes:
        e = c if e is None else c * a + e * (1 - a)
        out.append(e)
    return out


class Chart:
    """Closed candles of the alert's timeframe with their EMAs, looked up by open time."""

    def __init__(self, candles, tf):
        self.tf, self.sec = tf, TF_SECONDS[tf]
        self.t = [c[0] for c in candles]
        self.h = [c[2] for c in candles]
        self.l = [c[3] for c in candles]
        self.c = [c[4] for c in candles]
        closes = self.c
        self.e9, self.e20 = ema(closes, 9), ema(closes, 20)
        self.at = {t: i for i, t in enumerate(self.t)}


def swing_at(ch, i, n, s, first):
    """The swing low (s>0) / high confirmed by candle i's close, pivot n candles back, or None."""
    j = i - n
    if j - n < 0 or j < first:
        return None
    if s > 0:
        v = ch.l[j]
        if v < min(ch.l[j - n:j]) and v <= min(ch.l[j + 1:i + 1]):
            return v * (1 - SWING_BUF / 100)
    else:
        v = ch.h[j]
        if v > max(ch.h[j - n:j]) and v >= max(ch.h[j + 1:i + 1]):
            return v * (1 + SWING_BUF / 100)
    return None


def walk(rule, entry, stop0, s, fine, k0, ch, fill_secs):
    """fine = [ts, h, l, c]; k0 = first 15m candle the order can fill on."""
    rp = abs(entry - stop0) / entry * 100
    res = {"risk_pct": rp}
    if rp <= 0:
        return {**res, "outcome": "bad stop"}
    t0 = fine[k0][0] if k0 < len(fine) else None
    hit = lambda b, lvl: (b[2] <= lvl) if s > 0 else (b[1] >= lvl)
    fi = None
    for k in range(k0, len(fine)):
        if fine[k][0] >= t0 + fill_secs:
            break
        if hit(fine[k], entry):
            fi = k
            break
    if fi is None:
        last = fine[-1][0] if fine else 0
        return {**res, "outcome": "waiting" if t0 is None or last < t0 + fill_secs else "no fill"}
    res["fill_ts"] = fine[fi][0]
    R = lambda px: s * (px - entry) / entry * 100 / rp
    fee = FEE / rp

    def out(why, px, k, slip=True, extra=None):
        r = R(px) - (px / entry * SLIP / rp if slip else 0) - fee
        return {**res, "outcome": why, "r": r, "exit_ts": fine[k][0], **(extra or {})}

    stop, why = stop0, "SL"
    best = 0.0
    tgt, bot_stop = 1.5, None
    armed = False
    fill_bar_open = fine[fi][0] - fine[fi][0] % ch.sec
    first = ch.at.get(fill_bar_open, len(ch.t))
    n_sw = int(rule.split()[1]) if rule.startswith("Swing") else 0
    for k in range(fi, len(fine)):
        b = fine[k]
        if hit(b, stop):
            return out(why, stop, k)
        if k > fi:
            if rule.endswith("R fixed") and R(b[1] if s > 0 else b[2]) >= float(rule.split("R")[0]):
                return out("TP", entry * (1 + s * float(rule.split("R")[0]) * rp / 100), k, slip=False)
        if rule == "Bot exits" and k > fi:
            best = max(best, R(b[1] if s > 0 else b[2]))
            while best >= tgt - 1e-9:
                lvl = max(1.5, tgt - 0.5)
                if bot_stop is None or lvl > bot_stop:
                    bot_stop, why = lvl, "Trail TP"
                tgt += 0.25
            if best >= 1.0 - 1e-9 and (bot_stop is None or 0.75 > bot_stop):
                bot_stop, why = 0.75, "SL shift"
            if bot_stop is not None:
                stop = entry * (1 + s * bot_stop * rp / 100)
        # candle of the alert's timeframe closes with this 15m candle?
        end = b[0] + 900
        if end % ch.sec:
            continue
        i = ch.at.get(end - ch.sec)
        if i is None:
            continue
        c = ch.c[i]
        if rule.startswith("EMA20"):
            side = s * (c - ch.e20[i])
            if side < 0 and (armed or rule == "EMA20 close"):
                return out("EMA20 close", c, k, slip=False)
            armed = armed or side > 0
        elif rule.startswith("EMA9"):
            side = s * (c - ch.e9[i])
            if side < 0 and (armed or rule == "EMA9 low"):
                lvl = ch.l[i] if s > 0 else ch.h[i]
                if s * (lvl - stop) > 0:
                    stop, why = lvl, "EMA9 low"
            armed = armed or side > 0
        elif n_sw:
            lvl = swing_at(ch, i, n_sw, s, first)
            if lvl is not None and s * (lvl - stop) > 0:
                stop, why = lvl, "Swing"
    return {**res, "outcome": "open", "open_r": R(fine[-1][3]) - fee}


def symbol_setup(symbol, since, now):
    """(alerts, fine 15m candles, {tf: Chart}, hourly candles) for one symbol."""
    contract = scanner.delta_contract(symbol)
    pair = bitunix_data.pair_for(symbol, contract)
    get = lambda res, start: fbt._cached(f"tx_{pair}_{res}_{int(start) // DAY}",
                                         lambda: bitunix_candles(pair, res, start, now))
    daily, four = get("1d", HISTORY_START), get("4h", HISTORY_START)
    hourly = get("1h", since - 30 * DAY)
    raw = get("15m", since - 3 * DAY)
    fine = [[c[0], c[2], c[3], c[4]] for c in raw]
    fts = [b[0] for b in fine]
    opens = {c[0]: c[1] for c in raw}
    charts = {"1d": Chart([c for c in daily if c[0] + DAY <= now], "1d"),
              "4h": Chart([c for c in four if c[0] + 4 * 3600 <= now], "4h")}
    alerts = []
    for tf, base, evalc, look in (("1d", daily, four, 4 * 3600), ("4h", four, hourly, 3600)):
        band = fbt.band_for(tf)
        for t in fbt.replay(CRYPTO, symbol, tf, base, evalc, now):
            if t["kind"] != "trendline" or t["alert_ts"] < since:
                continue
            p = t["plan"]
            s = -1 if p["side"] == "short" else 1
            edge = p["entry"] * (1 + s * band)
            k = bisect.bisect_left(fts, t["alert_ts"])
            k0 = next((j + 1 for j in range(k, len(fine)) if fine[j][0] < t["alert_ts"] + look
                       and ((fine[j][2] <= edge) if s > 0 else (fine[j][1] >= edge))),
                      bisect.bisect_left(fts, t["alert_ts"] + look))
            alerts.append((tf, "touch", p["side"], p["entry"], p["sl"], t["alert_ts"], k0))
        for t in tlb.breaks(CRYPTO, symbol, tf, base, evalc, now, since, rules=BREAK_RULE):
            k0 = bisect.bisect_left(fts, t["alert_ts"])
            if k0 >= len(fine):
                continue
            entry, sl = opens[fine[k0][0]], t["plan"]["sl"]
            s = 1 if t["plan"]["side"] == "long" else -1
            if (sl >= entry) if s > 0 else (sl <= entry):
                continue
            alerts.append((tf, "break", t["plan"]["side"], entry, sl, t["alert_ts"], k0))
    return alerts, fine, charts, hourly


def symbol_trades(symbol, since, now):
    alerts, fine, charts, _hourly = symbol_setup(symbol, since, now)
    got = []
    for tf, kind, side, entry, sl, ts, k0 in alerts:
        s = -1 if side == "short" else 1
        base = {"symbol": symbol, "tf": tf, "kind": kind, "side": side, "entry": entry, "sl": sl, "alert_ts": ts}
        for rule in RULES:
            w = walk(rule, entry, sl, s, fine, k0, charts[tf], FILL_SECONDS[tf] if kind == "touch" else 900)
            w["news"] = w.get("fill_ts") is not None and news_overlap(w["fill_ts"], w["fill_ts"] + 900)
            got.append({**base, "rule": rule, **w})
    return got


def _safe(symbol, since, now):
    try:
        return symbol_trades(symbol, since, now)
    except Exception as error:  # noqa: BLE001
        print(f"{symbol} failed: {error!r}")
        return None


# ----------------------------------------------------------------- report

HEAD = ("| Exit | Closed | Won | Total R | R/trade | %/trade | PF | Max DD | Avg hold | Biggest win | Open |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|")


def row(name, rows):
    rows = sorted(rows, key=lambda t: t["alert_ts"])
    st = stats(rows)
    opened = sum(1 for t in rows if t.get("outcome") == "open")
    if not st:
        return f"| {name} | 0 | | | | | | | | | {opened} |"
    done = [t for t in rows if t.get("r") is not None]
    hold = sum(t["exit_ts"] - t["fill_ts"] for t in done) / len(done) / DAY
    big = max(t["r"] for t in done)
    return (f"| {name} | {st['n']} | {st['wins'] / st['n'] * 100:.0f}% | {st['tot']:+.1f}R | {st['avg']:+.3f}R | "
            f"{st['pct']:+.2f}% | {st['pf']:.2f} | -{st['dd']:.1f}R | {hold:.1f}d | {big:+.1f}R | {opened} |")


def table(title, rows):
    lines = ["", f"### {title}", "", HEAD]
    for rule in RULES:
        lines.append(row(rule, [t for t in rows if t["rule"] == rule]))
    return lines


def report(since_text, got, failed, now):
    ok = [t for t in got if t.get("fill_ts") is not None and not t.get("news")]
    news = len({(t["symbol"], t["tf"], t["alert_ts"], t["kind"]) for t in got if t.get("news")})
    alerts = len({(t["symbol"], t["tf"], t["alert_ts"], t["kind"]) for t in got})
    cut = int(datetime(2026, 9, 1, tzinfo=IST).timestamp())
    sel = lambda tf=None, kind=None, after=None: [t for t in ok if (tf is None or t["tf"] == tf)
                                                  and (kind is None or t["kind"] == kind)
                                                  and (after is None or t["alert_ts"] >= after)]
    text = [f"# Trendline trailing exits - {since_text} to {ist(now)[:10]}", "",
            f"{alerts} TL alerts (1D + 4H, touches + breaks), Bitunix candles, walked on 15m. "
            f"{news} fills within 15 min of US CPI / PPI / FOMC left out. "
            + (f"FAILED symbols: {', '.join(failed)}." if failed else "No symbol failed."), "",
            "Rules: see the script's docstring. R after fees; %/trade = R x stop %."]
    for tf in ("1d", "4h"):
        for kind in ("break", "touch"):
            text += table(f"{tf.upper()} {kind}es" if kind == "touch" else f"{tf.upper()} breaks", sel(tf, kind))
    text += ["", "## Holds up? (same tables, 1 Sep 2026 on)"]
    for tf in ("1d", "4h"):
        for kind in ("break", "touch"):
            text += table(f"{tf.upper()} {kind}, since 1 Sep 2026", sel(tf, kind, cut))
    text += ["", "## Older half vs newer half (by alert time)"]
    for tf in ("1d", "4h"):
        for kind in ("break", "touch"):
            rows = sel(tf, kind)
            ts = sorted({t["alert_ts"] for t in rows})
            mid = ts[len(ts) // 2] if ts else 0
            text += table(f"{tf.upper()} {kind}, older half", [t for t in rows if t["alert_ts"] < mid])
            text += table(f"{tf.upper()} {kind}, newer half", [t for t in rows if t["alert_ts"] >= mid])
    text += ["", "## Buys vs sells (1D breaks)"]
    text += table("1D breaks, buys", [t for t in sel("1d", "break") if t["side"] == "long"])
    text += table("1D breaks, sells", [t for t in sel("1d", "break") if t["side"] == "short"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"trades_{since_text}.json.gz").write_bytes(gzip.compress(json.dumps(got, separators=(",", ":")).encode()))
    (OUT / f"SUMMARY_{since_text}.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n".join(text))


def main(since_text):
    since = int(datetime.fromisoformat(since_text).replace(tzinfo=IST).timestamp())
    now = int(time.time())
    symbols = [s for s in config.CRYPTO_WATCHLIST if s not in config.COMMODITY_SYMBOLS]
    got, failed = [], []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for symbol, res in zip(symbols, pool.map(lambda x: _safe(x, since, now), symbols)):
            if res is None:
                failed.append(symbol)
                continue
            print(f"{symbol}: {len(res) // len(RULES)} alerts")
            got += res
    got.sort(key=lambda t: t["alert_ts"])
    report(since_text, got, failed, now)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2025-01-01")
    main(ap.parse_args().since)
