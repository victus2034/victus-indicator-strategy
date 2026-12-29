"""History alerts over a demerger are left out (lakky, 2026-12-29: "make sure Indian market data ... no flaw in it")."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "research"))
import fibtl_rebuild as rb  # noqa: E402

DAY = 86400
GAP = 100 * DAY


def chart(after):
    """Closes at 775 until day 100, which opens at `after` (VEDL, 30 Apr 2026: 289.5)."""
    rows = [[d * DAY, 770.0, 780.0, 765.0, 775.0] for d in range(90, 100)]
    return rows + [[d * DAY, after, after * 1.02, after * 0.98, after] for d in range(100, 110)]


def alert(sent, **result):
    return {"alert_ts": sent, "result": result}


class Demergers(unittest.TestCase):
    def test_the_day_is_found(self):
        self.assertEqual(rb.demerger_days(chart(289.5)), [GAP])
        self.assertEqual(rb.demerger_days(chart(775 * 0.703)), [GAP])      # STLTECH
        self.assertEqual(rb.demerger_days(chart(775 * 0.82)), [])          # a crash is a real loss
        self.assertEqual(rb.demerger_days([]), [])

    def test_what_goes(self):
        for name, t, gone in (
            ("a break that day", alert(GAP + 9 * 3600, filled=True, fill_ts=GAP + 10 * 3600), True),
            ("six days later", alert(GAP + 6 * DAY), True),
            ("seven days later", alert(GAP + 7 * DAY), False),
            ("open across it", alert(GAP - 5 * DAY, filled=True, fill_ts=GAP - 4 * DAY, resolved=True, end_ts=GAP), True),
            ("still open", alert(GAP - 5 * DAY, filled=True, fill_ts=GAP - 4 * DAY, resolved=False), True),
            ("closed before", alert(GAP - 5 * DAY, filled=True, fill_ts=GAP - 4 * DAY, resolved=True, end_ts=GAP - DAY), False),
            ("never filled", alert(GAP - 5 * DAY, filled=False, resolved=True), False),
        ):
            with self.subTest(name):
                self.assertEqual(rb.over_demerger(t, [GAP]), gone)


if __name__ == "__main__":
    unittest.main()
