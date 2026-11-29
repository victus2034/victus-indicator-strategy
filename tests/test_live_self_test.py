"""coindcx_live.self_test (2026-11-29): one smallest-size CoinDCX round trip, checked on a fake exchange."""
import unittest

import coindcx_live as live


class FakeDcx:
    def __init__(self, stop_ok=True, existing=False):
        self.pos, self.stops, self.calls, self.stop_ok = None, [], [], stop_ok
        if existing:
            self.pos = {"id": "p0", "active_pos": 5, "avg_price": 2.0}

    def instrument(self, pair):
        return {"min_quantity": 1, "quantity_increment": 1, "price_increment": 0.0001, "min_notional": 6}

    def create_order(self, pair, side, kind, qty, lev, price=None):
        self.calls.append(("buy", pair, qty, lev))
        self.pos = {"id": "p1", "pair": pair, "active_pos": qty, "avg_price": 2.0}
        return {"id": "o1"}

    def positions(self):
        return {"B-XRP_USDT": self.pos} if self.pos else {}

    def set_stop(self, pid, stop):
        self.calls.append(("stop", stop))
        self.stops = [{"id": "s1", "pair": "B-XRP_USDT", "order_type": "stop_market",
                       "stop_price": stop if self.stop_ok else stop * 0.9}]

    def open_orders(self):
        return list(self.stops)

    def exit(self, pid):
        self.calls.append(("exit", pid))
        self.pos, self.stops = None, []

    def cancel(self, oid):
        self.stops = [o for o in self.stops if o["id"] != oid]


class SelfTest(unittest.TestCase):
    def test_round_trip_passes(self):
        ex = FakeDcx()
        self.assertTrue(live.self_test("XRPUSD", ex, wait=0, price=2.0))
        self.assertEqual(ex.calls[0], ("buy", "B-XRP_USDT", 4, 2))         # 6 x 1.2 / 2 = 3.6 -> 4 above min notional
        self.assertEqual([c[1] for c in ex.calls if c[0] == "stop"], [1.9, 1.94])
        self.assertEqual(ex.calls[-1], ("exit", "p1"))
        self.assertIsNone(ex.pos)

    def test_wrong_stop_fails_and_still_closes(self):
        ex = FakeDcx(stop_ok=False)
        self.assertFalse(live.self_test("XRPUSD", ex, wait=0, price=2.0))
        self.assertIsNone(ex.pos)

    def test_open_position_is_left_alone(self):
        ex = FakeDcx(existing=True)
        self.assertFalse(live.self_test("XRPUSD", ex, wait=0, price=2.0))
        self.assertFalse(any(c[0] in ("buy", "exit") for c in ex.calls))


if __name__ == "__main__":
    unittest.main()
