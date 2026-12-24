"""A split Yahoo has not adjusted everywhere must not alert (lakky, 2026-12-24: BOSCHLTD's 8 impossible 4H alerts)."""
import unittest
from datetime import datetime, timedelta
from unittest import mock

import fib_trendline_data as ftd

NOW = int(datetime(2026, 12, 23, 13, 20, tzinfo=ftd.IST).timestamp())
DAYS = 40


def day(i):
    """Midnight IST, i days before 23 Dec 2026."""
    return int((datetime(2026, 12, 23, tzinfo=ftd.IST) - timedelta(days=i)).timestamp())


def charts(hourly_x=1, daily_x=1, drop_yesterday=False, jump=1.0, jump_ago=0, tfs=("4h", "1d", "1w", "1M")):
    """nse_charts on a stock at ~2,800; candles before today are `x` times too high where not adjusted."""
    hourly, daily = [], []
    for i in range(DAYS, -1, -1):
        c = 2800.0 + 10 * (i % 5)
        c *= jump if i <= jump_ago else 1
        row = [c, c + 20, c - 20, c + 5]
        if not (drop_yesterday and i == 1):
            daily.append([day(i), *(v * (daily_x if i else 1) for v in row)])
        hourly += [[day(i) + 33300 + 3600 * k, *(v * (hourly_x if i else 1) for v in row)] for k in range(4)]
    feed = {"1h": hourly, "1d": daily, "1w": daily[::5], "1M": daily[::20]}
    with mock.patch.object(ftd, "nse_download", lambda symbols, tf: {"BOSCHLTD.NS": [list(c) for c in feed[tf]]}), \
            mock.patch.object(ftd.time, "time", lambda: NOW), mock.patch("builtins.print"):
        return ftd.nse_charts(["BOSCHLTD.NS"], list(tfs))["BOSCHLTD.NS"]


class LiveSplitTests(unittest.TestCase):
    def test_old_1h_candles_go_on_the_daily_scale(self):
        got = charts(hourly_x=4)
        self.assertLess(max(c[2] for c in got["4h"]), 2900)
        for a, b in zip(got["4h"], charts()["4h"]):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, places=6)

    def test_a_stock_no_chart_has_adjusted_yet_is_held(self):
        self.assertEqual(charts(hourly_x=4, daily_x=4), {"4h": [], "1d": [], "1w": [], "1M": []})
        # a 1:2 bonus is the smallest one it knows for sure
        self.assertEqual(charts(hourly_x=1.5, daily_x=1.5)["4h"], [])

    def test_yesterday_missing_from_the_daily_rows(self):
        # the previous session's daily row is often missing while NSE trades, so nothing says its 1h candles are 4x
        self.assertEqual(charts(hourly_x=4, drop_yesterday=True)["4h"], [])

    def test_adjusted_1h_candles_on_an_old_daily_chart(self):
        self.assertEqual(charts(daily_x=4)["1d"], [])

    def test_good_1h_candles_are_not_bent_to_an_unadjusted_daily_chart(self):
        # TRENT: the daily candles before 1 Jan 2026 are 1.5x its (adjusted) 1h ones
        rows = [[day(i) + 33300, 100.0, 101.0, 99.0, 100.0] for i in range(30, -1, -1)]
        daily = [[r[0] - 33300, *(v * (1.5 if n < 15 else 1) for v in r[1:])] for n, r in enumerate(rows)]
        self.assertNotEqual(ftd.on_daily_scale(rows, daily), rows)
        self.assertEqual(ftd.live_scale(rows, daily), rows)

    def test_ordinary_and_real_moves_are_not_held(self):
        self.assertTrue(all(charts().values()))
        self.assertTrue(all(charts(jump=0.75).values()))                    # a real 25% overnight fall
        self.assertTrue(all(charts(jump=0.5, jump_ago=20).values()))        # an old one (a demerger) stays charted


if __name__ == "__main__":
    unittest.main()
