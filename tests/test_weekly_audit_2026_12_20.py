"""Weekly audit, 2026-12-20: fib / TL alerts of coins Delta does not list were never graded."""
import unittest
from unittest.mock import patch

import coindcx_live as live
import config
import fib_trendline_daily_report as report
import news_calendar

DAY = 86400
NOW = 1_797_000_000 // DAY * DAY + 6 * 3600
H4 = 4 * 3600


def bitunix_rows(start, n, price=100.0):
    """Bitunix-shaped 4h candles (six columns: volume last), drifting up 1% a candle."""
    out, p = [], price
    for i in range(n):
        out.append([start + i * H4, p, p * 1.012, p * 0.999, p * 1.01, 5.0])
        p *= 1.01
    return out


def fet_record(**kw):
    r = {"id": "tl|FETUSD|1d|0|1|2", "market": "crypto", "symbol": "FETUSD", "tf": "1d", "kind": "trendline",
         "sent_ts": NOW - 3 * DAY, "plan": {"side": "long", "entry": 100.0, "sl": 98.0, "target_r": 1}}
    r.update(kw)
    return r


class NotOnDeltaIsGradedOnBitunix(unittest.TestCase):
    def test_not_delta_listed_coins_read_bitunix(self):
        self.assertIn("FETUSD", config.CRYPTO_WATCHLIST)
        self.assertNotIn("FETUSD", config.DELTA_LISTED_SYMBOLS)
        rows = bitunix_rows(NOW - 4 * DAY, 30)
        with patch.object(report.bitunix_data, "klines", return_value=rows) as kl, \
                patch.object(report, "delta_candles", side_effect=AssertionError("Delta asked")):
            got = report.eval_candles("crypto", "FETUSD", "4h", NOW - 3 * DAY, NOW)
        self.assertEqual(kl.call_args[0][:2], ("FETUSDT", "4h"))
        self.assertTrue(got and all(len(c) == 5 for c in got))        # simulate unpacks five columns
        self.assertTrue(all(c[0] + H4 <= NOW for c in got))           # closed candles only

    def test_gold_reads_its_bitunix_pair(self):
        with patch.object(report.bitunix_data, "klines", return_value=[]) as kl, \
                patch.object(report, "delta_candles", side_effect=AssertionError("Delta asked")):
            report.eval_candles("crypto", "XAUUSD", "4h", NOW - DAY, NOW)
        self.assertEqual(kl.call_args[0][0], "XAUUSDT")

    def test_delta_listed_coins_keep_delta(self):
        with patch.object(report.bitunix_data, "klines", side_effect=AssertionError("Bitunix asked")), \
                patch.object(report, "delta_candles", return_value=[]) as dc:
            report.eval_candles("crypto", "BTCUSD", "4h", NOW - DAY, NOW)
        dc.assert_called_once()

    def test_score_resolves_the_alert(self):
        rows = bitunix_rows(NOW - 3 * DAY + H4, 12, price=99.0)
        with patch.object(report.bitunix_data, "klines", return_value=rows):
            results = report.score([fet_record()], {}, NOW)
        res = results[fet_record()["id"]]
        self.assertTrue(res["filled"])                    # was: open and unfilled for good (no Delta candles)
        self.assertEqual(res["outcome"], "1R")


class NewsWording(unittest.TestCase):
    def test_after_the_release_does_not_say_away(self):
        o = {"symbol": "SOLUSD", "side": "long", "id": "x"}
        s = live.new_state(NOW - DAY)
        after = news_calendar.NEWS_TS[-5] + 600
        with patch.object(config, "COINDCX_LIVE_NEWS_MIN", 30):
            why = live.blocked(s, o, after)
        self.assertEqual(why, "news: 10 min from a CPI / PPI / FOMC release (limit 30 min)")


if __name__ == "__main__":
    unittest.main()
