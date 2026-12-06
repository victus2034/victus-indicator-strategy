"""Weekly audit, 2026-12-06: the with-BTC-trend setup when BTC's trend cannot be read (Bitunix down, short history)."""
import unittest

import coindcx_live as live
from tests.test_coindcx_live import NOW, FakeExchange, record, state
from tests.test_live_trend_tl import btc, hooks


def down(now):
    raise RuntimeError("bitunix down")


class UnknownTrendTests(unittest.TestCase):
    def test_a_break_still_trades_when_btc_candles_fail(self):
        s, ex = state(), FakeExchange()
        r = record(symbol="SOLUSD", broken=True)
        live.tick(s, ex, [r], NOW, **dict(hooks(btc(0.01)), btc_4h=down))
        o = s["orders"][r["id"]]
        self.assertNotEqual(o["status"], "error")                 # was "alert unreadable": the break was lost
        self.assertEqual(ex.orders[0]["type"], "market_order")
        self.assertEqual(o["rules"], live.tl_rules())  # the demo's TL exits, kept on the order since 6 Dec

    def test_a_touch_waits_and_trades_once_the_trend_is_read(self):
        for bad in (down, lambda now: []):
            s, ex = state(), FakeExchange()
            r = record(symbol="SOLUSD")
            live.tick(s, ex, [r], NOW, **dict(hooks(btc(0.01)), btc_4h=bad))
            self.assertNotIn(r["id"], s["orders"])                # was skipped for good ("BTC 4h unknown")
            self.assertEqual(ex.orders, [])
            live.tick(s, ex, [r], NOW + 300, **hooks(btc(0.01)))
            o = s["orders"][r["id"]]
            self.assertEqual(o["status"], "pending")
            self.assertEqual(o["setup"], "trend")


if __name__ == "__main__":
    unittest.main()
