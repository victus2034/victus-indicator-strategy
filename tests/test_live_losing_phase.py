"""Live bot: Partial exits and the journal's Losing phase for added strategies (lakky, 2026-12-25: "yes make live bot to
do it"). The clock's fixture holds 480 alerts judged by the journal's own botLpClock."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

import coindcx_live as live
import config
import losing_phase
from tests.test_coindcx_live import DAY, NOW, FakeExchange, record, state
from tests.test_live_custom import entry, spec, using
from tests.test_live_fib_v210 import HOOKS, bars_from, fib

PAIR = "B-BTC_USDT"
PHASE = {"by": "days", "n": 2, "hold": "6d", "keep": ["spbr", "rsbr"], "tests": [["adx", "gt|25"]],
         "ex": {"target": 1, "step": 0, "gap": 0}, "sl": {"mode": "follow", "at": 0.5, "to": 0, "gap": 0.5, "hold": "5d"}}


class Exchange(FakeExchange):
    """Market orders on an open position change its size, as CoinDCX's one position a coin does."""
    land = True

    def create_order(self, pair, side, order_type, qty, leverage, price=None):
        got = super().create_order(pair, side, order_type, qty, leverage, price)
        if self.land and pair in self.pos:
            self.pos[pair]["active_pos"] = round(self.pos[pair]["active_pos"] + (qty if side == "buy" else -qty), 9)
        return got


class Spec(unittest.TestCase):
    def test_reads_both(self):
        got = live.custom_spec(spec(kind="trendline", levels=[], partQ=75, partAt=3, lp=PHASE))
        self.assertEqual((got["partQ"], got["partAt"], got["lp"]["keep"]), (75, 3, ("spbr", "rsbr")))
        self.assertEqual(live.custom_rules(got)["part_share"], 0.75)
        json.dumps(got)

    def test_bad_ones_refuse_the_list(self):
        phase = lambda **kw: dict(kind="trendline", levels=[], lp=dict(PHASE, **kw))  # noqa: E731
        for bad in (dict(partQ=95, partAt=1), dict(partQ=50), dict(partQ=50, partAt=2, step=0), dict(lp="on"), dict(lp=PHASE),
                    phase(n=1), phase(n=2.5), phase(by="weeks"), phase(hold="9d"), phase(keep=["L2"]), phase(tests=[["rsi", 3]]),
                    phase(tests=[["ema", "with|coin"]]), phase(ex={"target": 1, "pause": 2}), phase(more=1),
                    phase(sl=dict(PHASE["sl"], mode="jump")), phase(sl=dict(PHASE["sl"], mode="shift", at=1, to=1))):
            got, why = live.setting_value("custom", [dict(entry(), bot=spec(**bad))], NOW)
            self.assertIsNone(got, bad)
            self.assertTrue(why.startswith("custom"), why)

    def test_the_phases_ema_is_read_far_enough_back(self):
        s = live.custom_spec(spec(kind="trendline", levels=[], lp=dict(PHASE, tests=[["ema", "with|coin|100"]])))
        self.assertEqual(live.daily_filters.days_needed([s]), 800)


class Clock(unittest.TestCase):
    def test_same_as_the_journal(self):
        cases = json.loads((Path(__file__).parent / "fixtures/losing_phase_clock.json").read_text())
        phases = 0
        for case in cases:
            c = case["lp"]
            lp = losing_phase.parse({"by": c["by"], "n": c["n"], "hold": c["hold"], "keep": None}, "trendline")
            lp["sl"] = c["sl"]
            clock = {}
            for k, (t, start, stop) in enumerate(case["al"]):
                done = sorted((end, r) for _, end, r in case["tr"][:k] if end <= t)
                clock = losing_phase.at(lp, json.loads(json.dumps(clock)), done, t)
                on = clock["on"]
                self.assertEqual((on["start"] if on else None, losing_phase.stop_rule_on(lp, clock, done, t)), (start, bool(stop)))
                phases += bool(on)
        self.assertGreater(phases, 50)

    def test_only_this_strategys_closed_trades_count(self):
        o = {"custom_id": "a", "status": "closed", "exit_ts": 5, "r": -1}
        self.assertEqual(losing_phase.closed_trades([o, dict(o, custom_id="b"), dict(o, r=None), dict(o, status="open")], "a"), [(5, -1.0)])


def lost(days_ago, r=-1.0, sid="cabc123"):
    ts = NOW - days_ago * DAY
    return {"id": f"old{days_ago}", "custom_id": sid, "status": "closed", "symbol": "ETHUSD", "side": "long", "sent_ts": ts - 60,
            "placed_ts": ts - 60, "exit_ts": ts, "r": r, "pnl": r, "booked": "fill"}


class Phase(unittest.TestCase):
    def run_alert(self, record_, lp, orders, **hooks):
        s, ex = state(), FakeExchange()
        s["orders"] = {o["id"]: o for o in orders}
        with using(spec(kind="trendline", levels=[], shAt=1, shTo=0.25, lp=lp)), \
                patch.object(config, "COINDCX_LIVE_BREAKS", False), patch.object(config, "COINDCX_LIVE_TREND_TL", False):
            live.tick(s, ex, [record_], NOW, **dict(HOOKS, price_now=lambda sym: 100.0, **hooks))
        return s, ex, s["orders"].get(record_["id"])

    def brk(self):
        r = record(side="long", broken=True)
        r["key"] = "tlbreak|BTCUSD|1d|1|1|2"            # RS TL BR
        return r

    def test_no_phase_the_slots_own_exits(self):
        lp = dict(PHASE, tests=[])
        _, _, o = self.run_alert(self.brk(), lp, [lost(3), lost(2, r=1.0)])
        self.assertNotIn("phase", o)
        self.assertEqual((o["rules"]["target"], o["rules"]["shift_at"]), (2, 1))

    def test_in_a_phase_its_own_exits_and_stop(self):
        _, _, o = self.run_alert(self.brk(), dict(PHASE, tests=[]), [lost(3), lost(2)])
        self.assertEqual(o["phase"]["why"], "2 losing days in a row")
        r = o["rules"]
        self.assertEqual((r["target"], r["step"], r["shift_at"], r["follow_at"], r["follow_gap"]), (1, 0, 0, 0.5, 0.5))

    def test_a_type_it_does_not_keep_is_left_out(self):
        s, ex, o = self.run_alert(self.brk(), dict(PHASE, tests=[], keep=["spbr"]), [lost(3), lost(2)])
        self.assertEqual(ex.orders, [])
        self.assertIn("losing phase (2 losing days in a row), it trades spbr", o["reason"])

    def test_its_filter_unknown_waits(self):
        _, ex, o = self.run_alert(self.brk(), PHASE, [lost(3), lost(2)], history=lambda sym, now: [])
        self.assertEqual((o, ex.orders), (None, []))        # asked again next tick

    def test_after_its_time_the_normal_rules(self):
        _, _, o = self.run_alert(self.brk(), dict(PHASE, tests=[]), [lost(12), lost(11)])
        self.assertNotIn("phase", o)                         # 6 days from the 2nd losing day are over

    def test_stop_follows_the_price(self):
        o = {"id": "x", "side": "long", "entry": 100.0, "sl": 98.0, "stop_pct": 2.0, "best_r": 0.8, "stop_r": None, "tgt_r": 1,
             "rules": {"target": 1, "step": 0, "gap": 0, "shift_at": 0, "shift_to": 0, "follow_at": 0.5, "follow_gap": 0.5}}
        live.apply_best(o, NOW)
        self.assertAlmostEqual(o["stop_r"], 0.3)
        o["best_r"] = 0.95
        live.apply_best(o, NOW)
        self.assertAlmostEqual(o["stop_r"], 0.45)


class Partial(unittest.TestCase):
    def open_trade(self, side="long", **kw):
        s, ex = state(), Exchange()
        alert = fib("L3", side=side, sl=95.0 if side == "long" else 105.0)
        with using(spec(**dict(dict(partQ=75, partAt=1.5, shAt=0, shTo=0), **kw))):
            live.tick(s, ex, [alert], NOW, **dict(HOOKS, price_now=lambda sym: 100.0))
        o, sign = s["orders"][alert["id"]], 1 if side == "long" else -1
        ex.pos[PAIR] = {"id": "p1", "pair": PAIR, "active_pos": sign * o["qty"], "avg_price": o["entry"], "stop_loss_trigger": o["sl"]}
        live.tick(s, ex, [], NOW + 300, candles=lambda *a: [])
        self.assertEqual(o["status"], "open")
        return s, ex, o

    def bar(self, o, t, r):
        sign = 1 if o["side"] == "long" else -1
        price = o["entry"] + sign * r * abs(o["entry"] - o["sl"])
        return [t, o["entry"], max(price, o["entry"]), min(price, o["entry"]), price], price

    def test_share_closed_once_and_the_rest_runs(self):
        for side in ("long", "short"):
            s, ex, o = self.open_trade(side)
            t = NOW + 300
            for i, r in enumerate((1.4, 1.6, 1.6, 1.6)):
                bar, price = self.bar(o, t + i * 120, r)
                live.tick(s, ex, [], t + (i + 1) * 120, candles=bars_from([bar]))
                self.assertEqual(len(ex.orders), 1 if i == 0 else 2, side)   # nothing under 1.5R, then one order only
            sent = ex.orders[1]
            self.assertEqual((sent["side"], sent["type"]), ("sell" if side == "long" else "buy", "market_order"))
            self.assertAlmostEqual(sent["qty"], live.step_round(o["qty"] * 0.75, 0.001))
            self.assertTrue(o["part"]["done"])
            self.assertEqual(ex.stops, [("p1", o["sl"])] if ex.stops else [])       # the stop stays where it was
            # the rest closes at -1R on the exchange: 75% of +1.6R and 25% of -1R, fees once
            loss, back, now = o["sl"], ("sell" if side == "long" else "buy"), t + 900
            ex.fills = lambda a, b: [{"pair": PAIR, "side": back, "price": price, "qty": sent["qty"], "ts": t + 200},
                                     {"pair": PAIR, "side": back, "price": loss, "qty": o["qty"] - sent["qty"], "ts": t + 800}]
            ex.pos = {}
            live.tick(s, ex, [], now, candles=lambda *a: [])
            live.tick(s, ex, [], now + config.LIVE_GONE_GRACE_SECONDS, candles=lambda *a: [])
            share = sent["qty"] / o["qty"]
            fee = config.COINDCX_DEMO_ROUND_TRIP_COST_PCT / o["stop_pct"]
            self.assertAlmostEqual(o["r"], share * 1.6 - (1 - share) - fee, places=2)
            self.assertAlmostEqual(o["pnl"], o["risk"] * o["r"], places=2)
            self.assertEqual((o["exit_why"], o["exit_price"]), ("SL", loss))

    def test_no_answer_is_not_sent_twice(self):
        s, ex, o = self.open_trade()
        real = ex.create_order

        def silent(*a, **k):
            real(*a, **k)
            raise requests.ConnectionError("no answer")
        ex.create_order = silent
        t = NOW + 300
        bar, _ = self.bar(o, t, 1.6)
        live.tick(s, ex, [], t + 120, candles=bars_from([bar]))
        for i in range(2, 8):
            live.tick(s, ex, [], t + 120 * i, candles=lambda *a: [])
        self.assertEqual(len(ex.orders), 2)
        self.assertTrue(o["part"]["done"])

    def test_refused_is_asked_again_later(self):
        s, ex, o = self.open_trade()
        tries = []

        def refuse(*a, **k):
            tries.append(a)
            raise RuntimeError("HTTP 422 nope")
        real, ex.create_order = ex.create_order, refuse
        t = NOW + 300
        bar, _ = self.bar(o, t, 1.6)
        live.tick(s, ex, [], t + 120, candles=bars_from([bar]))
        live.tick(s, ex, [], t + 240, candles=lambda *a: [])
        self.assertEqual((len(tries), o["status"]), (1, "open"))
        ex.create_order = real
        live.tick(s, ex, [], t + 120 + live.PART_RETRY_SECONDS, candles=lambda *a: [])
        self.assertEqual(len(ex.orders), 2)
        self.assertAlmostEqual(ex.pos[PAIR]["active_pos"], o["qty"] - o["part"]["qty"])

    def test_landing_after_the_stop_is_closed_and_booked_as_the_stop(self):
        s, ex, o = self.open_trade()
        t = NOW + 300
        ex.land = False
        bar, _ = self.bar(o, t, 1.6)
        live.tick(s, ex, [], t + 120, candles=bars_from([bar]))
        ex.pos[PAIR]["active_pos"] = -o["part"]["qty"]          # the stop closed it first, then the sell opened a short
        live.tick(s, ex, [], t + 240, candles=lambda *a: [])
        self.assertEqual(ex.exits, ["p1"])
        ex.pos = {}
        ex.fills = lambda a, b: [{"pair": PAIR, "side": "sell", "price": o["sl"], "qty": o["qty"], "ts": t + 100},
                                 {"pair": PAIR, "side": "sell", "price": o["sl"], "qty": o["part"]["qty"], "ts": t + 101}]
        live.tick(s, ex, [], t + 900, candles=lambda *a: [])
        live.tick(s, ex, [], t + 900 + config.LIVE_GONE_GRACE_SECONDS, candles=lambda *a: [])
        self.assertEqual((o["status"], o["exit_why"]), ("closed", "SL"))
        self.assertLess(o["r"], -1)

    def test_too_small_to_split_keeps_the_whole_trade(self):
        s, ex, o = self.open_trade()
        base = ex.instrument
        ex.instrument = lambda pair: dict(base(pair), min_notional=1e6)
        t = NOW + 300
        bar, _ = self.bar(o, t, 1.6)
        live.tick(s, ex, [], t + 120, candles=bars_from([bar]))
        self.assertIn("smallest order", o["part"]["none"])
        self.assertEqual(len(ex.orders), 1)

    def test_the_partials_fills_alone_do_not_close_the_trade(self):
        s, ex, o = self.open_trade()
        o["part"] = {"qty": o["qty"] * 0.75, "price": 101.0, "sent": NOW}
        fills = [{"pair": PAIR, "side": "sell", "price": 101.0, "qty": o["qty"] * 0.75, "ts": NOW + 400}]
        self.assertIsNone(live.closing_price(o, fills, NOW + 900))
        o["part"]["done"] = True
        self.assertIsNone(live.closing_price(o, fills, NOW + 900))


if __name__ == "__main__":
    unittest.main()
