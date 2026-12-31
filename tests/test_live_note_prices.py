"""CoinDCX's own prices for the journal's Open positions (lakky, 2026-12-31): written next to the state, never traded on."""
import unittest
from unittest.mock import patch

import coindcx_data
import coindcx_live as live

NOW = 1798736000


def state(*orders):
    return {"orders": {str(i): {"pair": pair, "status": status} for i, (pair, status) in enumerate(orders)}}


class NotePrices(unittest.TestCase):
    def test_open_and_waiting_coins_once_each(self):
        asked = []

        def read(pair, **request):
            asked.append((pair, request["attempts"]))
            return {"BTCUSDT": 100.5, "1000PEPEUSDT": 0.01}[pair]

        s = state(("B-BTC_USDT", "open"), ("B-BTC_USDT", "pending"), ("B-1000PEPE_USDT", "pending"), ("B-ETH_USDT", "closed"),
                  ("DELTA:SOLUSD", "open"))
        live.note_prices(s, NOW + 0.7, read)
        self.assertEqual(s["px"], {"at": NOW, "prices": {"B-BTC_USDT": 100.5, "B-1000PEPE_USDT": 0.01}})
        self.assertEqual(asked, [("1000PEPEUSDT", 1), ("BTCUSDT", 1)])

    def test_a_failed_read_keeps_the_last_prices_and_their_time_and_asks_no_more(self):
        asked = []

        def read(pair, **request):
            asked.append(pair)
            raise RuntimeError("down")

        s = state(("B-BTC_USDT", "open"), ("B-ETH_USDT", "open"))
        s["px"] = {"at": 1, "prices": {"B-BTC_USDT": 99}}
        live.note_prices(s, NOW, read)
        self.assertEqual((s["px"]["at"], len(asked)), (1, 1))

    def test_nothing_open_leaves_nothing_behind(self):
        s = state(("B-BTC_USDT", "closed"))
        s["px"] = {"at": 1, "prices": {"B-BTC_USDT": 99}}
        live.note_prices(s, NOW, None)
        self.assertNotIn("px", s)

    def test_the_price_is_asked_once_with_a_short_wait(self):
        with patch.object(coindcx_data.requests, "get", side_effect=OSError("no net")) as get, self.assertRaises(OSError):
            coindcx_data.last_price("BTCUSDT", attempts=1, timeout=5)
        self.assertEqual((get.call_count, get.call_args.kwargs["timeout"], get.call_args.kwargs["params"]["pair"]), (1, 5, "B-BTC_USDT"))


if __name__ == "__main__":
    unittest.main()
