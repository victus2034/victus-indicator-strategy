"""Historical perp funding rates + daily volumes for the journal TL check (lakky, 2026-12-12: "so add the funding also").

Research only, writes research/out/funding/. Tries every public source and keeps what answers:
  coindcx  - CoinDCX futures funding history (the broker lakky trades on), if a public endpoint serves it
  delta    - Delta India FUNDING:<SYM>USD candles
  gate     - Gate.io USDT perps funding history (long history; a proxy)
  okx      - OKX funding history (last ~3 months; cross-check)
  bitunix  - Bitunix funding history, if served
Also Bitunix daily quote volume for every Bitunix perp since Dec 2024 (period top-coins check).
Each file: {source, symbol, rows: [[ts seconds, rate as a fraction per funding], ...]}; SUMMARY.json says what worked.
"""
import json, time, sys
from pathlib import Path
import requests

OUT = Path(__file__).resolve().parent / "out" / "funding"
OUT.mkdir(parents=True, exist_ok=True)
COINS = ("BTC ETH ZEC SOL XRP HYPE NEAR BNB DOGE 1000PEPE ENA SUI UNI ADA LINK TRUMP AVAX WLD AAVE INJ TAO XMR LTC FIL ASTER "
         "BCH ARB VVV XLM ONDO TRX DOT ZRO FET APT 1000SHIB ICP TIA OP ETHFI JUP CRV ETC 1000BONK ATOM").split()
START = 1733011200  # 2024-12-01
NOW = int(time.time())
S = requests.Session(); S.headers["User-Agent"] = "research-client"
log = {}


def get(url, **params):
    for i in range(3):
        try:
            r = S.get(url, params=params, timeout=25)
            if r.status_code == 429:
                time.sleep(2 + 2 * i); continue
            return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") or r.text[:1] in "[{" else r.text[:300])
        except Exception as e:  # noqa: BLE001
            err = str(e)[:200]; time.sleep(1 + i)
    return None, err


def save(src, coin, rows):
    rows = sorted({int(t): float(v) for t, v in rows}.items())
    (OUT / f"{src}_{coin}.json").write_text(json.dumps({"source": src, "symbol": coin, "rows": rows}))
    return len(rows)


def gate(coin):
    c = coin.replace("1000PEPE", "PEPE").replace("1000SHIB", "SHIB").replace("1000BONK", "BONK")
    mult = 1.0  # rates are per contract notional; unaffected by the 1000x naming
    rows, to = [], NOW
    while to > START:
        st, js = get("https://api.gateio.ws/api/v4/futures/usdt/funding_rate", contract=f"{c}_USDT", limit=1000, **{"from": START, "to": to})
        if st != 200 or not isinstance(js, list) or not js:
            if not rows: return f"{st} {str(js)[:120]}"
            break
        rows += [(x["t"], float(x["r"]) * mult) for x in js]
        new_to = min(x["t"] for x in js) - 1
        if new_to >= to or len(js) < 1000: break
        to = new_to
    return save("gate", coin, rows)


def okx(coin):
    c = coin.replace("1000PEPE", "PEPE").replace("1000SHIB", "SHIB").replace("1000BONK", "BONK")
    rows, after = [], None
    for _ in range(30):
        p = dict(instId=f"{c}-USDT-SWAP", limit=100)
        if after: p["after"] = after
        st, js = get("https://www.okx.com/api/v5/public/funding-rate-history", **p)
        d = js.get("data") if isinstance(js, dict) else None
        if st != 200 or not d:
            if not rows: return f"{st} {str(js)[:120]}"
            break
        rows += [(int(x["fundingTime"]) // 1000, float(x["realizedRate"] or x["fundingRate"])) for x in d]
        after = d[-1]["fundingTime"]
    return save("okx", coin, rows)


def delta(coin):
    rows, a = [], START
    while a < NOW:
        b = min(NOW, a + 2000 * 3600)
        st, js = get("https://api.india.delta.exchange/v2/history/candles", resolution="1h", symbol=f"FUNDING:{coin}USD", start=a, end=b)
        res = js.get("result") if isinstance(js, dict) else None
        if st != 200 or res is None:
            if not rows: return f"{st} {str(js)[:120]}"
            break
        rows += [(x["time"], float(x["close"])) for x in res]
        a = b + 1
    if rows: (OUT / f"delta_raw_{coin}.json").write_text(json.dumps(rows[:50]))
    return save("delta", coin, rows)


def coindcx(coin):
    tries = [("https://api.coindcx.com/exchange/v1/derivatives/futures/data/funding_rate_history", dict(pair=f"B-{coin}_USDT")),
             ("https://public.coindcx.com/market_data/v3/funding_rate_history", dict(pair=f"B-{coin}_USDT")),
             ("https://api.coindcx.com/exchange/v1/derivatives/futures/data/stats", dict(pair=f"B-{coin}_USDT"))]
    seen = []
    for url, p in tries:
        st, js = get(url, **p)
        seen.append(f"{url.split('/')[-1]}: {st} {str(js)[:160]}")
    return " | ".join(seen)


def bitunix(coin):
    seen = []
    for path in ("/api/v1/futures/market/funding_rate_history", "/api/v1/futures/market/funding_rate/history", "/api/v1/futures/market/funding_rate"):
        st, js = get("https://fapi.bitunix.com" + path, symbol=f"{coin}USDT", limit=100)
        seen.append(f"{path}: {st} {str(js)[:160]}")
    return " | ".join(seen)


def bitunix_volumes():
    """Daily quote volume of every Bitunix USDT perp since START (for top-by-volume ranking per period)."""
    st, js = get("https://fapi.bitunix.com/api/v1/futures/market/tickers")
    syms = [x["symbol"] for x in (js.get("data") or [])] if isinstance(js, dict) else []
    out = {}
    for s in syms:
        rows, end = [], NOW * 1000
        for _ in range(6):
            st2, j2 = get("https://fapi.bitunix.com/api/v1/futures/market/kline", symbol=s, interval="1d", limit=200, startTime=START * 1000, endTime=end)
            d = j2.get("data") if isinstance(j2, dict) else None
            if not d: break
            rows += d
            oldest = min(int(x["time"]) for x in d)
            if len(d) < 200 or oldest <= START * 1000: break
            end = oldest
            time.sleep(0.15)
        if rows:
            k = rows[0]
            qv = "quoteVol" if "quoteVol" in k else ("turnover" if "turnover" in k else None)
            out[s] = sorted({int(x["time"]) // 1000: float(x.get(qv) or 0) if qv else float(x.get("baseVol", 0)) * float(x["close"]) for x in rows}.items())
        time.sleep(0.1)
    (OUT / "bitunix_daily_volume.json").write_text(json.dumps(out))
    return len(out), (list(js.get("data") or [{}])[0] if isinstance(js, dict) else str(js)[:200])


for coin in COINS:
    for name, fn in (("gate", gate), ("okx", okx), ("delta", delta), ("coindcx", coindcx), ("bitunix", bitunix)):
        if name in ("coindcx", "bitunix") and coin not in ("BTC", "ETH"):
            continue  # probes only
        try:
            log.setdefault(coin, {})[name] = fn(coin)
        except Exception as e:  # noqa: BLE001
            log.setdefault(coin, {})[name] = f"error {e}"[:200]
    print(coin, log[coin], flush=True)
try:
    log["_bitunix_volume"] = bitunix_volumes()
except Exception as e:  # noqa: BLE001
    log["_bitunix_volume"] = f"error {e}"
(OUT / "SUMMARY.json").write_text(json.dumps(log, indent=1, default=str))
print(json.dumps(log, indent=1, default=str)[:4000])
