import unittest
from unittest.mock import patch

import nse_config
import nse_scanner


def make_csv(symbols):
    header = "Symbol,Industry\n"
    rows = "\n".join(f"{s},Financial Services" for s in symbols)
    return header + rows


class FakeResponse:
    def __init__(self, text, ok=True):
        self.text = text
        self._ok = ok

    def raise_for_status(self):
        if not self._ok:
            raise RuntimeError("CSV fetch failed")


class LoadWatchlistTests(unittest.TestCase):
    def test_live_csv_is_sliced_to_the_rank_window(self):
        # Alphabetical order in the CSV, deliberately not rank order - the
        # sort against NSE_MARKET_CAP_RANK is what should decide the cut.
        symbols = list(nse_config.NSE_MARKET_CAP_RANK[:50])
        csv_text = make_csv(sorted(symbols))
        with patch.object(
            nse_scanner.requests, "get", return_value=FakeResponse(csv_text)
        ):
            with patch.object(nse_scanner, "NSE_RANK_START", 10):
                with patch.object(nse_scanner, "NSE_RANK_END", 20):
                    result = nse_scanner.load_watchlist()

        self.assertEqual(result, nse_config.NSE_MARKET_CAP_RANK[10:20])

    def test_a_failed_fetch_falls_back_to_the_same_rank_window(self):
        # A CSV outage falls back to the same rank window of
        # NSE_MARKET_CAP_RANK the live path cuts (not FALLBACK_WATCHLIST).
        with patch.object(
            nse_scanner.requests, "get", side_effect=RuntimeError("network down")
        ):
            result = nse_scanner.load_watchlist()

        expected = nse_config.NSE_MARKET_CAP_RANK[
            nse_config.NSE_RANK_START : nse_config.NSE_RANK_END
        ]
        self.assertEqual(result, expected)
        # Ranks 1-300 since 2026-12-21: the biggest names are in, 300 of them.
        self.assertEqual(result[:3], ["RELIANCE.NS", "BHARTIARTL.NS", "HDFCBANK.NS"])
        self.assertEqual(len(result), 300)

    def test_a_short_csv_also_falls_back_to_the_rank_window(self):
        with patch.object(
            nse_scanner.requests,
            "get",
            return_value=FakeResponse(make_csv(["RELIANCE"])),
        ):
            result = nse_scanner.load_watchlist()

        expected = nse_config.NSE_MARKET_CAP_RANK[
            nse_config.NSE_RANK_START : nse_config.NSE_RANK_END
        ]
        self.assertEqual(result, expected)


if __name__ == "__main__":
    unittest.main()
