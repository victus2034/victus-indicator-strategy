"""Live bot: an added strategy's Grade and Weekday rows (lakky, 2026-12-11: "work on everything", coordinator's list
"Grade + Weekday in the live bot"). The journal's sigGradeOf / sigDowOf: a trendline's grade from a break +1 / touch -1,
the alert's own stop under 1% -1 / 2%+ +1, BTC's trend with the trade +1 / against -1 (A 2+, B 0-1, C below 0); the
weekday by the alert's India date."""
import unittest
from datetime import datetime, timezone

import coindcx_live as live
from tests.test_coindcx_live import NOW, FakeExchange, record, state
from tests.test_live_custom import spec, using
from tests.test_live_fib_v210 import HOOKS
from tests.test_live_trend_tl import UP


def tl(**kw):
    return spec(kind="trendline", levels=[], tl=[], sl="pct", slPct=2, early=0, **kw)


class Grade(unittest.TestCase):
    def test_points_as_the_journal(self):
        brk_wide = record(broken=True, entry=100.0, sl=97.0)          # break +1, stop 3% +1 = 2 -> A even sideways
        touch_tight = record(entry=100.0, sl=99.5)                    # touch -1, stop 0.5% -1 = -2 -> C
        mid = record(entry=100.0, sl=98.5)                            # touch -1, stop 1.5% 0 = -1
        self.assertEqual(live.grade_of(live.grade_points(brk_wide, "side")), "A")
        self.assertEqual(live.grade_of(live.grade_points(touch_tight, "side")), "C")
        one = record(broken=True, entry=100.0, sl=98.5)              # break +1, stop 1.5% 0 = 1 -> B, not A
        self.assertEqual(live.grade_of(live.grade_points(one, "side")), "B")
        self.assertEqual([live.grade_of(p) for p in (2, 1, 0, -1)], ["A", "B", "B", "C"])
        sp = live.custom_spec(tl(grade=["A", "B"]))
        self.assertTrue(live.custom_grade_ok(sp, mid, "bull"))       # with BTC's trend: -1 + 1 = 0 -> B
        self.assertFalse(live.custom_grade_ok(sp, mid, "bear"))      # against: -2 -> C
        self.assertFalse(live.custom_grade_ok(sp, mid, "side"))      # sideways adds nothing: -1 -> C
        # unknown trend (BTC candles down): passes only when every grade it could be is picked
        self.assertTrue(live.custom_grade_ok(sp, brk_wide, None))     # 1..3 -> B or A
        self.assertFalse(live.custom_grade_ok(sp, mid, None))         # -2..0 -> C or B

    def test_spec(self):
        self.assertEqual(live.custom_spec(tl(grade=["C", "A"]))["grade"], ("A", "C"))
        self.assertEqual(live.custom_spec(tl(grade=["A", "B", "C"]))["grade"], ())   # all = no filter
        self.assertEqual(live.custom_spec(tl())["grade"], ())                        # older entries
        for bad in (tl(grade=["D"]), spec(grade=["A"])):                              # fibs have no grade
            with self.assertRaises(ValueError):
                live.custom_spec(bad)

    def test_place(self):
        good = record(broken=True, entry=100.0, sl=97.0)
        s, ex = state(), FakeExchange()
        with using(tl(grade=["A"])):
            live.tick(s, ex, [good], NOW, **dict(HOOKS, btc_4h=UP["btc_4h"]))
        o = s["orders"][good["id"]]
        self.assertEqual((o.get("setup"), o.get("grade"), o.get("btc_day")), ("custom", "A", "bull"))
        poor = record(entry=100.0, sl=99.5)
        s, ex = state(), FakeExchange()
        with using(tl(grade=["A"])):
            live.tick(s, ex, [poor], NOW, **dict(HOOKS, btc_4h=UP["btc_4h"]))
        o = s["orders"][poor["id"]]
        self.assertNotEqual(o.get("setup"), "custom")
        self.assertEqual(o.get("setup"), "trend")                        # left to the bot's own with-trend setup


class SkipReason(unittest.TestCase):
    """lakky, 2026-12-11: "give me a proper reason" (LTC 22:36 IST: "not taken (Trendline slot 2: BTC day)")."""

    def test_touch_off_the_trend_coins(self):
        r = record(symbol="LTCUSD", side="short", entry=100.0, sl=102.0)
        s, ex = state(), FakeExchange()
        with using(tl(btc=["wtr"])):
            live.tick(s, ex, [r], NOW, **dict(HOOKS, btc_4h=UP["btc_4h"]))
        why = s["orders"][r["id"]]["reason"]
        self.assertIn("BTC 4h bullish, it needs bearish (with trend for a sell)", why)
        self.assertIn("off-trend touches are off", why)
        self.assertIn("LTC is not one of TL with BTC trend's", why)

    def test_words(self):
        self.assertEqual(live.btc_need("atr", "long"), "bearish (against trend for a buy)")
        self.assertEqual(live.btc_need("side", "long"), "sideways")


class Weekday(unittest.TestCase):
    def test_ist_date(self):
        # 23:00 UTC is 04:30 the next day in India: the journal's date is the India one
        ts = int(datetime(2026, 12, 7, 23, 0, tzinfo=timezone.utc).timestamp())   # Mon 23:00 UTC
        self.assertEqual(live.alert_dow(ts), "tue")
        self.assertEqual(live.alert_dow(None), "")

    def test_wants(self):
        r = record()
        day = live.alert_dow(r["sent_ts"])
        other = [d for d in live.DOWS if d != day]
        self.assertTrue(live.custom_wants(r, live.custom_spec(tl(dow=[day]))))
        self.assertFalse(live.custom_wants(r, live.custom_spec(tl(dow=other))))
        self.assertEqual(live.custom_spec(tl(dow=list(live.DOWS)))["dow"], ())
        with self.assertRaises(ValueError):
            live.custom_spec(tl(dow=["monday"]))
        s, ex = state(), FakeExchange()
        with using(tl(dow=other)):
            live.tick(s, ex, [r], NOW, **HOOKS)
        self.assertNotEqual(s["orders"].get(r["id"], {}).get("setup"), "custom")


if __name__ == "__main__":
    unittest.main()
