"""Live bot: Step up risk, the Demo account's rule on real trades (lakky, 2026-12-25: "also add setup risk in live bot")."""
import unittest
from unittest.mock import patch

import coindcx_live as live
import config
from tests.test_coindcx_live import NOW, FakeExchange, record, state
from tests.test_live_fib_v210 import HOOKS, fib


def rule(mode="add", start=100.0, step=50.0, add=0.5, pct=2.0, since=NOW - 10000, risk=2.0, grow=25.0,
         rise=25.0, **kw):
    return patch.multiple(config, COINDCX_LIVE_RISK=risk, COINDCX_LIVE_UP_MODE=mode, COINDCX_LIVE_UP_START=start,
                          COINDCX_LIVE_UP_STEP=step, COINDCX_LIVE_UP_ADD=add, COINDCX_LIVE_UP_PCT=pct, COINDCX_LIVE_UP_FROM=since,
                          COINDCX_LIVE_UP_GROW=grow, COINDCX_LIVE_UP_RISE=rise, **kw)


def made(*pnls, ts=NOW - 5000):
    s = state()
    for i, pnl in enumerate(pnls):
        s["orders"][f"t{i}"] = {"id": f"t{i}", "status": "closed", "symbol": "ETHUSD", "side": "long", "pnl": pnl, "r": 1,
                                "exit_ts": ts + i, "placed_ts": ts - 90000}
    s["realized"] = sum(pnls)
    return s


class Steps(unittest.TestCase):
    def test_lakkys_example(self):
        # 10,000 at 200: 200 until 15,000, then +50 (or 2% of the step) every 5,000
        for mode, want in (("add", (200, 200, 250, 250, 300, 350)), ("pct", (200, 200, 300, 300, 400, 500))):
            with rule(mode, 10000.0, 5000.0, 50.0, 2.0, risk=200.0), patch.object(live, "RISK_MOST", 1e9):
                got = [live.stepped(made(x))[0] for x in (0, 4999, 5000, 9999, 10000, 15000)]
            self.assertEqual(tuple(got), want, mode)

    def test_by_growth(self):
        # 10,000 at 200, every 25% more: steps at 12,500, 15,625, 19,531.25; +50 each, or +25% each
        made_up = (-3000, 0, 2499, 2500, 5624, 5625, 9531.25)
        for mode, want in (("growadd", (200, 200, 200, 250, 250, 300, 350)),
                           ("growpct", (200, 200, 200, 250, 250, 312.5, 390.625))):
            with rule(mode, 10000.0, 0.0, 50.0, 0.0, risk=200.0), patch.object(live, "RISK_MOST", 1e9):
                got = [live.stepped(made(x))[0] for x in made_up]
            for g, w in zip(got, want):
                self.assertAlmostEqual(g, w, places=6, msg=mode)

    def test_by_growth_edges(self):
        with rule("growpct", start=100.0, grow=1.0, rise=100.0):    # hundreds of steps: the limit, never an overflow
            self.assertEqual(live.stepped(made(1e9))[0], 25.0)
            self.assertEqual(live.stepped(made(-500))[:2], (2.0, 0))    # under zero: the starting risk
        for grow in (0.0, 0.5):
            with rule("growpct", grow=grow):
                self.assertEqual(live.stepped(made(500)), (2.0, 0, None))
        with rule("growpct", start=100.0):
            self.assertEqual(live.stepped(made(30))[0], 2.5)
            self.assertEqual(live.stepped(made(30, -10))[0], 2.0)       # back under the step: down again
            self.assertEqual(live.stepped({"orders": {}})[:2], (2.0, 0))

    def test_off_and_unset(self):
        with rule("off"):
            self.assertEqual(live.stepped(made(500)), (2.0, 0, None))
        with rule(start=0.0):
            self.assertEqual(live.stepped(made(500)), (2.0, 0, None))
        self.assertEqual(config.COINDCX_LIVE_UP_MODE, "off")

    def test_down_again_never_under_the_start(self):
        with rule():
            self.assertEqual(live.stepped(made(60))[0], 2.5)
            self.assertEqual(live.stepped(made(60, -20))[0], 2.0)
            self.assertEqual(live.stepped(made(-90))[0], 2.0)

    def test_only_trades_closed_since_it_was_turned_on(self):
        with rule(since=NOW - 100):
            self.assertEqual(live.stepped(made(500))[:2], (2.0, 0))

    def test_never_over_the_settings_own_limit(self):
        with rule():
            self.assertEqual(live.stepped(made(1e6))[0], 25.0)

    def test_a_strategys_own_risk_moves_by_the_same_share(self):
        order = {"rules": {}, "kind": "fib"}
        with rule(COINDCX_LIVE_FIB_RISK=1.0):
            self.assertAlmostEqual(live.risk_now(made(60), order), 1.25)

    def test_kill_switch_counts_in_the_risk_of_the_moment(self):
        with rule(COINDCX_LIVE_MAX_DRAWDOWN_R=15):
            self.assertEqual(live.note_kill(made(60))["limit"], 37.5)
            self.assertEqual(live.note_kill(made(10))["limit"], 30.0)

    def test_the_order_is_sized_by_it(self):
        sizes = []
        for s in (made(1), made(60)):
            ex = FakeExchange()
            with rule():
                live.tick(s, ex, [fib()], NOW, **HOOKS)
            o = s["orders"][fib()["id"]]
            sizes.append(o["qty"])
            self.assertLessEqual(o["risk"], 2.5 + 1e-9)
        self.assertAlmostEqual(sizes[1] / sizes[0], 1.25, places=2)

    def test_from_the_journal(self):
        s = state()
        good = {"upMode": "add", "upStart": 24.7, "upStep": 12.0, "upAdd": 0.5, "upPct": 0, "upFrom": NOW - 60,
                "upGrow": 25, "upRise": 12.5}
        for k, v in good.items():
            self.assertIsNone(live.setting_value(k, v, NOW)[1], k)
        for mode in ("growadd", "growpct"):
            self.assertEqual(live.setting_value("upMode", mode, NOW), (mode, None))
        for k, v in (("upMode", "double"), ("upMode", []), ("upStep", -1), ("upAdd", 26), ("upPct", 101), ("upFrom", 5),
                     ("upGrow", 1001), ("upGrow", -1), ("upRise", 101)):
            self.assertIsNone(live.setting_value(k, v, NOW)[0], k)
        with rule():
            s = made(60)
            live.note_step(s, NOW)
            self.assertEqual(s["step"], {"risk": 2.5, "up": 1, "capital": 160.0})
        with rule("off"):
            live.note_step(s, NOW)
            self.assertIsNone(s["step"])


if __name__ == "__main__":
    unittest.main()
