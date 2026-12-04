"""lakky's journal setup (v12-04.223, 2026-12-04: "i want to implement this one only for now"),
replayed independently of the journal's code.

Signals > Trendline alerts: CRYPTO 1D, crypto only, Top 30 coins (30-day volume on both CoinDCX
and Delta, 14 Nov 2026), Type All (TL touches + TL BROKEN), BTC day = With trend:
  - BTC day (journal mktTrend): at 00:00 UTC, from closed Delta BTCUSD daily candles - Bullish when
    the last close is >= 0.75 ATR14 above its EMA20 and the EMA is above 5 days before; Bearish the
    mirror; else Sideways. With trend = a buy on a Bullish day or a sell on a Bearish day.
  - SL wick or body at least 0.75% past the alert's entry (journal_fib_setup_backtest.wick_body_stop)
  - Early entry 0.2%: a touch's limit sits 0.2% before the entry (above for a buy); the plan is
    scored at the alert's entry, R counted from the fill: R' = (R x risk - 0.2) / (risk + 0.2).
    Breaks keep their market entry.
  - Exit 1.5R, SL shift at +1R to +0.5R, Trail TP +0.5R steps 0.5R behind (never under 1.5R),
    held till TP / SL, fill within 20 days, fees 0.0826% on the fill's stop %, stop slip 0.05%.

Jobs:
  journal  - the journal's own alerts (fibtl rebuild before its cutoff, live after) since 1 Jun,
             Delta 15m / 1d, Delta BTC - to check the journal's 216 alerts / +0.18R.
  replay   - every 1D TL touch + break today's rules would have sent, whole crypto watchlist,
             Bitunix, from --since. Fills within 15 min of US CPI / PPI / FOMC left out.
             Also: BTC trend read on the alert day's own close (look-ahead) for contrast, top 30
             vs the other watchlist coins (survivorship), and BTC trend from Bitunix vs Delta.

    PYTHONPATH=research python research/tl_with_trend_backtest.py journal STATE_DIR
    PYTHONPATH=research python research/tl_with_trend_backtest.py replay --since 2026-09-01
"""
from __future__ import annotations

import argparse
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
from journal_fib_setup_backtest import (DAY, IST, delta, delta_name, ist, load, news_overlap,  # noqa: E402
                                        stats, wick_body_stop)
from journal_tl_setup_backtest import BREAK_RULE  # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "tl_with_trend"
TOP30 = ("BTC ETH ZEC SOL HYPE XRP NEAR 1000PEPE BNB DOGE ENA WLD UNI SUI ADA LINK AVAX INJ FIL AAVE TAO "
         "TRUMP ARB PENGU ONDO TRX ASTER ETHFI ETC OP").split()
TOP30 = tuple(s + "USD" for s in TOP30)
TARGET, SHIFT_AT, SHIFT_TO, STEP, GAP = 1.5, 1.0, 0.5, 0.5, 0.5
EARLY = 0.2
FEE, SLIP = 0.0826, 0.05
FILL_SECONDS = 20 * DAY
EMA_N, ATR_N, SLOPE_N, BAND, WARM = 20, 14, 5, 0.75, 40


# ----------------------------------------------------------------- BTC day (journal mktTrend)

def btc_bias(daily, now, same_day=False):
    """{UTC day start: bull / bear / side}. Default: the day is read from the candle before it
    (the journal's way, known at 00:00 UTC). same_day=True files each day under its own close
    (look-ahead, for contrast)."""
    rows, ema = [], None
    a = 2 / (EMA_N + 1)
    closed = [c for c in daily if c[0] + DAY <= now]
    for i, c in enumerate(closed):
        pc = closed[i - 1][4] if i else c[1]
        ema = c[4] if ema is None else c[4] * a + ema * (1 - a)
        rows.append((c[0], c[4], ema, max(c[2], pc) - min(c[3], pc)))
    out = {}
    for i in range(max(WARM, ATR_N, SLOPE_N + 1) - 1, len(rows)):
        d, close, e, _tr = rows[i]
        atr = sum(r[3] for r in rows[i - ATR_N + 1:i + 1]) / ATR_N
        if atr <= 0:
            continue
        dist, slope = (close - e) / atr, (e - rows[i - SLOPE_N][2]) / atr
        bias = "bull" if dist >= BAND and slope > 0 else "bear" if dist <= -BAND and slope < 0 else "side"
        out[d if same_day else d + DAY] = bias
    return out


def rel(bias, side):
    if bias not in ("bull", "bear"):
        return None
    return "with" if (bias == "bull") == (side != "short") else "against"


# ----------------------------------------------------------------- the walk (journal tgtWalk + tgtScore)

def walk(entry, fill, stop0, s, bars, t0):
    """bars = [ts, h, l, c, seconds]; candles opening at / after t0 only. The plan is walked at
    the alert's entry; the fill at `fill` (early entry) or entry."""
    rp = abs(entry - stop0) / entry * 100
    fp = abs(fill - stop0) / fill * 100
    adv = s * (fill - entry) / entry * 100
    bars = [b for b in bars if b[0] >= t0]
    mv = lambda px: s * (px - entry) / entry * 100 / rp
    hit = lambda b, lvl: (b[2] <= lvl) if s > 0 else (b[1] >= lvl)
    fi = next((i for i, b in enumerate(bars) if b[0] < t0 + FILL_SECONDS and hit(b, fill)), None)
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
    stop, why, tgt = None, "", TARGET

    def lift(best):
        nonlocal stop, why, tgt
        while best >= tgt - 1e-9:
            lvl = max(TARGET, tgt - GAP)
            if stop is None or lvl > stop + 1e-9:
                stop, why = lvl, "Trail TP"
            tgt += STEP
        if best >= SHIFT_AT - 1e-9 and (stop is None or SHIFT_TO > stop + 1e-9):
            stop, why = SHIFT_TO, "SL shift"

    best = max(0.0, mv(f[3]))
    lift(best)
    for b in bars[fi + 1:]:
        lvl = stop0 if stop is None else entry * (1 + s * stop * rp / 100)
        if hit(b, lvl):
            r0 = sl_r if stop is None else stop - (1 + s * stop * rp / 100) * SLIP / rp
            return {**res, "outcome": "SL" if stop is None else why, "r": conv(r0), "exit_ts": b[0], "best_r": round(best, 3)}
        best = max(best, mv(b[1] if s > 0 else b[2]))
        lift(best)
    return {**res, "outcome": "open", "best_r": round(best, 3)}


def play(tag, symbol, side, entry, alert_sl, t0, daily, fine):
    s = -1 if side == "short" else 1
    base = {"symbol": symbol, "level": tag, "side": side, "entry": entry, "alert_sl": alert_sl, "alert_ts": t0}
    stop, _sc = wick_body_stop(daily, t0, entry, s)
    if stop is None:
        return {**base, "outcome": "no stop", "risk_pct": 0.0}
    fill = entry if tag == "BR" else entry * (1 + s * EARLY / 100)
    w = walk(entry, fill, stop, s, fine, t0)
    w["news"] = w.get("fill_ts") is not None and news_overlap(w["fill_ts"], w["fill_ts"] + 900)
    return {**base, "sl": stop, **w}


# ----------------------------------------------------------------- report helpers

HEAD = ("| Set | Alerts | Closed | Won | Total R | R/trade | %/trade | PF | Max DD |\n"
        "|---|---|---|---|---|---|---|---|---|")


def row(name, rows):
    rows = sorted(rows, key=lambda t: t["alert_ts"])
    st = stats(rows)
    if not st:
        return f"| {name} | {len(rows)} | 0 | | | | | | |"
    return (f"| {name} | {len(rows)} | {st['n']} | {st['wins'] / st['n'] * 100:.0f}% | {st['tot']:+.1f}R | "
            f"{st['avg']:+.3f}R | {st['pct']:+.2f}% | {st['pf']:.2f} | -{st['dd']:.1f}R |")


def split_rows(name, rows):
    done = sorted([t for t in rows if t.get("r") is not None], key=lambda t: t["alert_ts"])
    k = int(len(done) * 0.6)
    return [row(f"{name}: older 60%", done[:k]), row(f"{name}: newest 40%", done[k:])]


def without_best(name, rows, n=3):
    by = {}
    for t in rows:
        if t.get("r") is not None:
            by[t["symbol"]] = by.get(t["symbol"], 0) + t["r"]
    best = sorted(by, key=by.get, reverse=True)[:n]
    return row(f"{name} without best {n} coins ({', '.join(b.replace('USD', '') for b in best)})",
               [t for t in rows if t["symbol"] not in best])


def bootstrap(rows, n=4000):
    import random
    rs = [t["r"] for t in rows if t.get("r") is not None]
    if len(rs) < 10:
        return ""
    rnd = random.Random(7)
    means = sorted(sum(rnd.choice(rs) for _ in rs) / len(rs) for _ in range(n))
    return f"{means[int(n * 0.025)]:+.3f}R to {means[int(n * 0.975)]:+.3f}R"


def report(title, intro, got, out_name, extra=()):
    ok = [t for t in got if t["outcome"] != "no stop" and not t.get("news")]
    news = sum(1 for t in got if t.get("news"))
    nostop = sum(1 for t in got if t["outcome"] == "no stop")
    wt = [t for t in ok if t["rel"] == "with"]
    at = [t for t in ok if t["rel"] == "against"]
    sd = [t for t in ok if t["rel"] is None]
    la = [t for t in ok if t["rel_same"] == "with"]
    kind = lambda rows, k: [t for t in rows if t["level"] == k]
    top = lambda rows: [t for t in rows if t["symbol"] in TOP30]
    rest = lambda rows: [t for t in rows if t["symbol"] not in TOP30]
    text = [f"# {title}", "", intro, f"{news} fills within 15 min of US CPI / PPI / FOMC left out; {nostop} alerts with no "
            "wick/body stop 0.75% past entry left out.", "", "## Top 30, BTC day", "", HEAD,
            row("All days", top(ok)), row("**With trend (journal, prev close)**", top(wt)),
            row("With trend, touches", kind(top(wt), "touch")), row("With trend, breaks", kind(top(wt), "BR")),
            row("Against trend", top(at)), row("Sideways day", top(sd)),
            row("With trend, same-day close (look-ahead)", top(la)),
            row("Touches, all days", kind(top(ok), "touch")), row("Breaks, all days", kind(top(ok), "BR")),
            "", f"With trend top 30: 95% range of R/trade {bootstrap(top(wt))}", "",
            "## Holds up / survivorship", "", HEAD] + split_rows("With trend top 30", top(wt)) + [
            without_best("With trend top 30", top(wt)),
            row("With trend, buys", [t for t in top(wt) if t["side"] == "long"]),
            row("With trend, sells", [t for t in top(wt) if t["side"] == "short"]),
            row("With trend, other watchlist coins (not top 30)", rest(wt)),
            row("All days, other watchlist coins", rest(ok)), *extra,
            "", "## By month (with trend, top 30)", "", HEAD]
    for m in sorted({ist(t["alert_ts"])[:7] for t in ok}):
        text.append(row(m, [t for t in top(wt) if ist(t["alert_ts"])[:7] == m]))
    text += ["", "## By coin (with trend, top 30)", "", HEAD]
    text += [row(sym, [t for t in wt if t["symbol"] == sym]) for sym in TOP30]
    text += ["", "## Trades (with trend, top 30)", "```"]
    for t in sorted(top(wt), key=lambda t: t["alert_ts"]):
        r = t.get("r")
        text.append(f"{ist(t['alert_ts'])} {t['symbol']:12} {t['level']:5} {t['side']:5} entry {t['entry']:.6g} sl {t.get('sl', 0):.6g} "
                    f"({t['risk_pct']:.2f}%) fill {ist(t['fill_ts']) if t.get('fill_ts') else '-'} "
                    f"exit {ist(t['exit_ts']) if t.get('exit_ts') else '-'} {t['outcome']}" + ("" if r is None else f" {r:+.3f}R"))
    text.append("```")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"trades_{out_name}.json").write_text(json.dumps(got, indent=0))
    (OUT / f"SUMMARY_{out_name}.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n".join(text[:text.index("## Trades (with trend, top 30)")]))


# ----------------------------------------------------------------- job 1: the journal's alerts

def journal(state, since, now):
    state = Path(state)
    meta = json.loads((state / "fibtl_rebuild_meta.json").read_text())
    cutoff = datetime.fromisoformat(meta["cutoff"]).timestamp()
    res = json.loads((state / "fibtl_rebuild_results.json").read_text())
    ok = lambda r: (r.get("kind") == "trendline" and r.get("tf") == "1d" and r.get("market") == "crypto"
                    and since <= r.get("sent_ts", 0) <= now and r.get("plan"))
    recs = [dict(r, rb=True) for r in load(state / "fibtl_rebuild_records.jsonl") if ok(r) and r["sent_ts"] < cutoff
            and not (res.get(r["id"]) or {}).get("news_window")]
    recs += [r for r in load(state / "fib_trendline_alert_records.jsonl") if ok(r) and r["sent_ts"] >= cutoff]
    crypto = set(config.CRYPTO_WATCHLIST) | set(TOP30)
    recs = [r for r in recs if r["symbol"] in crypto]
    recs.sort(key=lambda r: r["sent_ts"])
    btc = delta("BTCUSD", 1440, "1d", now - 400 * DAY, now)       # the journal's 400-day read
    bias, bias_same = btc_bias(btc, now), btc_bias(btc, now, same_day=True)
    cache = {}

    def candles(sym):
        if sym not in cache:
            d = delta_name(sym)
            cache[sym] = {"1d": delta(d, 1440, "1d", since - 320 * DAY, now) if d else [],
                          "15m": [[b[0], b[2], b[3], b[4], 900] for b in delta(d, 15, "15m", since - DAY, now)] if d else []}
        return cache[sym]

    got = []
    for rec in recs:
        p = rec["plan"]
        s = -1 if p["side"] == "short" else 1
        c = candles(rec["symbol"])
        t0 = rec["sent_ts"] // 60 * 60
        broken = bool(rec.get("broken"))
        start = t0
        if rec.get("rb") and not broken:
            edge = p["entry"] * (1 + s * 0.0075)
            first = next((b for b in c["15m"] if b[0] + 900 > t0 and ((b[2] <= edge) if s > 0 else (b[1] >= edge))), None)
            start = first[0] + 900 if first else now
        t = play("BR" if broken else "touch", rec["symbol"], p["side"], p["entry"], p["sl"], start, c["1d"], c["15m"])
        t["alert_ts"] = t0
        day = t0 - t0 % DAY
        t["bias"], t["rel"], t["rel_same"] = bias.get(day), rel(bias.get(day), p["side"]), rel(bias_same.get(day), p["side"])
        got.append(t)
    report(f"Journal's own alerts, CRYPTO 1D TL, {ist(since)[:10]} to {ist(now)[:10]}",
           "Journal screen (v12-04.223, All, Top 30, With trend): 216 alerts; older 60% +0.21R (129), newest 40% +0.14R (78), "
           "95% range +0.02 to +0.35R. Delta 15m / 1d, Delta BTCUSD for the BTC day; rebuilt touches fill only after the "
           "candle that reached the 0.75% band.", got, "journal")


# ----------------------------------------------------------------- job 2: today's rules, replayed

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
    opens = {c[0]: c[1] for c in raw}
    band = fbt.band_for("1d")
    out = []
    for t in fbt.replay(CRYPTO, symbol, "1d", daily, four, now):
        if t["kind"] != "trendline" or t["alert_ts"] < since:
            continue
        p = t["plan"]
        s = -1 if p["side"] == "short" else 1
        edge = p["entry"] * (1 + s * band)
        t0 = next((b[0] + 900 for b in fine if t["alert_ts"] <= b[0] < t["alert_ts"] + 4 * 3600
                   and ((b[2] <= edge) if s > 0 else (b[1] >= edge))), t["alert_ts"] + 4 * 3600)
        out.append(play("touch", symbol, p["side"], p["entry"], p["sl"], t0, daily, fine))
    for t in tlb.breaks(CRYPTO, symbol, "1d", daily, four, now, since, rules=BREAK_RULE):
        k = next((b[0] for b in fine if b[0] >= t["alert_ts"]), None)
        if k is None:
            continue
        entry, sl, s = opens[k], t["plan"]["sl"], 1 if t["plan"]["side"] == "long" else -1
        if (sl >= entry) if s > 0 else (sl <= entry):
            continue
        out.append(play("BR", symbol, t["plan"]["side"], entry, sl, k, daily, fine))
    return out


def _safe(symbol, since, now):
    try:
        return symbol_alerts(symbol, since, now)
    except Exception as error:  # noqa: BLE001
        print(f"{symbol} failed: {error!r}")
        return None


def replay(since_text):
    since = int(datetime.fromisoformat(since_text).replace(tzinfo=IST).timestamp())
    now = int(time.time())
    symbols = list(dict.fromkeys(list(TOP30) + list(config.CRYPTO_WATCHLIST)))
    got, failed = [], []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for symbol, res in zip(symbols, pool.map(lambda x: _safe(x, since, now), symbols)):
            if res is None:
                failed.append(symbol)
                continue
            print(f"{symbol}: {len(res)} alerts")
            got += res
    got.sort(key=lambda t: t["alert_ts"])
    bx = bitunix_candles("BTCUSD", "1d", HISTORY_START, now)
    dx = delta("BTCUSD", 1440, "1d", since - 400 * DAY, now)
    bias, bias_same, bias_d = btc_bias(bx, now), btc_bias(bx, now, same_day=True), btc_bias(dx, now)
    for t in got:
        day = t["alert_ts"] - t["alert_ts"] % DAY
        t["bias"], t["rel"], t["rel_same"] = bias.get(day), rel(bias.get(day), t["side"]), rel(bias_same.get(day), t["side"])
        t["rel_delta"] = rel(bias_d.get(day), t["side"])
    ok = [t for t in got if t["outcome"] != "no stop" and not t.get("news") and t["symbol"] in TOP30]
    agree = sum(1 for t in got if t["rel"] == t["rel_delta"])
    extra = [row("With trend, BTC day from Delta BTCUSD instead", [t for t in ok if t["rel_delta"] == "with"]),
             f"| (BTC day Bitunix vs Delta agree on {agree} of {len(got)} alerts) | | | | | | | | |"]
    report(f"Journal 1D TL with-trend setup, today's rules replayed - {since_text} to {ist(now)[:10]}",
           "TL touch + TL BROKEN, 1D, Bitunix 1d/4h/15m, BTC day from Bitunix BTC daily (journal rule). "
           + (f"FAILED symbols: {', '.join(failed)}." if failed else "No symbol failed."), got, since_text)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("job", choices=("journal", "replay"))
    ap.add_argument("state", nargs="?")
    ap.add_argument("--since", default="2026-09-01")
    ap.add_argument("--from-ist", default="2026-06-01T00:00")
    a = ap.parse_args()
    if a.job == "journal":
        journal(a.state, datetime.fromisoformat(a.from_ist).replace(tzinfo=IST).timestamp(), time.time())
    else:
        replay(a.since)
