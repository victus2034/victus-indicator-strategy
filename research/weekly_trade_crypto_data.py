"""Daily crypto candles for research/weekly_trade_crypto.py from Binance's public archive (spot; the perpetual when spot
is missing or ended earlier): the crypto watchlist and the 75 faded coins of fibtl_rebuild_2020.py."""
import csv
import io
import re
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "research")]
import config                                                            # noqa: E402
from fibtl_rebuild_2020 import BASE, FADED, binance_name, fetch, parse    # noqa: E402

OUT = ROOT / "research" / "out" / "nse_weekly_invest" / "crypto"
MINE = [s[:-3] for s in config.WATCHLIST if s not in config.COMMODITY_SYMBOLS]
# the same ticker was another coin, or a pre-market price, outside these days
ONLY = {"LIT": ("2026-03-17", "9999"), "PUMP": ("2025-07-10", "9999"), "LUNA": ("2017", "2022-05-13")}


def keys(kind, pair):
    text = fetch(f"{BASE}?prefix=data/{kind}/monthly/klines/{pair}/1d/&max-keys=1000").decode()
    return [k for k in re.findall(r"<Key>([^<]+-\d{4}-\d{2}\.zip)</Key>", text)]


def one(base):
    pair, times = binance_name(base)
    spot, perp = keys("spot", pair), keys("futures/um", base + "USDT")
    use, t, src = spot, times, "spot"
    if perp and (not spot or perp[-1][-11:-4] > spot[-1][-11:-4]):
        use, t, src = perp, 1, "perp"
    if not use:
        return base, 0, "none", "", ""
    rows = {}
    for k in use:
        with zipfile.ZipFile(io.BytesIO(fetch(f"{BASE}/{k}"))) as z:
            for r in parse(z.read(z.namelist()[0]).decode(), t, 86400):
                rows[r[0]] = r
    with open(OUT / f"{base}.csv", "w", newline="") as f:
        csv.writer(f).writerows(rows[x] for x in sorted(rows))
    return base, len(rows), src, use[0][-11:-4], use[-1][-11:-4]


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    todo = [b for b in dict.fromkeys(MINE + FADED) if not (OUT / f"{b}.csv").exists()]
    with ThreadPoolExecutor(24) as pool:
        for got in pool.map(one, todo):
            print(*got, flush=True)
