"""The test years' replay (research/fibtl_rebuild_2020.py): names, candles and dates."""
import io
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research"))

import config  # noqa: E402
import fibtl_rebuild_2020 as old  # noqa: E402
from zone_rebuild import news_overlap  # noqa: E402


def zipped(text):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("x.csv", text)
    return out.getvalue()


class TestYears(unittest.TestCase):
    def test_binance_name(self):
        self.assertEqual(old.binance_name("BTC"), ("BTCUSDT", 1))
        self.assertEqual(old.binance_name("1000PEPE"), ("PEPEUSDT", 1000))

    def test_parse_units_multiplier_and_bad_rows(self):
        text = ("open_time,open,high,low,close\n1577836800000,2,3,1,2.5,9\n1735689600000000,2,3,1,2.5,9\n"
                "1577836900000,2,3,1,2.5,9\n1577923200000,0,3,1,2.5,9\n")
        self.assertEqual(old.parse(text, 10, 86400), [[1577836800, 20, 30, 10, 25], [1735689600, 20, 30, 10, 25]])

    def test_candles_are_joined_in_order_and_stop_at_the_last_month(self):
        files = {f"data/spot/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-{m}.zip": f"{t}000,1,1,1,1\n"
                 for m, t in (("2020-02", 1580515200), ("2020-01", 1577836800), ("2024-01", 1704067200))}
        listing = "".join(f"<Key>{k}</Key><Key>{k}.CHECKSUM</Key>" for k in files).encode()

        def fetch(url):
            return listing if "?prefix=" in url else zipped(files[url[len(old.BASE) + 1:]])

        with mock.patch.object(old, "fetch", fetch):
            self.assertEqual([c[0] for c in old.candles("BTC", "1d")], [1577836800, 1580515200])

    def test_faded_coins_are_not_on_the_watchlist(self):
        live = {s[:-3] for s in config.WATCHLIST}
        self.assertEqual(len(old.FADED), len(set(old.FADED)))
        self.assertFalse(live & set(old.FADED))

    def test_news_dates_reach_back_to_2020(self):
        cpi = pd.Timestamp("2022-06-10 08:30", tz="America/New_York").timestamp()
        self.assertTrue(news_overlap(cpi, cpi + 60))
        self.assertFalse(news_overlap(cpi + 7200, cpi + 7260))


if __name__ == "__main__":
    unittest.main()
