"""Does the live bot take the alerts the journal's backtest takes? Every 1D crypto trendline alert on file since April
2023 goes through the bot's own filters (coindcx_live.custom_*) with the rules of the journal's Trendline slot 1.

lakky, 2026-12-23 ("fix this", the slot read "Backtest only"): its EMA, BTC volatility and ADX filters went live. The
journal reads CoinDCX candles and the bot Bitunix ones, so near a limit the two can answer differently: this counts it.

    python research/live_filters_check.py picks STATE_DIR [--candles DIR] [--out FILE]
    python research/live_filters_check.py compare PICKS JOURNAL [--out FILE]

STATE_DIR  the files of the scanner-runtime-state branch
DIR        the journal's own candles (its sync repo's dcx-candles files) instead of Bitunix
JOURNAL    the journal page's answers: {"rows": [{"k": alert id, "bd": BTC trend, "mv": BTC 24h %, "g": grade,
           "e": % past the EMA50, "v": BTC volatility, "a": ADX, "pre": passed every filter}]}
"""
import argparse
import bisect
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import bitunix_data  # noqa: E402
import coindcx_live as live  # noqa: E402
import config  # noqa: E402
import daily_filters  # noqa: E402
import scanner  # noqa: E402

DAY = 86400
OUT = ROOT / "research" / "out" / "live_filters"
RECORDS = ("fibtl_rebuild_2023_records.jsonl", "fibtl_rebuild_2025_records.jsonl", "fibtl_rebuild_records.jsonl",
           "fib_trendline_alert_records.jsonl")
# Trendline slot 1 on 23 Dec 2026, as the journal sends it (botSpecOf).
SLOT1 = {"id": "cslot01", "name": "Trendline slot 1", "kind": "trendline", "tf": "1d", "asset": "crypto", "btc": ["wtr"], "btcTf": "4h",
         "mv": ["with", "flat"], "grade": ["A", "B"], "ema": "ext|coin|50|20", "vol": 1.2, "adx": "gt|40", "cap": 7, "capWin": "4h",
         "sl": "near", "slGap": 1, "target": 2, "step": 0.25, "gap": 0, "shAt": 1.25, "shTo": 0}


def alerts(state_dir):
    """The scanner's 1D crypto trendline alerts, one per id, oldest first."""
    out = {}
    for name in RECORDS:
        with open(Path(state_dir) / name, encoding="utf-8") as f:
            for line in f:
                if '"trendline"' not in line or '"1d"' not in line:
                    continue
                r = json.loads(line)
                if r.get("kind") == "trendline" and r.get("tf") == "1d" and r.get("market") == "crypto" and r.get("plan"):
                    out[r["id"]] = r
    return sorted(out.values(), key=lambda r: float(r["sent_ts"]))


class Candles:
    """Every candle the filters read, asked for by time as the bot asks for them live."""

    def __init__(self, folder=None):
        self.folder, self.rows, self.missing = folder and Path(folder), {}, {}

    def _files(self, coin, tf):
        names = sorted(self.folder.glob(f"{coin}.15m.*.json")) if tf == "15m" else [self.folder / f"{coin}.{tf}.json"]
        return [[float(x) for x in row] for n in names if n.exists() for row in json.loads(n.read_text())["s"]]

    def load(self, symbol, tf, start):
        try:
            if not self.folder:
                rows = bitunix_data.klines(bitunix_data.bitunix_pair(symbol), tf, int(start), int(time.time()))
            elif tf == "4h":            # the journal builds it from its 15m candles
                rows = {}
                for t, o, h, l, c in self._files(live.demo.coin(symbol), "15m"):
                    k = rows.setdefault(t - t % (4 * 3600), [t - t % (4 * 3600), o, h, l, c])
                    k[2], k[3], k[4] = max(k[2], h), min(k[3], l), c
                rows = list(rows.values())
            else:
                rows = self._files(live.demo.coin(symbol), tf)
        except Exception as error:  # noqa: BLE001 - one coin must not stop the others
            self.missing[f"{symbol} {tf}"], rows = str(error)[:100], []
        rows = sorted(scanner.clean_candles(rows), key=lambda r: r[0])
        self.rows[symbol, tf] = ([r[0] for r in rows], rows)

    def between(self, symbol, tf, start, end):
        opens, rows = self.rows.get((symbol, tf), ([], []))
        return rows[bisect.bisect_left(opens, start):bisect.bisect_left(opens, end)]


def picks(state_dir, folder, out):
    spec, records = live.custom_spec(SLOT1), alerts(state_dir)
    records = [r for r in records if live.custom_wants(r, spec)]
    print(f"{len(records)} 1D crypto trendline alerts, {live.demo.coin(records[0]['symbol'])} to {live.demo.coin(records[-1]['symbol'])}")
    first, src, began, days = float(records[0]["sent_ts"]), Candles(folder), time.time(), daily_filters.days_needed([spec])
    jobs = [(s, "1d", first - days * DAY) for s in sorted({r["symbol"] for r in records} | {"BTCUSD"})]
    jobs += [("BTCUSD", "4h", first - 30 * DAY)] + [("BTCUSD", "15m", first - 2 * DAY)]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda j: src.load(*j), jobs))
    print(f"candles in {time.time() - began:.0f} s; none for: {src.missing or 'nothing'}")
    live.demo.fetch_candles = lambda symbol, start, end, tf="1m": src.between(symbol, tf, start, end)
    history = lambda symbol, now: src.between(symbol, "1d", now - days * DAY, now - DAY + 1)  # noqa: E731
    rows = []
    for r in records:
        sent, side, symbol = int(float(r["sent_ts"])), r["plan"]["side"], r["symbol"]
        now = sent + 60
        bias = live.btc_trend(src.between("BTCUSD", "4h", now - 30 * DAY, now - 4 * 3600 + 1), sent, 4 * 3600)
        move = live.btc_move_24h(sent)
        each = {}
        for row in ("ema", "vol", "adx"):
            only = dict(spec, **{k: "" if k != "vol" else 0 for k in ("ema", "vol", "adx") if k != row})
            each[row] = live.custom_daily_ok(only, symbol, side, sent, now, history)
        ok = live.custom_daily_ok(spec, symbol, side, sent, now, history)[0]
        rest = live.custom_btc_ok(spec, side, bias), live.custom_grade_ok(spec, r, bias), live.custom_mv_ok(spec, side, move)
        points = live.grade_points(r, bias) + (0 if bias not in ("bull", "bear") else 1 if live.with_trend(bias, side) else -1)
        rows.append({"k": r["id"], "bd": bias, "mv": None if move is None else round(move, 4), "g": live.grade_of(points),
                     **{n: (each[row][2] or {}).get(row) for n, row in (("e", "ema"), ("v", "vol"), ("a", "adx"))},
                     **{n: None if each[row][0] is None else int(each[row][0]) for n, row in (("ep", "ema"), ("vp", "vol"), ("ap", "adx"))},
                     "pre": bool(all(rest) and ok)})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"source": "CoinDCX" if folder else "Bitunix", "rows": rows}, separators=(",", ":")))
    print(f"{sum(x['pre'] for x in rows)} pass every filter; {sum(x['ep'] is None or x['ap'] is None for x in rows)} with no daily candle"
          f" -> {out}")


def compare(picks_file, journal_file, out):
    bot, page = json.loads(Path(picks_file).read_text()), json.loads(Path(journal_file).read_text())
    have = {x["k"]: x for x in bot["rows"]}
    pairs = sorted(((x, have[x["k"]]) for x in page["rows"] if x["k"] in have), key=lambda p: p[0]["t"])
    # Bitunix's 15m candles start on 31 May 2024: before that the bot's side has no BTC 24h move, which never happens live.
    start = next(j["t"] for j, b in pairs if b["mv"] is not None)
    pairs = [p for p in pairs if p[0]["t"] >= start]
    year = [p for p in pairs if p[0]["t"] >= pairs[-1][0]["t"] - 365 * DAY]
    rules = {"BTC trend 4h": lambda j, b: j["bd"] == b["bd"], "BTC 24h move": lambda j, b: kind(j["mv"]) == kind(b["mv"]),
             "Grade": lambda j, b: j["g"] == b["g"], "EMA": lambda j, b: j["ep"] == bool(b["ep"]),
             "BTC volatility": lambda j, b: j["vp"] == bool(b["vp"]), "ADX": lambda j, b: j["ap"] == bool(b["ap"]),
             "**All of them: takes the alert**": lambda j, b: j["pre"] == b["pre"]}
    share = lambda same, some: f"{sum(same(j, b) for j, b in some) / len(some) * 100:.2f}%"  # noqa: E731
    lines = [f"# Live bot ({bot['source']} candles) against the journal's backtest (CoinDCX candles), Trendline slot 1", "",
             "`research/live_filters_check.py`, part `live-filters`. 1D crypto trendline alerts, the bot's own filter code on one side and the"
             " journal page's on the other. Before Max trades and one trade per coin.", "",
             f"| Same answer | Since {pairs[0][0]['d'][:10]} ({len(pairs):,} alerts) | Last 12 months ({len(year):,}) |", "|---|---|---|"]
    lines += [f"| {name} | {share(same, pairs)} | {share(same, year)} |" for name, same in rules.items()]
    count = lambda some: (f"{sum(j['pre'] for j, _ in some):,} / {sum(b['pre'] for _, b in some):,} / "  # noqa: E731
                          f"{sum(j['pre'] and b['pre'] for j, b in some):,}")
    lines += [f"| Alerts taken: journal / bot / both | {count(pairs)} | {count(year)} |", "",
              "| Reading | Median gap | 99% within | Largest |", "|---|---|---|---|"]
    for name, key in (("% past the coin's EMA50", "e"), ("BTC volatility, x", "v"), ("ADX", "a"), ("BTC 24h move, %", "mv")):
        gaps = sorted(abs(j[key] - b[key]) for j, b in pairs if j[key] is not None and b[key] is not None)
        lines.append(f"| {name} | {gaps[len(gaps) // 2]:.3f} | {gaps[int(len(gaps) * .99)]:.3f} | {gaps[-1]:.3f} |")
    odd = [(j, b) for j, b in year if j["pre"] != b["pre"]]
    said = lambda x: f"{x['bd']}, {fmt(x['mv'])}, {fmt(x['e'])}, {fmt(x['v'])}, {fmt(x['a'])}"  # noqa: E731
    lines += ["", f"The {len(odd)} alerts of the last 12 months that only one side takes (BTC trend, BTC 24h move, EMA, volatility, ADX):", "",
              "| Alert | Taken by | Journal | Bot |", "|---|---|---|---|"]
    lines += [f"| {j['k'].split('|')[1]} {j['d']} | {'journal' if j['pre'] else 'bot'} | {said(j)} | {said(b)} |" for j, b in odd[::-1]]
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def kind(move):
    return None if move is None else "flat" if abs(move) < live.MV_PCT else "up" if move > 0 else "down"


def fmt(x):
    return "none" if x is None else f"{x:.2f}"


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=("picks", "compare"))
    p.add_argument("files", nargs="+")
    p.add_argument("--candles")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    assert "BTCUSD" in config.WATCHLIST
    if a.what == "picks":
        picks(a.files[0], a.candles, a.out or OUT / "picks.json")
    else:
        compare(a.files[0], a.files[1], a.out or OUT / "SUMMARY.md")
