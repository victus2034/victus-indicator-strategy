"""BTC day audit + hourly trend test (lakky, 2026-12-05: "deep audit of btc day and trend and do a hourly
change the trend and check does it make sense or not and is it able to make changes according to trend").

Part 1, audit of the BTC day the live bot and the journal use (coindcx_live.btc_bias / journal mktTrend):
  - live code vs the research port vs an independent pandas re-calc, every UTC day since 2025-01-01
  - Bitunix (bot) vs Delta (journal) BTC daily, and the bot's 320-day window vs full history
  - a day-by-day table (close, EMA20, ATR14, distance, slope, label) for a hand check
Part 2, hourly trends - each label read at an alert from candles closed by then (no look-ahead):
  daily      the live BTC day (fixed at 00:00 UTC)
  daily+1h   the same daily calc refreshed every hour, today's forming candle counted (close = last 1h close)
  4h         the same calc (EMA20, ATR14, 5-bar slope, 0.75 ATR) on 4h candles
  1h         the same calc on 1h candles
  agree      daily and daily+1h both with the trade
  - how fast each turns after BTC's big swings (10% zigzag on 1h closes), flips a month, 24h forward move
  - the 1D TL with-trend setup (top 30, touch + break, journal exits) re-filtered with each label, on the
    trades of research/out/tl_with_trend (replayed 2026-12-04; CPI / PPI / FOMC 15-min fills left out there).

    PYTHONPATH=research python research/btc_trend_audit.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import coindcx_live  # noqa: E402
from fib_trendline_data import HISTORY_START, bitunix_candles  # noqa: E402
from journal_fib_setup_backtest import DAY, delta, ist, stats  # noqa: E402
from tl_with_trend_backtest import TOP30, btc_bias as research_bias  # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "btc_trend"
TRADES = Path(__file__).resolve().parent / "out" / "tl_with_trend"
EMA_N, ATR_N, SLOPE_N, BAND, WARM = 20, 14, 5, 0.75, 40
START = 1735689600  # 2025-01-01 00:00 UTC
HOUR = 3600


def label(dist, slope):
    return "bull" if dist >= BAND and slope > 0 else "bear" if dist <= -BAND and slope < 0 else "side"


# ---------------------------------------------------------------- independent re-calc (pandas, not the bot's loop)

def pandas_labels(candles, period):
    """{close_ts: (label, close, ema, atr, dist, slope)} for each candle once WARM are in; label usable from close_ts."""
    df = pd.DataFrame(candles, columns=["t", "o", "h", "l", "c"]).astype(float)
    prev = df["c"].shift(1).fillna(df["o"])
    tr = pd.concat([df["h"], prev], axis=1).max(axis=1) - pd.concat([df["l"], prev], axis=1).min(axis=1)
    ema = df["c"].ewm(span=EMA_N, adjust=False).mean()
    atr = tr.rolling(ATR_N).mean()
    dist = (df["c"] - ema) / atr
    slope = (ema - ema.shift(SLOPE_N)) / atr
    out = {}
    for i in range(WARM - 1, len(df)):
        if atr.iloc[i] > 0:
            out[int(df["t"].iloc[i]) + period] = (label(dist.iloc[i], slope.iloc[i]), df["c"].iloc[i], ema.iloc[i],
                                                  atr.iloc[i], dist.iloc[i], slope.iloc[i])
    return out


def series(lbl):
    """sorted [(from_ts, label)] for bisect-style lookup."""
    return sorted((k, v[0] if isinstance(v, tuple) else v) for k, v in lbl.items())


def at(ser, ts, _cache={}):
    import bisect
    key = id(ser)
    if key not in _cache:
        _cache[key] = [s[0] for s in ser]
    i = bisect.bisect_right(_cache[key], ts) - 1
    return ser[i][1] if i >= 0 else None


# ---------------------------------------------------------------- daily calc refreshed each hour

def daily_hourly(daily, hourly):
    """{hour_ts: label}: daily rows closed before the hour's UTC day + today's forming candle from 1h closes."""
    a = 2 / (EMA_N + 1)
    rows, ema = [], None
    for i, c in enumerate(daily):
        pc = daily[i - 1][4] if i else c[1]
        ema = c[4] if ema is None else c[4] * a + ema * (1 - a)
        rows.append((c[0], c[4], ema, max(c[2], pc) - min(c[3], pc)))
    idx = {r[0]: i for i, r in enumerate(rows)}
    out, day_hi, day_lo, day_open, cur = {}, None, None, None, None
    for h in hourly:
        d = h[0] - h[0] % DAY
        if d != cur:
            cur, day_open, day_hi, day_lo = d, h[1], h[2], h[3]
        else:
            day_hi, day_lo = max(day_hi, h[2]), min(day_lo, h[3])
        close_ts = h[0] + HOUR
        j = idx.get(d - DAY)                     # last closed daily row
        if j is None or j < WARM - 1:
            continue
        if close_ts - d >= DAY:                  # the day just closed: the plain daily label takes over at 00:00
            continue
        pc = rows[j][1]
        e = h[4] * a + rows[j][2] * (1 - a)
        tr = max(day_hi, pc) - min(day_lo, pc)
        atr = (sum(r[3] for r in rows[j - ATR_N + 2:j + 1]) + tr) / ATR_N
        if atr <= 0:
            continue
        out[close_ts] = label((h[4] - e) / atr, (e - rows[j + 1 - SLOPE_N][2]) / atr)
    return out


# ---------------------------------------------------------------- swings: how fast each label turns

def zigzag(hourly, pct=10.0):
    """[(ts, price, 'top'|'bottom')] turning points of the 1h closes, each swing >= pct."""
    pts, ext, ext_ts, mode = [], hourly[0][4], hourly[0][0], None
    for h in hourly:
        p, t = h[4], h[0] + HOUR
        if mode in (None, "up") and p > ext or mode == "down" and p < ext:
            ext, ext_ts = p, t
        if mode != "down" and p <= ext * (1 - pct / 100):
            if mode == "up":
                pts.append((ext_ts, ext, "top"))
            mode, ext, ext_ts = "down", p, t
        elif mode != "up" and p >= ext * (1 + pct / 100):
            if mode == "down":
                pts.append((ext_ts, ext, "bottom"))
            mode, ext, ext_ts = "up", p, t
    return pts


def main():
    now = int(time.time())
    OUT.mkdir(parents=True, exist_ok=True)
    bd = bitunix_candles("BTCUSD", "1d", HISTORY_START, now)
    bd = [c for c in bd if c[0] + DAY <= now]
    b4 = [c for c in bitunix_candles("BTCUSD", "4h", START - 60 * DAY, now) if c[0] + 4 * HOUR <= now]
    b1 = [c for c in bitunix_candles("BTCUSD", "1h", START - 30 * DAY, now) if c[0] + HOUR <= now]
    dd = [c for c in delta("BTCUSD", 1440, "1d", START - 400 * DAY, now) if c[0] + DAY <= now]
    text = [f"# BTC day audit + hourly trend test ({ist(now)[:16]} IST)", "",
            f"Bitunix BTC 1d {len(bd)} candles, 4h {len(b4)}, 1h {len(b1)}; Delta BTCUSD 1d {len(dd)}.", ""]

    # ---- part 1: audit
    days = list(range(START, now - now % DAY + 1, DAY))
    live = {d: coindcx_live.btc_bias(bd, d) for d in days}
    live320 = {d: coindcx_live.btc_bias([c for c in bd if c[0] >= d - 320 * DAY], d) for d in days}
    port = research_bias(bd, now)
    pdl = pandas_labels(bd, DAY)
    delta_live = {d: coindcx_live.btc_bias(dd, d) for d in days}
    cmp = lambda other: [d for d in days if live[d] != (other.get(d)[0] if isinstance(other.get(d), tuple) else other.get(d))]
    diffs = {"research port": cmp(port), "independent pandas": cmp(pdl), "bot's 320-day window": cmp(live320),
             "Delta BTC daily (journal)": cmp(delta_live)}
    text += ["## 1. Audit: is the BTC day label computed right?", "",
             f"Days checked: {len(days)} (1 Jan 2025 - today, UTC days).", "", "| Check vs live code | Days that differ |", "|---|---|"]
    for k, v in diffs.items():
        text.append(f"| {k} | {len(v)}" + (f" ({', '.join(ist(d)[:10] for d in v[:8])}{' ...' if len(v) > 8 else ''})" if v else "") + " |")
    cnt = {k: sum(1 for d in days if live[d] == k) for k in ("bull", "bear", "side")}
    flips = sum(1 for a, b in zip(days, days[1:]) if live[a] != live[b])
    text += ["", f"Label mix: bull {cnt['bull']}, bear {cnt['bear']}, sideways {cnt['side']} days; {flips} changes "
             f"({flips / len(days) * 30:.1f} a month).", "",
             "Day by day, last 30 days (UTC day: label = from the candle that closed at its 00:00):", "",
             "| Day | BTC close before | EMA20 | ATR14 | Dist (ATR) | EMA slope 5d (ATR) | Label | Delta label |",
             "|---|---|---|---|---|---|---|---|"]
    for d in days[-30:]:
        v = pdl.get(d)
        if v:
            text.append(f"| {ist(d)[:10]} | {v[1]:,.0f} | {v[2]:,.0f} | {v[3]:,.0f} | {v[4]:+.2f} | {v[5]:+.2f} | "
                        f"**{live[d]}** | {delta_live[d]} |")
    (OUT / "btc_day_labels.json").write_text(json.dumps({str(d): live[d] for d in days}))

    # ---- part 2: hourly labels
    lab = {"daily (live)": series({d: live[d] for d in days if live[d]}),
           "daily+1h refresh": series({**{d: live[d] for d in days if live[d]}, **daily_hourly(bd, b1)}),
           "4h": series(pandas_labels(b4, 4 * HOUR)),
           "1h": series(pandas_labels(b1, HOUR))}
    hours = [h[0] + HOUR for h in b1 if h[0] + HOUR >= START]
    close_at = {h[0] + HOUR: h[4] for h in b1}
    text += ["", "## 2. Does each label follow BTC's trend?", "",
             "Hourly from 1 Jan 2025. Turn lag: after each 10%+ BTC swing top (bottom), hours until the label first "
             "reads bear (bull), and how much of the move was gone by then.", "",
             "| Label | Bull / bear / side (% of hours) | Changes a month | BTC next 24h on bull hours | on bear hours | "
             "Turn lag after tops | after bottoms | Move gone by then |", "|---|---|---|---|---|---|---|---|"]
    swings = zigzag([h for h in b1 if h[0] >= START])
    for name, ser in lab.items():
        ls = [at(ser, t) for t in hours]
        share = {k: sum(1 for x in ls if x == k) / len(ls) * 100 for k in ("bull", "bear", "side")}
        ch = sum(1 for a, b in zip(ls, ls[1:]) if a != b) / len(ls) * 720
        fwd = {"bull": [], "bear": []}
        for t, x in zip(hours, ls):
            if x in fwd and t + DAY in close_at:
                fwd[x].append((close_at[t + DAY] / close_at[t] - 1) * 100)
        lags = {"top": [], "bottom": []}
        gone = []
        for i, (ts, px, kind) in enumerate(swings):
            nxt = swings[i + 1][0] if i + 1 < len(swings) else now
            want = "bear" if kind == "top" else "bull"
            hit = next((t for t in hours if ts <= t <= nxt and at(ser, t) == want), None)
            if hit is None:
                lags[kind].append(None)
                continue
            lags[kind].append((hit - ts) / HOUR)
            far = swings[i + 1][1] if i + 1 < len(swings) else close_at[hours[-1]]
            if far != px:
                gone.append(abs(close_at[hit] - px) / abs(far - px) * 100)
        med = lambda xs: (f"{sorted(x for x in xs if x is not None)[len([x for x in xs if x is not None]) // 2] / 24:.1f} d"
                          f" ({sum(x is None for x in xs)} missed)") if any(x is not None for x in xs) else "-"
        avg = lambda xs: f"{sum(xs) / len(xs):+.2f}%" if xs else "-"
        text.append(f"| {name} | {share['bull']:.0f} / {share['bear']:.0f} / {share['side']:.0f} | {ch:.1f} | "
                    f"{avg(fwd['bull'])} | {avg(fwd['bear'])} | {med(lags['top'])} | {med(lags['bottom'])} | "
                    f"{sum(gone) / len(gone):.0f}% |" if gone else f"| {name} | | | | | | | |")
    text += ["", f"Swings found (10% zigzag, 1h closes): {len(swings)}.", "", "```"]
    text += [f"{ist(ts)[:16]} {kind:6} {px:,.0f}" for ts, px, kind in swings]
    text += ["```", "", "### Around the 4 Dec crash (label at each hour, IST)", "", "```"]
    for t in hours:
        if t >= now - 4 * DAY and (t % (3 * HOUR) == 0):
            text.append(f"{ist(t)[:16]} BTC {close_at[t]:>9,.0f}  " + "  ".join(f"{n.split()[0]}:{at(s, t)}" for n, s in lab.items()))
    text.append("```")

    # ---- part 3: the with-trend setup under each label
    text += ["", "## 3. 1D TL with-trend setup, each label", "",
             "Top 30, TL touch + break, journal exits (1.5R, trail 0.5R, SL shift +1R -> +0.5R), Bitunix replay of "
             "2026-12-04. Fills within 15 min of US CPI / PPI / FOMC left out. Label read from candles closed by the alert.", "",
             "| Period | Label | Trades | Won | Total R | R/trade | %/trade | Max DD |", "|---|---|---|---|---|---|---|---|"]
    rel = lambda b, side: b in ("bull", "bear") and (b == "bull") == (side != "short")
    check = []
    for since in ("2025-01-01", "2026-09-01"):
        got = json.loads((TRADES / f"trades_{since}.json").read_text())
        ok = [t for t in got if t["outcome"] != "no stop" and not t.get("news") and t["symbol"] in TOP30]
        for t in ok:
            d = t["alert_ts"] - t["alert_ts"] % DAY
            check.append((t["rel"] == "with") == rel(live.get(d), t["side"]))
        sets = {n: [t for t in ok if rel(at(s, t["alert_ts"]), t["side"])] for n, s in lab.items()}
        sets["agree (daily and daily+1h)"] = [t for t in sets["daily (live)"] if t in sets["daily+1h refresh"]]
        sets["all days (no filter)"] = ok
        for n, rows in sets.items():
            st = stats(sorted(rows, key=lambda t: t["alert_ts"]))
            if st:
                text.append(f"| {since[:7]} -> now | {n} | {st['n']} | {st['wins'] / st['n'] * 100:.0f}% | {st['tot']:+.1f}R | "
                            f"{st['avg']:+.3f}R | {st['pct']:+.2f}% | -{st['dd']:.1f}R |")
        for n in ("daily (live)", "4h", "1h"):
            done = sorted([t for t in sets[n] if t.get("r") is not None], key=lambda t: t["alert_ts"])
            k = int(len(done) * 0.6)
            for part, rows in (("older 60%", done[:k]), ("newest 40%", done[k:])):
                st = stats(rows)
                if st:
                    text.append(f"| {since[:7]} -> now | {n}, {part} | {st['n']} | {st['wins'] / st['n'] * 100:.0f}% | "
                                f"{st['tot']:+.1f}R | {st['avg']:+.3f}R | {st['pct']:+.2f}% | -{st['dd']:.1f}R |")
        st = stats(sorted([t for t in ok if t["level"] == "BR"], key=lambda t: t["alert_ts"]))
        text.append(f"| {since[:7]} -> now | breaks, all days (no filter) | {st['n']} | {st['wins'] / st['n'] * 100:.0f}% | "
                    f"{st['tot']:+.1f}R | {st['avg']:+.3f}R | {st['pct']:+.2f}% | -{st['dd']:.1f}R |")
        if since == "2025-01-01":
            qrows = []
            for q in sorted({ist(t["alert_ts"])[:4] + "Q" + str((int(ist(t["alert_ts"])[5:7]) - 1) // 3 + 1) for t in ok}):
                cell = []
                for n in ("daily (live)", "4h", "1h"):
                    st = stats(sorted([t for t in sets[n] if ist(t["alert_ts"])[:4] + "Q" + str((int(ist(t["alert_ts"])[5:7]) - 1) // 3 + 1) == q],
                                      key=lambda t: t["alert_ts"]))
                    cell.append(f"{st['avg']:+.2f}R ({st['n']})" if st else "-")
                qrows.append(f"| {q} | " + " | ".join(cell) + " |")
            quarters = ["", "By quarter, R/trade (trades), Jan 2025 -> now:", "", "| Quarter | daily (live) | 4h | 1h |", "|---|---|---|---|"] + qrows
            (OUT / "trade_labels.json").write_text(json.dumps([{"symbol": t["symbol"], "alert_ts": t["alert_ts"], "level": t["level"],
                "side": t["side"], "r": t.get("r"), **{n: at(s, t["alert_ts"]) for n, s in lab.items()}} for t in ok]))
        for n in ("daily+1h refresh", "4h", "1h"):
            for kind in ("touch", "BR"):
                st = stats(sorted([t for t in sets[n] if t["level"] == kind], key=lambda t: t["alert_ts"]))
                if st:
                    text.append(f"| {since[:7]} -> now | {n}, {'touches' if kind == 'touch' else 'breaks'} | {st['n']} | "
                                f"{st['wins'] / st['n'] * 100:.0f}% | {st['tot']:+.1f}R | {st['avg']:+.3f}R | {st['pct']:+.2f}% | -{st['dd']:.1f}R |")
        for kind in ("touch", "BR"):
            st = stats(sorted([t for t in sets["daily (live)"] if t["level"] == kind], key=lambda t: t["alert_ts"]))
            if st:
                text.append(f"| {since[:7]} -> now | daily (live), {'touches' if kind == 'touch' else 'breaks'} | {st['n']} | "
                            f"{st['wins'] / st['n'] * 100:.0f}% | {st['tot']:+.1f}R | {st['avg']:+.3f}R | {st['pct']:+.2f}% | -{st['dd']:.1f}R |")
    text += quarters
    text += ["", f"Check: the live label matches the 4 Dec replay's with/not on {sum(check)} of {len(check)} trades."]
    (OUT / "SUMMARY.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n".join(text))


if __name__ == "__main__":
    main()
