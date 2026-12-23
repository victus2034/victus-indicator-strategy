"""Live bot: an added strategy's EMA, BTC volatility and ADX rows (lakky, 2026-12-23: "fix this", Trendline slot 1 read
"Backtest only ... the bot has no live version"). daily_filters.py plays the journal's sigEmaPass / sigVolPass /
sigAdxPass; the expected values below were worked out by the journal's own code on the same candles."""
import csv
import json
import random
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import coindcx_live as live
import config
import daily_filters as filters
from tests.test_coindcx_live import DAY, NOW, FakeExchange, record, state
from tests.test_live_custom import entry, spec, using
from tests.test_live_fib_v210 import HOOKS, bars_from
from tests.test_live_trend_tl import UP

FIXTURE = Path(__file__).with_name("fixtures") / "doge_usdt_1d_bitunix_300.csv"
EMA_ROWS = ("with|coin|21", "with|coin|50", "with|coin|233", "against|coin|21", "ext|coin|50|20", "ext|coin|21|10",
            "stack|coin", "nochop|coin", "cross|coin|9-21", "cross|coin|50-200")
# An alert at 01:00 UTC of each day: whether a buy and a sell pass each row above, how far price is past EMA50 for a
# buy (%), the volatility ratio and the ADX.
JOURNAL = {
    "2026-02-08": ("01 01 00 10 11 10 01 11 01 00", -19.38656098137146, None, None),
    "2026-04-27": ("10 10 00 01 11 11 00 00 10 00", 3.4382150992805283, 0.5773099254315329, 20.285307427697937),
    "2026-05-10": ("10 10 00 01 11 11 10 11 10 00", 7.869919598128794, 0.6547758411525991, 43.488718244676356),
    "2026-08-22": ("10 10 01 01 01 01 00 00 10 01", 23.156729715255064, 0.8698985397231471, 25.404676918877758),
    "2026-09-30": ("10 10 10 01 11 11 00 11 10 01", 8.514430739819566, 1.2762609631570527, 32.22070941852294),
    "2026-10-13": ("01 01 01 10 11 11 00 00 01 01", -6.32223229144685, 1.2083060521885478, 22.848597638652382),
}


def doge():
    with FIXTURE.open() as f:
        return [[int(r["time"]), *(float(r[k]) for k in ("open", "high", "low", "close"))] for r in csv.DictReader(f)]


def days(step=0.0, swing=0.01, n=200, wild=0, wild_swing=0.03):
    """Daily candles closed before NOW's day: each close `step` above the last, high and low `swing` around it, and
    `wild_swing` around it on the last `wild` days."""
    out, close = [], 100.0
    for i in range(n):
        close *= 1 + step
        w = wild_swing if i >= n - wild else swing
        out.append([NOW - NOW % DAY - (n - i) * DAY, close, close * (1 + w), close * (1 - w), close])
    return out


def slot1(**kw):
    """Trendline slot 1 of 23 Dec as the journal sends it."""
    b = spec(id="cslot01", name="Trendline slot 1", kind="trendline", levels=[], asset="crypto", btc=["wtr"], mv=["with", "flat"],
             grade=["A", "B"], ema="ext|coin|50|20", vol=1.2, adx="gt|40", cap=7, capWin="4h", sl="near", slGap=1, slPct=0,
             early=0, target=2, step=0.25, gap=0, shAt=1.25, shTo=0)
    b.update(kw)
    return b


def only(**kw):
    """A trendline strategy with nothing but the rows given."""
    return spec(id="conly01", name="Trendline slot 1", kind="trendline", levels=[], early=0, **kw)


def run(strategy, alert, coin=None, btc=None, now=NOW, s=None, **hooks):
    s, ex = s or state(), FakeExchange()
    rows = {"BTCUSD": days() if btc is None else btc}
    base = dict(HOOKS, btc_4h=UP["btc_4h"], btc_24h=lambda ts: 0.0, price_now=lambda sym: 100.0,
                history=lambda sym, at: rows.get(sym, days() if coin is None else coin))
    with using(strategy), patch.object(config, "COINDCX_LIVE_TREND_TL", False), patch.object(config, "COINDCX_LIVE_BREAKS", False):
        live.tick(s, ex, [alert], now, **dict(base, **hooks))
    return s, ex, s["orders"].get(alert["id"])


def link(broken=True, **kw):
    return record(symbol="LINKUSD", broken=broken, entry=100.0, sl=97.0, **kw)


class SameAsTheJournal(unittest.TestCase):
    def test_every_row_on_real_candles(self):
        for day, (passes, past, swing, adx) in JOURNAL.items():
            at = int(datetime.fromisoformat(day + "T01:00").replace(tzinfo=timezone.utc).timestamp())
            rows = filters.closed_by(doge(), at)
            self.assertTrue(filters.up_to_date(rows, at))
            got = " ".join("".join(str(int(filters.check_ema(key, side, rows, "DOGE")[0])) for side in ("long", "short"))
                           for key in EMA_ROWS)
            self.assertEqual(got, passes, day)
            self.assertAlmostEqual(filters.check_ema("ext|coin|50|20", "long", rows, "DOGE")[1], past, 9, day)
            self.assertAlmostEqual(filters.check_ema("ext|coin|50|20", "short", rows, "DOGE")[1], -past, 9, day)
            for value, want in zip(filters.swing_and_adx(rows), (swing, adx)):
                self.assertIsNone(value) if want is None else self.assertAlmostEqual(value, want, 9, day)
            for limit in (1.1, 1.2, 1.3):
                self.assertEqual(filters.check_volatility(limit, "long", rows, "BTC")[0], swing is None or swing <= limit)
            for level in (20, 30, 40):
                self.assertEqual(filters.check_adx(f"gt|{level}", "long", rows, "DOGE")[0], adx is None or adx <= level)
                self.assertEqual(filters.check_adx(f"lt|{level}", "long", rows, "DOGE")[0], adx is None or adx >= level)

    def test_every_pick_of_the_journals_rows_is_read(self):
        for source in ("coin", "btc"):
            for n in (8, 9, 13, 20, 21, 34, 50, 55, 89, 100, 144, 200, 233):
                self.assertEqual(filters.parse_ema(f"with|{source}|{n}"), ("with", source, (n,), 0))
                for limit in (10, 15, 20, 25, 30):
                    self.assertEqual(filters.parse_ema(f"ext|{source}|{n}|{limit}"), ("ext", source, (n,), limit))
            for a, b in ((9, 21), (12, 26), (20, 50), (21, 55), (50, 200)):
                self.assertEqual(filters.parse_ema(f"cross|{source}|{a}-{b}"), ("cross", source, (a, b), 0))
            self.assertEqual(filters.parse_ema(f"stack|{source}")[2], (9, 21, 50))
            self.assertEqual(filters.parse_ema(f"nochop|{source}")[2], (3, 5, 8, 10, 12, 15, 30, 35, 40, 45, 50, 60))
        for level in (20, 25, 30, 35, 40):
            self.assertEqual((filters.parse_adx(f"gt|{level}"), filters.parse_adx(f"lt|{level}")), (("gt", level), ("lt", level)))

    def test_only_candles_closed_by_the_alert(self):
        rows, today = days(n=5), NOW - NOW % DAY
        self.assertEqual(len(filters.closed_by(rows + [[today, 1, 1, 1, 1]], NOW)), 5)      # today's is still forming
        self.assertEqual(len(filters.closed_by(rows, today - 1)), 4)                         # a second before the close
        self.assertTrue(filters.up_to_date(rows, NOW))
        self.assertFalse(filters.up_to_date(rows[:-1], NOW))                                 # yesterday's is missing
        self.assertFalse(filters.up_to_date([], NOW))


class Settings(unittest.TestCase):
    def test_spec_reads_them(self):
        got = live.custom_spec(slot1())
        self.assertEqual((got["ema"], got["vol"], got["adx"], got["asset"]), ("ext|coin|50|20", 1.2, "gt|40", "crypto"))
        old = live.custom_spec(spec())                                                       # saved before 23 Dec: all off
        self.assertEqual((old["ema"], old["vol"], old["adx"], old["asset"]), ("", 0.0, "", ""))
        json.dumps(live.fmt_value((got,)))                                                   # goes in the state file

    def test_a_row_it_cannot_read_refuses_the_list(self):
        for bad in ({"ema": "near|coin|50"}, {"ema": "ext|coin|50"}, {"ema": "with|eth|50"}, {"ema": "with|coin|1"},
                    {"ema": "with|coin|500"}, {"ema": "cross|coin|21-9"}, {"ema": "stack|coin|9"}, {"ema": ["with|coin|50"]},
                    {"vol": 0.5}, {"vol": 9}, {"vol": "1.2"}, {"adx": "gt"}, {"adx": "gt|0"}, {"adx": "over|40"}, {"asset": "stock"}):
            got, why = live.setting_value("custom", [dict(entry(), bot=slot1(**bad))], NOW)
            self.assertIsNone(got, bad)
            self.assertIn(next(iter(bad)), why)

    def test_a_rule_it_does_not_know_refuses_the_list(self):
        # a newer journal's rule used to be passed over, so the strategy would have traded without it
        got, why = live.setting_value("custom", [dict(entry(), bot=slot1(rsi="lt|30"))], NOW)
        self.assertIsNone(got)
        self.assertIn("rsi: a rule this bot does not know", why)

    def test_crypto_only_leaves_gold_and_silver_out(self):
        gold, silver = record(symbol="XAUUSD"), record(symbol="XAGUSD")
        crypto, every = live.custom_spec(slot1()), live.custom_spec(slot1(asset=""))
        self.assertEqual([live.custom_wants(r, crypto) for r in (gold, silver, link())], [False, False, True])
        self.assertEqual([live.custom_wants(r, every) for r in (gold, silver, link())], [True, True, True])


class Place(unittest.TestCase):
    def test_passes_and_keeps_what_it_read(self):
        s, ex, o = run(slot1(), link())
        self.assertEqual((o["status"], o["setup"], o["setup_name"]), ("pending", "custom", "Trendline slot 1"))
        self.assertEqual(ex.orders[0]["type"], "market_order")
        self.assertEqual(o["filters"], {"ema": 0.0, "vol": 1.0, "adx": 0.0})
        json.dumps(s)

    def test_its_exits(self):
        # BE at +1.25R (the stop goes to the entry itself), then from +2R the stop follows each +0.25R reached
        s, ex, o = run(slot1(), link())
        pos = {"id": "p1", "pair": o["pair"], "active_pos": 1, "avg_price": 100.1, "stop_loss_trigger": 98.0}
        ex.pos[o["pair"]] = pos
        live.tick(s, ex, [], NOW + 120, candles=lambda *a: [])
        self.assertEqual((o["status"], o.get("stop_r")), ("open", None))
        risk, t = o["entry"] - o["sl"], NOW + 180
        for best, stop_r, why in ((1.2, None, None), (1.3, 0.0, "SL shift"), (1.9, 0.0, "SL shift"), (2.3, 2.25, "Trail TP"), (3.1, 3.0, "Trail TP")):
            high = o["entry"] + best * risk
            live.tick(s, ex, [], t + 120, candles=bars_from([[t, high - 0.01, high, high - 0.01, high]]))
            t += 120
            self.assertEqual((o["status"], o.get("stop_r"), o.get("stop_why")), ("open", stop_r, why), best)
            if stop_r is not None:
                self.assertAlmostEqual(ex.stops[-1][1], o["entry"] + stop_r * risk, delta=0.1)      # one price step
        self.assertEqual(ex.exits, [])

    def test_too_far_past_the_ema(self):
        steep = days(step=0.01)                                             # +1% a day: 24.3% over its EMA50
        _, ex, o = run(only(ema="ext|coin|50|20"), link(), coin=steep)
        self.assertEqual((o["status"], ex.orders), ("skipped", []))
        self.assertIn("Trendline slot 1: LINK is 24.3% above its EMA50, limit 20%", o["reason"])
        self.assertEqual(run(only(ema="ext|coin|50|25"), link(), coin=steep)[2]["status"], "pending")
        # a sell is never past the EMA while price is above it
        self.assertEqual(run(only(ema="ext|coin|50|20"), link(side="short"), coin=steep, price_now=lambda sym: 100.0)[2]["setup"], "custom")

    def test_ema_of_btc(self):
        up = days(step=0.01)
        self.assertEqual(run(only(ema="with|btc|50"), link(), btc=up)[2]["status"], "pending")
        o = run(only(ema="with|btc|50"), link(), btc=days(step=-0.01), coin=up)[2]
        self.assertRegex(o["reason"], r"BTC is \d+\.\d% below its EMA50, a buy needs it above")

    def test_btc_swings_too_wide(self):
        o = run(only(vol=1.2), link(), btc=days(wild=14))[2]
        self.assertRegex(o["reason"], r"Trendline slot 1: BTC swings \d\.\d\dx its usual day, limit 1\.2x")
        self.assertEqual(run(only(vol=1.2), link(), coin=days(wild=14))[2]["status"], "pending")      # the coin's own do not count

    def test_adx(self):
        trend = days(step=0.01)                                             # one way every day: ADX 100
        self.assertIn("LINK ADX 100.0 is over 40", run(only(adx="gt|40"), link(), coin=trend)[2]["reason"])
        self.assertIn("LINK ADX 0.0 is under 20", run(only(adx="lt|20"), link())[2]["reason"])
        self.assertEqual(run(only(adx="lt|20"), link(), coin=trend)[2]["status"], "pending")

    def test_a_new_coin_has_no_value(self):
        young = days(n=30)
        o = run(only(ema="ext|coin|50|20", vol=1.2, adx="gt|40"), link(), coin=young)[2]
        self.assertEqual((o["status"], o["filters"]), ("pending", {"ema": None, "vol": 1.0, "adx": None}))
        self.assertIn("LINK has no EMA50 yet", run(only(ema="with|coin|50"), link(), coin=young)[2]["reason"])

    def test_no_candles_waits_then_trades(self):
        def down(sym, now):
            raise RuntimeError("bitunix down")
        for missing in (down, lambda sym, now: days()[:-1], lambda sym, now: []):       # down, yesterday's not served, none
            s, ex, o = run(slot1(), link(), history=missing)
            self.assertIsNone(o)                                            # nothing booked: asked again next tick
            self.assertEqual(ex.orders, [])
            self.assertEqual(run(slot1(), link(), s=s, now=NOW + 120)[2]["status"], "pending")

    def test_no_candles_until_the_alert_is_old_is_a_skip(self):
        late = link(sent=NOW - config.COINDCX_LIVE_MAX_ALERT_AGE + 600)
        s = state()
        s["started_ts"] = late["sent_ts"]
        _, ex, o = run(slot1(), late, s=s, history=lambda sym, now: [])
        self.assertEqual((o["status"], ex.orders), ("skipped", []))
        self.assertIn("Trendline slot 1: LINK daily candles not in", o["reason"])

    def test_an_alert_left_out_takes_no_place_under_max_trades(self):
        one, two = link(sent=NOW - 900), record(symbol="SOLUSD", broken=True, entry=100.0, sl=97.0, sent=NOW - 600)
        s, ex = state(), FakeExchange()
        steep = {"LINKUSD": days(step=0.01)}
        with using(only(ema="ext|coin|50|20", cap=1, capWin="1d")), patch.object(config, "COINDCX_LIVE_BREAKS", False):
            live.tick(s, ex, [one, two], NOW, **dict(HOOKS, price_now=lambda sym: 100.0,
                                                     history=lambda sym, now: steep.get(sym, days())))
        self.assertEqual([s["orders"][r["id"]]["status"] for r in (one, two)], ["skipped", "pending"])


class History(unittest.TestCase):
    def test_read_once_a_tick_and_far_enough_back(self):
        calls = []

        def klines(pair, interval, start, end):
            calls.append((pair, interval, (end - start) // DAY))
            return days()
        with patch.object(live.bitunix_data, "klines", klines), patch.dict(live._HISTORY, {"now": None, "rows": {}}), using(slot1()):
            for sym in ("BTCUSD", "LINKUSD", "BTCUSD"):
                live.daily_history(sym, NOW)
            live.daily_history("BTCUSD", NOW + 120)
        self.assertEqual(calls, [("BTCUSDT", "1d", 400), ("LINKUSDT", "1d", 400), ("BTCUSDT", "1d", 400)])

    def test_as_many_days_as_the_strategies_need(self):
        for rows, days_read in (((), 320), ((only(vol=1.2, adx="gt|40"),), 320), ((slot1(),), 400), ((only(ema="cross|coin|9-21"),), 320),
                                ((only(ema="with|btc|233"),), 1000), ((slot1(), only(ema="stack|coin"), only(ema="with|coin|100")), 800)):
            self.assertEqual(filters.days_needed(rows), days_read, rows)

    def test_those_days_read_the_same_as_the_whole_history(self):
        dice, long, close = random.Random(23), [], 100.0
        for i in range(1000):
            close *= 1 + dice.uniform(-0.05, 0.051)
            long.append([i * DAY, close, close * (1 + dice.uniform(0, 0.04)), close * (1 - dice.uniform(0, 0.04)), close])
        for check, row in ((filters.check_ema, "ext|coin|50|20"), (filters.check_volatility, 1.2), (filters.check_adx, "gt|40")):
            of = {"ema": row} if check is filters.check_ema else {}
            whole, needed = (check(row, "long", rows, "X") for rows in (long, long[-filters.days_needed([of]):]))
            self.assertAlmostEqual(whole[1], needed[1], places=4, msg=row)
            self.assertEqual(whole[0], needed[0])


if __name__ == "__main__":
    unittest.main()
