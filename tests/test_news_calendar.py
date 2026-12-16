"""News rule of the live bot (lakky, 2026-12-13, journal v.300 News trades)."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import coindcx_live as live
import config
import news_calendar as nc

NOW = 1796429387


class Calendar(unittest.TestCase):
    def test_times_new_york(self):
        # CPI 12 Mar 2025 08:30 EDT = 12:30 UTC; FOMC 29 Jan 2025 14:00 EST = 19:00 UTC
        self.assertIn(1741782600, nc.NEWS_TS)
        self.assertIn(1738177200, nc.NEWS_TS)

    def test_matches_backtest_calendar(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research"))
        try:
            import zone_rebuild as zr
        except Exception as e:  # research stack not importable here
            self.skipTest(str(e))
        want = {t for t in zr.NEWS_TS if t >= nc.NEWS_TS[0]}
        self.assertEqual(want - set(nc.NEWS_TS), set())

    def test_2027_releases(self):
        # audit 2026-12-16: FOMC ended 2026-12-09 and PPI 2027-01-14, so the rule went quiet in 2027.
        # FOMC 27 Jan 2027 14:00 EST = 19:00 UTC; PPI 12 Feb 2027 08:30 EST = 13:30 UTC
        self.assertIn(1801076400, nc.NEWS_TS)
        self.assertIn(1802439000, nc.NEWS_TS)

    def test_every_list_reaches_ahead(self):
        # Fails 45 days before any list runs out: add next year's dates from the BLS CPI / PPI schedules and the
        # Fed's FOMC calendar. Past the last date near_news is False, so the bot would trade through news unnoticed.
        import time
        for name in ("CPI", "PPI", "FOMC"):
            last = nc._ts(getattr(nc, name)[-1], 0, 0)
            self.assertGreater(last, time.time() + 45 * 86400, f"news_calendar.{name} ends {getattr(nc, name)[-1]}")

    def test_near(self):
        t = 1741782600
        self.assertTrue(nc.near_news(t - 14 * 60, 15))
        self.assertTrue(nc.near_news(t + 15 * 60, 15))
        self.assertFalse(nc.near_news(t + 16 * 60, 15))
        self.assertAlmostEqual(nc.minutes_to_news(t - 5 * 60), 5)
        self.assertIsNone(nc.minutes_to_news(1500000000))


class Blocked(unittest.TestCase):
    def state(self):
        return {"orders": {}, "realized": 0.0, "events": []}

    def order(self):
        return {"id": "a", "symbol": "BTCUSD", "side": "long", "status": "new"}

    def test_off_by_default(self):
        self.assertEqual(config.COINDCX_LIVE_NEWS_MIN, 0)
        with patch.object(config, "COINDCX_LIVE_MAX_SIDE_PER_DAY", 0):
            self.assertIsNone(live.blocked(self.state(), self.order(), 1741782600))

    def test_blocks_inside_window_only(self):
        with patch.object(config, "COINDCX_LIVE_MAX_SIDE_PER_DAY", 0), patch.object(config, "COINDCX_LIVE_NEWS_MIN", 30):
            why = live.blocked(self.state(), self.order(), 1741782600 + 20 * 60)
            self.assertIn("news", why)
            self.assertIn("20 min", why)
            self.assertIsNone(live.blocked(self.state(), self.order(), 1741782600 + 31 * 60))

    def test_journal_setting(self):
        self.assertEqual(live.SETTINGS["newsMin"][0], "COINDCX_LIVE_NEWS_MIN")


if __name__ == "__main__":
    unittest.main()
