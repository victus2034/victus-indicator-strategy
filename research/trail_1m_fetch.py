"""1m CoinDCX candles around the moment a Trail TP stop is first moved (lakky, 2026-12-24 audit: "make sure things
works practically"). The journal walks 15m candles and books a moved stop at its own price; the live bot can only move
it a minute or two later, when price may be back past it. research/in/trail_1m_windows.json holds [coin, first 15m
candle that reached the target]; each window is WINDOW_MIN of 1m candles. Research only: writes research/out/trail_1m/.
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "trail_1m"
WINDOW_MIN = 180
URL = "https://public.coindcx.com/market_data/candlesticks"


def one(item):
    coin, start = item
    params = {"pair": f"B-{coin}_USDT", "from": start, "to": start + WINDOW_MIN * 60, "resolution": "1", "pcode": "f"}
    error = ""
    for attempt in range(4):
        try:
            answer = requests.get(URL, params=params, timeout=30)
            if answer.ok:
                rows = answer.json().get("data") or []
                return coin, start, sorted([int(r["time"]) // 1000, r["open"], r["high"], r["low"], r["close"]] for r in rows), ""
            error = f"HTTP {answer.status_code}"
        except Exception as exc:  # noqa: BLE001
            error = str(exc)[:80]
        time.sleep(2 * (attempt + 1))
    return coin, start, [], error


def main():
    windows = json.loads((HERE / "in" / "trail_1m_windows.json").read_text())
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(one, windows))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "windows.json").write_text(json.dumps([[c, s, rows] for c, s, rows, _ in done]))
    empty = [(c, s, e) for c, s, rows, e in done if not rows]
    print(f"{len(done)} windows, {len(empty)} empty, first empty: {empty[:5]}")


if __name__ == "__main__":
    main()
