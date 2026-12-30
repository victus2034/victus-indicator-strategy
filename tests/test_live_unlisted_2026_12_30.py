"""A position the exchange's list leaves out (lakky, 2026-12-30: "Yes, fix it"). CoinDCX keeps one position a coin, so an order
sent because the list showed nothing on it joined the one held there: the bot's stop then covered all of it and its exit
closed all of it. The size last shown and the exchange's fills since then say whether something is still held."""
import json
import unittest
from unittest.mock import patch

import coindcx_live as live
import config
import delta_live
from tests import test_coindcx_live as base
from tests.test_coindcx_live import HOOKS, NOW, FakeExchange, record, state

setUpModule, tearDownModule = base.setUpModule, base.tearDownModule
PAIR = live.demo.coindcx_pair("BTCUSD")
MIN = 60


class Merging(FakeExchange):
    """One position a coin: every fill adds to it or takes off it. `hide` leaves it out of the answers: "row" (no row),
    "empty" (a row with size 0), or a set of answer numbers without it (0 = a tick's first, 1 = right before an order)."""

    def __init__(self, pair=PAIR):
        super().__init__()
        self.pair, self.rows, self.hide, self.asked, self.fills_down, self.late = pair, [], None, 0, False, 0

    def fill(self, side, qty, ts, price=100.0):
        self.rows.append({"pair": self.pair, "side": side, "price": price, "qty": qty, "ts": ts})
        size = round(self.pos.get(self.pair, {}).get("active_pos", 0) + (qty if side == "buy" else -qty), 9)
        self.pos[self.pair] = {"pair": self.pair, "id": "p", "active_pos": size, "avg_price": price, "stop_loss_trigger": None}
        if not size:
            del self.pos[self.pair]

    def create_order(self, pair, side, order_type, qty, leverage, price=None):
        got = super().create_order(pair, side, order_type, qty, leverage, price)
        if order_type == "market_order":
            self.open.discard(got["id"])
            self.fill(side, qty, NOW)
        return got

    def positions(self):
        n, self.asked = self.asked, self.asked + 1
        if self.hide == "row" or isinstance(self.hide, set) and n in self.hide:
            return {}
        if self.hide == "empty":
            return {k: dict(p, active_pos=0) for k, p in self.pos.items()}
        return dict(self.pos)

    def fills(self, since, until):
        if self.fills_down:
            raise RuntimeError("CoinDCX trades: HTTP 502")
        return [f for f in self.rows if since <= f["ts"] <= until - self.late]


def alert(sent=NOW - 600):
    return record(broken=True, sent=sent)


def look(s, ex, at, records=()):
    """One tick of the bot."""
    ex.asked = 0
    live.tick(s, ex, list(records), at, **HOOKS, candles=lambda *a: [])


def one(s):
    return next(iter(s["orders"].values()))


class LeftOut(unittest.TestCase):
    def mine_only(self, ex, size=5.0):
        self.assertEqual((ex.orders, ex.stops, ex.exits), ([], [], []))
        self.assertEqual(ex.pos[ex.pair]["active_pos"], size)

    def held_since(self, minutes=30, side="buy"):
        """A position opened by hand that the bot's looks have seen."""
        ex, s = Merging(), state()
        ex.fill(side, 5.0, NOW - (minutes + 1) * MIN)
        for m in range(minutes, 0, -2):
            look(s, ex, NOW - m * MIN)
        return ex, s

    def test_left_out_of_every_answer(self):
        for hide in ("row", "empty"):
            for side in ("buy", "sell"):
                with self.subTest(hide=hide, side=side):
                    ex, s = self.held_since(side=side)
                    ex.hide = hide
                    for m in (0, 2, 4):
                        look(s, ex, NOW + m * MIN, [alert()])
                    self.mine_only(ex, 5.0 if side == "buy" else -5.0)
                    self.assertEqual(s["orders"], {})               # not lost either: asked again
                    ex.hide = None
                    look(s, ex, NOW + 6 * MIN, [alert()])
                    self.mine_only(ex, 5.0 if side == "buy" else -5.0)
                    self.assertIn("did not open", one(s)["reason"])

    def test_left_out_only_right_before_the_order(self):
        ex, s = Merging(), state()
        ex.fill("buy", 5.0, NOW - 90)                               # opened since the last look, shown by this one
        ex.hide = {1}
        look(s, ex, NOW, [alert()])
        self.mine_only(ex)

    def test_opened_a_moment_ago_and_the_list_is_behind(self):
        for hide in ("row", "empty"):
            with self.subTest(hide=hide):
                ex, s = Merging(), state()
                look(s, ex, NOW - 2 * MIN)
                ex.fill("buy", 5.0, NOW - 3)
                ex.hide = hide
                look(s, ex, NOW, [alert()])
                self.mine_only(ex)

    def test_half_of_it_closed_is_not_all_of_it(self):
        ex, s = self.held_since()
        ex.fill("sell", 2.5, NOW - 30)
        ex.hide = "row"
        look(s, ex, NOW, [alert()])
        self.mine_only(ex, 2.5)

    def test_trade_history_down_waits_while_it_was_shown(self):
        ex, s = self.held_since()
        ex.hide, ex.fills_down = "row", True
        look(s, ex, NOW, [alert()])
        self.mine_only(ex)
        self.assertEqual(s["orders"], {})

    def test_failed_reads_now_and_then_are_not_an_outage(self):
        ex, s = self.held_since()
        ex.hide = "row"
        for m in range(0, 300, 4):
            ex.fills_down = m % 20 == 0
            look(s, ex, NOW + m * MIN, [alert()])
        self.mine_only(ex)

    def test_a_trade_of_the_bots_booked_as_gone_with_no_closing_fill(self):
        ex, s = Merging(), state()
        look(s, ex, NOW, [alert()])
        for m in (2, 4):
            look(s, ex, NOW + m * MIN)
        qty, ex.hide = one(s)["qty"], "row"
        for m in range(6, 42, 2):
            look(s, ex, NOW + m * MIN)
        self.assertEqual(one(s)["status"], "closed")                # half an hour without its row
        look(s, ex, NOW + 42 * MIN, [alert(sent=NOW + 41 * MIN)])
        self.assertEqual((len(ex.orders), ex.pos[PAIR]["active_pos"]), (1, qty))

    def test_never_cleared_up_ends_with_a_reason(self):
        ex, s = self.held_since()
        ex.hide = "row"
        look(s, ex, NOW, [alert()])
        look(s, ex, NOW + 340 * MIN, [alert()])
        self.mine_only(ex)
        self.assertEqual(one(s)["status"], "error")
        self.assertIn("still held", one(s)["reason"])

    def test_on_delta_too(self):
        ex, s = Merging(delta_live.pair_for("BTCUSD")), state()
        both = live.Router(Merging(), ex)
        with patch.object(config, "LIVE_DELTA", True), patch.dict("os.environ", {"DELTA_API_KEY": "k", "DELTA_API_SECRET": "s"}):
            ex.fill("buy", 5.0, NOW - 5 * MIN)
            look(s, both.delta, NOW - 2 * MIN)
            ex.hide = "row"
            live.tick(s, both, [alert()], NOW, **HOOKS, candles=lambda *a: [])
        self.assertEqual((ex.orders, both.dcx.orders), ([], []))


class StillTrades(unittest.TestCase):
    """What must not change: a coin that is really flat is traded in the same tick."""

    def goes_in(self, ex, s, at=NOW, records=None):
        look(s, ex, at, records or [alert()])
        self.assertEqual((len(ex.orders), one(s)["status"]), (1, "pending"))

    def test_a_coin_never_held(self):
        for down in (False, True):                                  # trade history down says nothing against it
            ex, s = Merging(), state()
            ex.fills_down = down
            self.goes_in(ex, s)

    def test_closed_since_it_was_shown(self):
        ex, s = Merging(), state()
        ex.fill("buy", 5.0, NOW - 7 * MIN)
        for m in (6, 4, 2):
            look(s, ex, NOW - m * MIN)
        ex.fill("sell", 2.0, NOW - 50)
        ex.fill("sell", 3.0, NOW - 40)
        self.goes_in(ex, s)

    def test_closed_long_ago(self):
        ex, s = Merging(), state()
        ex.fill("buy", 5.0, NOW - 40 * 3600)
        for h in (39.5, 39, 38, 37):
            look(s, ex, NOW - int(h * 3600))
        ex.fill("sell", 5.0, NOW - 37 * 3600 + 60)
        for h in (36.9, 30, 20, 12, 1):
            look(s, ex, NOW - int(h * 3600))
        self.goes_in(ex, s)

    def test_trade_history_down_for_an_hour_no_longer_holds_an_alert_back(self):
        ex, s = Merging(), state()
        ex.fill("buy", 5.0, NOW - 9 * MIN)
        look(s, ex, NOW - 8 * MIN)
        ex.fill("sell", 5.0, NOW - 7 * MIN)
        ex.fills_down = True
        for m in range(0, 60, 2):
            look(s, ex, NOW + m * MIN, [alert()])
            self.assertEqual((ex.orders, s["orders"]), ([], {}))
        self.goes_in(ex, s, NOW + 60 * MIN)

    def test_opened_and_closed_between_two_looks(self):
        ex, s = Merging(), state()
        look(s, ex, NOW - 2 * MIN)
        ex.fill("sell", 5.0, NOW - 80)
        ex.fill("buy", 5.0, NOW - 20)
        self.goes_in(ex, s)

    def test_closed_and_the_history_is_a_tick_behind(self):
        ex, s = Merging(), state()
        ex.fill("buy", 5.0, NOW - 5 * MIN)
        look(s, ex, NOW - 2 * MIN)
        ex.fill("sell", 5.0, NOW - 2)
        ex.late = live.FILL_SLACK_SECONDS + 60
        look(s, ex, NOW, [alert()])
        self.assertEqual((ex.orders, s["orders"]), ([], {}))
        self.goes_in(ex, s, NOW + 2 * MIN)

    def test_shown_for_a_look_after_it_closed(self):
        ex, s = Merging(), state()
        ex.fill("buy", 5.0, NOW - 41 * MIN)
        for m in (40, 30, 20):
            look(s, ex, NOW - m * MIN)
        old = dict(ex.pos)
        ex.fill("sell", 5.0, NOW - 10 * MIN - 5)
        now_flat, ex.pos = ex.pos, old                              # the list is behind the close at this look
        look(s, ex, NOW - 10 * MIN)
        ex.pos = now_flat
        self.goes_in(ex, s)

    def test_opened_between_the_ticks_clock_and_its_look(self):
        for closed in (3, 50):                                      # minutes later
            with self.subTest(closed=closed):
                ex, s = Merging(), state()
                ex.fill("buy", 2.0, NOW - 60 * MIN + 4)
                ex.fill("buy", 3.0, NOW - 60 * MIN + 9)             # in the size it shows, and stamped after the tick's clock
                look(s, ex, NOW - 60 * MIN)
                for m in range(2, closed, 2):
                    look(s, ex, NOW - (60 - m) * MIN)
                ex.fill("sell", 5.0, NOW - (60 - closed) * MIN)
                self.goes_in(ex, s)

    def test_the_bots_own_trade_closed_at_its_stop(self):
        ex, s = Merging(), state()
        look(s, ex, NOW, [alert()])
        look(s, ex, NOW + 2 * MIN)
        ex.fill("sell", one(s)["qty"], NOW + 3 * MIN, one(s)["sl"])
        for m in (4, 6):
            look(s, ex, NOW + m * MIN)
        self.assertEqual(one(s)["status"], "closed")
        look(s, ex, NOW + 8 * MIN, [alert(sent=NOW + 7 * MIN)])
        self.assertEqual(len(ex.orders), 2)

    def test_a_close_no_fill_shows_does_not_block_the_coin_for_good(self):
        ex, s = Merging(), state()
        ex.fill("buy", 5.0, NOW - 26 * 3600)
        look(s, ex, NOW - 25 * 3600)
        ex.pos = {}
        look(s, ex, NOW - 2 * MIN)
        self.assertEqual(s["held"], {})
        self.goes_in(ex, s)

    def test_a_row_that_cannot_be_read_stops_nothing(self):
        ex, s = Merging(), state()
        ex.pos["B-X_USDT"] = {"pair": "B-X_USDT", "active_pos": "?"}
        self.goes_in(ex, s)


class Kept(unittest.TestCase):
    def test_the_state_changes_only_every_half_hour(self):
        """Every change of the state is a commit in the sync repo."""
        ex, s, seen = Merging(), state(), []
        ex.fill("buy", 5.0, NOW - MIN)
        for m in range(0, 120, 2):
            look(s, ex, NOW + m * MIN)
            seen.append(json.dumps(s["held"]))
        self.assertEqual(len(set(seen)), 4)


class TradeHistory(unittest.TestCase):
    def test_the_first_day_is_asked_whole(self):
        """from_date is a UTC day. A trade opened and closed at 01:00 IST (still the day before in UTC) was asked for from
        the IST date on, so its fills were never found."""
        sent, ex = [], live.CoinDCX("k", "s")
        with patch.object(ex, "post", lambda path, body: sent.append(body) or []):
            at = live.datetime(2026, 12, 10, 1, 0, tzinfo=live.scanner.IST).timestamp()
            ex.fills(at, at + 900)
            ex.fills(at + 6 * 3600, at + 7 * 3600)
        self.assertEqual([(b["from_date"], b["to_date"]) for b in sent], [("2026-12-09", "2026-12-11"), ("2026-12-10", "2026-12-11")])


class DeltaAnswer(unittest.TestCase):
    def test_an_answer_that_is_not_a_list_is_a_failed_read(self):
        ex = delta_live.Delta("k", "s")
        for got in (None, {}):
            with patch.object(ex, "call", lambda *a, **k: got), self.assertRaises(RuntimeError):
                ex.positions()
        with patch.object(ex, "call", lambda *a, **k: []):
            self.assertEqual(ex.positions(), {})


if __name__ == "__main__":
    unittest.main()
