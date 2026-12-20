"""Research only (lakky, 2026-12-20): "after certain R i want to switch to 9ema trail" - the
9 EMA trail from Trading With Sidhant's 9-20 EMA video (7:20-8:00): a candle closing below the
9 EMA does not exit; you exit only if that candle's low breaks (mirror for a sell).

Same alerts, entries, first stops, fees and 15m walk as tl_trail_exit_backtest.py (TL touches +
breaks, 1D + 4H, crypto watchlist, Bitunix). Exits:

  2R fixed         stop or a 2R target (lakky: every backtest with 2R, not 1R)
  Bot exits        1.5R + Trail TP +0.25R / 0.5R behind, SL shift +1R -> +0.75R (live bot's break exits)
  EMA9 from fill   9 EMA trail from the fill (the earlier test)
  EMA9 @X          the alert's SL only, no target, until price has traded +X R; from then each candle
                   that closes past the 9 EMA moves the stop to its low / high (never back).
                   X = 0.5, 1, 1.5, 2, 3
  ... +BE          at +X R the stop also goes to entry
  ... low TF       the 9 EMA read one timeframe lower (1D alert -> 4h candles, 4H alert -> 1h),
                   as the video does (1h execution, 4h trend)

    PYTHONPATH=research python research/tl_ema9_switch_backtest.py --since 2026-06-20
"""
from __future__ import annotations

import argparse
import collections
import gzip
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import tl_trail_exit_backtest as tx  # noqa: E402
from journal_fib_setup_backtest import DAY, IST, ist, news_overlap, stats  # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "tl_ema9_switch"
SWITCH_AT = (0.5, 1.0, 1.5, 2.0, 3.0)
RULES = ["2R fixed", "Bot exits", "EMA9 from fill"]
for _low in (False, True):
    for _be in (False, True):
        for _x in SWITCH_AT:
            RULES.append(f"EMA9 @{_x:g}R" + (" +BE" if _be else "") + (" low TF" if _low else ""))


def parse(rule):
    x = float(rule.split("@")[1].split("R")[0])
    return x, "+BE" in rule, "low TF" in rule


def walk_switch(entry, stop0, s, fine, k0, ch, fill_secs, x, be):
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
    fee = FEE_R = tx.FEE / rp

    stop, why, on = stop0, "SL", False
    for k in range(fi, len(fine)):
        b = fine[k]
        if hit(b, stop):
            r = R(stop) - stop / entry * tx.SLIP / rp - FEE_R
            return {**res, "outcome": why, "r": r, "exit_ts": b[0], "switched": on}
        if not on and k > fi and R(b[1] if s > 0 else b[2]) >= x - 1e-9:
            on = True
            if be and s * (entry - stop) > 0:
                stop, why = entry, "BE"
        if not on:
            continue
        end = b[0] + 900
        if end % ch.sec:
            continue
        i = ch.at.get(end - ch.sec)
        if i is None:
            continue
        if s * (ch.c[i] - ch.e9[i]) < 0:
            lvl = ch.l[i] if s > 0 else ch.h[i]
            if s * (lvl - stop) > 0:
                stop, why = lvl, "EMA9 low"
    return {**res, "outcome": "open", "open_r": R(fine[-1][3]) - fee, "switched": on}


def symbol_trades(symbol, since, now):
    alerts, fine, charts, hourly = tx.symbol_setup(symbol, since, now)
    lower = {"1d": charts["4h"], "4h": tx.Chart([c for c in hourly if c[0] + 3600 <= now], "1h")}
    got = []
    for tf, kind, side, entry, sl, ts, k0 in alerts:
        s = -1 if side == "short" else 1
        base = {"symbol": symbol, "tf": tf, "kind": kind, "side": side, "entry": entry, "sl": sl, "alert_ts": ts}
        fill_secs = tx.FILL_SECONDS[tf] if kind == "touch" else 900
        for rule in RULES:
            if rule in ("2R fixed", "Bot exits"):
                w = tx.walk(rule, entry, sl, s, fine, k0, charts[tf], fill_secs)
            elif rule == "EMA9 from fill":
                w = tx.walk("EMA9 low", entry, sl, s, fine, k0, charts[tf], fill_secs)
            else:
                x, be, low = parse(rule)
                w = walk_switch(entry, sl, s, fine, k0, lower[tf] if low else charts[tf], fill_secs, x, be)
            w["news"] = w.get("fill_ts") is not None and news_overlap(w["fill_ts"], w["fill_ts"] + 900)
            got.append({**base, "rule": rule, **w})
    return got


def _safe(symbol, since, now):
    try:
        return symbol_trades(symbol, since, now)
    except Exception as error:  # noqa: BLE001
        print(f"{symbol} failed: {error!r}")
        return None


HEAD = ("| Exit | Closed | Won | Total R | R/trade | w/o top 1% wins | Median | %/trade | PF | Max DD | Avg hold | "
        "Months up | Open |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|")


def row(name, rows):
    rows = sorted(rows, key=lambda t: t["alert_ts"])
    st = stats(rows)
    opened = sum(1 for t in rows if t.get("outcome") == "open")
    if not st:
        return f"| {name} | 0 | | | | | | | | | | | {opened} |"
    done = [t for t in rows if t.get("r") is not None]
    rs = sorted(t["r"] for t in done)
    top = max(1, len(rs) // 100)
    trim = sum(rs[:-top]) / (len(rs) - top) if len(rs) > top else 0
    hold = sum(t["exit_ts"] - t["fill_ts"] for t in done) / len(done) / DAY
    mon = collections.defaultdict(float)
    for t in done:
        mon[datetime.fromtimestamp(t["alert_ts"], timezone.utc).strftime("%Y-%m")] += t["r"]
    up = sum(1 for v in mon.values() if v > 0)
    return (f"| {name} | {st['n']} | {st['wins'] / st['n'] * 100:.0f}% | {st['tot']:+.1f}R | {st['avg']:+.3f}R | "
            f"{trim:+.3f}R | {statistics.median(rs):+.2f}R | {st['pct']:+.2f}% | {st['pf']:.2f} | -{st['dd']:.1f}R | "
            f"{hold:.1f}d | {up}/{len(mon)} | {opened} |")


def report(since_text, got, failed, now):
    ok = [t for t in got if t.get("fill_ts") is not None and not t.get("news")]
    alerts = len({(t["symbol"], t["tf"], t["alert_ts"], t["kind"]) for t in got})
    news = len({(t["symbol"], t["tf"], t["alert_ts"], t["kind"]) for t in got if t.get("news")})
    by = collections.defaultdict(dict)
    for t in ok:
        by[(t["symbol"], t["tf"], t["kind"], t["alert_ts"], t["entry"])][t["rule"]] = t
    text = [f"# 9 EMA trail after +X R - TL alerts {since_text} to {ist(now)[:10]}", "",
            f"{alerts} TL alerts (1D + 4H, touches + breaks), Bitunix, walked on 15m, fees in. {news} news fills left out. "
            + (f"FAILED: {', '.join(failed)}." if failed else "No symbol failed."), "",
            "Tables use only trades closed under every exit (same trades for each row). "
            "'w/o top 1% wins' = R/trade with the biggest 1% of wins removed. Months up = months with a positive total."]
    for tf in ("1d", "4h"):
        for kind in ("break", "touch"):
            common = [v for k, v in by.items() if k[1] == tf and k[2] == kind and all(v.get(r, {}).get("r") is not None for r in RULES)]
            text += ["", f"### {tf.upper()} {kind}es ({len(common)} trades)" if kind == "touch"
                     else f"### {tf.upper()} breaks ({len(common)} trades)", "", HEAD]
            text += [row(rule, [v[rule] for v in common]) for rule in RULES]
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
    ap.add_argument("--since", default="2026-06-20")
    main(ap.parse_args().since)
