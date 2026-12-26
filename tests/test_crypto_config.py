import os
import unittest
from unittest.mock import patch


class CryptoConfigTests(unittest.TestCase):
    def test_default_distance_window_alerts_within_a_fifth_of_a_percent(self):
        # Distance is measured to the entry edge, so this is how close price
        # has to come to the level actually traded before an alert fires.
        with patch.dict(os.environ, {"VICTUS_TIMEFRAME": "4h"}, clear=True):
            import config

            self.assertEqual(config.MIN_DISTANCE_PCT, 0.0)
            self.assertEqual(config.MAX_DISTANCE_PCT, 0.20)

    def test_watchlist_groups_are_composed_without_duplicates(self):
        with patch.dict(os.environ, {}, clear=True):
            import config

            self.assertEqual(len(config.CRYPTO_WATCHLIST), 42)
            self.assertLessEqual(len(config.CRYPTO_WATCHLIST), 100)
            self.assertEqual(
                config.WATCHLIST,
                config.CRYPTO_WATCHLIST
                + config.OTHER_WATCHLIST
                + config.XSTOCK_WATCHLIST,
            )
            self.assertEqual(len(config.WATCHLIST), len(set(config.WATCHLIST)))

    def test_xstock_list_is_the_2026_11_08_review(self):
        # lakky, 2026-11-08: >= 1M a day on Delta and no pump/dump chart
        # (research/coin_list_review.py). SOXL failed the chart; META, NVDA
        # and MRVL the volume; QQQ came in.
        with patch.dict(os.environ, {}, clear=True):
            import config

            # 2026-12-09 (lakky): xStocks, gold and silver removed - crypto only.
            self.assertEqual(config.XSTOCK_WATCHLIST, [])
            self.assertEqual(config.OTHER_WATCHLIST, [])

    def test_coin_list_review_removals_are_gone(self):
        # lakky, 2026-11-08: pump/dump charts and coins under 100M a day.
        with patch.dict(os.environ, {}, clear=True):
            import config

            # FIL, AVAX, TAO and AAVE came back on 2026-11-14, ONDO on 2026-11-29.
            for symbol in ("QNTUSD", "RLCUSD", "STRKUSD", "BTWUSD", "SOXLBUSD", "METAXUSD",
                           "NVDAXUSD", "MRVL/USDT:USDT"):
                self.assertNotIn(symbol, config.WATCHLIST)
                self.assertNotIn(symbol, config.DELTA_LISTED_SYMBOLS)

    def test_top30_additions_2026_11_14(self):
        # lakky, 2026-11-14: the top 30 by volume on both CoinDCX and Delta, Bitunix perp, no pump/dump
        # chart (research/top30_brokers.py). Delta lists all six, so they are not NOT_DELTA_LISTED.
        with patch.dict(os.environ, {}, clear=True):
            import config

            for symbol in ("AVAXUSD", "INJUSD", "AAVEUSD", "TAOUSD"):
                self.assertIn(symbol, config.CRYPTO_WATCHLIST)
                self.assertIn(symbol, config.DELTA_LISTED_SYMBOLS)
                self.assertIn(symbol, config.BITUNIX_SYMBOLS)
            for symbol in ("JCTUSD", "AKEUSD", "IRYSUSD", "BTWUSD", "AINUSD", "INITUSD", "PUMPUSD"):
                self.assertNotIn(symbol, config.WATCHLIST)

    def test_consistency_additions_2026_11_29(self):
        # lakky, 2026-11-29: steady CoinDCX volume (median day >= 10M over 30 and 90
        # days), Bitunix perp, no pump/dump or messy candles (part vol-consistency /
        # candle-quality). Five are not on Delta; the messy ones stay out.
        with patch.dict(os.environ, {}, clear=True):
            import config

            # 2026-12-09 (lakky): only these six stay; the other 15 were trimmed.
            added = ["TRUMPUSD", "XMRUSD", "TRXUSD", "XLMUSD", "DOTUSD", "FILUSD"]
            for symbol in added:
                self.assertIn(symbol, config.CRYPTO_WATCHLIST)
                self.assertIn(symbol, config.BITUNIX_SYMBOLS)
            # 2026-12-10 (lakky, CoinDCX only): FET ICP CRV ATOM back, not on Delta.
            self.assertEqual(config.NOT_DELTA_LISTED_CRYPTO, {"FETUSD", "ICPUSD", "XAUUSD", "XAGUSD"})
            for symbol in ("PENGUUSD", "FARTCOINUSD", "AEROUSD", "AKEUSD", "QNTUSD", "BTWUSD", "PONSUSD", "STRKUSD",
                           "USELESSUSD", "WLFIUSD", "XPLUSD", "HBARUSD", "DASHUSD", "PUMPUSD", "LITUSD"):
                self.assertNotIn(symbol, config.WATCHLIST)

    def test_fill50_additions_2026_12_10(self):
        # lakky, 2026-12-10: CoinDCX only, up to 50 (research/fill50_audit.py, part fill50).
        with patch.dict(os.environ, {}, clear=True):
            import config

            for symbol in ("1000SHIBUSD", "ZROUSD", "ICPUSD", "APTUSD", "FETUSD", "ETHFIUSD",
                           "OPUSD", "LTCUSD", "ONDOUSD", "ARBUSD", "ETCUSD"):
                self.assertIn(symbol, config.CRYPTO_WATCHLIST)
                self.assertIn(symbol, config.BITUNIX_SYMBOLS)

    def test_quality_removals_2026_12_26(self):
        # lakky, 2026-12-26: "yes remove it i dont want to compromise on quality" - failed that day's fill50 audit.
        with patch.dict(os.environ, {}, clear=True):
            import config

            for symbol in ("1000BONKUSD", "ATOMUSD", "JUPUSD", "CRVUSD", "TIAUSD"):
                self.assertNotIn(symbol, config.WATCHLIST)
                self.assertNotIn(symbol, config.DELTA_LISTED_SYMBOLS)
                self.assertNotIn(symbol, config.NOT_DELTA_LISTED_CRYPTO)

    def test_gold_silver_on_coindcx_2026_12_10(self):
        # lakky, 2026-12-10 card "Add gold + silver (XAU, XAG)": in the bot's list, not crypto anywhere else.
        with patch.dict(os.environ, {}, clear=True):
            import config
            import coindcx_demo
            import daily_backtest_summary
            import scanner

            for symbol in ("XAUUSD", "XAGUSD"):
                self.assertIn(symbol, config.CRYPTO_WATCHLIST)
                self.assertIn(symbol, config.BITUNIX_SYMBOLS)
                self.assertIn(symbol, config.COMMODITY_SYMBOLS)
                self.assertEqual(daily_backtest_summary.market_class(symbol), daily_backtest_summary.MARKET_OTHER)
                self.assertFalse(scanner.trend_filter_applies(symbol))
            self.assertEqual(coindcx_demo.coindcx_pair("XAUUSD"), "B-XAU_USDT")
            self.assertEqual(coindcx_demo.coindcx_pair("XAGUSD"), "B-XAG_USDT")
            self.assertTrue(scanner.trend_filter_applies("BTCUSD"))

    def test_non_delta_xstock_symbols_are_gone(self):
        # 2026-09-16: none of these five is listed on Delta, where Shiva trades.
        with patch.dict(os.environ, {}, clear=True):
            import config

            for symbol in (
                "BZ/USDT:USDT",
                "SAMSUNG/USDT:USDT",
                "AXTI/USDT:USDT",
                "SLX/USDT:USDT",
                "MSFT/USDT:USDT",
            ):
                self.assertNotIn(symbol, config.WATCHLIST)

    def test_non_delta_symbols_from_the_volume_sweep_are_gone(self):
        # Not listed on Delta, so not a trade Shiva can take (2026-09-15 cut).
        with patch.dict(os.environ, {}, clear=True):
            import config

            for symbol in ("CL/USDT", "KORU/USDT", "ACE/USDT"):
                self.assertNotIn(symbol, config.CRYPTO_WATCHLIST)

    def test_every_crypto_symbol_is_delta_listed(self):
        # The 2026-09-15 cut's whole point: no crypto symbol should scan,
        # and therefore alert, for a venue Shiva does not trade on any more.
        with patch.dict(os.environ, {}, clear=True):
            import config

            # 2026-10-13: the CoinDCX 100M+ additions Delta does not list are
            # the only exception, and they are named.
            self.assertEqual(
                set(config.CRYPTO_WATCHLIST) - config.DELTA_LISTED_SYMBOLS,
                config.NOT_DELTA_LISTED_CRYPTO,
            )

    def test_every_watchlist_symbol_is_delta_listed(self):
        # 2026-09-16: the xStock cut extended the same rule to the whole
        # watchlist, not just crypto - WATCHLIST is now exactly
        # DELTA_LISTED_SYMBOLS, xStock included.
        with patch.dict(os.environ, {}, clear=True):
            import config

            self.assertEqual(
                set(config.WATCHLIST) - config.NOT_DELTA_LISTED_CRYPTO,
                config.DELTA_LISTED_SYMBOLS,
            )

    def test_thin_volume_symbols_are_removed(self):
        # Measured over 96 30m candles: all ten traded under
        # 11,000 per candle against a watchlist median near 200,000, and
        # several had candles with no trades at all.
        with patch.dict(os.environ, {}, clear=True):
            import config

            for symbol in (
                "FLNC/USDT:USDT",
                "IBM/USDT:USDT",
                "PHAROS/USDT",
                "SOXX/USDT:USDT",
                "NVDL/USDT:USDT",
                "BABA/USDT:USDT",
                "DELL/USDT:USDT",
                "AVGO/USDT:USDT",
                "TAIKO/USDT",
                "TQQQ/USDT:USDT",
                "OPENAI/USDT:USDT",
                "AMZNXUSD",
                # Not thin but dead: unlisted, last candle ten days old.
                "VANRY/USDT",
                # The token is thin even where the ETF behind it is not.
                "SPYXUSD",
            ):
                self.assertNotIn(symbol, config.WATCHLIST)

    def test_sector_context_survives_dropping_a_watchlist_symbol(self):
        # SOXX is both a scanned symbol and the sector reference for the
        # semiconductor names. Dropping it from the watchlist must not take
        # the sector context with it - that comes from the listed ETF.
        import xstock_hybrid_rating as rating

        self.assertEqual(rating.XSTOCK_UNDERLYINGS["INTCBUSD"]["sector"], "SOXX")

    def test_low_volume_and_unlisted_crypto_symbols_are_removed(self):
        with patch.dict(os.environ, {}, clear=True):
            import config

            removed_symbols = {
                "EVAAUSD",
                "BILLUSD",
                # RIVERUSD is gone from this list: re-measured on
                # 2026-09-01 at $6.8M over seven days on Delta, and it
                # answered with 1,000 candles. As the sweep test above
                # says, a removal is only as good as the last measurement.
                "VELVET/USDT",
                "T/USDT",
                "MUSD",
                "TRIA/USDT",
                "MAGMA/USDT",
                "SXT/USDT",
                "CVX/USDT:USDT",
                "THE/USDT",
                "FET/USDT",
                "DODO/USDT",
                "AIOTUSD",
                "SYN/USDT",
                "LIT/USDT",
                "RIF/USDT",
            }
            self.assertTrue(removed_symbols.isdisjoint(config.WATCHLIST))

    def test_crypto_slx_is_excluded_to_avoid_xstock_symbol_collision(self):
        # SLX/USDT:USDT itself came out of XSTOCK_WATCHLIST entirely on
        # 2026-09-16 (not on Delta), but the collision it was named for
        # still matters: CRYPTO_WATCHLIST must never carry the bare
        # SLX/USDT contract, since scanner.active_watchlist() cannot tell
        # it apart from the xStock symbol by suffix alone.
        with patch.dict(os.environ, {}, clear=True):
            import config

            self.assertNotIn("SLX/USDT", config.CRYPTO_WATCHLIST)
            self.assertNotIn("SLX/USDT:USDT", config.XSTOCK_WATCHLIST)

    def test_active_watchlist_blocks_misidentified_xstock_contracts(self):
        import scanner

        symbols = scanner.active_watchlist()

        self.assertNotIn("BZ/USDT:USDT", symbols)
        self.assertNotIn("SLX/USDT:USDT", symbols)


if __name__ == "__main__":
    unittest.main()
