"""Which broker's candles to backtest on (lakky, 2026-12-10: "make a comparison of coindcx candle with
another broker like bitunix, binance, coinbase or any other broker because delta makes some random
candles so avoid for now").

For every watchlist coin, the same candles from CoinDCX futures, Bitunix, Binance USD-M, OKX, Bybit and
Delta India, at 1d since 1 Jan 2025 and 15m over the last 30 days. Each source is put on one price scale
(1000PEPE vs PEPE: the median close ratio to the consensus) and each candle is checked against the
consensus = the median of the OTHER sources at the same open time:
  - close off:   |close - consensus close| / consensus close, median per source
  - bad wick:    a high above the highest other source's high (or a low below the lowest other's low)
                 by more than max(0.3%, 0.5 x the candle's consensus range) - a spike no one else printed
  - flat:        open = high = low = close (no trade in the candle)
  - missing:     consensus candles the source does not have
Also whether a browser page (the journal) may read each API: its Access-Control-Allow-Origin header.

Writes research/out/candle_compare/{summary.md, per_coin.json}. Read only.

    PYTHONPATH=research python research/candle_source_compare.py
"""
from __future__ import annotations

import json
import statistics as st
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bitunix_data  # noqa: E402
import config  # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "candle_compare"
DAY = 86400
NOW = int(time.time()) // 900 * 900
WINDOWS = {"1d": (int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp()), NOW // DAY * DAY),
           "15m": (NOW - 30 * DAY, NOW - 900)}
SEC = {"1d": DAY, "15m": 900}
UA = {"User-Agent": "candle-compare/1.0", "Origin": "https://example.github.io"}


def get(url, params=None, tries=4):
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=30, headers=UA)
            if r.status_code == 429:
                time.sleep(2 * (i + 1))
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"HTTP {r.status_code} {r.text[:120]}")
            return r
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise last


def closed(rows, res):
    lo, hi = WINDOWS[res]
    return {r[0]: r for r in rows if lo <= r[0] <= hi and r[0] + SEC[res] <= NOW}


# ---- sources: base ("BTC", "1000PEPE") -> {open s: [t, o, h, l, c]}
def coindcx(base, res):
    pair = f"B-{base}_USDT"
    lo, hi = WINDOWS[res]
    step = {"1d": 500 * DAY, "15m": 500 * 900}[res]
    out = []
    t = lo
    while t < hi:
        r = get("https://public.coindcx.com/market_data/candlesticks",
                {"pair": pair, "from": t, "to": min(hi + SEC[res], t + step), "resolution": "1D" if res == "1d" else "15", "pcode": "f"})
        j = r.json()
        rows = j if isinstance(j, list) else (j.get("data") or [])
        for k in rows:
            ts = int(k["time"]); ts = ts // 1000 if ts > 10 ** 11 else ts
            out.append([ts, float(k["open"]), float(k["high"]), float(k["low"]), float(k["close"])])
        t += step
        time.sleep(0.05)
    return closed(out, res)


def bitunix(base, res):
    rows = bitunix_data.klines(base + "USDT", res, WINDOWS[res][0], WINDOWS[res][1] + SEC[res])
    return closed([r[:5] for r in rows], res)


def delta(base, res):
    sym = base + "USD"
    lo, hi = WINDOWS[res]
    out, t = [], lo
    while t <= hi:
        we = min(hi, t + 1900 * SEC[res])
        j = get(config.DELTA_API_BASE_URL + "/v2/history/candles", {"symbol": sym, "resolution": res, "start": t, "end": we}).json()
        out += [[int(k["time"]), float(k["open"]), float(k["high"]), float(k["low"]), float(k["close"])] for k in j.get("result") or []]
        t = we + SEC[res]
        time.sleep(0.1)
    return closed(out, res)


def binance(base, res):
    lo, hi = WINDOWS[res]
    out, t = [], lo
    while t <= hi:
        j = get("https://fapi.binance.com/fapi/v1/klines", {"symbol": base + "USDT", "interval": res, "startTime": t * 1000, "limit": 1500}).json()
        if not j:
            break
        out += [[int(k[0]) // 1000, float(k[1]), float(k[2]), float(k[3]), float(k[4])] for k in j]
        t = int(j[-1][0]) // 1000 + SEC[res]
        if len(j) < 1500:
            break
    return closed(out, res)


def okx(base, res):
    inst = f"{base.removeprefix('1000')}-USDT-SWAP"
    bar = {"1d": "1Dutc", "15m": "15m"}[res]
    lo, hi = WINDOWS[res]
    out, after = [], (hi + SEC[res]) * 1000
    for _ in range(400):
        j = get("https://www.okx.com/api/v5/market/history-candles", {"instId": inst, "bar": bar, "after": after, "limit": 100}).json()
        rows = j.get("data") or []
        if not rows:
            break
        out += [[int(k[0]) // 1000, float(k[1]), float(k[2]), float(k[3]), float(k[4])] for k in rows]
        after = int(rows[-1][0])
        if after // 1000 <= lo:
            break
        time.sleep(0.11)
    return closed(out, res)


def bybit(base, res):
    lo, hi = WINDOWS[res]
    out, end = [], (hi + SEC[res]) * 1000
    for _ in range(100):
        j = get("https://api.bybit.com/v5/market/kline", {"category": "linear", "symbol": base + "USDT", "interval": "D" if res == "1d" else "15",
                                                         "end": end, "limit": 1000}).json()
        rows = (j.get("result") or {}).get("list") or []
        if not rows:
            break
        out += [[int(k[0]) // 1000, float(k[1]), float(k[2]), float(k[3]), float(k[4])] for k in rows]
        end = int(rows[-1][0]) - 1
        if end // 1000 <= lo:
            break
    return closed(out, res)


SOURCES = {"coindcx": coindcx, "bitunix": bitunix, "binance": binance, "okx": okx, "bybit": bybit, "delta": delta}
CORS = {"coindcx": "https://public.coindcx.com/market_data/candlesticks?pair=B-BTC_USDT&from=1765000000&to=1765090000&resolution=1D&pcode=f",
        "bitunix": config.BITUNIX_API_BASE_URL + "/api/v1/futures/market/kline?symbol=BTCUSDT&interval=1d&limit=2",
        "binance": "https://fapi.binance.com/fapi/v1/klines?symbol=BTCUSDT&interval=1d&limit=2",
        "okx": "https://www.okx.com/api/v5/market/candles?instId=BTC-USDT-SWAP&bar=1Dutc&limit=2",
        "bybit": "https://api.bybit.com/v5/market/kline?category=linear&symbol=BTCUSDT&interval=D&limit=2",
        "delta": config.DELTA_API_BASE_URL + "/v2/history/candles?symbol=BTCUSD&resolution=1d&start=1765000000&end=1765090000"}


def fetch_all(base, res):
    got, errs = {}, {}
    for name, fn in SOURCES.items():
        if name == "delta" and base + "USD" in config.NOT_DELTA_LISTED_CRYPTO:
            errs[name] = "not listed"
            continue
        try:
            rows = fn(base, res)
            if rows:
                got[name] = rows
            else:
                errs[name] = "no candles"
        except Exception as e:  # noqa: BLE001
            errs[name] = str(e)[:100]
    return got, errs


def compare(got, res):
    """Per source: n, missing, close-off median %, bad wicks, flat."""
    names = list(got)
    # one price scale: the median ratio of each source's close to the median of all at shared times
    ts = sorted(set().union(*[set(g) for g in got.values()]))
    raw_med = {t: st.median([got[n][t][4] for n in names if t in got[n]]) for t in ts}
    scale = {}
    for n in names:
        rs = [got[n][t][4] / raw_med[t] for t in got[n] if raw_med[t] > 0]
        r = st.median(rs) if rs else 1
        scale[n] = min((1, 1000, 0.001, 10, 0.1), key=lambda k: abs(r * 1 / k - 1)) if rs else 1
    sc = {n: {t: [t] + [v / scale[n] for v in got[n][t][1:5]] for t in got[n]} for n in names}
    out = {}
    for n in names:
        others = [m for m in names if m != n]
        if not others:
            continue
        off, bad, flat, cmp_n, miss = [], 0, 0, 0, 0
        bad_list = []
        for t in ts:
            have = [m for m in others if t in sc[m]]
            if len(have) < 2:
                continue
            if t not in sc[n]:
                miss += 1
                continue
            k = sc[n][t]
            cmp_n += 1
            cc = st.median(sc[m][t][4] for m in have)
            ch, cl = max(sc[m][t][2] for m in have), min(sc[m][t][3] for m in have)
            rng = st.median(sc[m][t][2] - sc[m][t][3] for m in have)
            tol = max(0.003 * cc, 0.5 * rng)
            off.append(abs(k[4] - cc) / cc * 100)
            if k[2] > ch + tol or k[3] < cl - tol:
                bad += 1
                bad_list.append([t, round((k[2] - ch) / cc * 100, 2) if k[2] > ch + tol else round((k[3] - cl) / cc * 100, 2)])
            if k[1] == k[2] == k[3] == k[4]:
                flat += 1
        out[n] = {"n": cmp_n, "missing": miss, "close_off_med": round(st.median(off), 4) if off else None,
                  "close_off_p99": round(sorted(off)[int(len(off) * 0.99)], 3) if off else None,
                  "bad_wicks": bad, "flat": flat, "first": datetime.fromtimestamp(min(got[n]), timezone.utc).strftime("%Y-%m-%d"),
                  "worst": sorted(bad_list, key=lambda x: -abs(x[1]))[:3]}
    return out


def cors():
    out = {}
    for name, url in CORS.items():
        try:
            r = requests.get(url, timeout=20, headers=UA)
            out[name] = f"{r.status_code} ACAO={r.headers.get('Access-Control-Allow-Origin')}"
        except Exception as e:  # noqa: BLE001
            out[name] = "error " + str(e)[:60]
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    bases = [s[:-3] for s in config.WATCHLIST]
    per = {}

    def one(base):
        r = {}
        for res in ("1d", "15m"):
            got, errs = fetch_all(base, res)
            r[res] = {"cmp": compare(got, res), "errs": errs}
        print(base, {res: {n: (v["bad_wicks"], v["close_off_med"]) for n, v in r[res]["cmp"].items()} for res in r}, flush=True)
        return base, r

    with ThreadPoolExecutor(4) as pool:
        for base, r in pool.map(one, bases):
            per[base] = r
    (OUT / "per_coin.json").write_text(json.dumps(per, indent=1))
    cs = cors()
    L = [f"# Candle sources compared - {len(bases)} coins, built {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", "",
         "Each candle vs the median of the other sources at the same time. Bad wick = a high/low past every other",
         "source by more than max(0.3%, half the candle's range). Per 1,000 candles. Read only.", ""]
    for res in ("1d", "15m"):
        L += [f"## {res} ({'since 1 Jan 2025' if res == '1d' else 'last 30 days'})", "",
              "| Source | coins | candles | bad wicks /1000 | flat /1000 | missing % | close off median % | close off p99 % |", "|---|---|---|---|---|---|---|---|"]
        for n in SOURCES:
            rows = [per[b][res]["cmp"][n] for b in bases if n in per[b][res]["cmp"]]
            N = sum(x["n"] for x in rows)
            if not N:
                errs = sorted({per[b][res]["errs"].get(n, "") for b in bases})[:2]
                L.append(f"| {n} | 0 | 0 | - | - | - | - | {'; '.join(errs)} |")
                continue
            M = sum(x["missing"] for x in rows)
            L.append(f"| {n} | {len(rows)} | {N} | {1000 * sum(x['bad_wicks'] for x in rows) / N:.2f} | {1000 * sum(x['flat'] for x in rows) / N:.2f} | "
                     f"{100 * M / (N + M):.2f} | {st.median([x['close_off_med'] for x in rows]):.4f} | {st.median([x['close_off_p99'] for x in rows]):.3f} |")
        L += ["", "Coins with the most bad wicks:", ""]
        worst = sorted(((per[b][res]["cmp"][n]["bad_wicks"], b, n, per[b][res]["cmp"][n]["worst"]) for b in bases for n in per[b][res]["cmp"]), reverse=True)[:15]
        for w, b, n, ex in worst:
            if w:
                L.append(f"- {b} {n}: {w} ({', '.join(datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%d %H:%M') + f' {p:+}%' for t, p in ex)})")
        L.append("")
    L += ["## Can the journal (a web page) read it?", ""] + [f"- {n}: {v}" for n, v in cs.items()]
    (OUT / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
