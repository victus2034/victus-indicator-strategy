"""Fib + trendline alerts: the engines, the 0-0.75% band, trade scoring, replay and the once-only rules."""
import os
import pathlib
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

import fib_engine
import fib_trendline_backtest as ftb
import fib_trendline_data as ftd
import fib_trendline_scanner as fts
import fib_trendline_trades as ftt
from trendlines import RESISTANCE, SUPPORT, build_trendlines

REFERENCE = pathlib.Path(__file__).resolve().parents[2] / "indicator improvent by claude" / "fib_reference.py"
MARKER = "# ---- copied from fib_reference.py below this line ----\n"


class FibEngineIsTheIndicatorsTests(unittest.TestCase):
    @unittest.skipUnless(REFERENCE.exists(), "indicator folder is not beside this repo (CI)")
    def test_fib_engine_is_fib_reference_unchanged(self):
        ours = pathlib.Path(fib_engine.__file__).read_text(encoding="utf-8").split(MARKER, 1)[1]
        theirs = REFERENCE.read_text(encoding="utf-8")
        self.assertEqual(
            ours.replace("\r\n", "\n"), theirs.replace("\r\n", "\n"),
            "fib_reference.py changed - copy it into fib_engine.py below the marker again",
        )

    def test_levels_are_shivas_ex1_labels(self):
        self.assertEqual([round(v, 2) for v in fib_engine.levels(94.89, 110.55)], [105.23, 103.50, 101.94, 100.21])


class FibDiesPastItsStopTests(unittest.TestCase):
    """v12.7.10-11 (lakky, DOGE 1D 2026-10-13): a fib is dead once price trades past
    its strong box's stop (25% of the box height past L4), and the new fib starts
    at the old extreme."""

    def doge(self, extra=None):
        path = pathlib.Path(__file__).resolve().parent / "fixtures" / "doge_usdt_1d_bitunix_300.csv"
        rows = [line.split(",") for line in path.read_text().splitlines()[1:]] + ([extra] if extra else [])
        stamp = [datetime.fromtimestamp(int(r[0]), timezone.utc).strftime("%Y-%m-%d") for r in rows]
        snaps, _ = fib_engine.run(stamp, [float(r[2]) for r in rows], [float(r[3]) for r in rows])
        live = snaps[-1]
        return live["d"], live["O"], stamp[live["Ot"]], live["E"], stamp[live["Et"]]

    def test_doge_1d_is_the_up_fib_on_lakkys_chart(self):
        # it was the May SELL fib 0.11857 -> 0.06762, though price ran to 0.1059 through both sell boxes
        self.assertEqual(self.doge(), (1, 0.06762, "2026-08-01", 0.1059, "2026-09-22"))
        self.assertEqual([round(v, 5) for v in fib_engine.levels(0.06762, 0.1059)],
                         [0.09288, 0.08867, 0.08485, 0.08064])

    def test_doge_1d_holds_through_a_wick_under_l4_above_the_stop(self):
        # Oct 13: low 0.07994, under L4 0.08064, above the stop 0.07959 - v12.7.10 killed the fib here
        oct13 = ["1791849600", "0.08497", "0.08544", "0.07994", "0.08492"]
        self.assertEqual(self.doge(oct13), (1, 0.06762, "2026-08-01", 0.1059, "2026-09-22"))

    def test_an_up_fib_dies_past_its_stop_and_the_down_move_starts_at_its_top(self):
        # base 100 (bar 0), top 200 (bar 5): L4 = 134, stop = 200 - 0.6875 * 100 = 131.25
        h = [101, 120, 140, 160, 180, 200, 190, 170, 150, 140, 136, 135, 134]
        l = [100, 110, 130, 150, 170, 190, 180, 160, 145, 137, 135, 132, 130]
        snaps, _ = fib_engine.run([str(i) for i in range(len(h))], h, l, N=2)
        self.assertEqual([(s["d"], s["O"], s["E"]) for s in snaps[-2:]], [(1, 100, 200), (-1, 200, 130)])
        self.assertTrue(snaps[-1]["ended"])


    def magic(self, upto=None):
        path = pathlib.Path(__file__).resolve().parent / "fixtures" / "magic_usdt_4h_bitunix_400.csv"
        rows = [line.split(",") for line in path.read_text().splitlines()[1:]]
        stamp = [datetime.fromtimestamp(int(r[0]), timezone.utc).strftime("%Y-%m-%d %H:%M") for r in rows]
        k = stamp.index(upto) + 1 if upto else len(rows)
        snaps, _ = fib_engine.run(stamp[:k], [float(r[2]) for r in rows[:k]], [float(r[3]) for r in rows[:k]])
        live = snaps[-1]
        return live["d"], live["O"], stamp[live["Ot"]], live["E"], stamp[live["Et"]]

    def test_magic_4h_sell_fib_holds_through_wicks_past_its_stop(self):
        # v12.7.12 (lakky, MAGIC 4H 2026-10-13): the SELL fib was born from a stop kill on Oct 11;
        # the Oct 12 wick to 0.14649 and the Oct 13 wick to 0.14225 passed its stop (0.14129)
        # and v12.7.11 flipped it back to BUY 0.09225 -> 0.14649
        sell = (-1, 0.16358, "2026-10-10 00:00", 0.09225, "2026-10-11 00:00")
        self.assertEqual(self.magic("2026-10-11 00:00"), sell)
        self.assertEqual(self.magic(), sell)
        self.assertEqual([round(v, 5) for v in fib_engine.levels(0.16358, 0.09225)],
                         [0.13933, 0.13148, 0.12435, 0.1165])

    def test_ena_4h_sell_fib_holds_through_a_wick_just_past_its_stop(self):
        # v12.10.3 (lakky, ENA 4H 2026-10-26): the 26 Oct 12:00 UTC high 0.21279 passed the
        # SELL fib's stop 0.21264 by 0.07%; v12.10.2 flipped it to BUY 0.18371 -> 0.21279
        path = pathlib.Path(__file__).resolve().parent / "fixtures" / "ena_usdt_4h_bitunix_400.csv"
        rows = [line.split(",") for line in path.read_text().splitlines()[1:]]
        stamp = [datetime.fromtimestamp(int(r[0]), timezone.utc).strftime("%Y-%m-%d %H:%M") for r in rows]
        snaps, _ = fib_engine.run(stamp, [float(r[2]) for r in rows], [float(r[3]) for r in rows])
        live = snaps[-1]
        self.assertEqual((live["d"], live["O"], stamp[live["Ot"]], live["E"], stamp[live["Et"]]),
                         (-1, 0.22579, "2026-10-21 16:00", 0.18371, "2026-10-24 16:00"))
        stop = 0.18371 + fib_engine.KILL * (0.22579 - 0.18371)
        self.assertAlmostEqual(stop, 0.21264, places=5)
        self.assertLess(max(float(r[2]) for r in rows[-8:]), stop * (1 + fib_engine.KILL_BUFFER))

    def test_a_wick_just_past_the_stop_does_not_kill(self):
        # base 100, top 200, stop 131.25: a low of 131.2 is only 0.04% past it, the fib holds
        h = [101, 120, 140, 160, 180, 200, 190, 170, 150, 140, 136, 135, 134]
        l = [100, 110, 130, 150, 170, 190, 180, 160, 145, 137, 135, 132, 131.2]
        snaps, _ = fib_engine.run([str(i) for i in range(len(h))], h, l, N=2)
        self.assertEqual((snaps[-1]["d"], snaps[-1]["O"], snaps[-1]["E"]), (1, 100, 200))
        l[-1] = 131   # 0.19% past: dead
        snaps, _ = fib_engine.run([str(i) for i in range(len(h))], h, l, N=2)
        self.assertEqual((snaps[-1]["d"], snaps[-1]["O"], snaps[-1]["E"]), (-1, 200, 131))

    def test_a_fresh_flip_still_dies_past_its_origin(self):
        # the up fib 100 -> 200 flips past its stop (130); the down fib 200 -> 130 is fresh,
        # a high past 200 still kills it
        h = [101, 120, 140, 160, 180, 200, 190, 170, 150, 140, 136, 135, 134, 180, 199, 201]
        l = [100, 110, 130, 150, 170, 190, 180, 160, 145, 137, 135, 132, 130, 133, 170, 190]
        snaps, _ = fib_engine.run([str(i) for i in range(len(h))], h, l, N=2)
        self.assertEqual([(s["d"], s["O"], s["E"]) for s in snaps[-4:]],
                         [(-1, 200, 130), (-1, 200, 130), (-1, 200, 130), (1, 130, 201)])


def zones_by_number(d, base, top):
    return {z["zone"]: z for z in fts.fib_zones(d, base, top)}


class FibZoneNumberingTests(unittest.TestCase):
    def test_zone_2_is_the_lower_box_on_an_up_move(self):
        z = zones_by_number(1, 94.89, 110.55)
        self.assertLess(z[2]["high"], z[1]["low"])

    def test_zone_2_is_the_upper_box_on_a_down_move(self):
        z = zones_by_number(-1, 110.55, 94.89)
        self.assertGreater(z[2]["low"], z[1]["high"])

    def test_entry_is_shivas_ex2_trades(self):
        # EX 2/278 ETH, fib 2562.8 -> 2806.6. His entries: 2723.94 (zone 1), 2672.86 (zone 2),
        # the zone top. (Read off his chart, so within 0.02%.)
        z = zones_by_number(1, 2562.8, 2806.6)
        for g, want in zip((z[1]["entry"], z[2]["entry"]), (2723.94, 2672.86)):
            self.assertLess(abs(g - want) / want, 0.0002)

    def test_sl_is_the_sr_zone_rule(self):
        # Lakky, 2026-10-08: 25% of the box's height beyond its far edge, as scanner.planned_stop_price.
        import scanner
        for d, a, b in ((1, 2562.8, 2806.6), (-1, 110.55, 94.89)):
            for zone in zones_by_number(d, a, b).values():
                zone_type = "demand" if d == 1 else "supply"
                self.assertAlmostEqual(
                    zone["sl"], scanner.planned_stop_price(zone_type, {"top": zone["high"], "bottom": zone["low"]}))
                self.assertTrue(zone["sl"] < zone["low"] if d == 1 else zone["sl"] > zone["high"])

    def test_short_entry_is_the_zone_bottom(self):
        z = zones_by_number(-1, 110.55, 94.89)[1]
        self.assertEqual(z["entry"], z["low"])
        self.assertGreater(z["sl"], z["entry"])


class DeeperZoneOnlyTests(unittest.TestCase):
    """Notion 20 (Lakky, 2026-10-08): a buy alerts the lower zone, a sell the upper one - never the shallow box."""

    def alerts(self, d, price):
        base, top = (90.0, 110.0) if d == 1 else (110.0, 90.0)
        snap = {"d": d, "O": base, "E": top, "Ot": 0, "Et": 20}
        candles = [[i * 14400, 100.0, 111.0, 89.0, 100.0] for i in range(60)]
        with mock.patch.object(fts.fib_engine, "run", return_value=([snap] * 60, [])), \
                mock.patch.object(fts, "build_trendlines", return_value=[]):
            got = fts.analyse(ftd.CRYPTO, "BTCUSD", "4h", candles, 10**10, price=price)["fib"]
        return [z["zone"] for z in got]

    def test_a_buy_alerts_the_lower_zone_only(self):
        zones = zones_by_number(1, 90.0, 110.0)
        self.assertEqual(self.alerts(1, zones[1]["high"] + 0.1), [])      # upper (shallow) box
        self.assertEqual(self.alerts(1, zones[2]["high"] + 0.1), [2])     # lower (deeper) box

    def test_a_sell_alerts_the_upper_zone_only(self):
        zones = zones_by_number(-1, 110.0, 90.0)
        self.assertEqual(self.alerts(-1, zones[1]["low"] - 0.1), [])      # lower (shallow) box
        self.assertEqual(self.alerts(-1, zones[2]["low"] - 0.1), [2])     # upper (deeper) box

    def test_the_backtest_replays_the_same_rule(self):
        self.assertEqual(ftb.ALERT_ZONES, fts.FIB_ALERT_ZONES)


class FibLevelAlertTests(unittest.TestCase):
    """lakky, 2026-10-20: every fib level alerts once each; L1 is off everywhere since 2026-11-10 (L2-L4 on every timeframe)."""

    def levels(self, d, price, tf="4h"):
        base, top = (90.0, 110.0) if d == 1 else (110.0, 90.0)
        snap = {"d": d, "O": base, "E": top, "Ot": 0, "Et": 20}
        candles = [[i * 14400, 100.0, 111.0, 89.0, 100.0] for i in range(60)]
        with mock.patch.object(fts.fib_engine, "run", return_value=([snap] * 60, [])), \
                mock.patch.object(fts, "build_trendlines", return_value=[]):
            got = fts.analyse(ftd.CRYPTO, "BTCUSD", tf, candles, 10**10, price=price)["fib"]
        return {z["level"]: z for z in got}

    def edges(self, d):
        return fts.fib_levels(d, *((90.0, 110.0) if d == 1 else (110.0, 90.0)))

    def test_a_buy_alerts_each_level_on_its_approach(self):
        e = self.edges(1)
        self.assertEqual(self.levels(1, e["L1"] * 1.004, "1d"), {})
        self.assertEqual(list(self.levels(1, e["L2"] * 1.004, "1d")), ["L2"])
        self.assertEqual(list(self.levels(1, e["L3"] * 1.004, "1d")), ["L3"])
        self.assertEqual(list(self.levels(1, e["L4"] * 1.004, "1d")), ["L4"])

    def test_a_sell_mirrors_it(self):
        e = self.edges(-1)
        self.assertEqual(self.levels(-1, e["L1"] * 0.996, "1d"), {})
        for level in ("L2", "L3", "L4"):
            self.assertEqual(list(self.levels(-1, e[level] * 0.996, "1d")), [level], level)

    def test_no_timeframe_alerts_l1(self):
        self.assertTrue(all("L1" not in lv for lv in fts.FIB_ALERT_LEVELS.values()))

    def test_4h_has_no_l1(self):
        e = self.edges(1)
        self.assertEqual(self.levels(1, e["L1"] * 1.004, "4h"), {})
        self.assertEqual(list(self.levels(1, e["L2"] * 1.004, "4h")), ["L2"])

    def test_every_level_trades_its_own_entry_with_its_own_stop(self):
        e = self.edges(1)
        stops = fts.fib_level_stops(1, 90.0, 110.0, bodies=[(100.0, 100.0)])   # the test candles' bodies
        self.assertEqual(len(set(stops.values())), 4)
        for level in ("L2", "L4"):
            z = self.levels(1, e[level] * 1.004, "1d")[level]
            self.assertAlmostEqual(z["plan"]["entry"], e[level])
            self.assertAlmostEqual(z["plan"]["sl"], stops[level])
        self.assertAlmostEqual(self.levels(1, e["L3"] * 1.004, "1d")["L3"]["plan"]["entry"], e["L3"])

    def test_l3_keeps_its_old_key_and_the_others_get_the_level(self):
        e = self.edges(1)
        l3 = self.levels(1, e["L3"] * 1.004)["L3"]["key"]
        self.assertTrue(l3.endswith("|2"), l3)
        self.assertTrue(self.levels(1, e["L4"] * 1.004)["L4"]["key"].endswith("|2|L4"))
        self.assertTrue(self.levels(1, e["L2"] * 1.004)["L2"]["key"].endswith("|1|L2"))

    def test_past_the_far_edge_is_no_alert(self):
        self.assertNotIn("L4", self.levels(1, self.edges(1)["L4"] * 0.999))

    def test_the_title_and_record_name_the_level(self):
        z = self.levels(1, self.edges(1)["L4"] * 1.004)["L4"]
        self.assertIn("FIB L4", fts.format_fib_alert(ftd.CRYPTO, "BTCUSD", "4h", 100.0, z))
        planned = fts.plan_alerts({}, ftd.CRYPTO, "BTCUSD", "4h", {"fib": [z], "touch": [], "break": [], "price": 100.0}, 10**9)
        self.assertEqual(planned[0][3]["level"], "L4")

    def test_an_old_alert_is_not_sent_again(self):
        e = self.edges(1)
        z = self.levels(1, e["L3"] * 1.004)["L3"]
        state = {z["key"]: {"seen": 1, "sent": 1}}
        planned = fts.plan_alerts(state, ftd.CRYPTO, "BTCUSD", "4h", {"fib": [z], "touch": [], "break": [], "price": 100.0}, 10**9)
        self.assertEqual(planned, [])

    def test_no_setting_for_a_timeframe_is_the_old_l3_only_rule(self):
        with mock.patch.object(fts, "FIB_ALERT_LEVELS", {}):
            self.assertEqual([lv for lv, _ in fts.fib_legs(1, 90.0, 110.0, "4h")], ["L3"])


class DistanceBandTests(unittest.TestCase):
    """Shiva: alerts from 0.75% away down to 0.00% (1.5% at first)."""

    zone = {"low": 100.0, "high": 110.0}

    def test_long_fib_distance_is_down_to_the_zone_top(self):
        self.assertAlmostEqual(fts.fib_distance(1, self.zone, 111.1), 1.0)
        self.assertEqual(fts.fib_distance(1, self.zone, 105.0), 0.0)
        self.assertIsNone(fts.fib_distance(1, self.zone, 99.0))       # already past it

    def test_no_fib_alert_once_price_is_through_the_stop(self):
        # The SL line sits inside the zone; below it a long is already stopped.
        zone = {"low": 100.0, "high": 110.0, "sl": 104.5}
        self.assertEqual(fts.fib_distance(1, zone, 106.0), 0.0)
        self.assertIsNone(fts.fib_distance(1, zone, 104.0))
        short = {"low": 100.0, "high": 110.0, "sl": 105.5}
        self.assertEqual(fts.fib_distance(-1, short, 104.0), 0.0)
        self.assertIsNone(fts.fib_distance(-1, short, 106.0))

    def test_no_fib_alert_once_the_forming_candle_reached_the_entry(self):
        # BNB 1M, 2026-10-12: October had traded down to 716.91 on Oct 8; entry
        # 838.05 was alerted at 751.92, already inside the zone.
        bnb = {"entry": 838.05}
        self.assertTrue(fts.entry_already_touched(1, bnb, 751.92, (716.91, 810.67)))
        self.assertTrue(fts.entry_already_touched(1, bnb, 842.0, (716.91, 850.0)))   # back above, same candle
        self.assertFalse(fts.entry_already_touched(1, bnb, 842.0, (839.0, 850.0)))   # approaching
        self.assertFalse(fts.entry_already_touched(1, bnb, 842.0, None))
        short = {"entry": 100.0}
        self.assertTrue(fts.entry_already_touched(-1, short, 99.5, (95.0, 100.4)))
        self.assertFalse(fts.entry_already_touched(-1, short, 99.5, (95.0, 99.8)))

    def test_the_forming_candle_range_comes_from_finer_charts(self):
        day = 86400
        oct1 = 1_790_812_800                    # 2026-10-01 UTC
        charts = {"1M": [[oct1 - 30 * day, 1, 2, 0.5, 1.5], [oct1, 760, 811, 760, 752]],
                  "1d": [[oct1 - day, 1, 1, 1, 1], [oct1 + 7 * day, 776, 777, 716.91, 735]]}
        self.assertEqual(fts.current_candle_range(ftd.CRYPTO, charts, "1M", oct1 + 11 * day), (716.91, 811))
        # Bitunix: the newest daily candle is closed, so today's candle has nothing yet
        self.assertIsNone(fts.current_candle_range(ftd.CRYPTO, {"1d": charts["1d"]}, "1d", oct1 + 9 * day))

    def test_the_forming_4h_candle_counts_too(self):
        # QNT 1D, 2026-10-16: Bitunix serves closed candles only, so a 1D range
        # missed the 4H candle forming now and a 4H chart had no range at all.
        h4 = 14400
        day0 = 1_792_108_800                    # 2026-10-16 00:00 UTC
        now = day0 + 15 * 3600 + 50 * 60        # 21:20 IST
        charts = {"1d": [[day0 - 86400, 1, 2, 0.5, 1.5]],
                  "4h": [[day0 + i * h4, 0, 212.92, 202.45 + i, 0] for i in range(3)]}
        live = [day0 + 3 * h4, 202.0, 203.4, 200.30, 201.1]
        self.assertEqual(fts.current_candle_range(ftd.CRYPTO, charts, "1d", now), (202.45, 212.92))
        self.assertEqual(fts.current_candle_range(ftd.CRYPTO, charts, "1d", now, live), (200.30, 212.92))
        self.assertTrue(fts.entry_already_touched(
            1, {"entry": 200.436}, 201.1, fts.current_candle_range(ftd.CRYPTO, charts, "1d", now, live)))
        self.assertIsNone(fts.current_candle_range(ftd.CRYPTO, charts, "4h", now))
        self.assertEqual(fts.current_candle_range(ftd.CRYPTO, charts, "4h", now, live), (200.30, 203.4))
        stale = [day0 + 2 * h4, 0, 999, 1, 0]   # an older candle never widens this one
        self.assertIsNone(fts.current_candle_range(ftd.CRYPTO, charts, "4h", now, stale))

    def test_short_fib_distance_is_up_to_the_zone_bottom(self):
        self.assertAlmostEqual(fts.fib_distance(-1, self.zone, 99.0), 1.0)
        self.assertIsNone(fts.fib_distance(-1, self.zone, 111.0))

    def test_band_is_zero_to_three_quarters(self):
        self.assertTrue(fts.in_band(0.75))
        self.assertEqual(fts.FIB_TL_MAX_DISTANCE_PCT, 0.75)
        self.assertTrue(fts.in_band(0.0))
        self.assertFalse(fts.in_band(-0.4))         # through the line before the close: a break, not a BUY
        self.assertFalse(fts.in_band(0.76))
        self.assertFalse(fts.in_band(1.2))
        self.assertFalse(fts.in_band(None))

    def test_1w_and_1m_band_is_three_percent(self):
        # lakky (2026-10-21): time to get ready on the big timeframes, crypto and NSE
        for tf in ("1w", "1M"):
            self.assertTrue(fts.in_band(2.99, tf))
            self.assertTrue(fts.in_band(3.0, tf))
            self.assertFalse(fts.in_band(3.01, tf))
            self.assertFalse(fts.in_band(-0.1, tf))
            self.assertAlmostEqual(ftb.band_for(tf), 0.03)
        for tf in ("4h", "1d", None):
            self.assertFalse(fts.in_band(0.76, tf))
        self.assertAlmostEqual(ftb.band_for("1d"), 0.0075)
        with mock.patch.object(ftb, "EARLY_BAND", False):
            self.assertAlmostEqual(ftb.band_for("1w"), 0.0075)

    def test_line_distance_is_on_the_approach_side(self):
        self.assertAlmostEqual(fts.line_distance(SUPPORT, 100.0, 101.0), 1.0)
        self.assertAlmostEqual(fts.line_distance(RESISTANCE, 100.0, 99.0), 1.0)


class CurrentPriceTests(unittest.TestCase):
    def test_every_timeframe_uses_the_freshest_candle(self):
        charts = {"4h": [[100, 0, 0, 0, 10.0], [200, 0, 0, 0, 11.0]],
                  "1d": [[50, 0, 0, 0, 9.0]],            # a lagging daily candle
                  "1M": [[10, 0, 0, 0, 8.0]]}
        self.assertEqual(fts.current_price(charts), 11.0)


class AlertTextTests(unittest.TestCase):
    def test_every_alert_names_its_timeframe_and_market(self):
        z = {**zones_by_number(1, 90, 110)[2], "d": 1, "base": 90, "top": 110, "distance": 0.8}
        z["plan"] = ftt.fib_plan(1, z)
        text = fts.format_fib_alert(ftd.NSE, "RELIANCE.NS", "4h", 100.0, z)
        self.assertIn("· **4H NSE**", text)
        self.assertIn("RELIANCE · FIB L3 · BUY", text)
        self.assertNotIn("Zone", text)                                   # edges stay in the record
        self.assertEqual(len(text.splitlines()), 3)
        self.assertIn(f"Entry {fts.price_text(z['high'])} · SL", text)           # a long buys the top
        short = {**zones_by_number(-1, 110, 90)[1], "d": -1, "base": 110, "top": 90, "distance": 0.5}
        short["plan"] = ftt.fib_plan(-1, short)
        self.assertIn(f"Entry {fts.price_text(short['low'])} · SL",
                      fts.format_fib_alert(ftd.CRYPTO, "BTCUSD", "1d", 95.0, short))   # a short sells the bottom
        self.assertIn("0.80% away", text)
        self.assertNotIn("(L3) ·", text)                                 # the title already names it
        tp = z["plan"]["entry"] + (z["plan"]["entry"] - z["plan"]["sl"])
        self.assertIn(f"· TP {fts.price_text(tp)} (1R)", text)
        t = {"kind": SUPPORT, "level": 100.0, "distance": 1.2, "from": (90, "2026-08-06 00:00"), "to": (95, "2026-09-16 00:00"),
             "plan": ftt.trendline_plan(True, 100.0, "1d")}
        text = fts.format_touch_alert(ftd.CRYPTO, "BTCUSD", "1d", 101.2, t)
        self.assertIn("· **1D Crypto**", text)
        self.assertIn("SL 98.50 (1.50%) · TP 101.50 (1R)", text)
        self.assertIn("**BTC · S TL · BUY**", text)
        self.assertIn("Price 101.20 · 1.20% away", text)
        self.assertEqual(len(text.splitlines()), 3)                      # line points stay in the record
        self.assertNotIn("Line ", text)

    def test_prices_read_like_a_chart(self):
        cases = {1967.699951: "1967.70", 54.86: "54.86", 0.08709: "0.08709",
                 0.000915: "0.000915", 115.0: "115.00", 0.084943: "0.084943"}
        for value, text in cases.items():
            self.assertEqual(fts.price_text(value), text)
        self.assertEqual(fts.stamp_text("2026-08-10 00:00"), "10 Aug")
        self.assertEqual(fts.stamp_text("2026-07-08 13:15"), "8 Jul 13:15")

    def test_fib_levels_run_l1_to_l4_in_the_order_price_reaches_them(self):
        # lakky's BNB 1D chart: 717.73 / 687.66 weaker, 660.33 / 630.26 stronger
        buy = fts.fib_levels(1, 545.0, 815.0)
        self.assertEqual([round(buy[k], 2) for k in ("L1", "L2", "L3", "L4")], [723.2, 693.5, 666.5, 636.8])
        z = zones_by_number(1, 545.0, 815.0)[2]
        self.assertAlmostEqual(buy["L3"], z["entry"])                     # the bot's entry is L3
        sell = fts.fib_levels(-1, 12.286, 2.314)                          # UNI 1W, Oct 7
        self.assertEqual([round(sell[k], 3) for k in ("L1", "L2", "L3", "L4")], [5.704, 6.801, 7.799, 8.896])
        self.assertAlmostEqual(sell["L3"], zones_by_number(-1, 12.286, 2.314)[2]["entry"])

    def test_zone_names_follow_the_chart(self):
        self.assertEqual([fts.zone_name(1, 1), fts.zone_name(1, 2)], ["UPPER", "LOWER"])
        self.assertEqual([fts.zone_name(-1, 1), fts.zone_name(-1, 2)], ["LOWER", "UPPER"])
        for d, base, top in ((1, 90, 110), (-1, 110, 90)):
            z = zones_by_number(d, base, top)
            upper = 1 if fts.zone_name(d, 1) == "UPPER" else 2
            self.assertGreater(z[upper]["low"], z[3 - upper]["high"])     # "UPPER" really is higher

    def test_broken_line_wording(self):
        b = {"kind": RESISTANCE, "level": 100.0, "close": 101.0, "time": "2026-10-08 09:15",
             "from": (90, "2026-07-08 13:15"), "to": (95, "2026-08-03 00:00")}
        text = fts.format_break_alert(ftd.CRYPTO, "ETHUSD", "4h", b)
        self.assertIn("**ETH · R TL BROKEN**", text)
        self.assertEqual(text.splitlines()[1], "Close 101.00 above line 100.00")
        self.assertEqual(len(text.splitlines()), 2)


def rising_lows_then_break():
    """Two swing lows at 100 and 110, higher prices between, then a close under the line."""
    lows = [130.0] * 60
    lows[10] = 100.0
    lows[35] = 110.0
    highs = [v + 5 for v in lows]
    closes = [v + 2 for v in lows]
    return highs, lows, closes


class TrendlineTests(unittest.TestCase):
    def test_two_rising_swing_lows_make_a_support_line(self):
        highs, lows, closes = rising_lows_then_break()
        lines = [l for l in build_trendlines(highs, lows, closes, 10, 6) if l.kind == SUPPORT]
        self.assertEqual([(l.x1, l.y1, l.x2, l.y2) for l in lines], [(10, 100.0, 35, 110.0)])
        self.assertTrue(lines[0].alive)
        self.assertEqual(lines[0].created, 45)

    def test_a_close_through_ends_the_line(self):
        highs, lows, closes = rising_lows_then_break()
        closes[50] = 100.0            # line is at 116 by bar 50
        line = [l for l in build_trendlines(highs, lows, closes, 10, 6) if l.kind == SUPPORT][0]
        self.assertEqual(line.broken_at, 50)
        self.assertTrue(line.live_during(50))       # still on the chart while bar 50 forms
        self.assertFalse(line.live_during(51))
        self.assertFalse(line.live_during(45))      # drawn at bar 45's close

    def test_a_close_before_the_line_is_drawn_ends_it(self):
        # v12.7.9 (Lakky, DABUR 1D): a close through between the swing (35) and the
        # confirm bar (45) used to go unchecked, so the line was drawn alive and kept going
        highs, lows, closes = rising_lows_then_break()
        closes[40] = 90.0
        line = [l for l in build_trendlines(highs, lows, closes, 10, 6) if l.kind == SUPPORT][0]
        self.assertEqual(line.broken_at, 40)
        self.assertFalse(any(line.live_during(b) for b in range(60)))   # never alertable
        old = [l for l in build_trendlines(highs, lows, closes, 10, 6, check_confirm_window=False)
               if l.kind == SUPPORT][0]
        self.assertTrue(old.alive)                                      # the old rule, research only

    def test_no_broken_alert_for_a_line_broken_before_it_was_drawn(self):
        highs, lows, closes = rising_lows_then_break()
        closes[44] = 90.0             # the bar before the confirm bar
        candles = [[i * 86400, c, h, l, c] for i, (h, l, c) in enumerate(zip(highs[:46], lows[:46], closes[:46]))]
        with mock.patch.object(fts.fib_engine, "run", return_value=([{"d": 1, "O": 0.0, "E": 0.0, "Ot": 0, "Et": 0}] * 46, [])):
            got = fts.analyse(ftd.NSE, "X.NS", "1d", candles, 10**10, price=130.0)
        self.assertEqual((got["touch"], got["break"]), ([], []))

    def test_falling_swing_highs_make_a_resistance_line(self):
        highs = [100.0] * 60
        highs[10], highs[35] = 150.0, 140.0
        lows = [v - 5 for v in highs]
        lines = build_trendlines(highs, lows, [v - 2 for v in highs], 10, 6)
        self.assertEqual([(l.kind, l.y1, l.y2) for l in lines], [(RESISTANCE, 150.0, 140.0)])

    def test_history_keeps_lines_pushed_out_by_newer_ones(self):
        lows = [200.0] * 200
        for k, i in enumerate(range(10, 190, 12)):
            lows[i] = 100.0 + k       # rising swing lows: a new support line on each
        highs = [v + 5 for v in lows]
        closes = [v + 50 for v in lows]
        kept = build_trendlines(highs, lows, closes, 5, 3)
        everything = build_trendlines(highs, lows, closes, 5, 3, history=True)
        self.assertEqual(len([l for l in kept if l.kind == SUPPORT]), 3)
        self.assertGreater(len(everything), len(kept))
        self.assertTrue(all(l.trimmed_at is not None for l in everything if l not in kept))


class CandleTests(unittest.TestCase):
    def test_monthly_candles_group_by_calendar_month(self):
        day = lambda y, m, d: int(datetime(y, m, d, tzinfo=timezone.utc).timestamp())
        daily = [[day(2026, 8, 30), 1, 5, 1, 2], [day(2026, 8, 31), 2, 6, 0.5, 3], [day(2026, 9, 1), 3, 4, 2, 3.5]]
        months = ftd.monthly_from_daily(daily)
        self.assertEqual(months[0], [day(2026, 8, 1), 1, 6, 0.5, 3])
        self.assertEqual(months[1], [day(2026, 9, 1), 3, 4, 2, 3.5])

    def test_the_current_month_is_still_forming(self):
        sept = int(datetime(2026, 9, 1, tzinfo=timezone.utc).timestamp())
        self.assertFalse(ftd.candle_is_closed(ftd.CRYPTO, sept, "1M", datetime(2026, 9, 29, tzinfo=timezone.utc).timestamp()))
        self.assertTrue(ftd.candle_is_closed(ftd.CRYPTO, sept, "1M", datetime(2026, 10, 1, tzinfo=timezone.utc).timestamp()))

    def test_nse_candles_close_with_the_session(self):
        at = lambda h, m: datetime(2026, 9, 29, h, m, tzinfo=ftd.IST).timestamp()
        # the 13:15 4h candle ends at the 15:30 close, not 17:15
        self.assertTrue(ftd.candle_is_closed(ftd.NSE, int(at(13, 15)), "4h", at(15, 31)))
        self.assertFalse(ftd.candle_is_closed(ftd.NSE, int(at(13, 15)), "4h", at(15, 0)))
        self.assertFalse(ftd.candle_is_closed(ftd.NSE, int(at(0, 0)), "1d", at(14, 0)))


class NseDailyGapTests(unittest.TestCase):
    """GLENMARK 1D (Lakky, 2026-10-10): Yahoo's daily rows left out Oct 8 during the Oct 9 session."""

    @staticmethod
    def at(d, h=0, m=0):
        return int(datetime(2026, 10, d, h, m, tzinfo=ftd.IST).timestamp())

    def test_a_missing_session_is_built_from_1h(self):
        daily = [[self.at(7), 2314.9, 2326.8, 2274.4, 2282.3], [self.at(9), 2207.0, 2293.0, 2203.0, 2258.9]]
        hourly = [[self.at(7, 15, 15), 2280, 2283, 2279, 2282.3],
                  [self.at(8, 9, 15), 2280.0, 2284.0, 2250.0, 2255.0],
                  [self.at(8, 14, 15), 2255.0, 2260.0, 2181.2, 2190.0],
                  [self.at(8, 15, 15), 2190.0, 2195.0, 2185.0, 2192.2],
                  [self.at(9, 9, 15), 2207.0, 2260.0, 2203.0, 2258.9]]
        got = ftd.fill_daily_gaps(daily, hourly)
        self.assertEqual(got[0], daily[0])
        self.assertEqual(got[1], [self.at(8), 2280.0, 2284.0, 2181.2, 2192.2])
        self.assertEqual(got[2], daily[1])

    def test_rows_yahoo_has_are_left_alone(self):
        daily = [[self.at(8), 1, 2, 0.5, 1.5]]
        self.assertEqual(ftd.fill_daily_gaps(daily, [[self.at(8, 9, 15), 9, 9, 9, 9]]), daily)

    def test_the_gap_is_what_kept_the_line_alive(self):
        highs, lows, closes = rising_lows_then_break()
        closes[50] = 100.0                                  # the line is at 116 by bar 50
        full = [[i * 86400, c, h, l, c] for i, (h, l, c) in enumerate(zip(highs, lows, closes))]
        gap = full[:50] + full[51:]
        alive = lambda candles: [l for l in build_trendlines([c[2] for c in candles], [c[3] for c in candles],
                                                             [c[4] for c in candles], 10, 6) if l.kind == SUPPORT][0].alive
        self.assertTrue(alive(gap))
        self.assertFalse(alive(full))


class SimulateTests(unittest.TestCase):
    plan = {"side": "long", "entry": 100.0, "sl": 99.0}

    def run_bars(self, *bars, tf="30m"):
        candles = [[1000 + 300 * (k + 1), 0, h, l, 0] for k, (h, l) in enumerate(bars)]
        return ftt.simulate(self.plan, ftd.CRYPTO, tf, 1000, candles)

    def test_fill_then_two_r(self):
        r = self.run_bars((101, 99.9), (101.5, 100.2), (102.1, 101))
        self.assertEqual((r["outcome"], r["r1"], r["r2"]), ("2R", True, True))

    def test_sl_before_1r(self):
        self.assertEqual(self.run_bars((101, 99.9), (100.5, 98.9))["outcome"], "SL")

    def test_one_r_then_falling_back_is_1r_closed_at_breakeven(self):
        r = self.run_bars((100.5, 99.9), (101.2, 100.2), (100.5, 98.8))
        self.assertEqual((r["outcome"], r["r1"], r["be"], r["sl"]), ("1R", True, True, False))

    def test_half_r_then_back_is_breakeven_not_sl(self):
        # +0.5R (100.5) trades, then price falls through the old stop: out at BE
        r = self.run_bars((100.2, 99.9), (100.6, 100.2), (100.3, 98.5))
        self.assertEqual((r["outcome"], r["half"], r["be"], r["sl"]), ("BE", True, True, False))
        be = ftt.break_even_stop(self.plan, ftd.CRYPTO)
        self.assertAlmostEqual(be, 100 * (1 + ftt.BREAK_EVEN_PCT[ftd.CRYPTO] / 100))
        self.assertGreater(be, 100)          # clears the round trip, not bare entry

    def test_breakeven_moves_from_the_candle_after_half_r(self):
        # the candle that reaches +0.5R also dips under entry: order unknown, stop still the SL
        r = self.run_bars((100.2, 99.9), (100.6, 99.95))
        self.assertEqual(r["outcome"], "open")
        self.assertTrue(r["half"])
        self.assertEqual(self.run_bars((100.2, 99.9), (100.6, 99.95), (100.3, 100.05))["outcome"], "BE")

    def test_tight_stop_keeps_its_stop_when_breakeven_is_past_half_r(self):
        plan = {"side": "short", "entry": 100.0, "sl": 100.15}   # +0.5R = 99.925, BE stop 99.887
        candles = [[1300, 0, 100.05, 99.95, 0], [1600, 0, 99.95, 99.92, 0], [1900, 0, 100.0, 99.95, 0],
                   [2200, 0, 100.2, 99.95, 0]]
        r = ftt.simulate(plan, ftd.CRYPTO, "30m", 1000, candles)
        self.assertEqual((r["outcome"], r["half"], r["sl"]), ("SL", True, True))

    def test_short_breakeven(self):
        plan = {"side": "short", "entry": 100.0, "sl": 101.0}
        candles = [[1300, 0, 100.1, 99.9, 0], [1600, 0, 99.8, 99.4, 0], [1900, 0, 101.5, 99.7, 0]]
        r = ftt.simulate(plan, ftd.CRYPTO, "30m", 1000, candles)
        self.assertEqual((r["outcome"], r["be"]), ("BE", True))

    def test_a_candle_with_both_is_the_stop(self):
        r = self.run_bars((100.5, 99.9), (102.5, 98.5))
        self.assertEqual((r["outcome"], r["ambiguous"]), ("SL", True))

    def test_no_fill_after_the_wait(self):
        bars = [(102, 101)] * 31      # 5 x 30m = 30 five-minute candles
        self.assertEqual(self.run_bars(*bars)["outcome"], "no fill")
        self.assertEqual(self.run_bars(*bars[:30])["outcome"], "open")

    def test_nse_holds_count_trading_candles_not_the_night(self):
        # 20 x 30m hold = 120 five-minute candles, however many hours apart they are
        plan = {"side": "long", "entry": 100.0, "sl": 99.0}
        candles = [[1000 + 86400 * k, 0, 100.4, 99.5 if k == 1 else 100.3, 0] for k in range(1, 100)]
        self.assertEqual(ftt.simulate(plan, ftd.NSE, "30m", 1000, candles)["outcome"], "open")
        candles += [[1000 + 86400 * k, 0, 100.4, 100.3, 0] for k in range(100, 130)]
        self.assertEqual(ftt.simulate(plan, ftd.NSE, "30m", 1000, candles)["outcome"], "timeout")

    def test_candles_up_to_the_alert_are_ignored(self):
        candles = [[1000, 0, 101, 99.5, 0], [1300, 0, 101, 100.5, 0]]
        self.assertFalse(ftt.simulate(self.plan, ftd.CRYPTO, "30m", 1000, candles)["filled"])

    def test_summary_counts_and_costs(self):
        trades = [
            {"market": ftd.CRYPTO, "kind": "fib", "tf": "4h", "plan": self.plan,
             "result": {"outcome": o, "filled": True, "r1": o in ("1R", "2R"), "r2": o == "2R", "sl": o == "SL"}}
            for o in ("SL", "1R", "2R", "2R")
        ]
        row = ftt.summarise(trades)[0]
        self.assertEqual((row["SL"], row["1R"], row["2R"]), (1, 1, 2))
        self.assertAlmostEqual(row["win_1r"], 0.75)
        self.assertAlmostEqual(row["win_2r"], 2 / 3)
        cost = ftt.COST_PCT[ftd.CRYPTO]                    # % cost on a 1% risk = R
        self.assertAlmostEqual(row["net_r_1r"], (1 + 1 + 1 + ftt.stop_r(self.plan)) / 4 - cost)
        self.assertLess(ftt.stop_r(self.plan), -1)          # a stop pays its slip

    def test_summary_books_breakeven_at_its_offset_and_leaves_it_out_of_win_rate(self):
        be = {"outcome": "BE", "filled": True, "r1": False, "r2": False, "sl": False, "be": True}
        one_r_then_be = {"outcome": "1R", "filled": True, "r1": True, "r2": False, "sl": False, "be": True}
        sl = {"outcome": "SL", "filled": True, "r1": False, "r2": False, "sl": True, "be": False}
        trades = [{"market": ftd.CRYPTO, "kind": "fib", "tf": "4h", "plan": self.plan, "result": r}
                  for r in (be, one_r_then_be, sl)]
        row = ftt.summarise(trades)[0]
        be_r = ftt.break_even_r(self.plan, ftd.CRYPTO)
        # 1% risk: the offset in R, less the stop's slip
        self.assertLess(be_r, ftt.BREAK_EVEN_PCT[ftd.CRYPTO])
        self.assertGreater(be_r, ftt.BREAK_EVEN_PCT[ftd.CRYPTO] - 0.06)
        self.assertEqual((row["SL"], row["BE"], row["1R"]), (1, 1, 1))
        self.assertAlmostEqual(row["win_1r"], 0.5)
        cost, sl_r = ftt.COST_PCT[ftd.CRYPTO], ftt.stop_r(self.plan)
        self.assertAlmostEqual(row["net_r_1r"], (be_r + 1 + sl_r) / 3 - cost)
        self.assertAlmostEqual(row["net_r_2r"], (be_r + be_r + sl_r) / 3 - cost)


class ReplayTests(unittest.TestCase):
    def test_a_support_line_alerts_once_and_scores(self):
        # 4h bars; swing lows 100 (bar 10) and 110 (bar 35) -> support rising 0.4 a bar.
        highs, lows, closes = rising_lows_then_break()
        n = len(lows)
        t0 = int(datetime(2026, 1, 1, 12, tzinfo=ftd.IST).timestamp())
        base = [[t0 + i * 14400, closes[i], highs[i], lows[i], closes[i]] for i in range(n)]
        # line at bar 50 is 116: price dips to it, then rallies
        base[50][3] = 116.5
        evalc = []
        for i, b in enumerate(base):
            for k in range(4):        # 1h evaluation candles
                evalc.append([b[0] + k * 3600, b[1], b[2], b[3], b[4]])
        now = base[-1][0] + 10 * 14400
        out = ftb.replay(ftd.NSE, "X.NS", "4h", base, evalc, now)
        touches = [t for t in out if t["kind"] == "trendline"]
        self.assertTrue(touches)
        self.assertEqual(len({t["alert_ts"] // 14400 for t in touches}), len(touches))   # one per band entry
        self.assertTrue(all(t["plan"]["side"] == "long" for t in touches))


class OnceOnlyTests(unittest.TestCase):
    def fib(self, key="fib|X|4h|1|0|110|2"):
        return {"key": key, "d": 1, "zone": 2, "low": 100, "high": 101, "entry": 100.8, "sl": 100.7,
                "base": 90, "top": 110, "distance": 0.4, "plan": {"side": "long", "entry": 100.8, "sl": 100.7}}

    def touch(self, key="tl|X|4h|0|1|2"):
        return {"key": key, "kind": SUPPORT, "level": 100.0, "distance": 0.1, "from": (90, "2026-08-06 00:00"), "to": (95, "2026-09-16 00:00"),
                "plan": {"side": "long", "entry": 100.0, "sl": 99.0}}

    def analysis(self, fib=(), touch=()):
        return {"fib": list(fib), "touch": list(touch), "break": [], "price": 100.5}

    def plan(self, state, analysis, now):
        return fts.plan_alerts(state, ftd.CRYPTO, "X", "4h", analysis, now)

    def test_a_fib_zone_alerts_once(self):
        state = {}
        first = self.plan(state, self.analysis(fib=[self.fib()]), 0)
        self.assertEqual(len(first), 1)
        fts.mark_sent(state, first[0][1], 0)
        self.assertEqual(self.plan(state, self.analysis(fib=[self.fib()]), 10**6), [])

    def test_fib_and_trendline_go_to_different_channels(self):
        planned = self.plan({}, self.analysis(fib=[self.fib()], touch=[self.touch()]), 0)
        self.assertEqual(sorted(c for c, *_ in planned), ["fib", "trendline"])

    def test_alerts_carry_a_record_to_score(self):
        (_, _, _, record), = self.plan({}, self.analysis(fib=[self.fib()]), 0)
        self.assertEqual((record["kind"], record["tf"], record["plan"]["sl"]), ("fib", "4h", 100.7))
        t = self.touch()
        (_, _, _, record), = self.plan({}, self.analysis(touch=[t]), 0)
        self.assertEqual((record["from"], record["to"]), (list(t["from"]), list(t["to"])))   # off Discord, kept here

    def test_a_touch_rearms_only_after_leaving_the_band_and_a_candle(self):
        state = {}
        (_, key, _, _), = self.plan(state, self.analysis(touch=[self.touch()]), 0)
        fts.mark_sent(state, key, 0)
        self.assertEqual(self.plan(state, self.analysis(touch=[self.touch()]), 20000), [])
        self.plan(state, self.analysis(), 100)
        self.assertEqual(self.plan(state, self.analysis(touch=[self.touch()]), 200), [])
        self.plan(state, self.analysis(), 20000)
        self.assertEqual(len(self.plan(state, self.analysis(touch=[self.touch()]), 20001)), 1)


    def test_a_touch_whose_candle_already_reached_the_line_does_not_alert(self):
        # lakky 2026-10-12: the fib rule on trendlines too - and it never re-arms the band
        self.assertTrue(fts.line_already_touched(SUPPORT, 100.0, (99.8, 101.0)))
        self.assertFalse(fts.line_already_touched(SUPPORT, 100.0, (100.1, 101.0)))
        self.assertTrue(fts.line_already_touched(RESISTANCE, 100.0, (99.0, 100.2)))
        self.assertFalse(fts.line_already_touched(SUPPORT, 100.0, None))
        state = {}
        self.assertEqual(self.plan(state, self.analysis(touch=[{**self.touch(), "touched": True}]), 0), [])
        self.assertEqual(state, {})
        (_, key, _, _), = self.plan(state, self.analysis(touch=[self.touch()]), 100)
        fts.mark_sent(state, key, 100)
        self.plan(state, self.analysis(touch=[{**self.touch(), "touched": True}]), 30000)
        self.assertTrue(state[key]["in_band"])                            # still consumed
        self.assertEqual(self.plan(state, self.analysis(touch=[self.touch()]), 60000), [])

class LateBreakTests(unittest.TestCase):
    """A BROKEN alert goes out on the first passes after the breaking candle closes, never days later."""

    def brk(self, closed_at):
        return {"key": "tlbreak|X|1M|0|1|2", "kind": SUPPORT, "level": 4069.45, "close": 3875.3,
                "time": "2026-09-01 00:00", "from": (1642, "2026-08-06 00:00"), "to": (3701, "2026-09-16 00:00"), "closed_at": closed_at}

    def plan(self, closed_at, last_scan):
        analysis = {"fib": [], "touch": [], "break": [self.brk(closed_at)], "price": 3842.2}
        return fts.plan_alerts({}, ftd.NSE, "PFIZER.NS", "1M", analysis, 0, last_scan)

    def test_a_break_seen_on_the_first_pass_after_the_close_alerts(self):
        sept_close = datetime(2026, 10, 1, tzinfo=ftd.IST).timestamp()
        last_session = datetime(2026, 9, 30, 15, 20, tzinfo=ftd.IST).timestamp()
        self.assertEqual(len(self.plan(sept_close, last_session)), 1)

    def test_a_break_first_seen_sessions_later_is_dropped(self):
        # PFIZER, 2026-10-05: September's close broke the 1M line, but it posted on Oct 5
        # although passes had run on Oct 1 - other 1M breaks went out then.
        sept_close = datetime(2026, 10, 1, tzinfo=ftd.IST).timestamp()
        oct5_pass = datetime(2026, 10, 5, 15, 0, tzinfo=ftd.IST).timestamp()
        self.assertEqual(self.plan(sept_close, oct5_pass), [])

    def test_a_short_data_gap_can_still_catch_up(self):
        close = 1_000_000
        self.assertEqual(len(self.plan(close, close + fts.BREAK_GRACE_SECONDS - 60)), 1)

    def test_no_last_scan_yet_keeps_the_old_behaviour(self):
        self.assertEqual(len(self.plan(0, None)), 1)

    def test_break_carries_when_its_candle_closed(self):
        sept = int(datetime(2026, 9, 1, tzinfo=ftd.IST).timestamp())
        self.assertEqual(ftd.candle_close_ts(ftd.NSE, sept, "1M"), datetime(2026, 10, 1, tzinfo=ftd.IST).timestamp())
        self.assertEqual(ftd.candle_close_ts(ftd.CRYPTO, 0, "4h"), 4 * 3600)


class SeedingTests(unittest.TestCase):
    """A channel's first pass under a rule, per market, seeds silently; before a webhook nothing is recorded."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sent, self.status = [], []
        self.fibs = [OnceOnlyTests().fib("fib|X|4h|1|0|110|2")]
        self.touches = [OnceOnlyTests().touch("tl|X|4h|0|1|2")]
        tmp = pathlib.Path(self.tmp.name)
        analysis = lambda: {"4h": {"fib": list(self.fibs), "touch": list(self.touches), "break": [], "price": 100.5}}
        patches = [
            mock.patch.object(fts, "STATE_FILE", tmp / "state.json"),
            mock.patch.object(fts, "RECORDS_FILE", tmp / "records.jsonl"),
            mock.patch.object(fts, "scan_crypto", lambda tfs, now, since=None: [("X", analysis(), None)]),
            mock.patch.object(fts, "nse_session_open", lambda now: False),
            mock.patch.object(fts.scanner, "in_alert_window", lambda: True),
            mock.patch.object(fts.scanner, "send_discord_message",
                              lambda message, webhook_env_name, webhook_config_value: self.sent.append(webhook_env_name) or True),
            mock.patch.object(fts.scanner, "send_status_message", self.status.append),
            mock.patch("fib_trendline_daily_report.maybe_send", lambda state, now: None),
            mock.patch.dict(os.environ, {fts.FIB_ENV: "https://example.invalid/fib", fts.TL_ENV: ""}),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_seeds_each_channel_only_once_its_webhook_exists(self):
        fts.run_once()
        self.assertEqual(self.sent, [])                                  # fib seeded, not posted
        self.assertEqual(len(self.status), 1)
        self.assertNotIn(self.touches[0]["key"], fts.load_state())      # no webhook: nothing recorded

        self.fibs.append(OnceOnlyTests().fib("fib|X|4h|1|0|120|1"))     # a new fib zone
        fts.run_once()
        self.assertEqual(self.sent, [fts.webhook_env("fib", fts.CRYPTO)])
        self.assertEqual(len(fts.RECORDS_FILE.read_text().splitlines()), 1)   # recorded for the daily report

        os.environ[fts.TL_ENV] = "https://example.invalid/tl"           # trendline webhook added later
        fts.run_once()
        self.assertEqual(self.sent, [fts.webhook_env("fib", fts.CRYPTO)])                      # seeded, still no burst
        self.assertIn(self.touches[0]["key"], fts.load_state())
        self.assertEqual(len(self.status), 2)

    def test_each_awake_pass_records_when_its_market_was_scanned(self):
        fts.run_once()
        self.assertIn(fts.CRYPTO, fts.load_state()[fts.LAST_SCAN_KEY])
        self.assertNotIn(fts.NSE, fts.load_state()[fts.LAST_SCAN_KEY])   # NSE closed: not scanned

    def test_a_failing_daily_report_cannot_lose_the_alerts_it_follows(self):
        fts.run_once()                                                   # seed
        self.fibs.append(OnceOnlyTests().fib("fib|X|4h|1|0|130|1"))
        with mock.patch("fib_trendline_daily_report.maybe_send", side_effect=RuntimeError("boom")):
            fts.run_once()                                               # must not raise
        self.assertIn("fib|X|4h|1|0|130|1", fts.load_state())             # the sent alert is saved
        fts.run_once()
        self.assertEqual(self.sent, [fts.webhook_env("fib", fts.CRYPTO)])                       # and never sent twice

    def test_a_new_rule_version_reseeds(self):
        fts.run_once()
        state = fts.load_state()
        self.assertIn(f"fib:crypto:{fts.SEED_VERSION}", state[fts.SEEDED_KEY])


class DailyReportTests(unittest.TestCase):
    def setUp(self):
        import fib_trendline_daily_report as report

        self.report = report
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        tmp = pathlib.Path(self.tmp.name)
        for p in (mock.patch.object(report, "RECORDS_FILE", tmp / "records.jsonl"),
                  mock.patch.object(report, "RESULTS_FILE", tmp / "results.json"),
                  mock.patch("fib_level_whatif.LEVEL_RESULTS_FILE", tmp / "levels.json")):
            p.start()
            self.addCleanup(p.stop)
        self.sent_ts = int(datetime(2026, 9, 29, 10, 0, tzinfo=ftd.IST).timestamp())
        record = {"id": "a", "market": ftd.CRYPTO, "symbol": "BTCUSD", "tf": "30m", "kind": "fib", "zone": 2,
                  "sent_ts": self.sent_ts, "plan": {"side": "long", "entry": 100.0, "sl": 99.0}}
        report.RECORDS_FILE.write_text(__import__("json").dumps(record) + "\n")
        self.candles = [[self.sent_ts + 300, 0, 100.5, 99.9, 0], [self.sent_ts + 600, 0, 102.2, 100.1, 0]]

    def test_scores_yesterdays_alerts_and_keeps_final_results(self):
        with mock.patch.object(self.report, "eval_candles", lambda *a: self.candles) as _:
            text = self.report.run(datetime(2026, 9, 29).date(), self.sent_ts + 86400)
        self.assertIn("FIB BACKTEST · 29 SEP 2026", text)
        self.assertIn("Alerts 1 · Entries 1\n+2R 1\nWin rate 100.0%", text)
        self.assertIn("30m CRYPTO - Alerts 1 | Entries 1 | +2R 1 | 100.0%", text)
        self.assertIn("10:00 - Alerts 1 | Entries 1 | +2R 1 | 100.0%", text)
        self.assertIn("Lower zone - Alerts 1", text)     # zone 2 on a long, named as the alert names it
        self.assertNotIn("TRENDLINE", text)
        self.assertTrue(self.report.load_results()["a"]["resolved"])
        with mock.patch.object(self.report, "eval_candles", side_effect=AssertionError("re-scored")):
            self.report.run(datetime(2026, 9, 29).date(), self.sent_ts + 2 * 86400)

    def test_results_scored_before_breakeven_are_scored_once_more(self):
        old = {"a": {"outcome": "SL", "filled": True, "resolved": True, "r1": False, "r2": False, "sl": True}}
        # +0.5R (100.5) trades, then price falls through the stop: BE under the new rule
        candles = [[self.sent_ts + 300, 0, 100.2, 99.9, 0], [self.sent_ts + 600, 0, 100.6, 100.2, 0],
                   [self.sent_ts + 900, 0, 100.3, 98.5, 0]]
        records = self.report.load_records()
        with mock.patch.object(self.report, "eval_candles", lambda *a: candles):
            results = self.report.score(records, dict(old), self.sent_ts + 86400)
        self.assertEqual(results["a"]["outcome"], "BE")
        with mock.patch.object(self.report, "eval_candles", side_effect=AssertionError("re-scored")):
            self.report.score(records, results, self.sent_ts + 2 * 86400)

    def test_an_alert_sent_already_through_its_stop_is_no_fill_not_a_loss(self):
        records = self.report.load_records()
        records[0]["price"] = 98.5          # long, SL 99.0: already stopped when sent
        old = {"a": {"outcome": "SL", "filled": True, "resolved": True, "r1": False, "r2": False,
                     "sl": True, "be": False}}
        with mock.patch.object(self.report, "eval_candles", side_effect=AssertionError("scored")):
            results = self.report.score(records, dict(old), self.sent_ts + 86400)
        self.assertEqual(results["a"]["outcome"], "no fill")
        self.assertFalse(results["a"]["filled"])

    def test_posts_once_a_day_after_eight(self):
        state = {}
        calls = []
        at = lambda h: datetime(2026, 9, 30, h, 0, tzinfo=ftd.IST).timestamp()
        with mock.patch.object(self.report, "run", lambda day, now, send, **kw: calls.append(day)), \
                mock.patch.dict(os.environ, {self.report.WEBHOOK_ENV: "https://example.invalid/bt"}):
            self.report.maybe_send(state, at(7))
            self.report.maybe_send(state, at(9))
            self.report.maybe_send(state, at(12))
        self.assertEqual(calls, [datetime(2026, 9, 29).date()])

    def test_a_failed_second_card_does_not_repost_the_first(self):
        state = {}
        posted = []
        fail = {"on": True}

        def fake_send(card):
            if card == "card2" and fail["on"]:
                raise RuntimeError("discord down")
            posted.append(card)

        at = lambda h: datetime(2026, 9, 30, h, 0, tzinfo=ftd.IST).timestamp()
        with mock.patch.object(self.report, "load_records", return_value=[{"x": 1}]), \
                mock.patch.object(self.report, "score", return_value={}), \
                mock.patch.object(self.report, "save_results"), \
                mock.patch.object(self.report, "build_report", return_value=["card1", "card2"]), \
                mock.patch.object(self.report, "send_card", side_effect=fake_send), \
                mock.patch.dict(os.environ, {self.report.WEBHOOK_ENV: "https://example.invalid/bt"}):
            self.report.maybe_send(state, at(9))
            fail["on"] = False
            self.report.maybe_send(state, at(10))
            self.report.maybe_send(state, at(11))
        self.assertEqual(posted, ["card1", "card2"])
        self.assertEqual(state[self.report.REPORT_KEY], "2026-09-30")


if __name__ == "__main__":
    unittest.main()


class FailedSendBackoffTests(unittest.TestCase):
    """A failed Discord send must back off, yet still alert once Discord is back."""

    def run_pass(self, state, sent_ok, now):
        analysis = {"price": 100.0, "fib": [], "touch": [], "break": [
            {"key": "brk|X|4h|1", "kind": SUPPORT}]}
        with mock.patch.object(fts, "load_state", return_value=state), \
             mock.patch.object(fts, "save_state"), \
             mock.patch.object(fts, "scan_crypto", return_value=[("X", {"4h": analysis}, None)]), \
             mock.patch.object(fts, "plan_alerts", wraps=fts.plan_alerts), \
             mock.patch.object(fts, "format_break_alert", return_value="msg"), \
             mock.patch.object(fts, "send", return_value=sent_ok) as send, \
             mock.patch.object(fts.scanner, "get_env_or_config", return_value="http://hook"), \
             mock.patch.object(fts.scanner, "in_alert_window", return_value=True), \
             mock.patch.object(fts.scanner, "send_status_message"), \
             mock.patch.object(fts.time, "time", return_value=now), \
             mock.patch.dict("sys.modules", {"fib_trendline_daily_report": mock.MagicMock()}):
            fts.run_once()
        return send.call_count

    def test_failure_backs_off_then_retries_and_never_suppresses(self):
        seeded = {f"{c}:{m}:{fts.SEED_VERSION}": 1 for c in ("fib", "trendline") for m in (fts.CRYPTO, fts.NSE)}
        state = {fts.SEEDED_KEY: seeded}
        t = 1_000_000.0
        self.assertEqual(self.run_pass(state, False, t), 1)
        self.assertNotIn("brk|X|4h|1", state)                     # still alertable
        self.assertEqual(self.run_pass(state, False, t + 60), 0)  # backed off
        later = t + fts.RETRY_BACKOFF_SECONDS + 1
        self.assertEqual(self.run_pass(state, True, later), 1)    # retried, delivered
        self.assertIn("brk|X|4h|1", state)
        self.assertEqual(self.run_pass(state, True, later + 60), 0)


class DailyReportFetchFailureTests(unittest.TestCase):
    def test_failed_download_keeps_the_alert_in_the_tally_as_open(self):
        import fib_trendline_daily_report as fdr
        record = {"id": "a", "market": fts.CRYPTO, "symbol": "X", "tf": "4h", "sent_ts": 1_000_000,
                  "plan": {"side": "long", "entry": 1.0, "sl": 0.9}}
        with mock.patch.object(fdr, "eval_candles", side_effect=RuntimeError("down")):
            results = fdr.score([record], {}, 2_000_000)
        self.assertEqual(results["a"]["outcome"], "open")
        self.assertFalse(results["a"]["resolved"])


class AtomicStateWriteTests(unittest.TestCase):
    def test_a_crash_mid_write_leaves_the_old_state_intact(self):
        import scanner
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "alert_state.json"
            with mock.patch.object(scanner, "STATE_FILE", path):
                scanner.save_state({"a": 1})
                with mock.patch.object(scanner.json, "dump", side_effect=RuntimeError("killed")):
                    with self.assertRaises(RuntimeError):
                        scanner.save_state({"a": 2})
                self.assertEqual(scanner.load_state(), {"a": 1})


class PerMarketWebhookTests(unittest.TestCase):
    def test_each_market_has_its_own_channel_and_falls_back_to_the_shared_one(self):
        self.assertEqual(fts.webhook_env("fib", fts.NSE), "DISCORD_FIB_NSE_WEBHOOK_URL")
        self.assertEqual(fts.webhook_env("trendline", fts.CRYPTO), "DISCORD_TRENDLINE_CRYPTO_WEBHOOK_URL")
        env = {fts.FIB_ENV: "https://example.invalid/shared", "DISCORD_FIB_NSE_WEBHOOK_URL": "https://example.invalid/nse"}
        with mock.patch.dict(os.environ, env, clear=False):
            os.environ.pop("DISCORD_FIB_CRYPTO_WEBHOOK_URL", None)
            self.assertEqual(fts.webhook_url("fib", fts.NSE), "https://example.invalid/nse")
            self.assertEqual(fts.webhook_url("fib", fts.CRYPTO), "https://example.invalid/shared")



class RetentionTests(unittest.TestCase):
    def test_weekly_and_monthly_keys_outlive_the_flat_retention(self):
        import fib_trendline_scanner as fts
        flat = fts.STATE_RETENTION_SECONDS
        self.assertEqual(fts.retention_seconds("fib|BTCUSD|4h|1|2|3|1"), flat)
        self.assertGreater(fts.retention_seconds("fib|BTCUSD|1w|1|2|3|1"), flat)
        self.assertGreater(fts.retention_seconds("tl|BTCUSD|1M|support|a|b"), 4 * 365 * 86400)


class DeltaPagingTests(unittest.TestCase):
    def test_a_capped_page_keeps_paging_instead_of_stopping(self):
        import fib_trendline_data as data
        sec = data.TF_SECONDS["4h"]
        end = 10_000 * sec
        all_rows = [[t, 1.0, 1.0, 1.0, 1.0] for t in range(0, end + 1, sec)]

        def capped(contract, resolution, start, stop, attempts):
            rows = [r for r in all_rows if start <= r[0] <= stop]
            return rows[-1000:]          # the API returns at most 1000, the newest

        with mock.patch.object(data, "_delta_request", side_effect=capped):
            rows = data.delta_candles("BTCUSD", "4h", 0, end)
        self.assertEqual(len(rows), len(all_rows))

    def test_listing_inside_the_window_still_stops(self):
        import fib_trendline_data as data
        sec = data.TF_SECONDS["4h"]
        end = 10_000 * sec
        listed = 9_800 * sec
        calls = []

        def short_history(contract, resolution, start, stop, attempts):
            calls.append(start)
            return [[t, 1.0, 1.0, 1.0, 1.0] for t in range(max(start, listed), stop + 1, sec)]

        with mock.patch.object(data, "_delta_request", side_effect=short_history):
            rows = data.delta_candles("NEWUSD", "4h", 0, end)
        self.assertEqual(len(rows), 201)
        self.assertEqual(len(calls), 1)


class WickIntoBandTests(unittest.TestCase):
    """lakky, 2026-10-16 (QNT 1D): a wick into the band between two passes alerts too."""

    def fib(self, price, swept=None, forming=None):
        snap = {"d": 1, "O": 90.0, "E": 110.0, "Ot": 0, "Et": 20}
        candles = [[i * 14400, 100.0, 111.0, 89.0, 100.0] for i in range(60)]
        with mock.patch.object(fts.fib_engine, "run", return_value=([snap] * 60, [])), \
                mock.patch.object(fts, "build_trendlines", return_value=[]):
            return fts.analyse(ftd.CRYPTO, "BTCUSD", "4h", candles, 10**10, price=price,
                               forming=forming, swept=swept)["fib"]

    def test_a_fib_wick_into_the_band_alerts(self):
        entry = zones_by_number(1, 90.0, 110.0)[2]["entry"]
        live = entry * 1.012                                   # 1.2% away now
        self.assertEqual(self.fib(live), [])
        got = self.fib(live, swept=(entry * 1.004, live))     # wicked to 0.4% since the last pass
        self.assertEqual(len(got), 1)
        self.assertAlmostEqual(got[0]["distance"], 1.2)        # the message shows the price now
        # a wick through the entry since the last pass: listed as touched, plan_alerts alerts it once
        # (lakky, 2026-11-23); one the candle reached before this pass is not listed at all
        got = self.fib(live, swept=(entry * 0.999, live), forming=(entry * 0.999, live))
        self.assertEqual([(z["touched"], z["fresh"]) for z in got], [(True, True)])
        self.assertEqual(self.fib(live, swept=(entry * 1.004, live), forming=(entry * 0.999, live)), [])

    def test_a_trendline_wick_into_the_band_alerts(self):
        line = mock.Mock(kind=SUPPORT, alive=True, x1=5, x2=30, y1=95.0, y2=98.0)
        line.price_at.return_value = 100.0
        candles = [[i * 86400, 105.0, 106.0, 104.0, 105.0] for i in range(60)]

        def touches(price, swept=None):
            with mock.patch.object(fts.fib_engine, "run",
                                   return_value=([{"d": 1, "O": 0.0, "E": 0.0, "Ot": 0, "Et": 0}] * 60, [])), \
                    mock.patch.object(fts, "build_trendlines", return_value=[line]):
                return fts.analyse(ftd.CRYPTO, "BTCUSD", "1d", candles, 10**10, price=price, swept=swept)["touch"]

        self.assertEqual(touches(101.5), [])
        self.assertEqual(len(touches(101.5, swept=(100.5, 101.6))), 1)
        got = touches(101.5, swept=(99.5, 101.6))                        # wicked through since the last pass
        self.assertEqual([(t["touched"], t["fresh"]) for t in got], [(True, True)])   # lakky, 2026-11-23
        self.assertEqual(touches(99.0), [])                               # through it now, no sweep: not a touch

    def test_band_price_takes_the_approach_side_extreme(self):
        self.assertEqual(fts.band_price(True, 101.0, (100.2, 101.4)), 100.2)
        self.assertEqual(fts.band_price(False, 101.0, (100.2, 101.4)), 101.4)
        self.assertEqual(fts.band_price(True, 101.0, None), 101.0)
        self.assertEqual(fts.band_price(True, 100.0, (100.2, 101.4)), 100.0)   # the price now is deeper

    def test_the_sweep_starts_at_the_last_pass(self):
        now = 1_000_000
        self.assertEqual(fts.sweep_start(now - 300, now), now - 300)
        self.assertEqual(fts.sweep_start(now - 7200, now), now - fts.SWEEP_MAX_SECONDS)   # a missed night
        self.assertEqual(fts.sweep_start(None, now), now - fts.SWEEP_DEFAULT_SECONDS)
        rows = [[now - 600, 0, 5, 1, 0], [now - 240, 0, 3, 2, 0], [now - 60, 0, 4, 2.5, 0]]
        self.assertEqual(fts.swept_since(rows, now - 300), (2, 4))
        self.assertIsNone(fts.swept_since(rows, now))
        self.assertEqual(fts.swept_since(rows, now - 200, 300), (2, 4))


class FirstReachTests(unittest.TestCase):
    """lakky, 2026-11-23 ("make sure no ... alerts miss"): SUI / BTC 1D lines of 21 Nov were wicked through
    between two passes and never alerted. A level first reached since the last pass alerts once."""

    def touch(self, **kw):
        return {"key": "tl|X|1d|0|1|2", "kind": SUPPORT, "level": 100.0, "distance": 1.5, "from": (90, "2026-08-06 00:00"),
                "to": (95, "2026-09-16 00:00"), "plan": {"side": "long", "entry": 100.0, "sl": 99.0},
                "touched": True, "fresh": True, "candle": 86400 * 10, **kw}

    def plan(self, state, touch=(), fib=(), now=86400 * 10 + 600):
        return fts.plan_alerts(state, ftd.CRYPTO, "X", "1d",
                               {"fib": list(fib), "touch": list(touch), "break": [], "price": 101.5}, now)

    def test_a_line_wicked_through_since_the_last_pass_alerts_once(self):
        state = {}
        (_, key, text, _), = self.plan(state, [self.touch()])
        self.assertIn("touched since the last check", text)
        fts.mark_sent(state, key, 0)
        self.assertEqual(self.plan(state, [self.touch()], now=86400 * 10 + 900), [])        # same candle

    def test_a_candle_that_reached_the_line_earlier_stays_silent(self):
        state = {}
        self.assertEqual(self.plan(state, [self.touch(fresh=False)]), [])                   # reached on an earlier pass
        self.assertEqual(self.plan(state, [self.touch()], now=86400 * 10 + 900), [])        # wicked again: still silent
        self.assertEqual(len(self.plan(state, [self.touch(candle=86400 * 11)], now=86400 * 11 + 60)), 1)   # next candle

    def test_a_fib_entry_wicked_through_since_the_last_pass_alerts_once(self):
        fib = {"key": "fib|X|1d|1|0|110|2", "zone": 2, "low": 96.8, "high": 99.0, "entry": 99.0, "sl": 96.25,
               "level": "L3", "d": 1, "base": 90.0, "top": 110.0, "distance": 1.2, "touched": True, "fresh": True,
               "candle": 86400 * 10, "plan": {"side": "long", "entry": 99.0, "sl": 96.25}}
        state = {}
        (_, key, text, _), = self.plan(state, fib=[fib])
        self.assertIn("touched since the last check", text)
        fts.mark_sent(state, key, 0)
        self.assertEqual(self.plan(state, fib=[{**fib, "key": "fib|X|1d|1|0|110|2|L4"}, fib], now=86400 * 10 + 900)[0][1],
                         "fib|X|1d|1|0|110|2|L4")
        self.assertEqual(self.plan(state, fib=[{**fib, "fresh": False}], now=86400 * 10 + 900), [])


def test_fib_card_money_line_uses_each_trades_stop():
    """A fib SL on a 2.762% stop at -1.0475R, sized 10,000 x 5x, is -1,447."""
    import fib_trendline_daily_report as report
    from unittest import mock
    record = {"plan": {"entry": 100.0, "sl": 97.238, "side": "long"}, "market": "crypto"}
    result = {"filled": True, "outcome": "SL"}
    with mock.patch.object(report.trades, "booked_r", return_value=(-1.0475, -1.0475)):
        lines = report._day_block([(record, result)])
    assert lines[-1] == "10,000 at 5x: -1,447 (-14.5%)"
    with mock.patch.object(report.trades, "booked_r", return_value=(1.0, 1.9)):
        lines = report._day_block([(record, result)])
    assert lines[-1] == "10,000 at 5x: +1,381 (+13.8%) booking 1R / +2,624 (+26.2%) booking 2R"


def test_earlier_1w_result_is_shown_once_on_the_next_card():
    """lakky 2026-10-19: a 1W/1M alert closes days after its own card, so its result never
    reached Discord. It now shows once under CLOSED SINCE LAST CARD, then never again."""
    import fib_trendline_daily_report as report
    from datetime import date, datetime
    from unittest import mock
    ts = lambda d: datetime(*d, 12, tzinfo=report.IST).timestamp()  # noqa: E731
    plan = {"entry": 100.0, "sl": 95.0, "side": "long"}
    old = {"id": "a", "kind": "fib", "market": "nse", "tf": "1w", "plan": plan, "sent_ts": ts((2026, 10, 8))}
    before = {"id": "b", "kind": "fib", "market": "nse", "tf": "1M", "plan": plan, "sent_ts": ts((2026, 10, 1))}
    today = {"id": "c", "kind": "fib", "market": "crypto", "tf": "4h", "plan": plan, "sent_ts": ts((2026, 10, 19))}
    results = {
        "a": {"filled": True, "resolved": True, "outcome": "1R", "end_ts": ts((2026, 10, 19)) + 3600},
        "b": {"filled": True, "resolved": True, "outcome": "SL", "end_ts": ts((2026, 10, 9))},
        "c": {"filled": True, "resolved": True, "outcome": "SL", "end_ts": ts((2026, 10, 19))},
    }
    records = [old, before, today]
    joined = [(r, results[r["id"]]) for r in records]
    with mock.patch.object(report.trades, "booked_r", return_value=(1.0, 1.0)):
        card = report.build_card("fib", "FIB", date(2026, 10, 19), joined)
        assert "CLOSED SINCE LAST CARD (earlier alerts)\nClosed 1\n" in card
        assert "1W NSE - Alerts 1" in card
        assert "1M NSE" not in card          # closed before the fix: not dumped
        report.mark_reported(date(2026, 10, 19), records, results)
        assert results["a"]["reported"] and results["c"]["reported"]
        card = report.build_card("fib", "FIB", date(2026, 10, 20), joined)
        assert "CLOSED SINCE LAST CARD" not in card


class NseSessionOpenTests(unittest.TestCase):
    """NSE fib/TL passes start at the 09:15 open, not the 09:00 pre-open (2026-10-27 Discord audit)."""

    def at(self, hhmm, day="2026-10-27"):
        from datetime import datetime
        return datetime.fromisoformat(f"{day}T{hhmm}:00+05:30").timestamp()

    def test_pre_open_is_closed(self):
        self.assertFalse(fts.nse_session_open(self.at("09:13")))
        self.assertFalse(fts.nse_session_open(self.at("09:00")))

    def test_open_from_0915_to_cutoff(self):
        self.assertTrue(fts.nse_session_open(self.at("09:15")))
        self.assertTrue(fts.nse_session_open(self.at("12:00")))
        self.assertFalse(fts.nse_session_open(self.at("15:20")))

    def test_weekend_is_closed(self):
        self.assertFalse(fts.nse_session_open(self.at("10:00", day="2026-10-25")))

    def test_scan_nse_drops_candles_stamped_after_now(self):
        """A bar Yahoo stamps before it opens must not become the forming candle."""
        import nse_scanner
        now = self.at("13:14")
        bar = lambda hhmm: [self.at(hhmm), 100.0, 101.0, 99.0, 100.5]  # noqa: E731
        hourly = [bar("09:15"), bar("10:15"), bar("11:15"), bar("12:15"), bar("13:15")]
        seen = {}

        def fake_analyse(market, symbol, tf, candles, now_, price=None, forming=None, trend=None, swept=None):
            seen[tf] = (candles, swept)
            return {}

        with mock.patch.object(nse_scanner, "load_watchlist", lambda: ["X.NS"]), \
                mock.patch.object(fts, "nse_charts", lambda symbols, tfs: {"X.NS": {"4h": list(hourly)}}), \
                mock.patch.object(fts, "nse_download", lambda symbols, interval, period=None: {
                    "X.NS": [bar("13:05"), bar("13:10"), bar("13:15")]}), \
                mock.patch.object(fts, "analyse", fake_analyse):
            fts.scan_nse(["4h"], now, now - 600)
        candles, swept = seen["4h"]
        self.assertTrue(all(c[0] <= now for c in candles))
        self.assertEqual(len(candles), 4)


class SamePriceMergeTests(unittest.TestCase):
    """One message per price on a channel (lakky, 2026-10-27): 4H + 1D, 1W + 1M at one entry."""

    def fib(self, tf, entry, sl, level="L4", side="long"):
        key = f"fib|X.NS|{tf}|1|0|110|2|{level}"
        record = {"market": ftd.NSE, "symbol": "X.NS", "tf": tf, "kind": "fib", "level": level,
                  "plan": {"side": side, "entry": entry, "sl": sl}}
        mark = "BUY" if side == "long" else "SELL"
        message = (f"🟢 **X · FIB {level} · {mark}** · **{ftd.TF_LABEL[tf]} NSE**\n"
                   f"Price 288.10 · 0.70% away\nEntry {entry} · SL {sl} (x%) · TP y (1R)")
        return ("fib", key, message, record)

    def test_same_entry_two_timeframes_is_one_message(self):
        got = fts.merge_same_price(ftd.NSE, [self.fib("1d", 286.11, 270.0), self.fib("4h", 286.20, 280.0)])
        self.assertEqual(len(got), 1)
        channel, items, message = got[0]
        self.assertEqual(len(items), 2)
        self.assertEqual(message.split("\n"), [
            "🟢 **X · FIB L4 · BUY** · **4H + 1D NSE**",
            "Price 288.10 · 0.70% away",
            "4H · Entry 286.2 · SL 280.0 (x%) · TP y (1R)",
            "1D · Entry 286.11 · SL 270.0 (x%) · TP y (1R)",
        ])

    def test_different_levels_are_named(self):
        _, _, message = fts.merge_same_price(ftd.NSE, [self.fib("1w", 100.0, 90.0, "L1"),
                                                        self.fib("1M", 100.05, 80.0, "L2")])[0]
        self.assertIn("FIB L1/L2", message)
        self.assertIn("1W L1 · Entry", message)
        self.assertIn("1M L2 · Entry", message)

    def test_apart_or_opposite_or_other_channel_stay_separate(self):
        a = self.fib("4h", 100.0, 99.0)
        far = self.fib("1d", 100.2, 95.0)                      # 0.2% apart
        sell = self.fib("1d", 100.0, 101.0, side="short")
        tl = ("trendline",) + self.fib("1d", 100.0, 95.0)[1:]
        broken = ("trendline", "tlbreak|X.NS|1d|0|1|2", "BROKEN", None)
        for other in (far, sell, tl, broken):
            self.assertEqual(len(fts.merge_same_price(ftd.NSE, [a, other])), 2)

    def test_single_alert_is_unchanged(self):
        a = self.fib("4h", 100.0, 99.0)
        self.assertEqual(fts.merge_same_price(ftd.NSE, [a]), [("fib", [(a[1], a[3])], a[2])])

    def test_run_once_sends_one_message_and_records_both(self):
        import json as _json
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            seeded = {f"{c}:{m}:{fts.SEED_VERSION}": 1 for c in fts.CHANNELS for m in (fts.CRYPTO, fts.NSE)}
            (tmp / "state.json").write_text(_json.dumps({fts.SEEDED_KEY: seeded}))
            f4 = OnceOnlyTests().fib("fib|X|4h|1|0|110|2")
            f1 = dict(OnceOnlyTests().fib("fib|X|1d|1|0|110|2"), plan={"side": "long", "entry": 100.85, "sl": 99.0})
            analyses = {"4h": {"fib": [f4], "touch": [], "break": [], "price": 100.5},
                        "1d": {"fib": [f1], "touch": [], "break": [], "price": 100.5}}
            sent = []
            with mock.patch.object(fts, "STATE_FILE", tmp / "state.json"), \
                    mock.patch.object(fts, "RECORDS_FILE", tmp / "records.jsonl"), \
                    mock.patch.object(fts, "scan_crypto", lambda tfs, now, since=None: [("X", analyses, None)]), \
                    mock.patch.object(fts, "nse_session_open", lambda now: False), \
                    mock.patch.object(fts.scanner, "in_alert_window", lambda: True), \
                    mock.patch.object(fts.scanner, "send_discord_message",
                                      lambda message, webhook_env_name, webhook_config_value: sent.append(message) or True), \
                    mock.patch.object(fts.scanner, "send_status_message", lambda m: None), \
                    mock.patch("fib_trendline_daily_report.maybe_send", lambda state, now: None), \
                    mock.patch.dict(os.environ, {fts.FIB_ENV: "https://example.invalid/fib"}):
                fts.run_once()
                state = fts.load_state()
            self.assertEqual(len(sent), 1)
            self.assertIn("4H + 1D Crypto", sent[0])
            self.assertIn(f4["key"], state)
            self.assertIn(f1["key"], state)
            self.assertEqual(len((tmp / "records.jsonl").read_text().splitlines()), 2)

    def test_identical_plans_print_once(self):
        _, _, message = fts.merge_same_price(ftd.NSE, [self.fib("1w", 100.0, 90.0, "L3"),
                                                        self.fib("1M", 100.0, 90.0, "L3")])[0]
        self.assertEqual(message.split("\n")[0], "🟢 **X · FIB L3 · BUY** · **1W + 1M NSE**")
        self.assertEqual(message.split("\n")[2:], ["Entry 100.0 · SL 90.0 (x%) · TP y (1R)"])
