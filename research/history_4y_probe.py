"""Research only (lakky, 2026-12-13: "increase the backtest data from 2 years to 4 years").

How far back each watchlist coin's candles go, per source and timeframe, so the
journal's history can start ~Dec 2022 instead of Jan 2025:

- Bitunix (the alert candles): first 1d candle, and whether 1h / 15m exist at
  the first day and at 2022-12-13.
- CoinDCX (the journal's grading candles): whether 15m / 1h / 1d exist in a
  window at the start of each quarter from 2022-Q3.
- OKX (a third source): first 1d candle of the USDT swap and 15m at 2022-12-13.

Prints a table and writes research/out/history_4y/probe.json. Reads only.
"""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bitunix_data   # noqa: E402
import config         # noqa: E402

OUT = Path(__file__).resolve().parent / "out" / "history_4y"
DAY = 86400
TARGET = int(datetime(2022, 12, 13, tzinfo=timezone.utc).timestamp())
QUARTERS = [int(datetime(y, m, 1, tzinfo=timezone.utc).timestamp())
            for y in (2022, 2023, 2024) for m in (1, 4, 7, 10)] + [int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp())]
DCX = "https://public.coindcx.com/market_data/candlesticks"
OKX = "https://www.okx.com/api/v5/market/history-candles"


def day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d") if ts else "-"


def get(url, params, tries=4):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=30)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 * (i + 1))
                continue
            return r.json()
        except Exception:     # noqa: BLE001
            time.sleep(2 * (i + 1))
    return None


def base_of(sym):
    return sym[:-3] if sym.endswith("USD") else sym


def bitunix_first_day(pair):
    rows = bitunix_data.klines(pair, "1d", int(datetime(2019, 1, 1, tzinfo=timezone.utc).timestamp()), time.time())
    return rows[0][0] if rows else None, len(rows)


def bitunix_has(pair, interval, at):
    step = {"15m": 900, "1h": 3600}[interval]
    try:
        rows = bitunix_data._request(pair, interval, at * 1000, (at + 200 * step) * 1000, 200)
    except Exception:     # noqa: BLE001
        return None
    times = [int(r["time"]) // 1000 for r in rows]
    return min(times) if times else None


def dcx_has(base, res, at):
    size = {"15": 900, "60": 3600, "1D": DAY}[res]
    j = get(DCX, {"pair": f"B-{base}_USDT", "from": at, "to": at + 500 * size, "resolution": res, "pcode": "f"})
    rows = j if isinstance(j, list) else (j or {}).get("data") if isinstance(j, dict) else None
    if not rows:
        return None
    times = []
    for k in rows:
        t = int(k.get("time") or 0)
        times.append(t // 1000 if t > 1e11 else t)
    return min(times) if times else None


def okx_first(base, bar, before_ts=None):
    inst = f"{base}-USDT-SWAP"
    if before_ts is not None:
        j = get(OKX, {"instId": inst, "bar": bar, "after": (before_ts + 100 * 900) * 1000, "limit": 100})
        rows = (j or {}).get("data") or []
        return min(int(r[0]) // 1000 for r in rows) if rows else None
    # 1D: page back until empty.
    after, first = None, None
    for _ in range(40):
        params = {"instId": inst, "bar": "1Dutc", "limit": 100}
        if after:
            params["after"] = after
        j = get(OKX, params)
        rows = (j or {}).get("data") or []
        if not rows:
            break
        first = min(int(r[0]) for r in rows)
        after = first
        if len(rows) < 100:
            break
    return first // 1000 if first else None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    syms = list(config.WATCHLIST)
    out = {}
    print(f"target start {day(TARGET)}; {len(syms)} symbols")
    print("| coin | Bitunix 1d from | Bitunix 1h at target | Bitunix 15m at target | CoinDCX 15m from | CoinDCX 1h from | CoinDCX 1d from | OKX 1d from | OKX 15m at target |")
    print("|---|---|---|---|---|---|---|---|---|")
    for sym in syms:
        base = base_of(sym)
        pair = bitunix_data.pair_for(sym, sym)
        try:
            b1d, n = bitunix_first_day(pair)
        except Exception as e:     # noqa: BLE001
            b1d, n = None, 0
            print(f"  {sym}: bitunix error {e}")
        at = max(TARGET, b1d or TARGET)
        b1h = bitunix_has(pair, "1h", at)
        b15 = bitunix_has(pair, "15m", at)
        dcx = {}
        for res in ("15", "60", "1D"):
            first = None
            for q in QUARTERS:
                t = dcx_has(base, res, q)
                if t:
                    first = t
                    break
            dcx[res] = first
        o1d = okx_first(base, "1Dutc")
        o15 = okx_first(base, "15m", at) if o1d else None
        out[sym] = {"bitunix_1d": b1d, "bitunix_days": n, "bitunix_1h_at": b1h, "bitunix_15m_at": b15,
                    "dcx_15m": dcx["15"], "dcx_1h": dcx["60"], "dcx_1d": dcx["1D"], "okx_1d": o1d, "okx_15m_at": o15}
        print(f"| {base} | {day(b1d)} | {day(b1h)} | {day(b15)} | {day(dcx['15'])} | {day(dcx['60'])} | {day(dcx['1D'])} | {day(o1d)} | {day(o15)} |",
              flush=True)
    (OUT / "probe.json").write_text(json.dumps(out, indent=1))
    full = [s for s, v in out.items() if v["bitunix_1d"] and v["bitunix_1d"] <= TARGET]
    print(f"\nBitunix 1d from {day(TARGET)} or earlier: {len(full)} of {len(syms)}: {' '.join(base_of(s) for s in full)}")


if __name__ == "__main__":
    main()
