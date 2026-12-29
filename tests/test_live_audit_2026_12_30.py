"""Audit 2026-12-30 (lakky: "make sure there is no bug ... it has all the control of our money"): stops from the first
seconds, positions opened by hand, answers with rows missing, and settings that cannot be read."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import coindcx_live as live
import config
from tests import test_coindcx_live as base
from tests.test_coindcx_live import HOOKS, NOW, FakeExchange, daily, record, state

setUpModule, tearDownModule = base.setUpModule, base.tearDownModule
PAIR = live.demo.coindcx_pair("BTCUSD")
SPEC = {"id": "cabcd1", "name": "Slot 1", "kind": "trendline", "tf": "1d", "sl": "body", "slGap": 1, "target": 2, "step": 0.25,
        "shAt": 1, "shTo": 0.25}


def one(s):
    return next(iter(s["orders"].values()))


class Book(FakeExchange):
    """Fills market orders at 100, keeps one position a coin and lists every fill."""

    def __init__(self, lag=0):
        super().__init__()
        self.rows, self.lag, self.at = [], lag, NOW

    def create_order(self, pair, side, order_type, qty, leverage, price=None):
        got = super().create_order(pair, side, order_type, qty, leverage, price)
        if order_type == "market_order":
            self.open.discard(got["id"])
            self.pos[pair] = {"pair": pair, "id": "p", "active_pos": qty if side == "buy" else -qty, "avg_price": 100}
            self.rows.append({"pair": pair, "side": side, "price": 100, "qty": qty, "ts": self.at})
        return got

    def positions(self):
        self.lag -= 1
        return {} if self.lag >= 0 and self.orders else dict(self.pos)

    def set_stop(self, pid, stop):
        super().set_stop(pid, stop)
        for p in self.pos.values():
            p["stop_loss_trigger"] = stop

    def fills(self, since, until):
        return [f for f in self.rows if since <= f["ts"] <= until]


def opened(**kw):
    """A break bought at 100 whose stop is on the exchange."""
    ex, s = Book(), state()
    live.tick(s, ex, [record(broken=True, **kw)], NOW, **HOOKS)
    live.tick(s, ex, [], NOW, **HOOKS, candles=lambda *a: [])
    assert one(s)["status"] == "open" and ex.stops, one(s)
    return ex, s


def later(s, ex, minutes, bars=None):
    live.tick(s, ex, [], NOW + minutes * 60, **HOOKS, candles=bars or (lambda *a: []))


class StopAtOnce(unittest.TestCase):
    def test_the_stop_goes_in_with_the_order(self):
        ex, s = Book(), state()
        live.tick(s, ex, [record(broken=True)], NOW, **HOOKS)
        live.guard_new(s, ex, NOW, wait=lambda x: None)
        self.assertEqual(ex.stops, [("p", one(s)["sl"])])
        self.assertEqual(one(s)["stop_sent"], one(s)["sl"])

    def test_a_position_list_that_lags_is_asked_again(self):
        waits, ex, s = [], Book(lag=3), state()
        live.tick(s, ex, [record(broken=True)], NOW, **HOOKS)
        live.guard_new(s, ex, NOW, wait=waits.append)
        self.assertEqual((one(s)["status"], len(ex.stops), len(waits)), ("open", 1, 2))

    def test_never_listed_waits_for_the_next_tick(self):
        ex, s = Book(lag=99), state()
        live.tick(s, ex, [record(broken=True)], NOW, **HOOKS)
        live.guard_new(s, ex, NOW, wait=lambda x: None)
        self.assertEqual(one(s)["status"], "pending")
        self.assertNotIn("gone_since", one(s))

    def test_no_order_no_wait(self):
        waits = []
        live.guard_new(state(), Book(), NOW, wait=waits.append)
        self.assertEqual(waits, [])

    def test_a_tick_of_the_bot_does_it(self):
        ex, box = Book(), []
        with patch.object(config, "COINDCX_LIVE_ENABLED", True), patch.object(live, "CoinDCX", lambda k, s: ex), \
                patch.dict("os.environ", {"COINDCX_API_KEY": "k", "COINDCX_API_SECRET": "s"}), \
                patch.object(live, "load_state", state), patch.object(live, "save_state", lambda s: box.append(json.dumps(s))), \
                patch.object(live, "post", lambda s: True), patch.object(live, "STOP_LOOKS", (0,)), \
                patch.object(live.demo, "load_records", lambda: [record(broken=True)]), \
                patch.object(live.place, "__defaults__", (lambda sym, now: daily(), lambda sym: 100.0, lambda n: 0.5, lambda t: 0.5,
                                                          lambda n: [], lambda t: 0.5, lambda sym, now: daily())):
            live.run_tick(NOW)
        self.assertEqual(len(ex.stops), 1)
        self.assertEqual(one(json.loads(box[-1]))["status"], "open")

    def test_candles_down_does_not_keep_a_missing_stop_out(self):
        ex, s = opened()
        ex.pos[PAIR]["stop_loss_trigger"] = None
        ex.stops.clear()

        def down(*a):
            raise RuntimeError("Bitunix down")
        later(s, ex, 2, down)
        self.assertEqual(ex.stops, [("p", one(s)["sl"])])
        self.assertIn("Bitunix down", one(s)["last_error"])


class Size(unittest.TestCase):
    def custom(self, price, sl="body", gap=1):
        ex, s = Book(), state()
        rows = lambda sym, now: [[c[0], 97.0, 103.0, 96.0, 100.3] for c in daily()]  # noqa: E731 - body at 97
        spec = live.custom_spec(dict(SPEC, sl=sl, slGap=gap))
        with patch.object(config, "COINDCX_LIVE_CUSTOM", (spec,)):
            live.tick(s, ex, [record(broken=True)], NOW, **{**HOOKS, "price_now": lambda sym: price, "daily": rows})
        return ex, one(s)

    def test_a_price_just_short_of_the_stop_does_not_blow_up_the_size(self):
        usual, near = self.custom(100.0)[0].orders[0]["qty"], self.custom(97.05)[0].orders[0]["qty"]
        self.assertAlmostEqual(usual, config.COINDCX_LIVE_RISK / 3, delta=0.001)
        self.assertLessEqual(near, config.COINDCX_LIVE_RISK / (97.05 * config.COINDCX_LIVE_SL_GAP_PCT / 100))
        self.assertLess(near, usual * 4.2)                          # 20 times the size before: 1 / 0.05

    def test_a_tight_stop_of_its_own_keeps_its_size(self):
        ex, o = self.custom(100.0, sl="alert")                       # the alert's stop, 2% away
        self.assertAlmostEqual(ex.orders[0]["qty"], config.COINDCX_LIVE_RISK / 2, delta=0.001)


class ByHand(unittest.TestCase):
    def test_the_coin_opened_the_other_way_is_left_alone(self):
        ex, s = opened()
        ex.rows.append({"pair": PAIR, "side": "sell", "price": one(s)["sl"], "qty": one(s)["qty"], "ts": NOW + 60})
        ex.pos = {PAIR: {"pair": PAIR, "id": "p", "active_pos": -5.0, "avg_price": 97}}
        ex.stops.clear()
        for m in (2, 4):
            later(s, ex, m)
        self.assertEqual((ex.stops, ex.exits, one(s)["status"]), ([], [], "closed"))
        self.assertLess(one(s)["r"], -0.9)

    def test_so_is_the_coin_opened_again_the_same_way(self):
        ex, s = opened()
        ex.rows.append({"pair": PAIR, "side": "sell", "price": one(s)["sl"], "qty": one(s)["qty"], "ts": NOW + 60})
        ex.pos = {PAIR: {"pair": PAIR, "id": "p", "active_pos": 5.0, "avg_price": 97, "stop_loss_trigger": None}}
        ex.stops.clear()
        for m in (2, 4):
            later(s, ex, m)
        self.assertEqual((ex.stops, ex.exits, one(s)["status"]), ([], [], "closed"))

    def test_after_a_finished_partial_too(self):
        ex, s = opened()
        o = one(s)
        o["part"] = {"qty": o["qty"] / 2, "price": 103, "sent": NOW, "from": o["qty"], "done": True}
        ex.pos = {PAIR: {"pair": PAIR, "id": "p", "active_pos": -o["qty"] / 2, "avg_price": 97}}
        later(s, ex, 2)
        self.assertEqual(ex.exits, [])

    def test_a_partial_that_landed_after_the_stop_is_still_closed(self):
        ex, s = opened()
        o = one(s)
        o["part"] = {"qty": o["qty"] / 2, "price": 103, "sent": NOW, "from": o["qty"]}
        ex.pos = {PAIR: {"pair": PAIR, "id": "p", "active_pos": -o["qty"] / 2, "avg_price": 97}}
        later(s, ex, 2)
        self.assertEqual(ex.exits, ["p"])


class Gone(unittest.TestCase):
    def test_a_missing_row_does_not_close_a_trade(self):
        ex, s = opened()
        held, ex.pos = ex.pos, {}
        for m in (2, 4, 6):
            later(s, ex, m)
        self.assertEqual(one(s)["status"], "open")
        ex.pos = held
        later(s, ex, 8)
        self.assertEqual((one(s)["status"], "gone_since" in one(s)), ("open", False))

    def test_a_closing_fill_books_it_at_once(self):
        ex, s = opened()
        ex.rows.append({"pair": PAIR, "side": "sell", "price": 98, "qty": one(s)["qty"], "ts": NOW + 60})
        ex.pos = {}
        for m in (2, 4):
            later(s, ex, m)
        self.assertEqual((one(s)["status"], one(s)["exit_price"]), ("closed", 98))

    def test_never_seen_again_is_booked_after_half_an_hour(self):
        ex, s = opened()
        ex.pos = {}
        for m in (2, 4, 33):
            later(s, ex, m)
        self.assertEqual(one(s)["status"], "closed")

    def test_the_rest_of_a_limit_is_cancelled_with_the_trade(self):
        ex, s = Book(), state()
        live.tick(s, ex, [record()], NOW, **HOOKS)
        o = one(s)
        ex.pos = {PAIR: {"pair": PAIR, "id": "p", "active_pos": o["qty"] / 2, "avg_price": 100}}
        later(s, ex, 2)
        self.assertEqual((o["status"], ex.cancelled), ("open", []))
        ex.pos = {}
        later(s, ex, 4)
        self.assertEqual(ex.cancelled, ["o0"])

    def test_an_empty_row_does_not_hide_a_position(self):
        rows = [{"pair": PAIR, "active_pos": 2, "id": "a"}, {"pair": PAIR, "active_pos": 0, "id": "b"}]
        ex = live.CoinDCX("k", "s")
        with patch.object(ex, "pages", lambda *a: rows):
            self.assertEqual(ex.positions()[PAIR]["id"], "a")


class AskedAgain(unittest.TestCase):
    def test_prices_down_for_a_tick_do_not_lose_the_alert(self):
        ex, s = Book(), state()

        def down(sym):
            raise RuntimeError("Bitunix down")
        live.tick(s, ex, [record(broken=True)], NOW, **{**HOOKS, "price_now": down})
        self.assertEqual((s["orders"], ex.orders), ({}, []))
        live.tick(s, ex, [record(broken=True)], NOW + 120, **HOOKS)
        self.assertEqual(len(ex.orders), 1)

    def test_a_stop_waits_for_yesterdays_candle(self):
        ex, s = Book(), state()
        with patch.object(config, "COINDCX_LIVE_CUSTOM", (live.custom_spec(SPEC),)):
            old = lambda sym, now: [[c[0] - 86400, 97.0, 103.0, 96.0, 100.3] for c in daily()]  # noqa: E731
            live.tick(s, ex, [record(broken=True)], NOW, **{**HOOKS, "daily": old})
            self.assertEqual((s["orders"], ex.orders), ({}, []))


class Settings(unittest.TestCase):
    def run_with(self, text, s):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bot_settings.json"
            if text is not None:
                path.write_text(text)
            asked = []
            with patch.object(config, "COINDCX_LIVE_ENABLED", True), patch.object(live, "SETTINGS_FILE", path), \
                    patch.object(live, "CoinDCX", lambda k, x: Book()), patch.object(live, "load_state", lambda: s), \
                    patch.object(live, "save_state", lambda x: None), patch.object(live, "post", lambda x: True), \
                    patch.object(live.demo, "load_records", lambda: asked.append(1) or []), \
                    patch.dict("os.environ", {"COINDCX_API_KEY": "k", "COINDCX_API_SECRET": "s"}):
                old = {spec[0]: getattr(config, spec[0]) for spec in live.SETTINGS.values()}
                try:
                    live.run_tick(NOW)
                finally:
                    for name, value in old.items():
                        setattr(config, name, value)
            return asked

    def test_unreadable_settings_stop_new_trades(self):
        good = json.dumps({"at": "2026-12-25T12:56:25Z", "settings": {"breaks": False, "fib": False, "trend": False}})
        for broken in ("", good[:40], "[]", None):
            s = state()
            self.assertTrue(self.run_with(good, s))
            ran = json.loads(json.dumps(s["config"]))
            self.assertFalse(self.run_with(broken, s), broken)      # the alerts are not even read
            self.assertIn("none used", s["settings"]["bad"][0])
            self.assertEqual((s["config"], s["settings"]["at"]), (ran, "2026-12-25T12:56:25Z"))
            self.assertTrue(self.run_with(good, s))                 # it reads again: trading goes on
            self.assertEqual(s["settings"]["bad"], [])

    def test_no_file_ever_is_the_bots_own_config(self):
        self.assertTrue(self.run_with(None, state()))


class StateCopy(unittest.TestCase):
    def test_kept_outside_the_runners_folder(self):
        with tempfile.TemporaryDirectory() as d:
            main, copy = Path(d) / "state.json", Path(d) / "copy.json"
            with patch.object(live, "STATE_FILE", main):
                live.save_state({"orders": {}})
                self.assertFalse(copy.exists())
                with patch.dict("os.environ", {"VICTUS_COINDCX_LIVE_STATE_COPY": str(copy)}):
                    live.save_state({"orders": {"a": {}}})
                    self.assertEqual(copy.read_text(), main.read_text())
                    self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["copy.json", "state.json"])
                with patch.dict("os.environ", {"VICTUS_COINDCX_LIVE_STATE_COPY": str(Path(d) / "gone" / "copy.json")}):
                    live.save_state({"orders": {"b": {}}})          # a copy that cannot be written never stops the bot
                self.assertIn('"b"', main.read_text())


if __name__ == "__main__":
    unittest.main()
