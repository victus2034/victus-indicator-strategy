"""A rebuild keeps the published old Indian alerts (2026-12-29: Yahoo's 1h candles start 3 days later 3 days on)."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "research"))
import fibtl_rebuild as rb  # noqa: E402

DAY = 86400
NOW = 2000 * DAY
EDGE = NOW - rb.KEEP_BEFORE_DAYS * DAY
SINCE = EDGE - 200 * DAY
DONE = {"filled": True, "resolved": True, "fill_ts": 0, "end_ts": 1}


def rec(rid, sent, symbol="TCS.NS", market="nse", price=100.0):
    return {"id": rid, "sent_ts": sent, "symbol": symbol, "market": market, "price": price,
            "tf": "1d", "kind": "fib", "key": rid}


def run(prev, new, prev_res=None, new_res=None, price=100.0, jumps=None):
    daily = ([d * DAY for d in range(1000, 2000)], [price] * 1000)
    opens = {("nse", s, "1d"): daily for s in ("TCS.NS", "NEW.NS", "VEDL.NS")}
    opens[("nse", "TCS.NS", rb.trades.EVAL_RESOLUTION["nse"]["4h"])] = ([SINCE], [price])
    jumps = jumps or {"TCS.NS": [], "NEW.NS": [], "VEDL.NS": []}
    recs, res = rb.carry(prev, prev_res or {r["id"]: DONE for r in prev}, new, new_res or {r["id"]: DONE for r in new},
                         NOW, SINCE, opens, jumps)
    assert {r["id"] for r in recs} == set(res) and len(recs) == len(res)
    return sorted(res), res


class KeepsOld(unittest.TestCase):
    def test_old_from_the_published_file_recent_from_the_rebuild(self):
        prev = [rec("lost", EDGE - 9), rec("same", EDGE - 5), rec("recent-gone", EDGE + 5), rec("before", SINCE - 5)]
        new = [rec("same", EDGE - 5), rec("shifted", EDGE - 4), rec("recent", EDGE + 9)]
        self.assertEqual(run(prev, new)[0], ["lost", "recent", "same"])

    def test_crypto_new_and_dropped_stocks(self):
        prev = [rec("btc-old", EDGE - 9, "BTCUSD", "crypto"), rec("off-list", EDGE - 9, "GONE.NS")]
        new = [rec("btc", EDGE - 9, "BTCUSD", "crypto"), rec("first", EDGE - 9, "NEW.NS")]
        self.assertEqual(run(prev, new)[0], ["btc", "first"])

    def test_a_recent_4h_line_from_before_the_candles(self):
        def line(x1, sent):
            key = f"tl|TCS.NS|4h|1|{x1}|{EDGE}"
            return {**rec(f"{key}@{sent}|rb", sent), "tf": "4h", "kind": "trendline", "key": key}
        old, late = line(SINCE - DAY, EDGE + 50 * DAY), line(SINCE + 60 * DAY, EDGE + 50 * DAY)
        self.assertEqual(run([old, late], [])[0], [old["id"]])
        self.assertEqual(run([old], [old])[0], [old["id"]])

    def test_nothing_published(self):
        self.assertEqual(run([], [rec("a", EDGE - 9)])[0], ["a"])

    def test_a_split_since_takes_the_rebuild(self):
        prev, new = [rec("old-price", EDGE - 9, price=400.0)], [rec("new-price", EDGE - 9)]
        self.assertEqual(run(prev, new)[0], ["new-price"])

    def test_a_trade_open_then_gets_todays_grade(self):
        prev = [rec("a", EDGE - 9)]
        got = run(prev, prev, {"a": {"filled": True, "resolved": False}}, {"a": {**DONE, "outcome": "1R"}})[1]
        self.assertEqual(got["a"]["outcome"], "1R")

    def test_demerger_alerts_do_not_come_back(self):
        day = EDGE - 100 * DAY
        prev = [rec("false", day + 9, "VEDL.NS"), rec("fine", day + 30 * DAY, "VEDL.NS")]
        self.assertEqual(run(prev, [], jumps={"VEDL.NS": [day]})[0], ["fine"])


if __name__ == "__main__":
    unittest.main()
