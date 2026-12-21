"""Why the live bot lost 7-21 Dec 2026, and what would have helped (lakky, 2026-12-21: "check last 2
weeks trades why they went into losses" -> "Okay check it").

Live 7-21 Dec: 10 closed, 2 wins, 8 full -1R stops; every loser was +0.3R to +0.9R first and none reached
the +1R SL shift. Two questions:
  1. Would an earlier stop move (+0.5R) or a smaller take profit have saved them, without costing more
     on the winners over a long history?
  2. Is "Trendline slot 2" (the journal-added strategy, live since 11 Dec) worth keeping?

Replays the live bot on every 1D TL touch + TL BROKEN alert today's rules send (whole crypto watchlist,
Bitunix 1d / 4h / 15m, as tl_with_trend_backtest.replay), with the bot's routing:
  - Trendline slot 2 first (every TL type, all coins, BTC 4h with the trade, BTC 24h move with / flat
    (1.5%), at most 5 of its trades per rolling 24h): SL wick/body 0.75%, touch limit 0.2% early,
    1.5R + trail +0.5R with the stop at the TP reached (gap 0), SL shift +1R -> +0.25R.
  - else a TL break: on a with-trend top-30 coin the trend exits, else the break exits
    (1.5R + trail 0.25 / 0.5 behind, shift +1R -> +0.75R).
  - else a touch on a top-30 coin with BTC 4h with the trade: trend exits (1.5R + trail 0.5 / 0.5,
    shift +1R -> +0.5R, limit 0.2% early).
  - one trade per coin (a pending touch holds its coin up to 20 days); fills within 15 min of US
    CPI / PPI / FOMC left out.
Each exit variant is replayed as its own account (hold times change which alerts are free to trade).

    PYTHONPATH=research python research/loss_fix_backtest.py --since 2025-01-01
"""
from __future__ import annotations

import argparse
import bisect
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
from fib_trendline_data import CRYPTO, HISTORY_START, bitunix_candles, delta_candles  # noqa: E402
from journal_fib_setup_backtest import DAY, IST, ist, news_overlap, wick_body_stop  # noqa: E402
from journal_tl_setup_backtest import BREAK_RULE  # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "loss_fix"
TOP30 = tuple(config.COINDCX_LIVE_TREND_COINS)
EARLY, FEE, SLIP = 0.2, 0.0826, 0.05
FILL_SECONDS = 20 * DAY
MV_PCT, SLOT2_CAP = 1.5, 5

# target, trail step, trail gap, [(shift at, shift to)]
RULES = {
    "slot2": (1.5, 0.5, 0.0, [(1.0, 0.25)]),
    "break": (1.5, 0.25, 0.5, [(1.0, 0.75)]),
    "trend": (1.5, 0.5, 0.5, [(1.0, 0.5)]),
}


def v_now(r):
    return r


def v_shift(at, to):
    return lambda r: (r[0], r[1], r[2], sorted(r[3] + [(at, to)]))


def v_tp(tp, at=None, to=None):
    return lambda r: (tp, 0.0, 0.0, [(at, to)] if at is not None else [])


VARIANTS = {
    "Now (bot's exits)": v_now,
    "SL to breakeven at +0.5R": v_shift(0.5, 0.0),
    "SL to +0.1R at +0.5R": v_shift(0.5, 0.1),
    "SL to +0.25R at +0.75R": v_shift(0.75, 0.25),
    "SL to +0.5R at +0.75R": v_shift(0.75, 0.5),
    "Fixed TP 1R": v_tp(1.0),
    "Fixed TP 0.75R": v_tp(0.75),
    "Fixed TP 1R, BE at +0.5R": v_tp(1.0, 0.5, 0.0),
}


# ----------------------------------------------------------------- the walk

def walk(entry, fill, stop0, s, bars, tss, t0, rules):
    """bars = [ts, h, l, c, seconds]; candles opening at / after t0. Stop checked before target in a candle."""
    target, step, gap, shifts = rules
    rp = abs(entry - stop0) / entry * 100
    fp = abs(fill - stop0) / fill * 100
    adv = s * (fill - entry) / entry * 100
    mv = lambda px: s * (px - entry) / entry * 100 / rp
    hit = lambda b, lvl: (b[2] <= lvl) if s > 0 else (b[1] >= lvl)
    i = bisect.bisect_left(tss, t0)
    fi = None
    while i < len(bars) and bars[i][0] < t0 + FILL_SECONDS:
        if hit(bars[i], fill):
            fi = i
            break
        i += 1
    res = {"risk_pct": fp}
    if fi is None:
        seen = bars[-1][0] + bars[-1][4] if bars else 0
        return {**res, "outcome": "waiting" if seen < t0 + FILL_SECONDS else "no fill"}
    f = bars[fi]
    res["fill_ts"] = f[0]
    conv = lambda r0: (r0 * rp - adv) / (rp + adv) - FEE / fp
    sl_r = -1 - (stop0 / entry) * SLIP / rp
    if hit(f, stop0):
        return {**res, "outcome": "SL", "r": conv(sl_r), "exit_ts": f[0], "best_r": 0.0}
    stop, why, tgt = None, "", target

    def lift(best):
        nonlocal stop, why, tgt
        while step > 0 and best >= tgt - 1e-9:
            lvl = max(target, tgt - gap)
            if stop is None or lvl > stop + 1e-9:
                stop, why = lvl, "Trail TP"
            tgt += step
        for at, to in shifts:
            if at < target and best >= at - 1e-9 and (stop is None or to > stop + 1e-9):
                stop, why = to, "SL shift"

    best = max(0.0, mv(f[3]))
    lift(best)
    for b in bars[fi + 1:]:
        lvl = stop0 if stop is None else entry * (1 + s * stop * rp / 100)
        if hit(b, lvl):
            r0 = sl_r if stop is None else stop - (1 + s * stop * rp / 100) * SLIP / rp
            return {**res, "outcome": "SL" if stop is None else why, "r": conv(r0), "exit_ts": b[0], "best_r": round(best, 3)}
        best = max(best, mv(b[1] if s > 0 else b[2]))
        if step == 0 and best >= target - 1e-9:
            return {**res, "outcome": "Target", "r": conv(target), "exit_ts": b[0], "best_r": round(best, 3)}
        lift(best)
    return {**res, "outcome": "open", "best_r": round(best, 3)}


# ----------------------------------------------------------------- alerts (tl_with_trend_backtest.symbol_alerts)

def symbol_alerts(symbol, since, now):
    contract = scanner.delta_contract(symbol)
    if bitunix_data.uses_bitunix(symbol):
        pair = bitunix_data.pair_for(symbol, contract)
        get = lambda res, start: fbt._cached(f"jf_{pair}_{res}_{int(start) // DAY}", lambda: bitunix_candles(pair, res, start, now))
    else:
        get = lambda res, start: fbt._cached(f"jf_{contract}_{res}_{int(start) // DAY}", lambda: delta_candles(contract, res, max(start, now - 2000 * DAY), now))
    daily, four = get("1d", HISTORY_START), get("4h", HISTORY_START)
    raw = get("15m", since - 3 * DAY)
    fine = [[c[0], c[2], c[3], c[4], 900] for c in raw]
    tss = [b[0] for b in fine]
    opens = {c[0]: c[1] for c in raw}
    band = fbt.band_for("1d")
    alerts = []
    for t in fbt.replay(CRYPTO, symbol, "1d", daily, four, now):
        if t["kind"] != "trendline" or t["alert_ts"] < since:
            continue
        p = t["plan"]
        s = -1 if p["side"] == "short" else 1
        edge = p["entry"] * (1 + s * band)
        t0 = next((b[0] + 900 for b in fine if t["alert_ts"] <= b[0] < t["alert_ts"] + 4 * 3600
                   and ((b[2] <= edge) if s > 0 else (b[1] >= edge))), t["alert_ts"] + 4 * 3600)
        alerts.append(("touch", p["side"], p["entry"], p["sl"], t0, (t.get("line") or {}).get("kind")))
    for t in tlb.breaks(CRYPTO, symbol, "1d", daily, four, now, since, rules=BREAK_RULE):
        k = next((b[0] for b in fine if b[0] >= t["alert_ts"]), None)
        if k is None:
            continue
        entry, sl, s = opens[k], t["plan"]["sl"], 1 if t["plan"]["side"] == "long" else -1
        if (sl >= entry) if s > 0 else (sl <= entry):
            continue
        alerts.append(("BR", t["plan"]["side"], entry, sl, k, None))
    out = []
    for tag, side, entry, alert_sl, t0, _line in alerts:
        s = -1 if side == "short" else 1
        stop, _c = wick_body_stop(daily, t0, entry, s)
        base = {"symbol": symbol, "level": tag, "side": side, "entry": entry, "alert_ts": t0}
        if stop is None:
            continue
        fill = entry if tag == "BR" else entry * (1 + s * EARLY / 100)
        walks = {}
        for setup, rules in RULES.items():
            for name, fn in VARIANTS.items():
                w = walk(entry, fill, stop, s, fine, tss, t0, fn(rules))
                w["news"] = w.get("fill_ts") is not None and news_overlap(w["fill_ts"], w["fill_ts"] + 900)
                walks[f"{setup}|{name}"] = w
        out.append({**base, "sl": stop, "walks": walks})
    return out


def _safe(symbol, since, now):
    try:
        return symbol_alerts(symbol, since, now)
    except Exception as error:  # noqa: BLE001
        print(f"{symbol} failed: {error!r}")
        return None


# ----------------------------------------------------------------- BTC filters

def trend_series(candles, period):
    """[(close time, bull / bear / side)] - coindcx_live.btc_trend on every closed candle."""
    out, rows, ema, a = [], [], None, 2 / 21
    for i, c in enumerate(candles):
        pc = candles[i - 1][4] if i else c[1]
        ema = c[4] if ema is None else c[4] * a + ema * (1 - a)
        rows.append((c[4], ema, max(c[2], pc) - min(c[3], pc)))
        if len(rows) < 40:
            continue
        close, e, _ = rows[-1]
        atr = sum(r[2] for r in rows[-14:]) / 14
        if atr <= 0:
            continue
        dist, slope = (close - e) / atr, (e - rows[-6][1]) / atr
        out.append((c[0] + period, "bull" if dist >= 0.75 and slope > 0 else "bear" if dist <= -0.75 and slope < 0 else "side"))
    return out


def at(series, ts):
    i = bisect.bisect_right([x[0] for x in series], ts) - 1
    return series[i][1] if i >= 0 else None


def with_trend(bias, side):
    return (bias == "bull" and side == "long") or (bias == "bear" and side == "short")


# ----------------------------------------------------------------- the account

def account(alerts, variant, slot2_on=True):
    busy, slot2_taken, trades = {}, [], []
    for a in alerts:
        t0, sym, side = a["alert_ts"], a["symbol"], a["side"]
        if busy.get(sym, 0) > t0:
            continue
        wt = with_trend(a["btc4h"], side)
        setup = None
        if slot2_on and wt and a["mv"] in ("with", "flat") and sum(1 for x in slot2_taken if t0 - DAY < x <= t0) < SLOT2_CAP:
            setup = "slot2"
        elif a["level"] == "BR":
            setup = "trend" if sym in TOP30 and wt else "break"
        elif sym in TOP30 and wt:
            setup = "trend"
        if setup is None:
            continue
        w = a["walks"][f"{setup}|{variant}"]
        if w.get("news"):
            continue
        if setup == "slot2":
            slot2_taken.append(t0)
        if w["outcome"] in ("open", "waiting"):
            busy[sym] = float("inf")
        elif w["outcome"] == "no fill":
            busy[sym] = t0 + FILL_SECONDS
        else:
            busy[sym] = w["exit_ts"]
        trades.append({**{k: a[k] for k in ("symbol", "level", "side", "entry", "sl", "alert_ts", "btc4h", "mv")}, "setup": setup, **w})
    return trades


def stats(rows):
    done = [t for t in sorted(rows, key=lambda t: t.get("exit_ts", 0)) if t.get("r") is not None]
    if not done:
        return None
    rs = [t["r"] for t in done]
    eq = peak = dd = 0.0
    run = worst = 0
    for r in rs:
        eq += r
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
        run = run + 1 if r < 0 else 0
        worst = max(worst, run)
    win, loss = sum(r for r in rs if r > 0), -sum(r for r in rs if r < 0)
    return {"n": len(rs), "won": sum(r > 0 for r in rs) / len(rs) * 100, "tot": sum(rs), "avg": sum(rs) / len(rs),
            "pf": win / loss if loss else float("inf"), "dd": dd, "run": worst,
            "full": sum(1 for t in done if t["outcome"] == "SL")}


HEAD = "| Exits | Trades | Won | Full -1R | Total R | R/trade | PF | Max DD | Worst run |\n|---|---|---|---|---|---|---|---|---|"


def row(name, rows):
    st = stats(rows)
    if not st:
        return f"| {name} | 0 | | | | | | | |"
    return (f"| {name} | {st['n']} | {st['won']:.0f}% | {st['full']} | {st['tot']:+.1f}R | {st['avg']:+.3f}R | {st['pf']:.2f} | "
            f"-{st['dd']:.1f}R | {st['run']} |")


def main(since_text):
    since = int(datetime.fromisoformat(since_text).replace(tzinfo=IST).timestamp())
    now = int(time.time())
    symbols = list(dict.fromkeys(list(config.CRYPTO_WATCHLIST)))
    alerts, failed = [], []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for symbol, res in zip(symbols, pool.map(lambda x: _safe(x, since, now), symbols)):
            if res is None:
                failed.append(symbol)
                continue
            print(f"{symbol}: {len(res)} alerts", flush=True)
            alerts += res
    alerts.sort(key=lambda t: t["alert_ts"])
    b4 = bitunix_candles("BTCUSD", "4h", since - 60 * DAY, now)
    b15 = bitunix_candles("BTCUSD", "15m", since - 3 * DAY, now)
    series = trend_series([c for c in b4 if min(c[1:5]) > 0], 4 * 3600)
    close15 = {c[0]: c[4] for c in b15}
    for a in alerts:
        a["btc4h"] = at(series, a["alert_ts"])
        last = a["alert_ts"] // 900 * 900 - 900
        p = next((close15[t] for t in range(last, last - 4 * 900, -900) if t in close15), None)
        q = next((close15[t] for t in range(last - DAY, last - DAY - 4 * 900, -900) if t in close15), None)
        mv = None if not p or not q else (p - q) / q * 100
        a["mv"] = None if mv is None else "flat" if abs(mv) < MV_PCT else "with" if (mv > 0) == (a["side"] == "long") else "against"

    periods = [("Jan 2025 - now", since), ("Sep 2026 - now", datetime(2026, 9, 1, tzinfo=IST).timestamp()),
               ("1 Nov - now", datetime(2026, 11, 1, tzinfo=IST).timestamp()),
               ("7-21 Dec (the losing run)", datetime(2026, 12, 7, tzinfo=IST).timestamp())]
    text = [f"# Live bot exits + Trendline slot 2, replayed {since_text} to {ist(now)[:16]} IST", "",
            "Whole crypto watchlist, 1D TL touch + break, the live bot's routing (slot 2 first, then breaks / with-trend). "
            "R after fees. " + (f"FAILED: {', '.join(failed)}." if failed else "No symbol failed."), ""]
    books = {}
    for slot2_on in (True, False):
        for v in VARIANTS:
            books[(slot2_on, v)] = account(alerts, v, slot2_on)
    for label, start in periods:
        inp = lambda rows: [t for t in rows if t["alert_ts"] >= start]
        text += [f"## {label}", "", "### Whole bot as live now (with Trendline slot 2)", "", HEAD]
        text += [row(v, inp(books[(True, v)])) for v in VARIANTS]
        text += ["", "### Whole bot without Trendline slot 2 (own setups only)", "", HEAD]
        text += [row(v, inp(books[(False, v)])) for v in VARIANTS]
        text += ["", "### By setup, bot's exits now (with slot 2)", "", HEAD]
        now_rows = inp(books[(True, "Now (bot's exits)")])
        for setup in ("slot2", "break", "trend"):
            for lvl in ("touch", "BR"):
                text.append(row(f"{setup} {lvl}", [t for t in now_rows if t["setup"] == setup and t["level"] == lvl]))
        text += ["", "### Slot 2 trades, by exit variant", "", HEAD]
        text += [row(v, [t for t in inp(books[(True, v)]) if t["setup"] == "slot2"]) for v in VARIANTS]
        text.append("")
    text += ["## Trades 7 Dec - now (whole bot, exits now)", "```"]
    for t in books[(True, "Now (bot's exits)")]:
        if t["alert_ts"] >= periods[3][1]:
            r = t.get("r")
            text.append(f"{ist(t['alert_ts'])} {t['symbol']:12} {t['setup']:5} {t['level']:5} {t['side']:5} btc4h {t['btc4h']} mv {t['mv']} "
                        f"entry {t['entry']:.6g} sl {t['sl']:.6g} ({t['risk_pct']:.2f}%) {t['outcome']} best {t.get('best_r')}"
                        + ("" if r is None else f" {r:+.3f}R"))
    text.append("```")
    text += ["", "## Losers that went green first (exits now, closed at a full stop)", "", "| Period | Full stops | reached +0.5R | +0.75R |", "|---|---|---|---|"]
    for label, start in periods:
        sl = [t for t in books[(True, "Now (bot's exits)")] if t["alert_ts"] >= start and t["outcome"] == "SL"]
        text.append(f"| {label} | {len(sl)} | {sum(1 for t in sl if (t.get('best_r') or 0) >= 0.5)} | "
                    f"{sum(1 for t in sl if (t.get('best_r') or 0) >= 0.75)} |")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"SUMMARY_{since_text}.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n".join(text))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2025-01-01")
    main(ap.parse_args().since)
