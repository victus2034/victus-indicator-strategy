"""period_fib_forward: the period fib BREAK forward test (lakky, 2027-01-01)."""
import json
import unittest
from datetime import datetime, timezone
from unittest import mock

import period_fib_forward as pf

DAY = 86400


def ts(s):
    return int(datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())


# BTC 1w, Q1 2024 (Binance, whole dollars): the hand-checked trade of 1 Jan 2027.
BTC_Q1_2024 = [
    ["2024-01-01", 42284, 45880, 40750, 43929], ["2024-01-08", 43929, 48969, 41500, 41732],
    ["2024-01-15", 41732, 43578, 40280, 41580], ["2024-01-22", 41580, 42843, 38555, 42031],
    ["2024-01-29", 42031, 43882, 41805, 42583], ["2024-02-05", 42583, 48593, 42258, 48300],
    ["2024-02-12", 48300, 52817, 47710, 52138], ["2024-02-19", 52138, 52985, 50521, 51729],
    ["2024-02-26", 51729, 64000, 50901, 63114], ["2024-03-04", 63114, 69990, 59005, 68956],
    ["2024-03-11", 68956, 73777, 64533, 68393], ["2024-03-18", 68393, 68956, 60775, 67210],
    ["2024-03-25", 67210, 71770, 66385, 71280],
]
BTC = [[ts(r[0]), *r[1:]] for r in BTC_Q1_2024]


class FibRule(unittest.TestCase):
    def test_btc_q1_2024_flip_then_bounce(self):
        # up first (48969 > 45880), back under the start 40750 -> down from 48969, low 38555,
        # 29 Jan bounces 13.8% >= 5%: confirmed on index 4
        self.assertEqual(pf.fib(BTC, 5.0), (-1, 48969, 38555, 4))

    def test_no_bounce_no_fib(self):
        flat = [[i * DAY, 100, 101, 99, 100] for i in range(10)]
        self.assertIsNone(pf.fib(flat, 5.0))

    def test_touch_box2_2r_wins(self):
        row = pf.evaluate(BTC, (0, len(BTC)), pf.fib(BTC, 5.0), ts("2024-04-01"), True)
        self.assertEqual(row["side"], "BUY")
        self.assertAlmostEqual(row["line"], 38555 + 0.66 * (48969 - 38555), delta=1)
        self.assertEqual(row["t"][0], ts("2024-02-05"))
        v = dict(zip(pf.VARIANTS, row["v"]))
        self.assertEqual(v["touch|box2|2R"][0], "x")
        self.assertAlmostEqual(v["touch|box2|2R"][1], 2.0, places=3)
        # close entry: 5 Feb closed 48300 past the line, entered at 48300
        self.assertEqual(row["k"], [ts("2024-02-05"), 48300.0])

    def test_sl_and_target_in_one_candle_is_sl(self):
        # down 101 -> 95, a 3.7% bounce on candle 2, the 0.66 line 98.96 traded on candle 3,
        # candle 4 reaches every SL and every target
        c = [[0, 100, 101, 99, 100], [1, 100, 100, 95, 96], [2, 96, 98.5, 96, 98],
             [3, 98, 99.5, 97, 99.2], [4, 99, 110, 80, 95]]
        f = pf.fib(c, 3.0)
        self.assertEqual(f, (-1, 101, 95, 2))
        row = pf.evaluate(c, (0, len(c)), f, 10, True)
        hit = [(name, v) for name, v in zip(pf.VARIANTS, row["v"]) if v]
        self.assertEqual(len(hit), 24)
        for name, v in hit:
            self.assertEqual((v[0], v[1], v[2]), ("x", -1.0, 4), name)


class Periods(unittest.TestCase):
    def test_keys_and_ends(self):
        self.assertEqual(pf.period_key(ts("2024-03-31"), "quarter"), "2024Q1")
        self.assertEqual(pf.period_end("2024Q4", "quarter"), ts("2025-01-01"))
        self.assertEqual(pf.period_key(ts("2027-01-03"), "week"), "2026-12-28")     # a Sunday
        self.assertEqual(pf.period_end("2026-12", "month"), ts("2027-01-01"))

    def test_weekly_drops_unfinished_week(self):
        daily = [[ts("2026-12-21") + i * DAY, 10, 11 + i, 9 - i * 0.1, 10 + i] for i in range(10)]
        w = pf.weekly(daily)
        self.assertEqual(len(w), 1)
        self.assertEqual(w[0], [ts("2026-12-21"), 10, 17, 9 - 0.6, 16])


class SignalsAlerts(unittest.TestCase):
    def row(self):
        return pf.evaluate(BTC, (0, len(BTC)), pf.fib(BTC, 5.0), ts("2024-04-01"), True) | {
            "c": "BTCUSD", "tf": "1w", "p": "2024Q1", "done": True}

    def test_touch_at_its_15m_candle_and_close_at_the_candle_close(self):
        row, line = self.row(), self.row()["line"]
        week = ts("2024-02-05")
        # 15m candles: under the line, then the one that trades it (opens under it)
        fake = [[week + i * 900, line - 300, line - 100, line - 400, line - 200, 0] for i in range(10)]
        fake.append([week + 10 * 900, line - 50, line + 80, line - 60, line + 40, 0])
        calls = []

        def read(pair, interval, s, e):
            calls.append((pair, interval, s, e))
            return fake

        alerts = pf.alerts_of(row, "BTCUSDT", {}, read)
        touch, close = [a for a in alerts if a["mode"] == "touch"][0], [a for a in alerts if a["mode"] == "close"][0]
        self.assertEqual(calls, [("BTCUSDT", "15m", week, week + 7 * DAY)])
        self.assertEqual((touch["ts"], touch["entry"], touch["side"]), (week + 10 * 900, pf.sig(line), "long"))
        box = 0.11 * (48969 - 38555)
        self.assertAlmostEqual(touch["sl"], line - 2 * box, delta=0.5)
        self.assertEqual((touch["out"], touch["id"]), ("+2R", "pfib|BTCUSD|1w|2024Q1|touch|br"))
        self.assertLess(touch["r"], 2.0)        # after the taker cost
        # close entry: the 5 Feb week closed at 48300, sent at that close (12 Feb 00:00 UTC)
        self.assertEqual((close["ts"], close["entry"]), (ts("2024-02-12"), 48300.0))
        self.assertAlmostEqual(close["sl"], 48300 - 2 * box, delta=0.5)

    def test_gap_past_the_line_enters_at_the_open_and_kept_touch_is_not_read_again(self):
        row, line = self.row(), self.row()["line"]
        week = ts("2024-02-05")
        alerts = pf.alerts_of(row, "BTCUSDT", {}, lambda *a: [[week, line + 30, line + 90, line + 10, line + 50, 0]])
        touch = alerts[0]
        self.assertEqual(touch["entry"], pf.sig(line + 30))
        again = pf.alerts_of(row, "BTCUSDT", {touch["id"]: touch}, lambda *a: self.fail("read again"))
        self.assertEqual(again[0]["ts"], touch["ts"])

    def test_read_budget_keeps_close_alerts_and_says_so(self):
        row = self.row()
        ticks = iter([0, 100])         # start, then past the budget before the first fib
        alerts, errors = pf.build_alerts([row], {}, lambda *a: self.fail("read past the budget"), budget=50,
                                         clock=lambda: next(ticks))
        self.assertEqual([a["mode"] for a in alerts], ["close"])
        self.assertIn("next run goes on", errors[-1])

    def test_no_15m_candles_no_touch_alert(self):
        alerts = pf.alerts_of(self.row(), "BTCUSDT", {}, lambda *a: [])
        self.assertEqual([a["mode"] for a in alerts], ["close"])


class Run(unittest.TestCase):
    def test_run_offline_shape_and_no_network(self):
        start = ts("2022-01-03")
        day = [[start + i * DAY, 100 + (i % 40), 103 + (i % 40), 97 + (i % 40) - (i % 7), 101 + (i % 40)]
               for i in range(1200)]
        h4 = [[ts("2024-01-01") + i * 14400, 100 + (i % 60), 102 + (i % 60), 98 + (i % 60) - (i % 5), 100.5 + (i % 60)]
              for i in range(6000)]

        def fake(pair, interval, s, e):
            rows = day if interval == "1d" else h4
            return [r + [0.0] for r in rows if s <= r[0] < e]

        with mock.patch.object(pf.bitunix_data, "klines", side_effect=fake):
            data = pf.run(["BTCUSD"], now=ts("2025-06-01"))
        self.assertEqual(data["errors"], [])
        self.assertEqual(len(data["variants"]), 24)
        self.assertTrue(data["fibs"])
        for f in data["fibs"]:
            self.assertEqual(len(f["v"]), 24)
            self.assertEqual(len(f["risk"]), 8)
        json.dumps(data)        # writable as JSON


if __name__ == "__main__":
    unittest.main()
