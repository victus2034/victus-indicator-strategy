"""A second CoinDCX account (lakky, 2027-01-02: "i want bot to trade on that account with another strategy"): off until its
settings file says on, only the strategies that file names, and none of it touches the first account's run."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import coindcx_live as live
import config
from tests.test_coindcx_live import NOW, FakeExchange, daily, record, state
from tests.test_live_custom import spec

NAMES = [s[0] for s in live.SETTINGS.values()]


class Book(FakeExchange):
    def wallet(self):
        return {"INR": 5000.0}

    def open_orders(self):
        return [{"id": o, "total_quantity": 1, "remaining_quantity": 1} for o in self.open]


def entry(**kw):
    s = spec(**dict({"name": "RS breaks", "kind": "trendline", "levels": [], "tl": ["br"], "early": 0}, **kw))
    return {"id": s["id"], "name": s["name"], "kind": s["kind"], "cfg": {}, "bot": s, "why": []}


class Base(unittest.TestCase):
    account = "Friend"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.file, self.state_file = Path(d.name) / "bot_settings_2.json", Path(d.name) / "state_2.json"
        old = {n: getattr(config, n) for n in NAMES}
        self.addCleanup(lambda: [setattr(config, k, v) for k, v in old.items()])
        self.ex, self.records = Book(), []

    def write(self, on=True, **settings):
        self.file.write_text(json.dumps({"version": 1, "at": "2026-11-13T00:00:00Z", "on": on, "settings": settings}))

    def run_tick(self, now=NOW):
        hooks = (lambda sym, now: daily(), lambda sym: 100.0, lambda n: 0.5, lambda t: 0.5, lambda n: [], lambda t: 0.5, lambda sym, now: daily())
        with patch.object(config, "COINDCX_LIVE_ENABLED", True), patch.object(live, "CoinDCX", lambda k, s: self.ex), \
                patch.object(live, "ACCOUNT", self.account), patch.object(live, "SETTINGS_FILE", self.file), \
                patch.object(live, "STATE_FILE", self.state_file), patch.object(live, "post", lambda s: True), \
                patch.object(live, "STOP_LOOKS", (0,)), patch.object(live, "note_prices", lambda *a, **k: None), \
                patch.dict("os.environ", {"COINDCX_API_KEY": "k", "COINDCX_API_SECRET": "s", "DELTA_API_KEY": "", "DELTA_API_SECRET": "",
                                          "VICTUS_COINDCX_LIVE_STATE_COPY": ""}), \
                patch.object(live.demo, "load_records", lambda: self.records), patch.object(live.place, "__defaults__", hooks), \
                patch.object(live.manage, "__defaults__", (lambda *a: [], None)):
            live.run_tick(now)
        return json.loads(self.state_file.read_text())


class Off(Base):
    def test_no_file_trades_nothing_not_even_the_bots_own_strategies(self):
        self.records = [record(broken=True)]
        s = self.run_tick()
        self.assertEqual((self.ex.orders, s["orders"]), ([], {}))
        self.assertEqual(s["account"], {"name": "Friend", "on": False, "since": None, "why": "turned off"})
        self.assertEqual(s["wallet"]["INR"], 5000.0)
        self.assertFalse(s["config"]["breaks"] or s["config"]["fib"] or s["config"]["trend"])

    def test_on_must_be_true_itself(self):
        for on in (False, None, "true", 1):
            self.write(on=on, risk=1, custom=[entry(tl=["rsbr"])])
            self.records = [record(broken=True)]
            self.assertFalse(self.run_tick()["account"]["on"], on)
        self.assertEqual(self.ex.orders, [])

    def test_on_without_a_risk_trades_nothing(self):
        self.run_tick(NOW - 3600)
        self.write(custom=[entry()])
        self.run_tick(NOW - 1800)
        self.records = [record(broken=True)]
        s = self.run_tick()
        self.assertEqual(s["account"]["why"], "no risk a trade set")
        self.assertEqual(self.ex.orders, [])


class On(Base):
    def go(self, *custom):
        self.write(risk=1, custom=list(custom))
        self.run_tick(NOW - 1800)

    def test_its_strategy_trades(self):
        self.go(entry())
        self.records = [record(broken=True)]
        s = self.run_tick()
        self.assertEqual(len(self.ex.orders), 1)
        self.assertEqual([o["setup"] for o in s["orders"].values()], ["custom"])

    def test_on_with_no_strategy_trades_nothing(self):
        self.go()
        self.records = [record(broken=True)]
        self.run_tick()
        self.assertEqual(self.ex.orders, [])

    def test_alerts_from_before_it_was_turned_on_are_left(self):
        self.go(entry())
        self.records = [record(broken=True, sent=NOW - 3600)]
        self.run_tick()
        self.assertEqual(self.ex.orders, [])

    def test_off_and_on_again_starts_from_the_second_time(self):
        self.go(entry())
        self.write(on=False, risk=1, custom=[entry()])
        self.run_tick(NOW - 900)
        self.write(risk=1, custom=[entry()])
        s = self.run_tick(NOW - 300)
        self.assertEqual(s["account"]["since"], NOW - 300)
        self.records = [record(broken=True, sent=NOW - 600)]
        self.run_tick()
        self.assertEqual(self.ex.orders, [])

    def test_a_file_that_does_not_read_stops_new_trades_and_keeps_the_switch(self):
        self.go(entry())
        self.file.write_text('{"on": tr')
        self.records = [record(broken=True)]
        s = self.run_tick()
        self.assertEqual(self.ex.orders, [])
        self.assertTrue(s["account"]["on"])
        self.assertEqual(s["account"]["since"], NOW - 1800)

    def test_the_wallet_is_not_a_commit_every_tick(self):
        self.go(entry())
        at = self.run_tick(NOW - 1680)["wallet"]["at"]
        self.assertEqual(self.run_tick(NOW - 1560)["wallet"]["at"], at)


class TurnedOff(Base):
    def waiting(self):
        s = state()
        o = {"id": "x", "symbol": "BTCUSD", "pair": "B-BTC_USDT", "side": "long", "status": "pending", "exchange_id": "o0", "qty": 1,
             "entry": 100.0, "sl": 98.0, "sent_ts": NOW - 600, "placed_ts": NOW - 600, "stop_pct": 2.0}
        s["orders"] = {"x": o, "w": dict(o, id="w", status="waiting", exchange_id=None)}
        self.ex.open = {"o0"}
        return s, o

    def drop(self, s, now):
        live.drop_waiting(s, self.ex, self.ex.positions(), self.ex.open_orders(), now)

    def test_an_order_not_filled_is_taken_back(self):
        s, o = self.waiting()
        self.drop(s, NOW)
        self.assertEqual((self.ex.cancelled, o["status"], s["orders"]["w"]["status"]), (["o0"], "pending", "cancelled"))
        self.drop(s, NOW + 120)
        self.assertEqual(o["status"], "cancelled")

    def test_one_that_filled_as_the_cancel_went_out_stays_managed(self):
        s, o = self.waiting()
        self.drop(s, NOW)
        self.ex.pos["B-BTC_USDT"] = {"id": "p", "pair": "B-BTC_USDT", "active_pos": 1, "avg_price": 100.0}
        self.drop(s, NOW + 120)
        self.assertEqual(o["status"], "pending")      # manage() opens it and puts its stop in

    def test_an_open_trade_is_still_looked_after(self):
        self.write(risk=1, custom=[entry()])
        self.run_tick(NOW - 1800)
        self.records = [record(broken=True)]
        self.ex.create_order = lambda pair, side, kind, qty, lev, price=None: (
            self.ex.pos.update({pair: {"id": "p", "pair": pair, "active_pos": qty, "avg_price": 100.0}}), {"id": "o9"})[1]
        self.run_tick()
        self.assertEqual(len(self.ex.stops), 1)
        self.write(on=False, risk=1, custom=[entry()])
        s = self.run_tick(NOW + 120)
        self.assertEqual([o["status"] for o in s["orders"].values()], ["open"])
        self.assertEqual(self.ex.exits, [])


class FirstAccount(Base):
    account = ""

    def test_runs_as_before(self):
        self.run_tick(NOW - 1800)
        self.records = [record(broken=True)]
        s = self.run_tick()
        self.assertEqual(len(self.ex.orders), 1)        # its own strategies, no "on" asked
        self.assertNotIn("account", s)
        self.assertNotIn("wallet", s)
        self.assertEqual(live.ACCOUNT, "")


if __name__ == "__main__":
    unittest.main()
