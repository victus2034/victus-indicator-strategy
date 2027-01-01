"""Period fib BREAK strategy: forward test + backtest for the journal (lakky, 2027-01-01).

A test strategy, kept apart from every alert, the Discord channels and the live bot
(lakky: "I don't want to disturb current setup"). It reads candles, writes one file,
period_fib_trades.json, to the runtime-state branch, and nothing reads it but the
journal's separate Period fib page. It sends nothing and places nothing.

The fib is the v12.16 "trend change" day fib (Shiva_Indicator_v12.16.pine, lines
1849-1870), drawn once per longer period instead of once per day:
  chart 4h -> one fib per week (Monday 00:00 UTC), bounce 4 %
  chart 1d -> one fib per month,                   bounce 3 %
  chart 1w -> one fib per quarter,                 bounce 5 %
The first candle of the period starts it; the side that breaks first is the move; the
move is over once price comes back BOUNCE % from its extreme on a later candle (price
back through the start first = the other way, from the extreme so far). After that the
fib is fixed for the rest of the period. No bounce, no fib.

Trade = the BREAK of the 0.66 line (0.66 of the fib back from its extreme): after a
down move BUY the break up through it, after an up move SELL the break down. Only
candles after the confirming candle count. Variants (research/ in the fib backtest
folder, 1 Jan 2027: the best 1w settings were touch + 2 box + 2R):
  entry  touch : a stop order at the line (a candle opening past it fills at its open)
         close : the first candle closing past the line, filled at that close
  SL     box1 / box2 : 1 or 2 box sizes (0.11 / 0.22 of the fib) from the line (touch)
                       or the fill (close)
         pct075      : 0.75 % from the fill
         wick / body : the breakout candle's wick end / body end (close entry only)
  target 1R / 1.5R / 2R
One trade per fib. A trade still open when its period ends closes at the period's
last close ("time"), as in the research; HOLD_PERIODS > 0 lets it run that many periods more.
SL and target in one candle = SL. On a touch-fill candle only its close counts.

Everything is rebuilt from the candles on every run, so there is no state to lose and
the backtest and the forward test are the same code. A fib confirmed on or after
LIVE_FROM is the forward test. Change a rule and bump RULES_VERSION: the page shows it.
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone

import bitunix_data
from config import CRYPTO_WATCHLIST

RULES_VERSION = "1"
LIVE_FROM = int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp())
OUT = "period_fib_trades.json"
HOLD_PERIODS = 0                    # 0 = a trade still open closes at its period's last close (as the research)
DAY = 86400

# chart timeframe -> (source candles, period, bounce %, history start, candles a period)
TFS = {
    "4h": ("4h", "week", 4.0, "2024-01-01", 42),
    "1d": ("1d", "month", 3.0, "2022-01-01", 30),
    "1w": ("1d", "quarter", 5.0, "2022-01-01", 13),
}
ENTRY_SLS = [("touch", "box1"), ("touch", "box2"), ("touch", "pct075"),
             ("close", "box1"), ("close", "box2"), ("close", "pct075"), ("close", "wick"), ("close", "body")]
TARGETS = [("1R", 1.0), ("1.5R", 1.5), ("2R", 2.0)]
VARIANTS = [f"{m}|{s}|{t}" for m, s in ENTRY_SLS for t, _ in TARGETS]
COST_TAKER, COST_MAKER = 0.001, 0.0004      # of price, per round trip


def utc(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def period_key(ts, period):
    d = utc(ts)
    if period == "week":
        monday = ts - (d.weekday() * DAY + d.hour * 3600 + d.minute * 60 + d.second)
        return utc(monday).strftime("%Y-%m-%d")
    if period == "month":
        return d.strftime("%Y-%m")
    if period == "quarter":
        return f"{d.year}Q{(d.month - 1) // 3 + 1}"
    raise ValueError(period)


def period_end(key, period):
    """Epoch seconds the period ends (exclusive)."""
    if period == "week":
        start = datetime.strptime(key, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return int(start.timestamp()) + 7 * DAY
    if period == "month":
        y, m = map(int, key.split("-"))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        return int(datetime(y, m, 1, tzinfo=timezone.utc).timestamp())
    y, q = int(key[:4]), int(key[5])
    y, m = (y + 1, 1) if q == 4 else (y, 3 * q + 1)
    return int(datetime(y, m, 1, tzinfo=timezone.utc).timestamp())


def weekly(daily):
    """Monday weeks from daily candles [ts, o, h, l, c, ...]; a week not finished is left out."""
    out, cur = [], None
    for c in daily:
        k = period_key(c[0], "week")
        if cur is None or cur[0] != k:
            if cur:
                out.append(cur[1])
            start = int(datetime.strptime(k, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
            cur = (k, [start, c[1], c[2], c[3], c[4], 1])
        else:
            w = cur[1]
            w[2], w[3], w[4], w[5] = max(w[2], c[2]), min(w[3], c[3]), c[4], w[5] + 1
    if cur and cur[1][5] == 7:
        out.append(cur[1])
    return [w[:5] for w in out]


def fib(candles, bounce):
    """v12.16 trend change on one period's candles: (mv, start, extreme, confirm index) or None.
    mv 1 = up move (low -> high), -1 = down move."""
    o, h, l, c = ([x[i] for x in candles] for i in (1, 2, 3, 4))
    fH, fL, mv = h[0], l[0], 0
    mS = mE = None
    for i in range(1, len(candles)):
        if mv == 0:
            if h[i] > fH or l[i] < fL:
                up = (c[i] >= o[i]) if (h[i] > fH and l[i] < fL) else h[i] > fH
                mv = 1 if up else -1
                mS, mE = (fL, h[i]) if up else (fH, l[i])
        elif (l[i] < mS) if mv == 1 else (h[i] > mS):
            mv = -mv
            mS, mE = mE, (h[i] if mv == 1 else l[i])
        elif (h[i] > mE) if mv == 1 else (l[i] < mE):
            mE = h[i] if mv == 1 else l[i]
        elif ((mE - l[i]) / mE * 100 if mv == 1 else (h[i] - mE) / mE * 100) >= bounce:
            return mv, mS, mE, i
    return None


def walk(bars, side, px, sl, tgt, inside):
    """Exit of a trade over bars (the first is the entry bar when inside): (status, exit price, exit ts)."""
    for j, b in enumerate(bars):
        _, _, h, l, c = b[:5]
        if inside and j == 0:
            hs = c <= sl if side == 1 else c >= sl
            ht = c >= tgt if side == 1 else c <= tgt
        else:
            hs = l <= sl if side == 1 else h >= sl
            ht = h >= tgt if side == 1 else l <= tgt
        if hs:
            return "x", sl, b[0]
        if ht:
            return "x", tgt, b[0]
    return None


def sig(x):
    """A price to 6 significant figures, for a smaller file."""
    return float(f"{x:.6g}")


def evaluate(candles, idx, f, hold_end, final):
    """All variants for one fib. candles = the chart's candles, idx = this period's slice."""
    mv, s, e, ok = f
    a = candles[idx[0]:idx[1]]
    side = -mv
    r = abs(s - e)
    line = e - mv * 0.66 * r
    box = 0.11 * r
    touch = close = None
    for i in range(ok + 1, len(a)):
        b = a[i]
        if (b[2] >= line) if side == 1 else (b[3] <= line):
            gap = b[1] > line if side == 1 else b[1] < line
            touch = (idx[0] + i, b[1] if gap else line, not gap)
            break
    for i in range(ok + 1, len(a)):
        b = a[i]
        if (b[4] > line) if side == 1 else (b[4] < line):
            close = (idx[0] + i + 1, b[4], b)
            break
    # a trade runs past its period up to hold_end
    last = idx[1]
    while last < len(candles) and candles[last][0] < hold_end:
        last += 1
    res, risks = [], []
    for mode, slt in ENTRY_SLS:
        ent = touch if mode == "touch" else close
        if ent is None or (mode == "close" and ent[0] >= idx[1]):
            res += [None] * len(TARGETS)
            risks.append(None)
            continue
        if mode == "touch":
            i0, px, inside = ent
            anchor, bc = line, None
        else:
            i0, px, bc = ent
            inside, anchor = False, px
        sl = {"box1": anchor - side * box, "box2": anchor - side * 2 * box,
              "pct075": px - side * 0.0075 * px,
              "wick": (bc[3] if side == 1 else bc[2]) if bc else None,
              "body": (min(bc[1], bc[4]) if side == 1 else max(bc[1], bc[4])) if bc else None}[slt]
        risk = (px - sl) * side
        if risk <= 0:
            res += [None] * len(TARGETS)
            risks.append(None)
            continue
        risks.append(round(risk / px * 100, 3))
        bars = candles[i0:last]
        for _, tm in TARGETS:
            tgt = px + side * tm * risk
            w = walk(bars, side, px, sl, tgt, inside)
            if w:
                st, ex, ets = w
            elif last < len(candles) or final:
                st, ex, ets = "t", candles[last - 1][4], candles[last - 1][0]     # held to its time limit
            else:
                st, ex, ets = "o", candles[-1][4], None                          # still open
            res.append([st, round((ex - px) * side / risk, 3), ets])
    return {
        "side": "BUY" if side == 1 else "SELL", "s": sig(s), "e": sig(e), "line": sig(line),
        "ok": a[ok][0], "t": [candles[touch[0]][0], sig(touch[1])] if touch else None,
        "k": [candles[close[0] - 1][0], sig(close[1])] if close else None,
        "risk": risks, "v": res,
    }


def build(symbol, tf, candles, now):
    src, period, bounce, _, per_n = TFS[tf]
    groups, order = {}, []
    for i, c in enumerate(candles):
        k = period_key(c[0], period)
        if k not in groups:
            groups[k] = [i, i + 1]
            order.append(k)
        else:
            groups[k][1] = i + 1
    out = []
    for n, k in enumerate(order):
        i0, i1 = groups[k]
        end = period_end(k, period)
        done = end <= now
        if n == 0 or (done and i1 - i0 < 0.6 * per_n):
            continue            # the listing's first, partial period / a period with holes
        f = fib(candles[i0:i1], bounce)
        if f is None:
            continue
        hold_end = period_end(order[n + HOLD_PERIODS], period) if n + HOLD_PERIODS < len(order) else \
            end + (end - period_end(order[n - 1], period) if n else 0) * HOLD_PERIODS
        row = evaluate(candles, (i0, i1), f, hold_end, hold_end <= now)
        row.update({"c": symbol, "tf": tf, "p": k, "done": done})
        out.append(row)
    return out


def fetch(pair, tf, now):
    src, _, _, start, _ = TFS[tf]
    t0 = int(datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
    rows = bitunix_data.klines(pair, src, t0, now)
    rows = [r for r in rows if min(r[1:5]) > 0]
    return weekly(rows) if tf == "1w" else rows


def run(symbols, now=None):
    now = int(now or time.time())
    fibs, errors, daily_cache = [], [], {}
    for sym in symbols:
        pair = bitunix_data.pair_for(sym, sym)
        for tf in TFS:
            try:
                if TFS[tf][0] == "1d":
                    if pair not in daily_cache:
                        daily_cache[pair] = fetch(pair, "1d", now)
                    candles = weekly(daily_cache[pair]) if tf == "1w" else daily_cache[pair]
                else:
                    candles = fetch(pair, tf, now)
                if len(candles) < 30:
                    continue
                fibs += build(sym, tf, candles, now)
            except Exception as err:      # noqa: BLE001 - one coin must not stop the rest
                errors.append(f"{sym} {tf}: {type(err).__name__}: {err}"[:200])
    return {
        "version": 1, "rules": RULES_VERSION, "generated": now, "live_from": LIVE_FROM,
        "tfs": {tf: {"period": v[1], "bounce": v[2], "from": v[3]} for tf, v in TFS.items()},
        "variants": VARIANTS, "cost": {"taker": COST_TAKER, "maker": COST_MAKER},
        "hold_periods": HOLD_PERIODS, "coins": list(symbols), "fibs": fibs, "errors": errors,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--coins", nargs="*", help="symbols (default: the crypto watchlist)")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--dry-run", action="store_true", help="print a summary, write nothing")
    args = ap.parse_args(argv)
    data = run(args.coins or CRYPTO_WATCHLIST)
    n = len(data["fibs"])
    live = sum(1 for f in data["fibs"] if f["ok"] >= LIVE_FROM)
    print(f"{n} fibs ({live} since the forward test began), {len(data['errors'])} errors")
    for e in data["errors"][:10]:
        print("  ", e)
    if not args.dry_run:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(data, fh, separators=(",", ":"))
        print("wrote", args.out)
    return 0 if n or not data["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
