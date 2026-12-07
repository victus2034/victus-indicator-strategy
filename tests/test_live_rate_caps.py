"""Live bot: at most N new trades in the last hour / 4 hours / 24 hours (lakky, 2026-12-07)."""
import unittest
from unittest.mock import patch

import coindcx_live as live
import config

NOW = 1796429387


def sent(i, ago, exchange=True, status="open"):
    o = {"id": f"o{i}", "symbol": f"C{i}USD", "side": "long" if i % 2 else "short", "placed_ts": NOW - ago, "status": status}
    if exchange:
        o["exchange_id"] = f"x{i}"
    return o


def state(*orders):
    return {"orders": {o["id"]: o for o in orders}, "realized": 0.0, "events": []}


class RateCaps(unittest.TestCase):
    def setUp(self):
        for name in ("COINDCX_LIVE_MAX_SIDE_PER_DAY", "COINDCX_LIVE_MAX_PER_HOUR", "COINDCX_LIVE_MAX_PER_4H", "COINDCX_LIVE_MAX_PER_DAY"):
            p = patch.object(config, name, 0)
            p.start()
            self.addCleanup(p.stop)

    def check(self, st):
        new = {"id": "new", "symbol": "NEWUSD", "side": "long", "placed_ts": NOW, "status": "skipped"}
        st["orders"]["new"] = new
        return live.blocked(st, new, NOW, btc_move=lambda now: 0.0)

    def test_off_by_default(self):
        self.assertEqual((config.COINDCX_LIVE_MAX_PER_HOUR, config.COINDCX_LIVE_MAX_PER_4H, config.COINDCX_LIVE_MAX_PER_DAY), (0, 0, 0))
        self.assertIsNone(self.check(state(*[sent(i, 10) for i in range(30)])))

    def test_per_hour(self):
        with patch.object(config, "COINDCX_LIVE_MAX_PER_HOUR", 5):
            self.assertIsNone(self.check(state(*[sent(i, 600) for i in range(4)])))
            self.assertIn("5 new trades in the last hour already (limit 5)", self.check(state(*[sent(i, 600) for i in range(5)])))
            self.assertIsNone(self.check(state(*[sent(i, 3700) for i in range(5)])))      # an hour and 100 s ago: out of the window

    def test_per_4h_and_day(self):
        with patch.object(config, "COINDCX_LIVE_MAX_PER_4H", 5):
            self.assertIn("last 4 hours", self.check(state(*[sent(i, 3 * 3600) for i in range(5)])))
            self.assertIsNone(self.check(state(*[sent(i, 4 * 3600 + 5) for i in range(5)])))
        with patch.object(config, "COINDCX_LIVE_MAX_PER_DAY", 5):
            self.assertIn("last 24 hours", self.check(state(*[sent(i, 20 * 3600) for i in range(5)])))
            self.assertIsNone(self.check(state(*[sent(i, 25 * 3600) for i in range(5)])))

    def test_both_sides_and_closed_count_unsent_do_not(self):
        with patch.object(config, "COINDCX_LIVE_MAX_PER_HOUR", 5):
            self.assertIsNotNone(self.check(state(*[sent(i, 60, status="closed") for i in range(5)])))
            orders = [sent(i, 60, exchange=False, status="skipped") for i in range(8)]
            self.assertIsNone(self.check(state(*orders)))

    def test_tightest_window_wins(self):
        with patch.object(config, "COINDCX_LIVE_MAX_PER_HOUR", 2), patch.object(config, "COINDCX_LIVE_MAX_PER_DAY", 50):
            self.assertIn("last hour", self.check(state(sent(1, 100), sent(2, 200))))

    def test_settings_and_rules_line(self):
        for key in ("maxPerHour", "maxPer4h", "maxPerDay", "maxSidePerDay"):
            self.assertIn(key, live.SETTINGS)
        with patch.object(config, "COINDCX_LIVE_MAX_PER_HOUR", 5), patch.object(config, "COINDCX_LIVE_MAX_PER_4H", 8):
            self.assertIn("at most 5 per hour, 8 per 4 hours new trades", live.rules_text())
        self.assertNotIn("per hour", live.rules_text())


if __name__ == "__main__":
    unittest.main()
