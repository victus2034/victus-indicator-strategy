"""PUMP and LIT: candles from CoinDCX, because Bitunix does not list them (lakky, 2026-12-26)."""
import unittest
from unittest.mock import patch

import bitunix_data
import coindcx_data
import config
import fib_trendline_data
import scanner

DAY = 86400
START = config.COINDCX_CANDLE_STARTS["LITUSDT"]
SECONDS = {"1": 60, "5": 300, "15": 900, "60": 3600, "240": 14400, "1D": DAY}


class Book:
    """CoinDCX as probed: candles on the UTC grid from `since`, the one still forming included, at most `cap` a request."""

    def __init__(self, now, since=START - 400 * DAY, cap=1500):
        self.now, self.since, self.cap, self.asked = now, since, cap, []

    def price(self, ts):
        return 1 + (ts // 60 % 977) / 1000

    def __call__(self, pair, resolution, start, end, attempts=3):
        step = SECONDS[resolution]
        self.asked.append((pair, resolution, start, end))
        first = -(-max(start, self.since) // step) * step
        rows = [{"time": t * 1000, "open": self.price(t), "high": self.price(t) + 1, "low": self.price(t) / 2,
                 "close": self.price(t + step), "volume": 10} for t in range(first, min(end, self.now) + 1, step)]
        assert len(rows) <= self.cap, "asked for more than a page"
        return rows


class FeedTests(unittest.TestCase):
    def book(self, now, **kw):
        book = Book(now, **kw)
        for target in (patch.object(coindcx_data, "_request", book), patch("time.time", return_value=now),
                       patch.object(bitunix_data, "_request", side_effect=AssertionError("Bitunix asked"))):
            target.start()
            self.addCleanup(target.stop)
        return book

    def test_scanned_and_read_from_coindcx(self):
        for symbol in ("PUMPUSD", "LITUSD"):
            self.assertIn(symbol, config.CRYPTO_WATCHLIST)
            self.assertIn(symbol, config.NOT_DELTA_LISTED_CRYPTO)
            self.assertTrue(coindcx_data.uses_coindcx(bitunix_data.pair_for(symbol, scanner.delta_contract(symbol))))
        self.assertFalse(coindcx_data.uses_coindcx("BTCUSDT"))

    def test_closed_candles_only_none_missing_across_pages(self):
        now = START + 200 * DAY + 5000
        self.book(now)
        rows = bitunix_data.klines("LITUSDT", "1h", START, now + 1)
        self.assertEqual([r[0] for r in rows], list(range(START, now - 3600 + 1, 3600)))
        self.assertGreater(len(rows), 4 * coindcx_data.PAGE)

    def test_nothing_from_the_coin_that_had_the_name_before(self):
        now = START + 90 * DAY
        self.book(now)
        for tf in ("4h", "1d"):
            self.assertEqual(bitunix_data.klines("LITUSDT", tf, fib_trendline_data.HISTORY_START, now + 1)[0][0], START)

    def test_week_is_monday_to_monday_and_only_when_closed(self):
        now = START + 30 * DAY + 100
        self.book(now)
        weeks = bitunix_data.klines("LITUSDT", "1w", fib_trendline_data.HISTORY_START, now)
        days = {r[0]: r for r in bitunix_data.klines("LITUSDT", "1d", START, now)}
        self.assertTrue(all((r[0] - 4 * DAY) % (7 * DAY) == 0 and r[0] + 7 * DAY <= now for r in weeks))
        second = weeks[1]
        week = [days[second[0] + i * DAY] for i in range(7)]
        self.assertEqual(second[1:], [week[0][1], max(r[2] for r in week), min(r[3] for r in week), week[-1][4], 70])

    def test_forming_candle_and_last_price(self):
        opened = START + 50 * DAY
        now = opened + 3 * 3600 + 30
        book = self.book(now)
        forming = bitunix_data.forming_candle("LITUSDT", "4h", now)
        self.assertEqual((forming[0], forming[1], forming[5]), (opened, book.price(opened), 180 * 10))
        self.assertEqual(bitunix_data.last_price("LITUSDT"), book.price(now // 60 * 60 + 60))

    def test_every_chart_of_the_fib_scan(self):
        now = START + 200 * DAY
        self.book(now)
        charts = fib_trendline_data.crypto_charts("LITUSD", ("4h", "1d", "1w", "1M"), now, source="bitunix")
        self.assertTrue(all(charts[tf] and all(len(r) == 5 for r in charts[tf]) for tf in charts))

    def test_outage_skips_the_coin_instead_of_charting_another(self):
        with patch.object(bitunix_data, "CRYPTO_CANDLE_SOURCE", "bitunix"), \
             patch.object(scanner, "fetch_bitunix_ohlcv", side_effect=RuntimeError("down")), \
             patch.object(scanner, "fetch_delta_ohlcv", side_effect=AssertionError("Delta asked")), \
             patch.object(scanner, "fetch_exchange_ohlcv", side_effect=AssertionError("ccxt asked")):
            with self.assertRaisesRegex(RuntimeError, "down"):
                scanner.fetch_symbol_ohlcv("LITUSD")

    def test_failed_request_raises_after_three_tries(self):
        with patch.object(coindcx_data.requests, "get", side_effect=OSError("no route")) as get, \
             patch.object(coindcx_data.time, "sleep"):
            with self.assertRaises(OSError):
                coindcx_data.klines("LITUSDT", "1d", START, START + 10 * DAY)
        self.assertEqual(get.call_count, 3)


if __name__ == "__main__":
    unittest.main()
