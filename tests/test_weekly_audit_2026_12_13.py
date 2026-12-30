"""Weekly audit, 2026-12-13: coindcx_live.py (REAL money) and two leaking tests."""
import json
import tempfile
import unittest
from pathlib import Path

import coindcx_live as live
from tests.test_coindcx_live import NOW, state
from tests.test_live_custom import spec, using
from tests.test_live_fib_v210 import HOOKS, fib
from tests.test_live_real_exits import FillsExchange, fill
from tests.test_live_trend_tl import UP


def placed_limit(fills=()):
    """A 1D fib L2 limit order working on the exchange, and its exchange."""
    s, ex = state(), FillsExchange(fills)
    r = fib("L2")
    live.tick(s, ex, [r], NOW, **HOOKS)
    o = s["orders"][r["id"]]
    assert o["status"] == "pending", o
    return s, ex, o


def gone(s, ex, o):
    """The limit is no longer open and there is no position: two ticks (the grace, then the booking)."""
    ex.open.discard(o["exchange_id"])
    for t in (NOW + 300, NOW + 400):
        live.tick(s, ex, [], t, candles=lambda *a: [])


class FilledAndClosedBetweenTicks(unittest.TestCase):
    """Leftover since 15 Nov: a limit that filled and was stopped between two ticks was booked r=None, so its
    loss never reached the realized total or the kill switch."""

    def test_booked_at_the_exchanges_fills(self):
        s, ex, o = placed_limit()
        ex.fill_rows = [fill(o["pair"], "buy", o["entry"], o["qty"], NOW + 60),
                        fill(o["pair"], "sell", o["sl"], o["qty"], NOW + 120)]
        gone(s, ex, o)
        self.assertEqual(o["status"], "closed")
        self.assertEqual(o["booked"], "fill")
        self.assertEqual(o["fill_ts"], NOW + 60)
        self.assertLess(o["r"], -0.99)                       # was None: the loss went uncounted
        self.assertAlmostEqual(s["realized"], o["pnl"])
        self.assertEqual(o["exit_why"], "SL")
        kinds = [e.get("kind") for e in s["events"]]
        self.assertIn("entry", kinds)
        self.assertIn("exit", kinds)

    def test_a_close_above_the_stop_books_its_price(self):
        s, ex, o = placed_limit()
        ex.fill_rows = [fill(o["pair"], "buy", o["entry"], o["qty"], NOW + 60),
                        fill(o["pair"], "sell", o["entry"] * 1.01, o["qty"], NOW + 120)]
        gone(s, ex, o)
        self.assertGreater(o["r"], 0)
        self.assertEqual(o["exit_why"], "closed outside the bot")

    def test_no_fill_is_still_order_gone(self):
        s, ex, o = placed_limit()
        ex.fill_rows = [fill(o["pair"], "buy", o["entry"], o["qty"] * 0.3, NOW + 60)]   # under half its size
        gone(s, ex, o)
        self.assertEqual(o["status"], "pending")             # looked for this long first (audit 2026-12-30)
        live.tick(s, ex, [], o["gone_since"] + live.OUTSIDE_WAIT_SECONDS, candles=lambda *a: [])
        self.assertEqual((o["status"], o["r"]), ("closed", None))
        self.assertIn("order gone", o["exit_why"])
        self.assertEqual(s["realized"], 0)

    def test_fills_unavailable_is_order_gone(self):
        s, ex, o = placed_limit()
        ex.fail = True
        gone(s, ex, o)
        self.assertEqual(o["status"], "pending")             # looked for this long first (audit 2026-12-30)
        live.tick(s, ex, [], o["gone_since"] + live.OUTSIDE_WAIT_SECONDS, candles=lambda *a: [])
        self.assertEqual((o["status"], o["r"]), ("closed", None))


class AddedStrategyBtcDataDown(unittest.TestCase):
    """An added strategy whose BTC data could not be read skipped its alert for good."""

    def test_btc_move_down_waits_then_trades(self):
        mv = spec(mv=["flat"])
        s, ex = state(), FillsExchange()

        def down(ts):
            raise RuntimeError("bitunix down")
        with using(mv):
            live.tick(s, ex, [fib("L3")], NOW, **dict(HOOKS, btc_24h=down))
            self.assertNotIn(fib("L3")["id"], s["orders"])
            live.tick(s, ex, [fib("L3")], NOW + 300, **dict(HOOKS, btc_24h=lambda ts: 0.2))
        o = s["orders"][fib("L3")["id"]]
        self.assertEqual((o["status"], o["setup"]), ("pending", "custom"))

    def test_an_earlier_strategy_keeps_its_pick(self):
        first = spec(id="cfirst1", name="Fib slot 1", levels=["L2"], btc=["wtr"])
        second = spec(id="csecnd2", name="Fib slot 2", levels=["L2"])
        s, ex = state(), FillsExchange()
        with using(first, second):
            live.tick(s, ex, [fib("L2")], NOW, **dict(HOOKS, btc_4h=lambda now: []))     # BTC 4h unknown
            self.assertNotIn(fib("L2")["id"], s["orders"])                              # slot 2 did not take it
            live.tick(s, ex, [fib("L2")], NOW + 300, **dict(HOOKS, btc_4h=UP["btc_4h"]))
        self.assertEqual(s["orders"][fib("L2")["id"]]["custom_id"], "cfirst1")


class OddSettings(unittest.TestCase):
    def test_odd_values_are_refused_not_raised(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "bot_settings.json")
            p.write_text(json.dumps({"at": "x", "settings": {
                "fibLevels": [{"L2": 1}], "risk": 2,
                "custom": [{"name": "n", "bot": dict(spec(), capWin=["1d"])}]}}))
            values, bad, _ = live.read_settings(p, NOW)              # raised TypeError: the tick stopped
        self.assertEqual(values, {"COINDCX_LIVE_RISK": 2.0})
        self.assertEqual(len(bad), 2)

    def test_half_days_hold_is_refused(self):
        self.assertIsNotNone(live.setting_value("custom", [{"name": "n", "bot": spec(hold=2.5)}], NOW)[1])
        self.assertIsNone(live.setting_value("custom", [{"name": "n", "bot": spec(hold=20)}], NOW)[1])


if __name__ == "__main__":
    unittest.main()
