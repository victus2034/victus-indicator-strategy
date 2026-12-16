"""Live bot safe mode (lakky, 2026-12-16: "if a losing streak happen it goes to safe mode like in trend line its break and
in fib its l3,l4 ... when the loosing streak break and turn into positive we can back to normal strategy"): once the last
COINDCX_LIVE_SAFE_LOSSES closed trades were all losses, only trendline breaks and fib L3 / L4 go in; the next win ends it."""
import unittest
from unittest.mock import patch

import coindcx_live as live
import config

NOW = 1797400000          # 16 Dec 2026


def closed(i, r, exit_ts):
    return {"id": f"c{i}", "symbol": f"C{i}USD", "side": "long", "status": "closed", "r": r,
            "pnl": r * 2, "exit_ts": exit_ts, "placed_ts": exit_ts - 3600}


def state(*rs, start=NOW - 100 * 3600):
    """Closed trades with these R, oldest first, an hour apart."""
    orders = [closed(i, r, start + i * 3600) for i, r in enumerate(rs)]
    return {"orders": {o["id"]: o for o in orders}, "realized": sum(o["pnl"] for o in orders), "events": []}


def new(kind="trendline", broken=False, level=None):
    o = {"id": "new", "symbol": "NEWUSD", "side": "short", "placed_ts": NOW, "status": "skipped", "broken": broken}
    if kind == "fib":
        o.update(kind="fib", level=level)
    return o


class SafeMode(unittest.TestCase):
    def setUp(self):
        self.own = config.COINDCX_LIVE_SAFE_LOSSES        # config.py's value, before the pins below
        for name, value in (("COINDCX_LIVE_SAFE_LOSSES", 3), ("COINDCX_LIVE_MAX_SIDE_PER_DAY", 0),
                            ("COINDCX_LIVE_NEWS_MIN", 0), ("COINDCX_LIVE_BTC_FILTER", ""),
                            ("COINDCX_LIVE_MAX_DRAWDOWN_R", 0.0), ("COINDCX_LIVE_DISCORD", "trades")):
            p = patch.object(config, name, value)
            p.start()
            self.addCleanup(p.stop)

    def check(self, st, order):
        st["orders"][order["id"]] = order
        return live.blocked(st, order, NOW, btc_move=lambda now: 0.0)

    def test_run_counts_losses_since_the_last_win(self):
        self.assertEqual(live.losing_run(state(1.5, -1, -1, -1))[0], 3)
        self.assertEqual(live.losing_run(state(-1, -1, 0.2, -1))[0], 1)
        self.assertEqual(live.losing_run(state(-1, -1, 0.0, -1))[0], 3)   # a 0R close neither adds nor ends
        self.assertEqual(live.losing_run(state())[0], 0)

    def test_open_skipped_and_unbooked_trades_do_not_count(self):
        st = state(-1, -1, -1)
        st["orders"]["c2"].update(status="open")
        st["orders"]["x"] = {"id": "x", "symbol": "X", "status": "skipped", "r": -1, "exit_ts": NOW}
        st["orders"]["y"] = {"id": "y", "symbol": "Y", "status": "closed", "r": None, "exit_ts": NOW}
        self.assertEqual(live.losing_run(st)[0], 2)

    def test_order_by_exit_time_not_by_id(self):
        st = state(-1, -1, -1)
        st["orders"]["c0"]["r"] = 0.5
        st["orders"]["c0"]["exit_ts"] = NOW        # the win closed last
        self.assertEqual(live.losing_run(st)[0], 0)

    def test_safe_mode_skips_touches_and_shallow_fibs(self):
        st = state(-1, -1, -1)
        why = self.check(st, new())
        self.assertIn("safe mode: 3 losses in a row", why)
        for level in ("L1", "L2", None):
            self.assertIsNotNone(self.check(state(-1, -1, -1), new("fib", level=level)), level)

    def test_safe_mode_lets_breaks_and_deep_fibs_through(self):
        self.assertIsNone(self.check(state(-1, -1, -1), new(broken=True)))
        for level in ("L3", "L4"):
            self.assertIsNone(self.check(state(-1, -1, -1), new("fib", level=level)), level)

    def test_two_losses_or_a_win_is_normal(self):
        self.assertIsNone(self.check(state(-1, -1), new()))
        self.assertIsNone(self.check(state(-1, -1, -1, 0.3), new()))
        self.assertIsNone(self.check(state(-1, -1, -1, 0.3, -1, -1), new()))

    def test_default_is_three(self):
        self.assertEqual(self.own, 3)

    def test_zero_is_off(self):
        with patch.object(config, "COINDCX_LIVE_SAFE_LOSSES", 0):
            self.assertIsNone(self.check(state(*[-1] * 10), new()))

    def test_setting_from_the_journal(self):
        self.assertEqual(live.setting_value("safe", 4, NOW), (4, None))
        self.assertEqual(live.setting_value("safe", 0, NOW), (0, None))
        self.assertIsNone(live.setting_value("safe", 2.5, NOW)[0])
        self.assertIsNone(live.setting_value("safe", 21, NOW)[0])

    def test_state_and_discord_lines_on_and_off(self):
        st = state(-1, -1)
        self.assertFalse(live.note_safe(st, NOW)["on"])
        self.assertEqual(st["events"], [])
        st["orders"]["c9"] = closed(9, -1.1, NOW - 60)
        safe = live.note_safe(st, NOW)
        self.assertEqual((safe["on"], safe["losses"], safe["need"], safe["since"]), (True, 3, 3, NOW))
        self.assertIn("SAFE MODE on: 3 losses in a row", st["events"][-1]["text"])
        self.assertTrue(live.posted(st["events"][-1]))          # posted with the trades-only Discord setting
        live.note_safe(st, NOW + 120)
        self.assertEqual(len(st["events"]), 1)                   # no repeat while it stays on
        self.assertEqual(st["safe"]["since"], NOW)
        st["orders"]["c10"] = closed(10, 0.4, NOW + 200)
        safe = live.note_safe(st, NOW + 300)
        self.assertFalse(safe["on"])
        self.assertEqual(safe["ended"], NOW + 300)
        self.assertIn("SAFE MODE off: a win ended the losing run", st["events"][-1]["text"])

    def test_rules_line_names_it(self):
        self.assertIn("safe mode after 3 losses in a row: TL breaks + fib L3/L4 only until a win", live.rules_text())
        with patch.object(config, "COINDCX_LIVE_SAFE_LOSSES", 0):
            self.assertNotIn("safe mode", live.rules_text())

    def test_place_skips_a_touch_of_an_added_strategy(self):
        """End to end through place(): an added trendline strategy's touch is booked skipped in safe mode."""
        class Ex:
            def create_order(self, *a, **k):
                raise AssertionError("no order may go out")

            def instrument(self, pair):
                return {}
        spec = live.custom_spec({"id": "cslot2", "name": "Trendline slot 2", "kind": "trendline", "coins": ["NEAR"],
                                 "sl": "near", "slGap": 0.75, "early": 0.2, "target": 1.5, "step": 0.5, "gap": 0,
                                 "shAt": 1, "shTo": 0.25})
        st = state(-1, -1, -1)
        rec = {"id": "tl|NEARUSD|1d|0|1|2@1", "symbol": "NEARUSD", "kind": "trendline", "broken": False,
               "sent_ts": NOW - 300, "plan": {"side": "long", "entry": 1.7, "sl": 1.6}, "from": [0, 1.6], "to": [1, 1.7]}
        with patch.object(config, "COINDCX_LIVE_CUSTOM", (spec,)), \
                patch.object(config, "COINDCX_LIVE_TREND_TL", False):
            o = live.place(st, Ex(), rec, NOW, daily=lambda s, n: [], price_now=lambda s: 1.7,
                           btc_move=lambda n: 0.0, btc_at=lambda t: 0.0)
        self.assertEqual(o["status"], "skipped")
        self.assertIn("safe mode", o.get("reason", ""))


if __name__ == "__main__":
    unittest.main()
