"""Audit 2026-12-29 (lakky: "find as much as bugs you can"): positions opened by hand, answers that are not a list,
and orders that went out with no answer."""
import json
import unittest
from unittest.mock import patch

import requests

import coindcx_live as live
from tests import test_coindcx_live as base
from tests.test_coindcx_live import HOOKS, NOW, FakeExchange, record, state

setUpModule, tearDownModule = base.setUpModule, base.tearDownModule


def pair_of(s):
    return next(iter(s["orders"].values()))["pair"]


def one(s):
    return next(iter(s["orders"].values()))


PAIR = live.demo.coindcx_pair(record()["symbol"])


class OwnPosition(unittest.TestCase):
    """CoinDCX keeps one position a coin: an order on top of one opened by hand merged with it."""

    def test_no_order_on_top_of_a_position_opened_by_hand(self):
        for size in (5.0, -5.0):
            ex, s = FakeExchange(), state()
            ex.pos = {PAIR: {"pair": PAIR, "id": "mine", "active_pos": size, "avg_price": 100}}
            live.tick(s, ex, [record(broken=True)], NOW, **HOOKS)
            self.assertEqual((ex.orders, ex.stops, ex.exits), ([], [], []))
            self.assertEqual(one(s)["status"], "skipped")
            self.assertIn("did not open", one(s)["reason"])

    def test_an_empty_position_row_does_not_block(self):
        ex, s = FakeExchange(), state()
        ex.pos = {PAIR: {"pair": PAIR, "id": "p", "active_pos": 0}}
        live.tick(s, ex, [record(broken=True)], NOW, **HOOKS)
        self.assertEqual(len(ex.orders), 1)

    def test_positions_unread_before_the_order_waits_a_tick(self):
        class Flaky(FakeExchange):
            calls = 0

            def positions(self):
                self.calls += 1
                if self.calls == 2:
                    raise RuntimeError("CoinDCX positions: HTTP 503")
                return {}
        ex, s = Flaky(), state()
        live.tick(s, ex, [record(broken=True)], NOW, **HOOKS)
        self.assertEqual((ex.orders, s["orders"]), ([], {}))
        live.tick(s, ex, [record(broken=True)], NOW + 120, **HOOKS)
        self.assertEqual(len(ex.orders), 1)

    def limit(self, left):
        class Book(FakeExchange):
            def open_orders(self):
                return [{"id": o["id"], "pair": o["pair"], "total_quantity": o["qty"], "remaining_quantity": o["qty"] * left}
                        for o in self.orders if o["id"] in self.open]
        ex, s = Book(), state()
        live.tick(s, ex, [record()], NOW, **HOOKS)
        self.assertEqual(ex.orders[0]["type"], "limit_order")
        ex.pos = {PAIR: {"pair": PAIR, "id": "p", "active_pos": 0.5, "avg_price": 100}}
        live.tick(s, ex, [], NOW + 120, **HOOKS, candles=lambda *a: [])
        return ex, one(s)

    def test_a_position_by_hand_is_not_the_limits_fill(self):
        ex, o = self.limit(left=1)
        self.assertEqual((o["status"], ex.cancelled, ex.stops), ("cancelled", ["o0"], []))

    def test_a_part_filled_limit_still_gets_its_stop(self):
        ex, o = self.limit(left=0.5)
        self.assertEqual((o["status"], len(ex.stops)), ("open", 1))


class Answers(unittest.TestCase):
    def dcx(self, answers):
        class Http:
            sent = []

            def post(self, url, data=None, **k):
                self.sent.append(json.loads(data))
                got = answers.pop(0)

                class R:
                    status_code, text = 200, ""

                    def json(self):
                        return got
                return R()
        return live.CoinDCX("k", "s", session=Http())

    def test_an_answer_that_is_not_a_list_is_a_failed_read(self):
        for read in ("positions", "open_orders"):
            with self.assertRaises(RuntimeError):
                getattr(self.dcx([{"message": "try later"}]), read)()

    def test_open_trade_survives_such_an_answer(self):
        s = state()
        s["orders"]["a"] = {"id": "a", "symbol": "BTCUSD", "pair": PAIR, "side": "long", "status": "open", "gone_since": NOW - 900}
        live.tick(s, self.dcx([{"message": "try later"}]), [], NOW, **HOOKS)
        self.assertEqual(s["orders"]["a"]["status"], "open")
        self.assertIn("account_error", s)

    def test_rows_past_the_first_hundred_are_read(self):
        rows = [{"pair": f"P{i}", "active_pos": 0} for i in range(100)]
        ex = self.dcx([rows, [{"pair": "LAST", "active_pos": 2}]])
        self.assertIn("LAST", ex.positions())
        self.assertEqual([b["page"] for b in ex.http.sent], ["1", "2"])


class NoAnswer(unittest.TestCase):
    def send(self, error, **kw):
        class Slow(FakeExchange):
            def create_order(self, *a, **k):
                super().create_order(*a, **k)
                raise error
        ex, s = Slow(), state()
        live.tick(s, ex, [record(**kw)], NOW, **HOOKS)
        return ex, s

    def test_an_order_that_went_in_gets_its_stop(self):
        for error in (requests.ReadTimeout("read timed out"), RuntimeError("CoinDCX x: HTTP 502 bad gateway")):
            ex, s = self.send(error, broken=True)
            o = one(s)
            self.assertEqual((o["status"], o["unsure"]), ("error", True))
            sign = 1 if o["side"] == "long" else -1
            ex.pos = {PAIR: {"pair": PAIR, "id": "p", "active_pos": sign * o["qty"], "avg_price": 100}}
            live.tick(s, ex, [], NOW + 120, **HOOKS, candles=lambda *a: [])
            self.assertEqual((o["status"], ex.stops), ("open", [("p", round(o["sl"], 6))]))
            self.assertNotIn("unsure", o)
            self.assertIn("entry", [e["kind"] for e in s["events"]])

    def test_a_limit_on_the_book_is_found(self):
        ex, s = self.send(requests.ReadTimeout("read timed out"))
        o, sent = one(s), ex.orders[0]
        ex.open_orders = lambda: [{"id": "o0", "pair": PAIR, "side": sent["side"], "total_quantity": sent["qty"]}]
        live.tick(s, ex, [], NOW + 120, **HOOKS)
        self.assertEqual((o["status"], o["exchange_id"]), ("pending", "o0"))

    def test_another_position_is_left_alone(self):
        ex, s = self.send(requests.ReadTimeout("read timed out"), broken=True)
        o = one(s)
        sign = 1 if o["side"] == "long" else -1
        for size in (-sign * o["qty"], sign * o["qty"] * 3):
            ex.pos = {PAIR: {"pair": PAIR, "id": "mine", "active_pos": size, "avg_price": 100}}
            live.tick(s, ex, [], NOW + 120, **HOOKS)
            self.assertEqual((o["status"], ex.stops, ex.exits), ("error", [], []))

    def test_never_found_is_dropped(self):
        ex, s = self.send(requests.ReadTimeout("read timed out"), broken=True)
        live.tick(s, ex, [], NOW + live.UNSURE_SECONDS + 60, **HOOKS)
        self.assertEqual(one(s)["status"], "error")
        self.assertNotIn("qty", one(s))

    def test_a_refused_order_keeps_no_size(self):
        ex, s = self.send(RuntimeError("CoinDCX create: HTTP 400 Insufficient funds"), broken=True)
        self.assertEqual(one(s)["status"], "error")
        self.assertNotIn("unsure", one(s))
        self.assertNotIn("qty", one(s))

    def test_the_order_is_on_file_before_it_goes_out(self):
        saved = []

        class Killed(FakeExchange):
            def create_order(self, *a, **k):
                raise KeyboardInterrupt
        with patch.object(live, "SAVE", lambda s: saved.append(json.loads(json.dumps(s)))):
            with self.assertRaises(KeyboardInterrupt):
                live.tick(state(), Killed(), [record(broken=True)], NOW, **HOOKS)
        self.assertTrue(one(saved[-1])["unsure"])
        self.assertGreater(one(saved[-1])["qty"], 0)


if __name__ == "__main__":
    unittest.main()
