"""Daily volume of every watched coin on Bitunix (what the live bot reads) and on CoinDCX (what the journal could keep), for
the test of a "volume on the break" filter: do both give the same answer, and how clean is each one's volume.

lakky, 2026-12-28: "are these able to implement in live or in real data in trading or not and if yes then do it".

    python research/new_filters_volume.py [--since 2023-01-01]
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import bitunix_data  # noqa: E402
import coindcx_data  # noqa: E402
import config  # noqa: E402

OUT = ROOT / "research" / "out" / "new_filters" / "volume.json"


def read(source, symbol, start):
    pair = bitunix_data.bitunix_pair(symbol)
    try:
        if source == "bitunix":
            rows = bitunix_data.klines(pair, "1d", start, int(time.time()))
        else:
            rows, now = [], int(time.time())
            for at in range(start, now, coindcx_data.PAGE * 86400):
                rows += filter(None, map(coindcx_data._row, coindcx_data._request(pair, "1D", at, min(now, at + coindcx_data.PAGE * 86400))))
        return sorted({row[0]: [row[0], row[2], row[3], row[4], row[5]] for row in rows}.values())
    except Exception as error:  # noqa: BLE001 - one coin must not stop the others
        print(f"{source} {symbol}: {str(error)[:120]}")
        return []


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--since", default="2023-01-01")
    start = int(datetime.fromisoformat(p.parse_args().since).replace(tzinfo=timezone.utc).timestamp())
    coins = [s for s in config.WATCHLIST if s not in config.COMMODITY_SYMBOLS]
    out = {}
    for source in ("bitunix", "coindcx"):
        with ThreadPoolExecutor(4) as pool:
            out[source] = {s: rows for s, rows in zip(coins, pool.map(lambda s: read(source, s, start), coins))}
        print(source, {s: (len(rows), sum(1 for r in rows if not r[4])) for s, rows in out[source].items()})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, separators=(",", ":")))   # [open ts, high, low, close, volume]
