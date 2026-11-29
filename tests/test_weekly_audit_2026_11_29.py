"""Weekly audit, 2026-11-29: a "touched since the last check" alert whose send failed was lost."""
import unittest

import fib_trendline_data as ftd
import fib_trendline_scanner as fts
from trendlines import SUPPORT

CANDLE = 86400 * 10


def touch(**kw):
    return {"key": "tl|X|1d|0|1|2", "kind": SUPPORT, "level": 100.0, "distance": 1.5, "from": (90, "2026-08-06 00:00"),
            "to": (95, "2026-09-16 00:00"), "plan": {"side": "long", "entry": 100.0, "sl": 99.0},
            "touched": True, "fresh": True, "candle": CANDLE, **kw}


def fib(**kw):
    return {"key": "fib|X|1d|1|0|110|2", "zone": 2, "low": 96.8, "high": 99.0, "entry": 99.0, "sl": 96.25,
            "level": "L3", "d": 1, "base": 90.0, "top": 110.0, "distance": 1.2, "touched": True, "fresh": True,
            "candle": CANDLE, "plan": {"side": "long", "entry": 99.0, "sl": 96.25}, **kw}


def plan(state, touches=(), fibs=(), now=CANDLE + 600):
    return fts.plan_alerts(state, ftd.CRYPTO, "X", "1d",
                           {"fib": list(fibs), "touch": list(touches), "break": [], "price": 101.5}, now)


class FirstReachRetryTests(unittest.TestCase):
    def test_a_touch_whose_send_failed_alerts_on_the_next_pass(self):
        state = {}
        self.assertEqual(len(plan(state, [touch()])), 1)               # Discord down: never mark_sent
        again = plan(state, [touch(fresh=False)], now=CANDLE + 900)     # the wick is before this pass's sweep now
        self.assertEqual(len(again), 1)                                 # was []: the alert was lost
        self.assertIn("touched since the last check", again[0][2])
        fts.mark_sent(state, again[0][1], CANDLE + 900)
        self.assertEqual(plan(state, [touch(fresh=False)], now=CANDLE + 1200), [])

    def test_a_fib_whose_send_failed_alerts_on_the_next_pass(self):
        state = {}
        self.assertEqual(len(plan(state, fibs=[fib()])), 1)
        self.assertEqual(len(plan(state, fibs=[fib(fresh=False)], now=CANDLE + 900)), 1)

    def test_a_reach_while_still_in_the_band_stays_silent_after_leaving_it(self):
        state = {"tl|X|1d|0|1|2": {"sent": 0, "seen": CANDLE, "in_band": True}}
        self.assertEqual(plan(state, [touch()]), [])                    # in the band already: no alert
        state["tl|X|1d|0|1|2"]["in_band"] = False
        self.assertEqual(plan(state, [touch(fresh=False)], now=CANDLE + 900), [])

    def test_a_new_candle_ends_an_unsent_reach(self):
        state = {}
        plan(state, [touch()])
        self.assertEqual(plan(state, [touch(fresh=False, candle=CANDLE + 86400)], now=CANDLE + 86400 + 60), [])
        self.assertNotIn("tl|X|1d|0|1|2", state.get(fts.REACHED_PENDING_KEY, {}))

    def test_seeding_and_night_records_settle_the_reach(self):
        state = {}
        (_, key, _, _), = plan(state, [touch()])
        fts.mark_sent(state, key, CANDLE + 600)                        # seeded / recorded at night / sent
        self.assertEqual(state[fts.REACHED_KEY][key], CANDLE)
        self.assertNotIn(key, state[fts.REACHED_PENDING_KEY])


class MissCheckOutageTests(unittest.TestCase):
    def test_coins_that_could_not_be_checked_are_posted(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        import alert_miss_check as amc
        with tempfile.TemporaryDirectory() as d:
            Path(d, "fib_trendline_alert_records.jsonl").write_text("", encoding="utf-8")
            with patch.object(amc, "replay_alerts", side_effect=RuntimeError("bitunix down")), \
                    patch.object(amc.config, "CRYPTO_WATCHLIST", ["BTCUSD", "SUIUSD"]), \
                    patch.object(amc.scanner, "send_discord_message", return_value=True) as send:
                amc.main([d])                              # said "0 missed" and posted nothing
            text = send.call_args[0][0]
            self.assertIn("2 coin(s) could not be checked", text)
            self.assertIn("SUI", text)

    def test_all_clear_posts_nothing(self):
        import alert_miss_check as amc
        self.assertIsNone(amc.report([], [], 48))


if __name__ == "__main__":
    unittest.main()
