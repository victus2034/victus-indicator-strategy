"""The L1 history of the journal's backtest (lakky, 2026-12-30: "when i switch to l4 or l1 it shows no data")."""
import csv
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "research"))
import config  # noqa: E402
import fib_trendline_backtest as fbt  # noqa: E402
import fibtl_rebuild as rb  # noqa: E402
import fibtl_rebuild_l1 as l1  # noqa: E402
import tl_broken_alert_backtest as tlb  # noqa: E402
from fib_trendline_data import CRYPTO  # noqa: E402

FIXTURES = pathlib.Path(__file__).with_name("fixtures")
ALL = {tf: ("L1", "L2", "L3", "L4") for tf in config.FIB_ALERT_LEVELS}


def candles(name):
    with (FIXTURES / name).open(encoding="utf-8") as fh:
        return [[int(float(r["time"])), *(float(r[k]) for k in ("open", "high", "low", "close"))] for r in csv.DictReader(fh)]


def replay(rows, levels):
    """The daily chart's alerts at these levels, played on the daily candles themselves."""
    was = fbt.FIB_LEVELS
    fbt.FIB_LEVELS = levels
    try:
        return fbt.replay(CRYPTO, "DOGEUSD", "1d", rows, rows, rows[-1][0] + 86400)
    finally:
        fbt.FIB_LEVELS = was


class L1History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = candles("doge_usdt_1d_bitunix_300.csv")

    def test_l1_alone_is_the_l1_of_every_level(self):
        """Leaving the other levels out changes no L1 alert, and L1 changes none of theirs: the published files stay right."""
        every = [t for t in replay(self.rows, ALL) if t["kind"] == "fib"]
        with l1.only_l1():
            alone = fbt.replay(CRYPTO, "DOGEUSD", "1d", self.rows, self.rows, self.rows[-1][0] + 86400)
        self.assertTrue(alone)
        self.assertEqual({t["level"] for t in alone}, {"L1"})
        self.assertEqual(alone, [t for t in every if t["level"] == "L1"])
        live = [t for t in replay(self.rows, config.FIB_ALERT_LEVELS) if t["kind"] == "fib"]
        self.assertTrue(live)
        self.assertEqual(live, [t for t in every if t["level"] != "L1"])

    def test_fibs_that_turned_at_l1_are_in_it(self):
        """The reason L1 is replayed and not worked out from the deeper alerts: some fibs never got to L2."""
        got = [t for t in replay(self.rows, ALL) if t["kind"] == "fib"]
        deeper = {t["fib_id"] for t in got if t["level"] != "L1"}
        self.assertTrue([t for t in got if t["level"] == "L1" and t["fib_id"] not in deeper])

    def test_the_rows_read_as_l1_alerts(self):
        with l1.only_l1():
            got = fbt.replay(CRYPTO, "DOGEUSD", "1d", self.rows, self.rows, self.rows[-1][0] + 86400)
        recs, results = rb.records(got, {(CRYPTO, "DOGEUSD", "4h"): ([r[0] for r in self.rows], [r[1] for r in self.rows])})
        self.assertEqual(len(recs), len(got))
        for r in recs:
            self.assertRegex(r["id"], r"^fib\|DOGEUSD\|1d\|-?1\|\d+\|[\d.]+\|1\|L1@\d+\|rb$")
            self.assertEqual((r["kind"], r["level"], r["zone"], r["rebuild"]), ("fib", "L1", 1, True))
            self.assertIn(r["id"], results)

    def test_the_check_against_the_alerts_really_sent(self):
        """Only what can be compared counts: not a symbol gone from the list, nor a level reached before L1 alerts began."""
        day = 86400
        def rec(symbol, start, sent, level="L1"):
            return {"kind": "fib", "market": CRYPTO, "tf": "1d", "symbol": symbol, "sent_ts": sent * day,
                    "key": f"fib|{symbol}|1d|1|{start}|1.0|1|{level}"}
        recs = [rec("AUSD", 1, 101), rec("AUSD", 2, 50), rec("AUSD", 3, 130)]
        live = [rec("AUSD", 1, 100), rec("AUSD", 2, 103), rec("AUSD", 3, 110), rec("AUSD", 4, 111), rec("GONEUSD", 1, 105),
                rec("AUSD", 1, 100, "L2")]
        self.assertEqual(l1.live_match(live, recs), ({"crypto 1d": [1, 3]}, 1, 1))
        self.assertEqual(l1.live_match([], recs), ({}, 0, 0))

    def test_the_replay_is_put_back(self):
        """Another study in the same run still gets every level, the trendlines and the breaks."""
        before = fbt.TIMEFRAMES, fbt.FIB_LEVELS, fbt.EARLY_BAND, fbt.build_trendlines, tlb.breaks
        with self.assertRaises(ZeroDivisionError), l1.only_l1():
            self.assertEqual(fbt.FIB_LEVELS["1d"], ("L1",))
            1 / 0
        self.assertEqual((fbt.TIMEFRAMES, fbt.FIB_LEVELS, fbt.EARLY_BAND, fbt.build_trendlines, tlb.breaks), before)

    def test_no_l1_alert_is_turned_on(self):
        self.assertTrue(all("L1" not in levels for levels in config.FIB_ALERT_LEVELS.values()))


if __name__ == "__main__":
    unittest.main()
