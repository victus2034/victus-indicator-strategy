"""Live bot: strategies added in the journal from a Saved slot (lakky, 2026-12-11: "in auto trade add an option to
add the new strategy from a saved slot and remove a current strategy", decision card "Journal + live bot").
bot_settings.json "custom" = [{id, name, kind, slot, cfg, bot, why}]: the bot trades each "bot" spec (the journal's
botSpecOf) next to its own setups; "bot": null is the journal's backtest only. Removing a built-in setup is its
breaks / fib / trend setting off."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import coindcx_live as live
import config
from tests.test_coindcx_live import DAY, NOW, FakeExchange, record, state
from tests.test_live_fib_v210 import DAILY, HOOKS, bars_from, fib
from tests.test_live_trend_tl import UP


def spec(**kw):
    b = {"id": "cabc123", "name": "Fib slot 2", "kind": "fib", "tf": "1d", "levels": ["L3"], "tl": [], "coins": [], "btc": [],
         "btcTf": "4h", "sl": "pct", "slGap": 0, "slPct": 2, "early": 0.1, "target": 2, "step": 0.5, "gap": 0.5,
         "shAt": 1, "shTo": 0.25, "hold": 0, "risk": 0}
    b.update(kw)
    return b


def entry(**kw):
    b = spec(**kw)
    return {"id": b["id"], "name": b["name"], "kind": b["kind"], "slot": 2, "cfg": {"sigTgt": "2R"}, "bot": b, "why": []}


def using(*specs):
    return patch.object(config, "COINDCX_LIVE_CUSTOM", tuple(live.custom_spec(b) for b in specs))


class Settings(unittest.TestCase):
    def test_none_by_default(self):
        self.assertEqual(config.COINDCX_LIVE_CUSTOM, ())
        self.assertNotIn("added", live.rules_text())

    def test_valid_list_and_backtest_only_entries(self):
        got, why = live.setting_value("custom", [entry(), dict(entry(id="cxyz999"), bot=None)], NOW)
        self.assertIsNone(why)
        self.assertEqual([s["id"] for s in got], ["cabc123"])               # bot null: the journal's backtest only
        self.assertEqual(got[0]["levels"], ("L3",))

    def test_bad_entries_refuse_the_list(self):
        for bad in (spec(sl="next"), spec(shAt=3), spec(id="x"), spec(kind="zone"), spec(levels=[]), spec(target=0),
                    spec(tl=["sideways"]), spec(tf="4h"), spec(step=0.01), spec(early=5)):
            got, why = live.setting_value("custom", [dict(entry(), bot=bad)], NOW)
            self.assertIsNone(got, bad)
            self.assertTrue(why.startswith("custom"), why)
        self.assertIsNotNone(live.setting_value("custom", [entry()] * 7, NOW)[1])
        self.assertIsNotNone(live.setting_value("custom", "no", NOW)[1])
        self.assertIsNotNone(live.setting_value("custom", [entry(), entry()], NOW)[1])   # same id twice

    def test_from_the_file_and_back_in_the_state(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bot_settings.json"
            p.write_text(json.dumps({"at": "2026-12-11T05:00:00Z", "settings": {"custom": [entry()], "fib": False}}))
            s = state()
            old = live.apply_settings(s, NOW, p)
            try:
                self.assertEqual(config.COINDCX_LIVE_CUSTOM[0]["name"], "Fib slot 2")
                self.assertFalse(config.COINDCX_LIVE_FIB)
                json.dumps(s)                                                 # the state stays JSON
                self.assertEqual(s["config"]["custom"][0]["levels"], ["L3"])
                self.assertIn("Fib slot 2", live.rules_text())
                self.assertTrue(any("custom none → Fib slot 2" in e.get("text", "") for e in s["events"]))
            finally:
                for name, value in old.items():
                    setattr(config, name, value)


class Place(unittest.TestCase):
    def test_fib_level_only_the_added_strategy_wants(self):
        s, ex = state(), FakeExchange()
        self.assertFalse(live.eligible(fib("L3"), s, NOW))                  # the bot's own fib: L2 / L4
        with using(spec()):
            self.assertTrue(live.eligible(fib("L3"), s, NOW))
            live.tick(s, ex, [fib("L3")], NOW, **HOOKS)
        o = s["orders"][fib("L3")["id"]]
        self.assertEqual((o["setup"], o["status"], live.setup_of(o)), ("custom", "pending", "custom"))
        self.assertEqual(ex.orders[0]["type"], "limit_order")
        self.assertAlmostEqual(ex.orders[0]["price"], 100.1)               # 0.1% early, on the 0.1 step
        self.assertAlmostEqual(o["sl"], 98.0)                              # 2% from the alert's entry
        self.assertEqual(o["rules"], {"target": 2, "step": 0.5, "gap": 0.5, "shift_at": 1, "shift_to": 0.25, "hold_days": 0, "risk": 0})
        self.assertEqual(o["tgt_r"], 2)
        self.assertIn("FIB L3 [Fib slot 2] BUY", live.head_of(o))
        self.assertEqual(live.setup_risk(o), config.COINDCX_LIVE_RISK)

    def test_own_risk(self):
        s, ex = state(), FakeExchange()
        with using(spec(risk=3)):
            live.tick(s, ex, [fib("L3")], NOW, **HOOKS)
        self.assertEqual(live.setup_risk(s["orders"][fib("L3")["id"]]), 3)

    def test_added_strategy_comes_before_the_bots_own(self):
        s, ex = state(), FakeExchange()
        with using(spec(levels=["L2"], name="Mine")):
            live.tick(s, ex, [fib("L2")], NOW, **HOOKS)
        self.assertEqual(s["orders"][fib("L2")["id"]]["setup_name"], "Mine")

    def test_trendline_types_coins_and_stops(self):
        brk = record(side="long", broken=True)                              # BTCUSD support line by side: line 0
        brk["key"] = "tlbreak|BTCUSD|1d|1|1|2"                             # a resistance line broken upward: RS TL BR
        rsbr = spec(kind="trendline", levels=[], tl=["rsbr"], sl="wick", slGap=1, early=0, coins=["BTC"])
        self.assertTrue(live.custom_wants(brk, live.custom_spec(rsbr)))
        self.assertFalse(live.custom_wants(dict(brk, key="tlbreak|BTCUSD|1d|0|1|2"), live.custom_spec(rsbr)))
        self.assertFalse(live.custom_wants(brk, live.custom_spec(dict(rsbr, coins=["ETH"]))))
        self.assertFalse(live.custom_wants(dict(brk, broken=False), live.custom_spec(dict(rsbr, tl=["br"]))))
        self.assertTrue(live.custom_wants(dict(brk, broken=False), live.custom_spec(dict(rsbr, tl=["touch"]))))
        s, ex = state(), FakeExchange()
        with using(rsbr):
            live.tick(s, ex, [brk], NOW, **HOOKS)
        o = s["orders"][brk["id"]]
        self.assertEqual((o["setup"], ex.orders[0]["type"]), ("custom", "market_order"))
        self.assertEqual(o["sl"], 94.5)                                    # the newest wick 1%+ under 100 (99.5 - 5)

    def test_btc_filter(self):
        with_trend = spec(btc=["wtr"])
        s, ex = state(), FakeExchange()
        with using(with_trend):
            live.tick(s, ex, [fib("L3")], NOW, **dict(HOOKS, btc_4h=UP["btc_4h"]))      # BTC up, a buy: with trend
        self.assertEqual(s["orders"][fib("L3")["id"]]["btc_day"], "bull")
        self.assertEqual(s["orders"][fib("L3")["id"]]["status"], "pending")
        s, ex = state(), FakeExchange()
        short = fib("L3", side="short", sl=105.0)
        with using(with_trend):
            live.tick(s, ex, [short], NOW, **dict(HOOKS, btc_4h=UP["btc_4h"], price_now=lambda sym: 99.0))
        o = s["orders"][short["id"]]
        self.assertEqual(o["status"], "skipped")                            # L3 is no built-in level: nothing else takes it
        self.assertIn("not taken (Fib slot 2: BTC 4h bullish, it needs bearish (with trend for a sell); "
                      "own setups: 1D fib trades L2/L4 only)", o["reason"])
        self.assertEqual((o["btc_day"], o["btc_tf"]), ("bull", "4h"))
        self.assertEqual(ex.orders, [])
        s, ex = state(), FakeExchange()
        with using(with_trend):
            live.tick(s, ex, [fib("L3")], NOW, **dict(HOOKS, btc_4h=lambda now: []))   # trend unknown: asked again
        self.assertNotIn(fib("L3")["id"], s["orders"])                      # (weekly audit 2026-12-13)
        late = dict(fib("L3"), sent_ts=NOW - config.COINDCX_LIVE_MAX_ALERT_AGE + 600)
        s["started_ts"] = late["sent_ts"]
        with using(with_trend):
            live.tick(s, ex, [late], NOW, **dict(HOOKS, btc_4h=lambda now: []))   # about to age out: no pass, booked
        self.assertEqual(s["orders"][late["id"]]["status"], "skipped")

    def test_reason_names_the_added_strategy_when_own_setups_are_off(self):
        # audit 2026-12-16: HYPE's 16 Dec 1D break read "TL breaks are off" though "Trendline slot 2" had passed it on
        # BTC's 4h trend (a buy with BTC bearish): the added strategy's reason was dropped on the built-in path.
        tl = spec(kind="trendline", name="Trendline slot 2", levels=[], btc=["wtr"], sl="near", slGap=0.75, slPct=0)
        brk = record(side="short", entry=100.0, sl=102.0, broken=True)
        s, ex = state(), FakeExchange()
        with using(tl), patch.object(config, "COINDCX_LIVE_BREAKS", False), patch.object(config, "COINDCX_LIVE_TREND_TL", False):
            live.tick(s, ex, [brk], NOW, **dict(HOOKS, btc_4h=UP["btc_4h"]))         # BTC up, a sell: against
        o = s["orders"][brk["id"]]
        self.assertEqual(o["status"], "skipped")
        self.assertEqual(o["reason"], "not taken (Trendline slot 2: BTC 4h bullish, it needs bearish (with trend for a "
                                      "sell); own setups: TL breaks are off (journal settings))")
        self.assertEqual(ex.orders, [])
        s, ex = state(), FakeExchange()                                     # no added strategy: the old reason
        with patch.object(config, "COINDCX_LIVE_BREAKS", False), patch.object(config, "COINDCX_LIVE_TREND_TL", False):
            live.tick(s, ex, [brk], NOW, **HOOKS)
        self.assertEqual(s["orders"][brk["id"]]["reason"], "TL breaks are off (journal settings)")

    def test_falls_to_the_bots_own_when_the_filter_fails(self):
        s, ex = state(), FakeExchange()
        with using(spec(levels=["L2"], btc=["bear"])):
            live.tick(s, ex, [fib("L2")], NOW, **dict(HOOKS, btc_4h=UP["btc_4h"]))
        o = s["orders"][fib("L2")["id"]]
        self.assertNotEqual(o.get("setup"), "custom")
        self.assertEqual(o["status"], "pending")                            # the bot's own 1D fib L2

    def test_stop_past_price_is_skipped(self):
        s, ex = state(), FakeExchange()
        with using(spec()):
            live.tick(s, ex, [fib("L3")], NOW, **dict(HOOKS, price_now=lambda sym: 97.5))
        self.assertEqual(s["orders"][fib("L3")["id"]]["reason"], "price already past the stop")


class MoveAndCap(unittest.TestCase):
    """lakky, 2026-12-11: "its not possible to remove btc move and max trades its comes under startegy": the bot
    plays the slot's BTC move row and Max trades too."""

    def test_spec_reads_them(self):
        sp = live.custom_spec(spec(mv=["with", "flat"], cap=2, capWin="4h"))
        self.assertEqual((sp["mv"], sp["cap"], sp["capWin"]), (("with", "flat"), 2, "4h"))
        for bad in (spec(mv=["up"]), spec(cap=11), spec(cap=1.5), spec(capWin="2h")):
            self.assertIsNotNone(live.setting_value("custom", [dict(entry(), bot=bad)], NOW)[1], bad)
        self.assertEqual(live.custom_spec(spec())["cap"], 0)              # older entries: no cap, no move filter

    def test_btc_move_rule(self):
        sp = live.custom_spec(spec(mv=["with"]))
        self.assertTrue(live.custom_mv_ok(sp, "long", 2.0))
        self.assertFalse(live.custom_mv_ok(sp, "short", 2.0))
        self.assertFalse(live.custom_mv_ok(sp, "long", 1.0))               # under 1.5%: flat
        self.assertFalse(live.custom_mv_ok(sp, "long", None))              # no BTC prices: does not pass
        self.assertTrue(live.custom_mv_ok(live.custom_spec(spec(mv=["flat"])), "short", -1.4))
        self.assertTrue(live.custom_mv_ok(live.custom_spec(spec(mv=["against"])), "short", 1.6))

    def test_btc_move_24h_from_15m_closes(self):
        t = NOW - NOW % 900 + 300                                          # 5 minutes into a 15m candle
        rows = [[t - 300 - 900, 0, 0, 0, 103.0], [t - 300, 0, 0, 0, 999.0],          # the forming one is not read
                [t - 300 - DAY - 900, 0, 0, 0, 100.0]]
        with patch.object(live.demo, "fetch_candles", lambda sym, a, b, res: sorted(r for r in rows if a <= r[0] < b)):
            self.assertAlmostEqual(live.btc_move_24h(t), 3.0)

    def test_place_with_move_and_cap(self):
        s, ex = state(), FakeExchange()
        recs = [fib("L3", sent=NOW - 600 - i * 60) for i in range(3)]
        for i, r in enumerate(recs):
            r.update(symbol=["BTCUSD", "ETHUSD", "SOLUSD"][i], id=f"fib|X{i}|1d|long|L3@{r['sent_ts']}")
        with using(spec(mv=["with"], cap=2, capWin="1d")):
            live.tick(s, ex, list(reversed(recs)), NOW, **dict(HOOKS, btc_24h=lambda ts: 2.0))
        got = [s["orders"][r["id"]] for r in reversed(recs)]
        self.assertEqual([o.get("setup") for o in got], ["custom", "custom", None])
        self.assertIn("max 2 trades a 1d", got[2]["reason"])
        self.assertEqual(got[0]["btc_24h"], 2.0)
        s, ex = state(), FakeExchange()
        with using(spec(mv=["with"])):
            live.tick(s, ex, [fib("L3")], NOW, **dict(HOOKS, btc_24h=lambda ts: -2.0))
        self.assertIn("Fib slot 2: BTC move", s["orders"][fib("L3")["id"]]["reason"])


class Exits(unittest.TestCase):
    def open_trade(self, **kw):
        s, ex = state(), FakeExchange()
        with using(spec(**kw)):
            live.tick(s, ex, [fib("L3")], NOW, **HOOKS)
            o = s["orders"][fib("L3")["id"]]
            ex.pos["B-BTC_USDT"] = {"id": "p1", "pair": "B-BTC_USDT", "active_pos": 1, "avg_price": 100.1, "stop_loss_trigger": 98.0}
            live.tick(s, ex, [], NOW + 300, candles=lambda *a: [])
        self.assertEqual(o["status"], "open")
        return s, ex, o

    def test_no_trail_exits_at_the_target(self):
        s, ex, o = self.open_trade(step=0, gap=0)
        risk = o["entry"] - o["sl"]
        t = NOW + 300
        live.tick(s, ex, [], t + 120, candles=bars_from([[t, 100.1, 100.1 + 1.5 * risk, 100.0, 100.1 + 1.4 * risk]]))
        self.assertEqual(ex.exits, [])                                      # +1.5R: SL shift only
        self.assertAlmostEqual(o["stop_r"], 0.25)
        high = o["entry"] + 2.05 * risk
        live.tick(s, ex, [], t + 240, candles=bars_from([[t + 120, 100.2, high, 100.1 + 1.4 * risk, high - 0.1]]))
        self.assertEqual(ex.exits, ["p1"])
        self.assertEqual(o["stop_why"], "Target")

    def test_trail(self):
        s, ex, o = self.open_trade()
        risk, t = o["entry"] - o["sl"], NOW + 300
        high = o["entry"] + 2.6 * risk
        live.tick(s, ex, [], t + 120, candles=bars_from([[t, 100.1, high, 100.1, high]]))
        self.assertEqual(ex.exits, [])
        self.assertAlmostEqual(o["stop_r"], 2.0)                            # max(2R, 2.5R - 0.5R)
        self.assertEqual(o["stop_why"], "Trail TP")

    def test_trail_gap_zero(self):
        # the journal's "SL at the TP reached" (trail +0.5, no gap); 11 Dec the bot refused it ("gap 0")
        got, why = live.setting_value("custom", [dict(entry(), bot=spec(gap=0))], NOW)
        self.assertIsNone(why)
        self.assertEqual(got[0]["gap"], 0.0)
        s, ex, o = self.open_trade(gap=0)
        risk, t = o["entry"] - o["sl"], NOW + 300
        high = o["entry"] + 2.6 * risk
        live.tick(s, ex, [], t + 120, candles=bars_from([[t, 100.1, high, 100.1, high]]))
        self.assertEqual(ex.exits, [])
        self.assertAlmostEqual(o["stop_r"], 2.5)                            # stop at the 2.5R target reached
        self.assertEqual(o["stop_why"], "Trail TP")


if __name__ == "__main__":
    unittest.main()
