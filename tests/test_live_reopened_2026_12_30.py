"""Check of the 30 Dec audit's fixes (Victus Journal): a coin opened again by hand, with a stop of your own, before the bot
looked. Any stop at all passed for the bot's, so it moved yours or closed your position at market."""
import unittest

import coindcx_live as live
from tests import test_coindcx_live as base
from tests.test_live_audit_2026_12_30 import NOW, PAIR, later, one, opened

setUpModule, tearDownModule = base.setUpModule, base.tearDownModule


def fill(ex, side, qty, minutes, price=100):
    ex.rows.append({"pair": PAIR, "side": side, "price": price, "qty": qty, "ts": NOW + minutes * 60})


def stopped_and_reopened(ex, s, stop, avg=99, qty=None):
    """The bot's stop closed its trade; the same coin was bought again by hand a moment later."""
    o = one(s)
    qty = qty or o["qty"]
    fill(ex, "sell", o["qty"], 3, o["sl"])
    fill(ex, "buy", qty, 3.5, avg)
    ex.pos[PAIR] = {"pair": PAIR, "id": "p", "active_pos": qty, "avg_price": avg, "stop_loss_trigger": stop}
    ex.stops.clear()


def run_up(o, r):
    """1m candles whose best is r R."""
    top = o["fill_price"] + r * (o["fill_price"] - o["sl"])
    return lambda *a: [[NOW + 180, 100, top, 100, top]]


class ReopenedByHand(unittest.TestCase):
    def left_alone(self, ex, s):
        self.assertEqual(ex.stops, [])
        self.assertEqual(ex.exits, [])

    def test_your_own_stop_is_not_moved(self):
        ex, s = opened()
        stopped_and_reopened(ex, s, 97.5)
        later(s, ex, 4, run_up(one(s), 1.2))        # far enough for the bot to move its stop
        later(s, ex, 6, run_up(one(s), 1.2))
        self.left_alone(ex, s)
        self.assertEqual(ex.pos[PAIR]["stop_loss_trigger"], 97.5)
        self.assertEqual(one(s)["status"], "closed")
        self.assertAlmostEqual(one(s)["exit_price"], one(s)["sl"])

    def test_your_position_is_not_closed_at_market(self):
        ex, s = opened()
        stopped_and_reopened(ex, s, 97.5)
        o = one(s)
        top = o["fill_price"] + 1.2 * (o["fill_price"] - o["sl"])
        later(s, ex, 4, lambda *a: [[NOW + 180, 100, top, 97, 98]])     # up, then back under the stop it wants
        later(s, ex, 6)
        self.left_alone(ex, s)
        self.assertEqual(o["status"], "closed")

    def test_the_same_stop_at_another_price_is_yours_too(self):
        ex, s = opened()
        stopped_and_reopened(ex, s, one(s)["stop_sent"])
        later(s, ex, 4, run_up(one(s), 1.2))
        later(s, ex, 6, run_up(one(s), 1.2))
        self.left_alone(ex, s)
        self.assertEqual(one(s)["status"], "closed")

    def test_fills_not_readable_wait_for_the_next_look(self):
        ex, s = opened()
        stopped_and_reopened(ex, s, 97.5)
        good, ex.fills = ex.fills, lambda a, b: (_ for _ in ()).throw(RuntimeError("HTTP 502"))
        later(s, ex, 4, run_up(one(s), 1.2))
        self.left_alone(ex, s)
        self.assertEqual(one(s)["status"], "open")
        ex.fills = good
        later(s, ex, 6)
        later(s, ex, 8)
        self.left_alone(ex, s)
        self.assertEqual(one(s)["status"], "closed")
        self.assertNotIn("doubt_since", one(s))

    def test_a_list_without_the_entry_is_not_proof(self):
        ex, s = opened()
        stopped_and_reopened(ex, s, 97.5)
        good, ex.fills = ex.fills, lambda a, b: []       # one venue's history down reads as an empty list
        later(s, ex, 4, run_up(one(s), 1.2))
        self.left_alone(ex, s)
        ex.fills = good
        later(s, ex, 6)
        later(s, ex, 8)
        self.left_alone(ex, s)


class StillTheBots(unittest.TestCase):
    def test_a_running_trade_keeps_its_stop_and_trails(self):
        ex, s = opened()
        o, reads = one(s), []
        good, ex.fills = ex.fills, lambda a, b: reads.append(a) or good(a, b)
        ex.stops.clear()
        later(s, ex, 4)
        self.assertEqual((o["status"], ex.stops, ex.exits, reads), ("open", [], [], []))
        self.assertEqual(ex.pos[PAIR]["stop_loss_trigger"], o["sl"])
        later(s, ex, 6, run_up(o, 1.2))
        self.assertEqual(len(ex.stops), 1)
        self.assertGreater(ex.pos[PAIR]["stop_loss_trigger"], o["sl"])

    def test_a_stop_you_moved_yourself(self):
        ex, s = opened()
        o = one(s)
        ex.pos[PAIR]["stop_loss_trigger"] = o["sl"] + 0.3
        ex.stops.clear()
        later(s, ex, 4, run_up(o, 1.2))
        self.assertEqual((o["status"], len(ex.stops)), ("open", 1))

    def test_half_off_and_on_again_by_hand(self):
        ex, s = opened()
        o = one(s)
        for m in (1, 2):                                # as much sold as the whole trade, but never down to nothing
            fill(ex, "sell", o["qty"] / 2, m, 101)
            fill(ex, "buy", o["qty"] / 2, m + 0.5, 101)
        ex.pos[PAIR].update(avg_price=100.7, stop_loss_trigger=None)
        ex.stops.clear()
        later(s, ex, 4)
        self.assertEqual((o["status"], ex.stops), ("open", [("p", o["sl"])]))

    def test_nearly_all_taken_off_by_hand(self):
        ex, s = opened()
        o = one(s)
        o["qty"] = ex.rows[0]["qty"] = 1000                 # 1 of 1000 left, and the entry price reads a little different
        fill(ex, "sell", 999, 2, 101)
        ex.pos[PAIR].update(active_pos=1, avg_price=100.05)
        ex.stops.clear()
        later(s, ex, 4)
        later(s, ex, 6, run_up(o, 1.2))
        self.assertEqual((o["status"], len(ex.stops)), ("open", 1))

    def test_no_stop_and_no_fills_puts_it_back_at_once(self):
        ex, s = opened()
        ex.pos[PAIR]["stop_loss_trigger"] = None
        ex.stops.clear()
        ex.fills = lambda a, b: (_ for _ in ()).throw(RuntimeError("HTTP 502"))
        later(s, ex, 4)
        self.assertEqual(ex.stops, [("p", one(s)["sl"])])

    def test_the_wait_ends(self):
        for stop, minutes in ((97.5, 36), (None, 12)):
            with self.subTest(stop=stop):
                ex, s = opened()
                ex.pos[PAIR].update(avg_price=99, stop_loss_trigger=stop)
                ex.stops.clear()
                ex.fills = lambda a, b: (_ for _ in ()).throw(RuntimeError("HTTP 502"))
                later(s, ex, 4, run_up(one(s), 1.2))
                self.assertEqual(ex.stops, [])
                later(s, ex, minutes, run_up(one(s), 1.2))
                self.assertEqual(len(ex.stops), 1)


if __name__ == "__main__":
    unittest.main()
