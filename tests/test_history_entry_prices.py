"""History trades are priced on their own day (lakky, 2026-12-22: "Fix 117 wrong entry prices in the Indian history?" - yes)."""
import json
import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import config
import fib_trendline_backtest as fbt
import fib_trendline_data as ftd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "research"))
import fibtl_rebuild  # noqa: E402
import tl_broken_alert_backtest as tlb  # noqa: E402

RULE = (("at close, SL candle before break, 1R", "close", "before", 1),)
BREAK = 50                                            # the daily candle that closes under the line


def session(i):
    """Midnight IST of the i-th day of the chart."""
    return int((datetime(2025, 1, 1, tzinfo=ftd.IST) + timedelta(days=i)).timestamp())


def daily_chart():
    """60 daily candles: two swing lows at 100 and 110, then candle 50 closes at 100, under the line (116)."""
    lows = [130.0] * 60
    lows[10], lows[35] = 100.0, 110.0
    rows = [[session(i), low + 2, low + 5, low, low + 2] for i, low in enumerate(lows)]
    rows[BREAK] = [session(BREAK), 131.0, 135.0, 99.0, 100.0]
    for i in range(BREAK + 1, 60):
        rows[i] = [session(i), 98.0, 101.0, 90.0, 95.0]
    return rows


def hourly(rows, days):
    """The day's seven 1h candles from 09:15, for the sessions in `days`."""
    out = []
    for i in days:
        ts, o, h, l, c = rows[i]
        start = ts + 9 * 3600 + 900
        out += [[start + 3600 * k, o if k == 0 else c, h, l, c] for k in range(7)]
    return out


class BreakEntryDayTests(unittest.TestCase):
    def one(self, evalc, base=None):
        got = tlb.breaks(ftd.NSE, "TEST.NS", "1d", base or daily_chart(), evalc, session(400), 0, RULE)
        self.assertEqual(len(got), 1)
        return got[0]

    def test_entry_is_the_next_session_when_its_1h_candles_are_missing(self):
        # APARINDS: a break on 1 Jan 2025 was entered at the 1h open of 16 Sep 2025, twice the price it traded at.
        rows = daily_chart()
        later = [[session(300) + 9 * 3600 + 900 + 3600 * k, 250.0, 251.0, 249.0, 250.0] for k in range(7)]
        got = self.one(hourly(rows, range(0, 40)) + later)
        self.assertEqual((got["alert_ts"], got["plan"]["side"], got["plan"]["entry"]), (session(51), "short", 98.0))
        # graded on the days in between, not on the price months later: sl 135, 1R at 61
        self.assertEqual((got["result"]["filled"], got["result"]["fill_ts"]), (True, session(51)))
        self.assertEqual((got["result"]["outcome"], got["result"]["end_ts"]), ("SL", later[0][0]))

    def test_the_missing_days_are_graded(self):
        rows = daily_chart()
        rows[54] = [session(54), 95.0, 96.0, 60.0, 62.0]        # 1R (61) trades in the hole
        later = [[session(300) + 9 * 3600 + 900, 250.0, 251.0, 249.0, 250.0]]
        got = self.one(hourly(rows, range(0, 40)) + later, rows)
        self.assertEqual((got["result"]["outcome"], got["result"]["end_ts"]), ("1R", session(54)))

    def test_1h_candles_that_are_there_are_used_as_before(self):
        rows = daily_chart()
        evalc = hourly(rows, range(0, 60))
        self.assertEqual(ftd.fill_eval_gaps(rows, evalc, 86400), evalc)
        got = self.one(evalc)
        self.assertEqual((got["plan"]["entry"], got["result"]["fill_ts"]), (98.0, session(51) + 9 * 3600 + 900))

    def test_a_holiday_row_is_not_a_session(self):
        # Yahoo repeats the last close on 15 Jan 2026, when NSE was shut: nothing could be sold at 100 that day.
        rows = daily_chart()
        rows[51] = [session(51), 100.0, 100.0, 100.0, 100.0]
        got = self.one(hourly(rows, list(range(0, 51)) + list(range(52, 60))), rows)
        self.assertEqual((got["plan"]["entry"], got["result"]["fill_ts"]), (98.0, session(52) + 9 * 3600 + 900))

    def test_a_lone_closing_print_is_not_the_day(self):
        # 2 Feb 2026 (budget session): Yahoo's 1h has only the last print, the daily candle has the day.
        rows = daily_chart()
        evalc = hourly(rows, list(range(0, 51)) + list(range(52, 60)))
        evalc.append([session(51) + 15 * 3600 + 900, 95.0, 95.0, 95.0, 95.0])
        got = self.one(sorted(evalc), rows)
        self.assertEqual((got["plan"]["entry"], got["result"]["fill_ts"]), (98.0, session(51)))

    def test_crypto_days_before_the_4h_history(self):
        # BCH 2023: every 1D break from April to June was entered at the first 4h candle, 212.76, when it traded at 105-135.
        rows = [[i * 86400, *c[1:]] for i, c in enumerate(daily_chart())]
        four = [[58 * 86400 + 14400 * k, 212.76, 213.0, 212.0, 212.5] for k in range(12)]
        got = tlb.breaks(ftd.CRYPTO, "BCHUSD", "1d", rows, four, 400 * 86400, 0, RULE)
        self.assertEqual([(t["alert_ts"], t["plan"]["entry"]) for t in got], [(51 * 86400, 98.0)])

    def test_a_break_of_the_month_just_closed_is_entered_on_the_1st(self):
        # Five 1M breaks of November were entered on 2 Dec: with December still forming, its month was "31 days later".
        months = [int(datetime(2022 + (8 + i) // 12, (8 + i) % 12 + 1, 1, tzinfo=ftd.IST).timestamp()) for i in range(52)]
        rows = [[ts, *c[1:]] for ts, c in zip(months, daily_chart())]
        days = [ist(2026, 12, d) for d in (1, 2, 3)]
        daily = [[ts, o, o + 1, o - 1, o] for ts, o in zip(days, (98.0, 90.0, 85.0))]
        got = tlb.breaks(ftd.NSE, "TEST.NS", "1M", rows, daily, ist(2026, 12, 3, 12), 0, RULE)
        self.assertEqual([(t["alert_ts"], t["plan"]["entry"]) for t in got], [(ist(2026, 12, 1), 98.0)])


def ist(*when):
    return int(datetime(*when, tzinfo=ftd.IST).timestamp())


def utc(*when):
    return int(datetime(*when, tzinfo=timezone.utc).timestamp())


def candles(*opens):
    return [[ts, 100.0, 101.0, 99.0, 100.0] for ts in opens]


class RebuildCoverTests(unittest.TestCase):
    """The rebuild says up to when it has every alert, so the journal keeps the live ones after that (22 Dec 2026)."""

    def test_indian_alerts_during_the_session(self):
        base = {"4h": candles(ist(2026, 12, 21, 13, 15), ist(2026, 12, 22, 9, 15)),
                "1d": candles(ist(2026, 12, 21), ist(2026, 12, 22)), "1w": candles(ist(2026, 12, 14), ist(2026, 12, 21)),
                "1M": candles(ist(2026, 11, 1), ist(2026, 12, 1))}
        evals = {"1h": candles(ist(2026, 12, 22, 9, 15), ist(2026, 12, 22, 10, 15)), "1d": base["1d"]}
        got, now = {}, ist(2026, 12, 22, 10, 56)
        fibtl_rebuild.cover(got, ftd.NSE, base, evals, now)
        self.assertEqual(got, {"nse|4h": ist(2026, 12, 22, 9, 15), "nse|1d": ist(2026, 12, 22), "nse|1w": ist(2026, 12, 21),
                               "nse|1M": ist(2026, 12, 1), **{f"nse|{tf}|br": now for tf in ("4h", "1d", "1w", "1M")}})

    def test_indian_alerts_after_the_close(self):
        base = {"4h": candles(ist(2026, 12, 22, 9, 15), ist(2026, 12, 22, 13, 15)),
                "1d": candles(ist(2026, 12, 21), ist(2026, 12, 22)), "1w": candles(ist(2026, 12, 14), ist(2026, 12, 21))}
        evals = {"1h": candles(ist(2026, 12, 22, 14, 15), ist(2026, 12, 22, 15, 15)), "1d": base["1d"]}
        got, now, bell = {}, ist(2026, 12, 22, 16), ist(2026, 12, 22, 15, 30)
        fibtl_rebuild.cover(got, ftd.NSE, base, evals, now)
        # today's breaks enter at tomorrow's open: not in it yet
        self.assertEqual(got, {"nse|4h": now, "nse|1d": now, "nse|1w": ist(2026, 12, 21),
                               "nse|4h|br": bell, "nse|1d|br": bell, "nse|1w|br": bell})

    def test_crypto_has_closed_candles_only(self):
        base = {"4h": candles(utc(2026, 12, 21, 16), utc(2026, 12, 21, 20)), "1d": candles(utc(2026, 12, 21)),
                "1w": candles(utc(2026, 12, 14)), "1M": candles(utc(2026, 11, 1), utc(2026, 12, 1))}
        evals = {"1h": candles(utc(2026, 12, 22, 2)), "4h": base["4h"], "1d": base["1d"]}
        got, now, day = {}, utc(2026, 12, 22, 3, 20), utc(2026, 12, 22)
        fibtl_rebuild.cover(got, ftd.CRYPTO, base, evals, now)
        want = {"crypto|4h": day, "crypto|1d": day, "crypto|1w": utc(2026, 12, 21), "crypto|1M": utc(2026, 12, 1),
                "crypto|4h|br": utc(2026, 12, 22, 3), "crypto|1d|br": day, "crypto|1w|br": day, "crypto|1M|br": day}
        self.assertEqual(got, want)
        # a coin whose candles stop early (or are missing) does not take the others' back
        short = [{k: c[:1] for k, c in charts.items()} for charts in (base, evals)]
        fibtl_rebuild.cover(got, ftd.CRYPTO, *short, now)
        fibtl_rebuild.cover(got, ftd.CRYPTO, {tf: [] for tf in base}, {}, now)
        self.assertEqual(got, want)

    def test_the_meta_file_says_it(self):
        rows = daily_chart()
        charts = {"TEST.NS": ({"1d": rows}, {"1h": hourly(rows, range(0, 60))})}
        with tempfile.TemporaryDirectory() as out, \
                mock.patch.object(fibtl_rebuild, "OUT", pathlib.Path(out)), \
                mock.patch.object(fibtl_rebuild, "TIMEFRAMES", ["1d"]), \
                mock.patch.object(config, "WATCHLIST", []), \
                mock.patch.object(fbt, "nse_data", lambda symbols: charts), \
                mock.patch.object(fbt, "TIMEFRAMES", fbt.TIMEFRAMES), \
                mock.patch.object(fbt, "FIB_LEVELS", fbt.FIB_LEVELS), \
                mock.patch.object(fbt, "EARLY_BAND", fbt.EARLY_BAND), \
                mock.patch.object(fibtl_rebuild.time, "time", lambda: session(59) + 12 * 3600), \
                mock.patch.object(sys, "argv", ["fibtl_rebuild.py", "--since", "2025-01-01"]), \
                mock.patch("builtins.print"):
            fibtl_rebuild.main()
            meta = json.loads((pathlib.Path(out) / "fibtl_rebuild_meta.json").read_text(encoding="utf-8"))
        # 1 Mar 2025, 12:00 IST: that day's candle is still forming
        self.assertEqual((meta["cutoff"], meta["closed"], meta["tl_broken"]),
                         ("2025-03-01T06:30:00+00:00", {"nse|1d": "2025-02-28T18:30:00+00:00",
                                                        "nse|1d|br": "2025-03-01T06:30:00+00:00"}, 1))


class DailyScaleTests(unittest.TestCase):
    """BAJFINANCE: Yahoo's 1h candles were 5x the daily price until 13 Jun 2025 (a split adjusted on one chart only)."""

    def test_a_session_on_another_scale_is_brought_to_the_daily_one(self):
        rows = daily_chart()
        good = hourly(rows, range(0, 60))
        five = [[ts, *(x * 5 for x in c)] if ts < session(30) else [ts, *c] for ts, *c in good]
        got = ftd.on_daily_scale(five, rows)
        self.assertEqual([c[0] for c in got], [c[0] for c in good])
        for a, b in zip(got, good):
            for x, y in zip(a[1:], b[1:]):
                self.assertAlmostEqual(x, y, places=6)

    def test_ordinary_sessions_are_left_alone(self):
        rows = daily_chart()
        got = hourly(rows, range(0, 60))
        got[7 * 20 + 6][4] *= 1.12                    # 18 Mar 2025: the last 1h close is up to 13% off the day's
        self.assertEqual(ftd.on_daily_scale(got, rows), got)
        self.assertEqual(ftd.on_daily_scale(got, []), got)

    def load(self, one_hour, daily):
        charts = {"4h": ftd._resample_4h(one_hour), "1h": one_hour, "1d": daily, "1w": daily, "1M": daily,
                  "5m": [], "30m": []}
        with mock.patch.object(fbt, "_cached", lambda name, fetch: fetch()), \
                mock.patch.object(fbt, "nse_download", lambda symbols, tf: {"BAJFINANCE.NS": charts[tf]}), \
                mock.patch.object(fbt, "TIMEFRAMES", ["4h", "1d", "1w", "1M"]):
            return fbt.nse_data(["BAJFINANCE.NS"])["BAJFINANCE.NS"]

    def test_the_history_loader_uses_it_for_the_4h_chart_too(self):
        rows = daily_chart()
        good = hourly(rows, range(0, 60))
        five = [[ts, *(x * 5 for x in c)] if ts < session(30) else [ts, *c] for ts, *c in good]
        base, evals = self.load(five, rows)
        self.assertLess(max(c[2] for c in base["4h"]), 136)
        self.assertLess(max(c[2] for c in evals["1h"]), 136)
        self.assertEqual((base["1d"], evals["1d"]), (rows, rows))

    def test_a_first_session_the_download_cut_is_played_on_its_daily_candle(self):
        # A rebuild at 14:42 IST: the 1h candles, "700 days back" to the minute, started at 15:15 on 22 Jan 2025, and 11
        # breaks of the day before were entered there (DIXON at 14,420, not the day's open of 15,200).
        rows = daily_chart()
        cut = hourly(rows, range(BREAK + 1, 60))[6:]
        base, evals = self.load(cut, rows)
        self.assertEqual(evals["1h"], hourly(rows, range(BREAK + 2, 60)))
        self.assertEqual(base["4h"], ftd._resample_4h(evals["1h"]))
        entries = [tlb.breaks(ftd.NSE, "TEST.NS", "1d", rows, evalc, session(400), 0, RULE)[0]["plan"]["entry"]
                   for evalc in (cut, evals["1h"])]
        self.assertEqual(entries, [95.0, 98.0])                  # the last hour's price, the day's open

    def test_a_whole_first_session_and_a_listing_day_are_kept(self):
        rows = daily_chart()
        whole, listed = hourly(rows, range(20, 60)), hourly(rows, range(0, 60))[1:]
        self.assertEqual(self.load(whole, rows)[1]["1h"], whole)
        self.assertEqual(self.load(listed, rows)[1]["1h"], listed)        # trading starts at 10:00 on that day

    def test_a_rebuild_during_the_session_has_the_day_before(self):
        # 22 Dec, 10:56 IST: Yahoo's daily download had no 21 Dec row, so that day's 1D alerts were gone and its
        # weekly breaks entered a day late.
        rows = daily_chart()
        base, evals = self.load(hourly(rows, range(0, 60)), rows[:58] + rows[59:])
        self.assertEqual([c[0] for c in base["1d"]], [c[0] for c in rows])
        self.assertEqual(base["1d"][58], [session(58), 98.0, 101.0, 90.0, 95.0])
        self.assertEqual(evals["1d"], base["1d"])

    def test_a_stock_the_download_lost_is_asked_again(self):
        asked = []

        def download(symbols, tf):
            asked.append(list(symbols))
            return {s: [[1, 1, 1, 1, 1]] for s in symbols if s != "LICI.NS" or len(asked) > 1}

        with mock.patch.object(fbt, "nse_download", download):
            got = fbt.nse_charts(["LT.NS", "LICI.NS"], "4h")
            self.assertEqual((sorted(got), asked), (["LICI.NS", "LT.NS"], [["LT.NS", "LICI.NS"], ["LICI.NS"]]))
            fbt.nse_charts(["LT.NS"], "4h")
        self.assertEqual(len(asked), 3)                          # nothing missing: asked once


if __name__ == "__main__":
    unittest.main()
