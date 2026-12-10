"""Research only: every active CoinDCX USDT futures instrument, and which are not crypto
(lakky, 2026-12-10: "verify auto trade will be able to trade xstocks and gold silver").

Writes research/out/coindcx_instruments/INSTRUMENTS.md and instruments.json. Read only, no key.
"""
import json
import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent / "out" / "coindcx_instruments"
LIST = "https://api.coindcx.com/exchange/v1/derivatives/futures/data/active_instruments?margin_currency_short_name[]=USDT"
ONE = "https://api.coindcx.com/exchange/v1/derivatives/futures/data/instrument?pair={}&margin_currency_short_name=USDT"
WATCH = ("XAU", "PAXG", "XAG", "SLV", "GOLD", "SILVER", "CL", "BZ", "NATGAS", "COPPER", "XPT", "XPD",
         "TSLA", "SNDK", "QQQ", "NVDA", "SPY", "AAPL", "META", "MSTR", "COIN", "HOOD", "AMZN", "GOOGL", "MSFT", "CRCL")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "victus-research"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pairs = get(LIST)
    bases = sorted({str(p).removeprefix("B-").split("_")[0] for p in pairs})
    hits = [b for b in bases if any(b == w or b.startswith(w) for w in WATCH)]
    rows = {}
    for b in hits:
        try:
            ins = get(ONE.format(f"B-{b}_USDT")).get("instrument") or {}
        except Exception as exc:          # noqa: BLE001
            ins = {"error": str(exc)[:80]}
        rows[b] = {k: ins.get(k) for k in ("status", "min_quantity", "quantity_increment", "min_notional",
                                           "price_increment", "max_leverage_long", "max_leverage_short", "error")}
        time.sleep(0.1)
    json.dump({"fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "count": len(bases),
               "bases": bases, "non_crypto": rows}, open(OUT / "instruments.json", "w"), indent=1)
    lines = [f"# CoinDCX USDT futures ({time.strftime('%d %b %Y', time.gmtime())})", "",
             f"- Active instruments: {len(bases)}",
             f"- Gold / silver / oil / stock names found: {', '.join(hits) or 'none'}", "",
             "| Base | Status | Min qty | Step | Min notional | Max lev |", "|---|---|---|---|---|---|"]
    for b, r in rows.items():
        lines.append(f"| {b} | {r['status']} | {r['min_quantity']} | {r['quantity_increment']} | {r['min_notional']} | {r['max_leverage_long']} |")
    (OUT / "INSTRUMENTS.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
