"""Live bot: trades booked at the exchange's own closing price, and risk a trade per strategy.

lakky, 2026-12-06: "Fix that -23usd and also fix the whole interface as it only shows or works on the single
strategy". Until then a position that was gone was booked at its full stop unless the 1m candles said otherwise;
14 of the 18 CoinDCX trades from 14 Nov to 5 Dec had in fact closed above their stop (realized -23.77 USDT where
the exchange's fills make it about +7.7). Now the exchange's closing fills decide, live and for past trades."""
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import coindcx_live as live
import config
from tests.test_coindcx_live import DAY, NOW, FakeExchange, record, state
from tests.test_live_journal_settings import HOOKS


class FillsExchange(FakeExchange):
    def __init__(self, fills=(), fail=False):
        super().__init__()
        self.fill_rows, self.fail, self.asked = list(fills), fail, []

    def fills(self, since, until):
        self.asked.append((since, until))
        if self.fail:
            raise RuntimeError("CoinDCX /trades: HTTP 500")
        return [f for f in self.fill_rows if since <= f["ts"] <= until + DAY]


def closed(oid, pair="B-ETH_USDT", side="short", entry=100.0, sl=115.0, qty=0.1, fill=NOW - 5 * DAY, exit_=NOW - 4 * DAY,
           risk=1.5, r=-1.009, why="SL"):
    stop_pct = abs(sl - entry) / entry * 100
    return {"id": oid, "symbol": pair[2:].replace("_USDT", "USD"), "pair": pair, "side": side, "status": "closed",
            "entry": entry, "sl": sl, "qty": qty, "risk": risk, "stop_pct": stop_pct, "stop_r": None, "best_r": 0.3,
            "tick": 0.01, "fill_ts": fill, "exit_ts": exit_, "r": r, "pnl": round(risk * r, 4), "exit_why": why}


def fill(pair, side, price, qty, ts):
    return {"pair": pair, "side": side, "price": price, "qty": qty, "ts": ts}


class ClosingPrice(unittest.TestCase):
    def test_average_of_the_closing_side_up_to_the_size(self):
        o = closed("a")
        fills = [fill("B-ETH_USDT", "sell", 100.0, 0.1, NOW - 5 * DAY),          # its own entry: the other side
                 fill("B-ETH_USDT", "buy", 90.0, 0.06, NOW - 4 * DAY - 60),
                 fill("B-ETH_USDT", "buy", 92.0, 0.04, NOW - 4 * DAY - 59),
                 fill("B-ETH_USDT", "buy", 50.0, 0.1, NOW - 4 * DAY + 10),           # a later trade: past its size
                 fill("B-SOL_USDT", "buy", 1.0, 5, NOW - 4 * DAY - 60)]             # another coin
        self.assertAlmostEqual(live.closing_price(o, fills, o["exit_ts"] + 900), 90.8)

    def test_too_little_or_too_early_is_none(self):
        o = closed("a")
        self.assertIsNone(live.closing_price(o, [fill("B-ETH_USDT", "buy", 90.0, 0.04, NOW - 4 * DAY)], NOW))
        self.assertIsNone(live.closing_price(o, [fill("B-ETH_USDT", "buy", 90.0, 0.1, NOW - 6 * DAY)], NOW))
        self.assertIsNone(live.closing_price(dict(o, qty=0), [fill("B-ETH_USDT", "buy", 90.0, 0.1, NOW - 4 * DAY)], NOW))

    def test_coindcx_rows(self):
        ms = (NOW - DAY) * 1000
        self.assertEqual(live.cdx_fill({"pair": "B-ETH_USDT", "side": "BUY", "price": "1275.54", "quantity": "-0.018", "timestamp": ms}),
                         {"pair": "B-ETH_USDT", "side": "buy", "price": 1275.54, "qty": 0.018, "ts": NOW - DAY})
        iso = live.cdx_fill({"pair": "B-ETH_USDT", "side": "sell", "price": 1, "quantity": 1, "created_at": "2026-12-05T13:23:30Z"})
        self.assertEqual(iso["ts"], int(datetime(2026, 12, 5, 13, 23, 30, tzinfo=timezone.utc).timestamp()))
        for bad in ({}, {"pair": "B-ETH_USDT", "side": "hold", "price": 1, "quantity": 1, "timestamp": ms},
                    {"pair": "B-ETH_USDT", "side": "buy", "price": 0, "quantity": 1, "timestamp": ms},
                    {"pair": "B-ETH_USDT", "side": "buy", "price": 1, "quantity": 1, "timestamp": 5}, None):
            self.assertIsNone(live.cdx_fill(bad), bad)


class Rebook(unittest.TestCase):
    def setUp(self):
        self.s = state()
        # two shorts booked as full stops (5 Dec), one in profit and one a real stop with slippage, one with no fill
        self.s["orders"] = {o["id"]: o for o in (closed("win"), closed("stop", pair="B-SOL_USDT", entry=50.0, sl=55.0, qty=0.3,
                                                                                 exit_=NOW - 4 * DAY + 100),
                                                 closed("lost", pair="B-TAO_USDT", exit_=NOW - 4 * DAY - 200))}
        self.s["realized"] = round(sum(o["pnl"] for o in self.s["orders"].values()), 4)
        self.ex = FillsExchange([fill("B-ETH_USDT", "buy", 90.0, 0.1, NOW - 4 * DAY - 30),
                                 fill("B-SOL_USDT", "buy", 55.1, 0.3, NOW - 4 * DAY - 300)])

    def test_rebooked_at_the_exchange_close(self):
        before = self.s["realized"]
        self.assertEqual(live.rebook_closed(self.s, self.ex, NOW), 2)
        win, stop, lost = (self.s["orders"][k] for k in ("win", "stop", "lost"))
        cost = config.COINDCX_DEMO_ROUND_TRIP_COST_PCT
        self.assertAlmostEqual(win["r"], round(10.0 / win["stop_pct"] - cost / win["stop_pct"], 3))   # 100 -> 90 on a 15% stop
        self.assertEqual((win["booked"], win["exit_price"], win["exit_why"], win["booked_was"]), ("fill", 90.0, "closed outside the bot", [-1.009, -1.5135]))
        self.assertEqual((stop["exit_why"], stop["booked"]), ("SL", "fill"))
        self.assertLess(stop["r"], -1.0)                                   # slipped past its stop
        self.assertNotIn("booked", lost)
        self.assertEqual(lost["rebook_tries"], 1)
        self.assertAlmostEqual(self.s["realized"], round(before + win["pnl"] - (-1.5135) + stop["pnl"] - (-1.5135), 4), places=3)
        self.assertTrue(any("re-booked at the exchange's close 90" in e["text"] for e in self.s["events"]))

    def test_asked_once_every_half_hour_and_given_up_after_five(self):
        live.rebook_closed(self.s, self.ex, NOW)
        self.assertEqual(live.rebook_closed(self.s, self.ex, NOW + 60), 0)
        self.assertEqual(len(self.ex.asked), 1)
        for i in range(1, 6):
            live.rebook_closed(self.s, self.ex, NOW + i * live.REBOOK_EVERY_SECONDS)
        self.assertEqual(self.s["orders"]["lost"]["rebook_tries"], 5)
        asked = len(self.ex.asked)
        live.rebook_closed(self.s, self.ex, NOW + 10 * live.REBOOK_EVERY_SECONDS)
        self.assertEqual(len(self.ex.asked), asked)                       # nothing left to ask about
        self.assertEqual(self.s["orders"]["win"]["booked"], "fill")      # a rebooked trade is never booked twice

    def test_exchange_down_changes_nothing(self):
        was = self.s["realized"]
        self.assertEqual(live.rebook_closed(self.s, FillsExchange(fail=True), NOW), 0)
        self.assertEqual(self.s["realized"], was)
        self.assertNotIn("booked", self.s["orders"]["win"])

    def test_kill_switch_follows_and_a_restart_still_holds(self):
        with patch.object(config, "COINDCX_LIVE_MAX_DRAWDOWN_R", 15.0), patch.object(config, "COINDCX_LIVE_RISK", 0.1), \
                patch.object(config, "COINDCX_LIVE_KILL_FROM", 0):
            self.assertTrue(live.note_kill(self.s)["tripped"])        # 4.5 down > 1.5
            live.rebook_closed(self.s, self.ex, NOW)
            k = live.note_kill(self.s)
            # lost -1.51 (the peak stays 0), the win, then the slipped stop: down = minus their sum
            self.assertAlmostEqual(k["down"], round(-sum(o["pnl"] for o in self.s["orders"].values()), 2), places=2)
            self.assertLess(k["down"], 4.5 - 2)

    def test_a_cancelled_order_or_an_old_one_is_left_alone(self):
        self.s["orders"]["win"]["r"] = None
        self.s["orders"]["stop"]["exit_ts"] = NOW - 90 * DAY
        self.assertEqual(live.rebook_closed(self.s, self.ex, NOW), 0)


class LiveGone(unittest.TestCase):
    def test_a_gone_position_is_booked_at_its_closing_fill(self):
        s, ex = state(), FillsExchange()
        with patch.object(config, "COINDCX_LIVE_TOUCHES", True), patch.object(config, "COINDCX_LIVE_TREND_TL", False):
            live.place(s, ex, record(), NOW - 7200, **HOOKS)
        o = next(iter(s["orders"].values()))
        ex.pos = {o["pair"]: {"id": "p1", "pair": o["pair"], "active_pos": o["qty"], "avg_price": 100.0}}
        live.manage(s, ex, NOW - 7000, ex.positions(), set(), candles=lambda *a: [])
        self.assertEqual(o["status"], "open")
        ex.pos = {}
        ex.fill_rows = [fill(o["pair"], "sell", 101.5, o["qty"], NOW - 400)]
        bars = lambda *a: [[NOW - 600, 100.0, 101.6, 99.0, 101.5, 1]]       # noqa: E731
        live.manage(s, ex, NOW, {}, set(), candles=bars)               # first sight of it gone: waits the grace
        live.manage(s, ex, NOW + config.LIVE_GONE_GRACE_SECONDS + 1, {}, set(), candles=bars)
        self.assertEqual((o["status"], o["exit_price"], o["booked"], o["exit_why"]), ("closed", 101.5, "fill", "closed outside the bot"))
        self.assertGreater(o["r"], 0)
        self.assertAlmostEqual(s["realized"], o["pnl"])

    def test_no_fills_falls_back_to_the_candles(self):
        s, ex = state(), FakeExchange()                                 # an exchange with no fills call
        with patch.object(config, "COINDCX_LIVE_TOUCHES", True), patch.object(config, "COINDCX_LIVE_TREND_TL", False):
            live.place(s, ex, record(), NOW - 7200, **HOOKS)
        o = next(iter(s["orders"].values()))
        ex.pos = {o["pair"]: {"id": "p1", "pair": o["pair"], "active_pos": o["qty"], "avg_price": 100.0}}
        live.manage(s, ex, NOW - 7000, ex.positions(), set(), candles=lambda *a: [])
        ex.pos = {}
        bars = lambda *a: [[NOW - 600, 100.0, 100.8, 99.0, 100.4, 1]]       # noqa: E731
        live.manage(s, ex, NOW, {}, set(), candles=bars)
        live.manage(s, ex, NOW + config.LIVE_GONE_GRACE_SECONDS + 1, {}, set(), candles=bars)
        self.assertEqual((o["status"], o["exit_price"], o.get("booked")), ("closed", 100.4, None))


class RiskPerStrategy(unittest.TestCase):
    def test_each_strategy_its_own_risk_else_the_main_one(self):
        tl, fib, trend = {}, {"kind": "fib"}, {"setup": "trend", "kind": "trendline"}
        self.assertEqual([live.setup_of(o) for o in (tl, fib, trend)], ["tl", "fib", "trend"])
        with patch.object(config, "COINDCX_LIVE_RISK", 1.0), patch.object(config, "COINDCX_LIVE_TL_RISK", 0.0), \
                patch.object(config, "COINDCX_LIVE_FIB_RISK", 2.5), patch.object(config, "COINDCX_LIVE_TREND_RISK", 0.5):
            self.assertEqual([live.setup_risk(o) for o in (tl, fib, trend)], [1.0, 2.5, 0.5])

    def test_an_order_is_sized_on_its_strategys_risk(self):
        s, ex = state(), FakeExchange()
        with patch.object(config, "COINDCX_LIVE_TOUCHES", True), patch.object(config, "COINDCX_LIVE_TREND_TL", False), \
                patch.object(config, "COINDCX_LIVE_RISK", 1.0), patch.object(config, "COINDCX_LIVE_TL_RISK", 3.0):
            live.place(s, ex, record(), NOW, **HOOKS)
        o = next(iter(s["orders"].values()))
        self.assertEqual(o["status"], "pending")
        self.assertAlmostEqual(o["risk"], 3.0, delta=0.01)          # 100 -> 97 wick stop: 1 coin
        self.assertAlmostEqual(o["qty"], 1.0, places=3)

    def test_the_journal_can_set_them(self):
        with patch.object(config, "COINDCX_LIVE_FIB_RISK", 0.0):
            got, why = live.setting_value("fibRisk", 2, NOW)
            self.assertEqual((got, why), (2.0, None))
            self.assertIsNotNone(live.setting_value("fibRisk", 30, NOW)[1])
            self.assertEqual(live.setting_value("trendRisk", 0, NOW), (0.0, None))


if __name__ == "__main__":
    unittest.main()


class MinOrderValue(unittest.TestCase):
    """5 Dec 05:39 IST: TL break orders at ~6 USDT were refused ("Minimum order value should be 636.0 INR")."""

    INS = {"min_notional": 6, "quantity_increment": 0.1, "min_quantity": 0.1}

    def test_sized_with_twenty_percent_spare(self):
        qty, risk = live.quantity(0.223, 0.26, self.INS, risk=1.0)          # 1 / 0.037 = 27.0 -> 6.02 USDT
        self.assertAlmostEqual(qty, 32.3)                                     # 6 x 1.2 / 0.223 = 32.29 -> 32.3
        self.assertGreaterEqual(qty * 0.223, 7.2)
        self.assertAlmostEqual(risk, 32.3 * 0.037, places=6)

    def test_big_enough_order_is_left_alone(self):
        qty, _ = live.quantity(0.223, 0.23, self.INS, risk=1.0)              # 1 / 0.007 = 142.8 -> 31.8 USDT
        self.assertAlmostEqual(qty, 142.8)

    def test_spare_past_the_risk_cap_is_skipped(self):
        qty, why = live.quantity(0.223, 0.5, self.INS, risk=0.2)             # 32.3 x 0.277 = 8.9 > 5 x 0.2
        self.assertEqual(qty, 0)
        self.assertIn("min notional 7.2", why)
