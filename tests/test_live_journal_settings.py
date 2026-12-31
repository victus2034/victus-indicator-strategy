"""Live bot: settings from the journal (lakky, 2026-12-06: "add an option in settings to change the auto trade
settings from journal itself ... increase or decrease amount size or sometimes i want it to increase sl"), the
kill switch restart, and a position closed outside the bot booked at its real price (5 Dec: 11 shorts closed in
profit were booked as -1R stops and tripped the kill switch)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import coindcx_live as live
import config
from tests.test_coindcx_live import DAY, NOW, FakeExchange, daily, record, state

HOOKS = {"daily": lambda sym, now: daily(), "price_now": lambda sym: 100.0, "btc_move": lambda now: 0.5,
         "btc_4h": lambda now: []}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "bot_settings.json"

    def write(self, settings, at="2026-12-06T08:00:00Z", raw=None):
        self.path.write_text(raw if raw is not None else json.dumps({"version": 1, "at": at, "settings": settings}),
                             encoding="utf-8")

    def apply(self, s=None, now=NOW):
        s = s if s is not None else state()
        old = live.apply_settings(s, now, self.path)
        self.addCleanup(lambda: [setattr(config, k, v) for k, v in old.items()])
        return s


class Table(unittest.TestCase):
    def test_every_setting_is_a_config_value_and_the_bots_own_pass_their_limits(self):
        for key, spec in live.SETTINGS.items():
            self.assertTrue(hasattr(config, spec[0]), key)
            value = getattr(config, spec[0])
            got, why = live.setting_value(key, list(value) if isinstance(value, tuple) else value, NOW)
            self.assertIsNone(why, key)

    def test_journal_keys_match(self):
        # the journal's BOT_CFG_DEF keys (index.html), minus its coin list, plus the money ones
        journal = ("fib fibLevels fibFlat fibSlGap fibEarly fibTgt fibStep fibGap fibShAt fibShTo fibHold touches brSl slGap "
                   "tgt step gap shAt shTo fillDays trend trendTf trendEarly trendTgt trendStep trendGap trendShAt trendShTo "
                   "killR maxOpen risk maxLev minOrderX breaks killFrom tlRisk fibRisk trendRisk upMode upStart upStep upAdd upPct upFrom upGrow upRise maxSidePerDay maxPerHour maxPer4h maxPerDay newsMin custom").split()
        self.assertEqual(sorted(live.SETTINGS), sorted(journal))

    def test_tl_exits_are_the_demo_ones_by_default(self):
        self.assertEqual(live.tl_rules(), {"target": config.COINDCX_DEMO_TARGET_R, "step": config.COINDCX_DEMO_TRAIL_STEP_R,
                                           "gap": config.COINDCX_DEMO_TRAIL_GAP_R, "shift_at": config.COINDCX_DEMO_SHIFT_AT_R,
                                           "shift_to": config.COINDCX_DEMO_SHIFT_TO_R, "hold_days": 0})


class Read(Base):
    def test_no_file_changes_nothing(self):
        risk = config.COINDCX_LIVE_RISK
        s = self.apply()
        self.assertEqual(config.COINDCX_LIVE_RISK, risk)
        self.assertEqual(s["settings"], {"at": None, "used": [], "bad": [], "own": {}})
        self.assertEqual(s["config"]["risk"], risk)
        self.assertEqual(s["config"]["fibLevels"], list(config.COINDCX_LIVE_FIB_LEVELS))
        self.assertEqual(set(s["config"]), set(live.SETTINGS))
        self.assertEqual(s["events"], [])

    def test_good_values_are_used(self):
        self.write({"risk": 2, "slGap": 1.5, "fibLevels": ["L3", "L2"], "trend": False, "maxLev": 10, "trendTf": "1d"})
        s = self.apply()
        self.assertEqual(config.COINDCX_LIVE_RISK, 2.0)
        self.assertEqual(config.COINDCX_LIVE_SL_GAP_PCT, 1.5)
        self.assertEqual(config.COINDCX_LIVE_FIB_LEVELS, ("L2", "L3"))
        self.assertIs(config.COINDCX_LIVE_TREND_TL, False)
        self.assertEqual(config.COINDCX_LIVE_MAX_LEVERAGE, 10)
        self.assertEqual(s["settings"]["used"], ["fibLevels", "maxLev", "risk", "slGap", "trend", "trendTf"])
        self.assertEqual(s["config"]["risk"], 2.0)
        self.assertEqual(s["settings"]["own"]["risk"], 1.0)                   # the bot's own value, for "was"
        self.assertEqual(s["settings"]["own"]["fibLevels"], ["L2", "L4"])
        self.assertIn("risk 1 → 2", s["events"][0]["text"])
        self.assertEqual(s["events"][0]["kind"], "info")

    def test_bad_values_are_not_used_and_said(self):
        self.write({"risk": 500, "slGap": "2", "maxOpen": 2.5, "fib": 1, "brSl": "close", "fibLevels": ["L5"],
                    "nope": 1, "killFrom": 99, "fillDays": 30})
        before = config.COINDCX_LIVE_RISK
        s = self.apply()
        self.assertEqual(config.COINDCX_LIVE_RISK, before)
        self.assertEqual(config.COINDCX_DEMO_FILL_DAYS, 30)              # the good one still goes in
        self.assertEqual(s["settings"]["used"], ["fillDays"])
        self.assertEqual(len(s["settings"]["bad"]), 8)
        self.assertTrue(any("risk 500: outside 0.1 to 25" in b for b in s["settings"]["bad"]))
        warn = [e for e in s["events"] if e["kind"] == "warn"]
        self.assertEqual(len(warn), 1)
        self.assertIn("NOT used", warn[0]["text"])

    def test_exits_that_do_not_fit_keep_the_bots_own(self):
        self.write({"tgt": 2, "shAt": 1, "shTo": 1, "fibTgt": 3})              # shift to +1R at +1R: not below it
        s = self.apply()
        self.assertEqual(config.COINDCX_LIVE_TL_TARGET_R, config.COINDCX_DEMO_TARGET_R)
        self.assertEqual(config.COINDCX_LIVE_FIB_TARGET_R, 3.0)
        self.assertEqual(s["settings"]["used"], ["fibTgt"])
        self.assertIn("TL exits", s["settings"]["bad"][0])

    def test_unreadable_file_uses_nothing(self):
        self.write(None, raw='{"settings": {"risk": 2')
        s = self.apply()
        self.assertEqual(s["settings"]["used"], [])
        self.assertIn("not valid JSON", s["settings"]["bad"][0])

    def test_same_file_twice_says_it_once(self):
        self.write({"risk": 2})
        s = self.apply()
        n = len(s["events"])
        self.apply(s)
        self.assertEqual(len(s["events"]), n)


class Trading(Base):
    def test_risk_sizes_the_order(self):
        ex1, s1 = FakeExchange(), state()
        live.tick(s1, ex1, [record(broken=True)], NOW, **HOOKS)
        self.write({"risk": 3})
        self.apply()
        ex2, s2 = FakeExchange(), state()
        live.tick(s2, ex2, [record(broken=True)], NOW, **HOOKS)
        self.assertAlmostEqual(ex2.orders[0]["qty"], ex1.orders[0]["qty"] * 3, places=2)
        self.assertAlmostEqual(next(iter(s2["orders"].values()))["risk"], 3.0, places=1)

    def test_wider_sl_gap_moves_the_stop(self):
        # daily(): wick 97, bodies 100.2-100.3. A buy at 100: 0.75% -> the 97 wick; 3.5% -> nothing that far
        self.write({"slGap": 3.5})
        self.apply()
        ex, s = FakeExchange(), state()
        live.tick(s, ex, [record(broken=True)], NOW, **HOOKS)
        o = next(iter(s["orders"].values()))
        self.assertEqual(o["status"], "skipped")
        self.assertIn("3.5% past entry", o["reason"])

    def test_breaks_off(self):
        self.write({"breaks": False})
        self.apply()
        ex, s = FakeExchange(), state()
        live.tick(s, ex, [record(broken=True)], NOW, **HOOKS)
        self.assertEqual(ex.orders, [])
        self.assertIn("TL breaks are off", next(iter(s["orders"].values()))["reason"])
        self.assertIn("breaks off", live.rules_text())

    def test_new_exits_never_touch_an_open_trade(self):
        ex, s = FakeExchange(), state()
        live.tick(s, ex, [record(broken=True)], NOW, **HOOKS)
        o = next(iter(s["orders"].values()))
        self.assertEqual(o["rules"]["target"], 1.5)
        self.write({"tgt": 3, "step": 1, "gap": 1, "shAt": 2, "shTo": 1})
        self.apply()
        self.assertEqual(o["rules"]["target"], 1.5)                        # kept as it went in
        s2, ex2 = state(), FakeExchange()
        live.tick(s2, ex2, [record(broken=True)], NOW, **HOOKS)
        self.assertEqual(next(iter(s2["orders"].values()))["rules"],
                         {"target": 3.0, "step": 1.0, "gap": 1.0, "shift_at": 2.0, "shift_to": 1.0, "hold_days": 0})


def five_dec(s, n=11, r=-1.009, pnl=-1.83, at=NOW - 3600):
    """n trades booked as full stops (the 5 Dec mistake): 20.14 USDT down in all."""
    for i in range(n):
        k = f"x{at}-{i}"
        s["orders"][k] = {"id": k, "symbol": f"C{i}USD", "status": "closed", "r": r, "pnl": pnl,
                                "exit_ts": at, "side": "short"}
        s["realized"] = round(s["realized"] + pnl, 4)
    return s


class KillRestart(Base):
    def test_restart_counts_only_trades_closed_after_it(self):
        s = five_dec(state())
        self.assertTrue(live.note_kill(s)["tripped"])
        ex = FakeExchange()
        live.tick(s, ex, [record(broken=True)], NOW, **HOOKS)
        self.assertEqual(ex.orders, [])
        self.assertIn("kill switch", s["orders"][record(broken=True)["id"]]["reason"])
        self.write({"killFrom": NOW - 60})
        self.apply(s)
        kill = live.note_kill(s)
        self.assertEqual(kill, {"down": 0.0, "limit": 15.0, "from": NOW - 60, "tripped": False})
        live.tick(s, ex, [record(broken=True, sent=NOW - 300)], NOW, **HOOKS)
        self.assertEqual(len(ex.orders), 1)

    def test_losses_after_the_restart_still_count(self):
        s = five_dec(state())
        five_dec(s, n=9, pnl=-1.0, at=NOW - 30)
        self.write({"killFrom": NOW - 60})
        self.apply(s)
        self.assertEqual(live.note_kill(s)["down"], 9.0)
        five_dec(s, n=7, pnl=-1.0, at=NOW - 20)
        self.assertTrue(live.note_kill(s)["tripped"])                      # 16 >= 15

    def test_a_bigger_kill_limit_from_the_journal(self):
        s = five_dec(state())
        self.write({"killR": 30})
        self.apply(s)
        self.assertFalse(live.note_kill(s)["tripped"])


class ClosedOutside(unittest.TestCase):
    def link(self):
        """LINK short of 5 Dec: entry 7.46, stop 8.594, bought back at 6.982 by hand."""
        return {"id": "l", "symbol": "LINKUSD", "pair": "B-LINK_USDT", "side": "short", "status": "open", "entry": 7.46,
                "sl": 8.594, "stop_pct": (8.594 - 7.46) / 7.46 * 100, "qty": 3.22, "risk": 3.6515, "best_r": 0.5,
                "stop_r": None, "tgt_r": 1.5, "tick": 0.001, "checked_until": NOW - 240, "fill_ts": NOW - DAY,
                "position_id": "p", "stop_sent": 8.594, "rules": live.trend_rules()}

    def run_gone(self, o, bars, ticks=(NOW, NOW + 120)):
        s, ex = state(), FakeExchange()
        s["orders"]["l"] = o
        for t in ticks:
            live.manage(s, ex, t, {}, set(), candles=bars)
        return s

    def test_closed_by_hand_in_profit_is_booked_at_that_price(self):
        bars = lambda sym, a, b: [[t, 7.0, 7.01, 6.97, 6.982] for t in range(NOW - 240, b - 59, 60)]
        s = self.run_gone(self.link(), bars)
        o = s["orders"]["l"]
        self.assertEqual(o["status"], "closed")
        self.assertEqual(o["exit_why"], "closed outside the bot")
        self.assertAlmostEqual(o["r"], 0.42, places=2)                       # was booked -1.009 on 5 Dec
        self.assertGreater(o["pnl"], 1.4)
        self.assertEqual(s["realized"], o["pnl"])

    def test_stop_traded_is_still_the_stop(self):
        bars = lambda sym, a, b: [[NOW - 180, 8.4, 8.61, 8.3, 8.6]]
        o = self.run_gone(self.link(), bars)["orders"]["l"]
        self.assertEqual(o["exit_why"], "SL")
        self.assertLess(o["r"], -1)

    def test_no_prices_waits_then_books_the_stop(self):
        def down(*a):
            raise RuntimeError("bitunix down")
        s, ex = state(), FakeExchange()
        o = s["orders"]["l"] = self.link()
        live.manage(s, ex, NOW, {}, set(), candles=down)
        live.manage(s, ex, NOW + 120, {}, set(), candles=down)
        self.assertEqual(o["status"], "open")                                # asked again, not booked as a stop
        live.manage(s, ex, NOW + live.OUTSIDE_WAIT_SECONDS + 1, {}, set(), candles=down)
        self.assertEqual(o["status"], "closed")
        self.assertEqual(o["exit_why"], "SL")


class RunTick(Base):
    def test_a_tick_reads_the_file_and_reports_what_it_runs(self):
        self.write({"risk": 2, "killFrom": NOW - 60})
        state_file = Path(self.dir.name) / "coindcx_live_state.json"
        state_file.write_text(json.dumps(five_dec(state())), encoding="utf-8")
        olds = {n: getattr(config, n) for n in ("COINDCX_LIVE_RISK", "COINDCX_LIVE_KILL_FROM")}
        self.addCleanup(lambda: [setattr(config, k, v) for k, v in olds.items()])
        with patch.object(config, "COINDCX_LIVE_ENABLED", True), patch.object(live, "STATE_FILE", state_file), \
                patch.object(live, "SETTINGS_FILE", self.path), patch.object(live.demo, "load_records", lambda: []), \
                patch.dict("os.environ", {"COINDCX_API_KEY": "", "COINDCX_API_SECRET": ""}):
            s = live.run_tick(NOW)
        self.assertEqual(s["config"]["risk"], 2.0)
        self.assertEqual(s["settings"]["used"], ["killFrom", "risk"])
        self.assertEqual(s["kill"]["limit"], 30.0)
        self.assertFalse(s["kill"]["tripped"])


if __name__ == "__main__":
    unittest.main()
