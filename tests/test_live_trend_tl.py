"""Live bot: the 1D TL "with the BTC trend" setup next to the 22 Nov / 24 Nov rules (lakky, 2026-12-04:
journal v12-04.223 Signals screen, "i want both to run"). Top 30 coins, a buy on a bullish BTC day or a sell
on a bearish one, touch limit 0.2% early / break at market, wick or body SL 0.75% past the alert's entry,
1.5R + Trail TP (+0.5R, 0.5R behind), SL shift +1R -> +0.5R. Replay: research/tl_with_trend_backtest.py."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import coindcx_live as live
import config
from tests.test_coindcx_live import DAY, NOW, FakeExchange, daily, record, state

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research"))


def btc(step=0.01, n=80):
    """BTC daily candles closed before NOW's day, each close `step` above the last (a trend)."""
    out, p = [], 100.0
    for i in range(n):
        ts = NOW - NOW % DAY - (n - i) * DAY
        c = p * (1 + step)
        out.append([ts, p, max(p, c) * 1.002, min(p, c) * 0.998, c])
        p = c
    return out


def btc4h(step=0.004, n=80):
    """BTC 4h candles closed by NOW, each close `step` above the last."""
    out, p = [], 100.0
    for i in range(n):
        ts = NOW - NOW % (4 * 3600) - (n - i) * 4 * 3600
        c = p * (1 + step)
        out.append([ts, p, max(p, c) * 1.001, min(p, c) * 0.999, c])
        p = c
    return out


def hooks(btc_rows, step=None):
    """BTC daily rows for the BTC day, and 4h rows trending the same way (step from the daily rows)."""
    if step is None:
        step = 0.004 if btc_rows[-1][4] > btc_rows[0][4] * 1.01 else -0.004 if btc_rows[-1][4] < btc_rows[0][4] * 0.99 else 0.0
    return {"daily": lambda sym, now: btc_rows if sym == "BTCUSD" else daily(),
            "price_now": lambda sym: 100.5, "btc_move": lambda now: 0.0, "btc_at": lambda ts: 0.0,
            "btc_4h": lambda now: btc4h(step)}


UP, DOWN = hooks(btc(0.01)), hooks(btc(-0.01))


class Bias(unittest.TestCase):
    def test_trend_days(self):
        self.assertEqual(live.btc_bias(btc(0.01), NOW), "bull")
        self.assertEqual(live.btc_bias(btc(-0.01), NOW), "bear")
        self.assertEqual(live.btc_bias(btc(0.0), NOW), "side")
        self.assertIsNone(live.btc_bias(btc(0.01, n=30), NOW))                # too few candles to judge

    def test_same_as_the_replay_that_matched_the_journal(self):
        import random
        import tl_with_trend_backtest as tw
        rnd, p, rows = random.Random(3), 60000.0, []
        t0 = NOW - NOW % DAY - 200 * DAY
        for i in range(200):
            c = p * (1 + rnd.gauss(0.002, 0.025))
            rows.append([t0 + i * DAY, p, max(p, c) * 1.005, min(p, c) * 0.995, c])
            p = c
        want = tw.btc_bias(rows, NOW)
        checked = 0
        for day, bias in want.items():
            self.assertEqual(live.btc_bias(rows, day + 3600), bias, day)
            checked += 1
        self.assertGreater(checked, 150)

    def test_the_day_is_read_from_candles_closed_before_it(self):
        rows = btc(0.01)
        crash = rows[:-1] + [[rows[-1][0], rows[-1][1], rows[-1][1], 50.0, 50.0]]    # today's candle: not yet closed
        day = NOW - NOW % DAY
        self.assertEqual(live.btc_bias(crash + [[day, 50, 51, 10, 10]], NOW), live.btc_bias(crash, NOW))


class FourHour(unittest.TestCase):
    """lakky, 2026-12-05, "go with 4h": the setup reads the BTC trend off 4h candles closed by the alert."""

    def test_default_is_4h(self):
        self.assertEqual(config.COINDCX_LIVE_TREND_TF, "4h")

    def test_4h_calc_is_the_day_calc_on_4h_candles(self):
        self.assertEqual(live.btc_trend(btc4h(0.004), NOW, 4 * 3600), "bull")
        self.assertEqual(live.btc_trend(btc4h(-0.004), NOW, 4 * 3600), "bear")
        self.assertEqual(live.btc_trend(btc4h(0.0), NOW, 4 * 3600), "side")
        rows = btc(0.01)
        day = NOW - NOW % DAY
        self.assertEqual(live.btc_trend(rows, day, DAY), live.btc_bias(rows, NOW))

    def test_only_4h_candles_closed_by_the_alert_count(self):
        rows = btc4h(0.004)
        ts = rows[-1][0] + 4 * 3600                                   # the last candle closed at the alert
        crash = rows + [[ts, rows[-1][4], rows[-1][4], 1.0, 1.0]]     # forming at the alert: not read
        self.assertEqual(live.btc_trend(crash, ts, 4 * 3600), "bull")
        self.assertEqual(live.btc_trend(crash, ts + 4 * 3600, 4 * 3600), "bear")

    def test_bot_reads_no_4h_candle_still_open_at_the_alert(self):
        rows = btc4h(0.004)
        ts = rows[-1][0] + 4 * 3600 + 600                             # 10 min into the next 4h candle
        crash = rows + [[rows[-1][0] + 4 * 3600, rows[-1][4], rows[-1][4], 1.0, 1.0]]
        self.assertEqual(live.btc_trend_at(ts, ts + 3600, lambda s, n: [], lambda now: crash), "bull")

    def test_bot_uses_4h_and_1d_switches_back(self):
        mixed = hooks(btc(0.01), step=-0.004)                         # BTC day bull, 4h bear
        self.assertEqual(live.btc_trend_at(NOW, NOW, mixed["daily"], mixed["btc_4h"]), "bear")
        with patch.object(config, "COINDCX_LIVE_TREND_TF", "1d"):
            self.assertEqual(live.btc_trend_at(NOW, NOW, mixed["daily"], mixed["btc_4h"]), "bull")


class Pick(unittest.TestCase):
    def test_touch_with_trend_is_eligible_on_top_30_only(self):
        s = state()
        self.assertTrue(live.eligible(record(symbol="SOLUSD"), s, NOW))
        self.assertFalse(live.eligible(record(symbol="XMRUSD"), s, NOW))          # on the watchlist, not top 30
        with patch.object(config, "COINDCX_LIVE_TREND_TL", False):
            self.assertFalse(live.eligible(record(symbol="SOLUSD"), s, NOW))

    def test_rules_line(self):
        self.assertIn("1D TL with BTC trend, top 30: touches 0.2% early + breaks, wick/body SL, 1.5R + trail 0.5R, "
                      "SL shift +1R -> +0.5R", live.rules_text())


class Place(unittest.TestCase):
    def test_buy_touch_on_bullish_day(self):
        s, ex = state(), FakeExchange()
        r = record(symbol="SOLUSD")
        live.tick(s, ex, [r], NOW, **UP)
        o = s["orders"][r["id"]]
        self.assertEqual(o["status"], "pending")
        self.assertEqual(o["setup"], "trend")
        self.assertEqual(ex.orders[0]["type"], "limit_order")
        self.assertEqual(ex.orders[0]["price"], 100.2)                    # 0.2% above the 100 entry
        self.assertEqual(o["sl"], 97.0)                                     # wick 0.75%+ past the alert's 100
        self.assertEqual(o["tgt_r"], 1.5)
        self.assertEqual(o["rules"], live.trend_rules())
        self.assertEqual(live.head_of(o), "SOL TL TREND BUY")

    def test_sell_touch_on_bearish_day(self):
        s, ex = state(), FakeExchange()
        r = record(symbol="SOLUSD", side="short", sl=103.0)
        live.tick(s, ex, [r], NOW, **dict(DOWN, price_now=lambda sym: 99.5))
        o = s["orders"][r["id"]]
        self.assertEqual(ex.orders[0]["side"], "sell")
        self.assertEqual(ex.orders[0]["price"], 99.8)                     # 0.2% below
        self.assertEqual(o["sl"], 101.0)                                    # newest high 0.75%+ above 100 (daily())

    def test_touch_against_or_sideways_is_skipped(self):
        for hk, side in ((UP, "short"), (DOWN, "long"), (hooks(btc(0.0)), "long")):
            s, ex = state(), FakeExchange()
            r = record(symbol="SOLUSD", side=side)
            live.tick(s, ex, [r], NOW, **hk)
            self.assertEqual(ex.orders, [])
            self.assertIn("not with the BTC trend (BTC 4h", s["orders"][r["id"]]["reason"])

    def test_break_with_trend_gets_the_trend_exits(self):
        s, ex = state(), FakeExchange()
        r = record(symbol="SOLUSD", broken=True)
        live.tick(s, ex, [r], NOW, **UP)
        o = s["orders"][r["id"]]
        self.assertEqual(ex.orders[0]["type"], "market_order")
        self.assertEqual(o["rules"], live.trend_rules())
        self.assertEqual(live.head_of(o), "SOL TL BR TREND BUY")

    def test_break_against_trend_keeps_the_old_rules(self):
        s, ex = state(), FakeExchange()
        r = record(symbol="SOLUSD", broken=True)
        live.tick(s, ex, [r], NOW, **DOWN)
        o = s["orders"][r["id"]]
        self.assertEqual(ex.orders[0]["type"], "market_order")
        self.assertNotIn("rules", o)                                        # the demo exits (0.25R trail, +0.75R shift)
        self.assertEqual(live.head_of(o), "SOL TL BR BUY")

    def test_one_trade_per_coin_across_both(self):
        s, ex = state(), FakeExchange()
        live.tick(s, ex, [record(symbol="SOLUSD", broken=True, sent=NOW - 900), record(symbol="SOLUSD")], NOW, **UP)
        self.assertEqual(len(ex.orders), 1)


class Exits(unittest.TestCase):
    def test_trail_and_shift(self):
        o = {"id": "x", "best_r": 0.0, "tgt_r": 1.5, "stop_r": None, "rules": live.trend_rules()}
        for best, stop in ((0.9, None), (1.0, 0.5), (1.5, 1.5), (1.9, 1.5), (2.0, 1.5), (2.5, 2.0), (3.1, 2.5)):
            o["best_r"] = best
            live.apply_best(o, NOW)
            self.assertEqual(o["stop_r"], stop, best)

    def test_no_time_exit(self):
        self.assertEqual(live.trend_rules()["hold_days"], 0)


if __name__ == "__main__":
    unittest.main()
