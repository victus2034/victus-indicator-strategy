"""Live bot: at most COINDCX_LIVE_MAX_SIDE_PER_DAY new trades one side per UTC day (lakky, 2026-12-05,
decision card "Max 5 new one side a day"; 5 Dec the bot opened 11 shorts off one daily candle)."""
import unittest
from unittest.mock import patch

import coindcx_live as live
import config

DAY = 86400
NOW = 1796429387          # 5 Dec 2026 00:09 UTC


def sent(i, side, ts=NOW, exchange=True, status="open"):
    o = {"id": f"o{i}", "symbol": f"C{i}USD", "side": side, "placed_ts": ts, "status": status}
    if exchange:
        o["exchange_id"] = f"x{i}"
    return o


def state(*orders):
    return {"orders": {o["id"]: o for o in orders}, "realized": 0.0, "events": []}


class SideCap(unittest.TestCase):
    def setUp(self):
        p = patch.object(config, "COINDCX_LIVE_MAX_SIDE_PER_DAY", 5)
        p.start()
        self.addCleanup(p.stop)

    def check(self, st, side="short", now=NOW):
        new = {"id": "new", "symbol": "NEWUSD", "side": side, "placed_ts": now, "status": "skipped"}
        st["orders"]["new"] = new
        return live.blocked(st, new, now, btc_move=lambda now: 0.0)

    def test_default_is_five(self):
        self.assertEqual(config.COINDCX_LIVE_MAX_SIDE_PER_DAY, 5)

    def test_fifth_goes_sixth_is_blocked(self):
        self.assertIsNone(self.check(state(*[sent(i, "short") for i in range(4)])))
        why = self.check(state(*[sent(i, "short") for i in range(5)]))
        self.assertIn("5 new sells already today (limit 5 a day)", why)

    def test_closed_orders_still_count(self):
        # a trade that opened and closed today still used today's slot
        why = self.check(state(*[sent(i, "short", status="closed") for i in range(5)]))
        self.assertIsNotNone(why)

    def test_other_side_not_counted(self):
        self.assertIsNone(self.check(state(*[sent(i, "short") for i in range(5)]), side="long"))

    def test_yesterday_not_counted(self):
        old = [sent(i, "short", ts=NOW - DAY) for i in range(5)]
        self.assertIsNone(self.check(state(*old)))

    def test_resets_at_utc_midnight(self):
        late = [sent(i, "short", ts=NOW - NOW % DAY - 60) for i in range(5)]   # 23:59 UTC the day before
        self.assertIsNone(self.check(state(*late)))

    def test_skipped_and_unsent_not_counted(self):
        orders = [sent(i, "short", exchange=False, status="skipped") for i in range(5)]
        orders += [sent(10 + i, "short", exchange=False, status="error") for i in range(3)]
        self.assertIsNone(self.check(state(*orders)))

    def test_zero_is_off(self):
        with patch.object(config, "COINDCX_LIVE_MAX_SIDE_PER_DAY", 0):
            self.assertIsNone(self.check(state(*[sent(i, "short") for i in range(20)])))

    def test_rules_line_names_it(self):
        self.assertIn("at most 5 new buys / sells a day", live.rules_text())

    def test_place_skips_the_sixth(self):
        """End to end through place(): with 5 shorts sent today a sixth break is skipped, no order goes out."""
        class Ex:
            def create_order(self, *a, **k):
                raise AssertionError("no order may go out")

            def instrument(self, pair):
                return {}
        st = state(*[sent(i, "short") for i in range(5)])
        rec = {"id": "tlbreak|LINKUSD|1d|0|1|2@1", "symbol": "LINKUSD", "kind": "trendline", "broken": True,
               "sent_ts": NOW - 300, "plan": {"side": "short", "entry": 7.5, "sl": 8.9}}
        with patch.object(config, "COINDCX_LIVE_TREND_TL", False):
            o = live.place(st, Ex(), rec, NOW, daily=lambda s, n: [], price_now=lambda s: 7.5,
                           btc_move=lambda n: 0.0, btc_at=lambda t: 0.0)
        self.assertEqual(o["status"], "skipped")
        self.assertIn("limit 5 a day", o["reason"])


if __name__ == "__main__":
    unittest.main()


class FillsCache(unittest.TestCase):
    def test_a_new_exchange_is_asked_again(self):
        """CI 6 Dec: the fills cache was keyed by id(ex); a new FakeExchange reused a freed one's id and got its fills."""
        class Ex:
            def __init__(self, rows):
                self.rows = rows

            def fills(self, since, until):
                return self.rows
        st = {"orders": {}}
        self.assertEqual(live.exchange_fills(Ex([1]), st, NOW), [1])
        for _ in range(50):                      # freed objects' ids get reused: every new one must be asked
            self.assertEqual(live.exchange_fills(Ex([]), st, NOW), [])
