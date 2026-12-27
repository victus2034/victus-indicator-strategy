"""Weekly audit, 2026-12-27: one unreadable candle row (a null or missing price or time) raised for the whole coin, so
its zone / fib / trendline pass, entry confirm sweep and live-bot candles were skipped. Bitunix and CoinDCX (PUMP, LIT)."""
import time
import unittest
from unittest.mock import Mock, patch

import bitunix_data
import coindcx_data

H1 = 3600


def bitunix_row(ts, price=1.0):
    return {"time": ts * 1000, "open": price, "high": price * 1.01, "low": price * 0.99, "close": price, "baseVol": 5}


class BitunixBadRows(unittest.TestCase):
    def test_bad_row_dropped_and_paging_goes_on(self):
        now = int(time.time()) // H1 * H1
        book = [bitunix_row(now - (i + 1) * H1) for i in range(250)]          # newest first, 250 candles listed
        book[3]["close"] = None                                                # torn price
        book[7].pop("time")                                                    # no time at all
        book[9]["high"] = "nan"                                                # not a number
        asked = []

        def serve(pair, interval, start_ms, end_ms, limit, attempts=3):
            # the newest `limit` opening before end_ms (rows with no time ride along with their neighbours)
            asked.append(end_ms)
            i = next(i for i, row in enumerate(book) if row.get("time", (now - 8 * H1) * 1000) < end_ms)
            return book[i:i + limit]

        with patch.object(bitunix_data, "_request", side_effect=serve):
            got = bitunix_data.klines("BTCUSDT", "1h", now - 400 * H1, now)
        self.assertGreaterEqual(len(asked), 2, "a full page with a bad row must not end the paging")
        self.assertEqual(len(got), 250 - 3)
        self.assertTrue(all(len(c) == 6 and c[4] is not None for c in got))
        self.assertEqual([c[0] for c in got], sorted(c[0] for c in got))

    def test_last_price_skips_a_torn_newest_row(self):
        now = int(time.time()) // 60 * 60
        rows = [bitunix_row(now - 120, 2.0), dict(bitunix_row(now - 60, 3.0), close=None)]
        with patch.object(bitunix_data, "_request", return_value=rows):
            self.assertEqual(bitunix_data.last_price("BTCUSDT"), 2.0)
        with patch.object(bitunix_data, "_request", return_value=[{"time": None}]):
            with self.assertRaises(RuntimeError):
                bitunix_data.last_price("BTCUSDT")


def response(rows):
    r = Mock()
    r.json.return_value = rows
    r.raise_for_status = lambda: None
    return r


class CoinDcxBadRows(unittest.TestCase):
    def test_bad_rows_dropped(self):
        now = int(time.time()) // H1 * H1
        good = {"time": (now - 2 * H1) * 1000, "open": "1", "high": "2", "low": "0.5", "close": "1.5", "volume": None}
        rows = [good, {"open": 1, "high": 1, "low": 1, "close": 1},
                {"time": (now - 3 * H1) * 1000, "open": 1, "high": 1, "low": 1, "close": None}]
        with patch.object(coindcx_data.requests, "get", return_value=response(rows)):
            got = coindcx_data.klines("PUMPUSDT", "1h", now - 10 * H1, now)
        self.assertEqual(got, [[now - 2 * H1, 1.0, 2.0, 0.5, 1.5, 0.0]])

    def test_last_price_skips_a_torn_row(self):
        now = int(time.time())
        rows = [{"time": (now - 120) * 1000, "open": 1, "high": 1, "low": 1, "close": 4.0},
                {"time": (now - 60) * 1000, "open": 1, "high": 1, "low": 1, "close": None}]
        with patch.object(coindcx_data.requests, "get", return_value=response(rows)):
            self.assertEqual(coindcx_data.last_price("PUMPUSDT"), 4.0)


if __name__ == "__main__":
    unittest.main()
