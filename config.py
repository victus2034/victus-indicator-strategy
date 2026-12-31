import math
import os
from datetime import time as datetime_time


def env_int(name, default):
    value = os.getenv(name, "").strip()
    try:
        return int(value) if value else default
    except ValueError:
        return default


def env_float(name, default):
    value = os.getenv(name, "").strip()
    try:
        return float(value) if value else default
    except ValueError:
        return default


def env_flag(name, default=False):
    value = os.getenv(name, "").strip().lower()
    if not value:
        return default
    return value in {"1", "true", "yes", "on"}


# Cut to the Delta contracts worth scanning, 2026-09-01. The watchlist had
# grown to 119 scanned symbols, 30% of which traded under $50,000 a day on
# Delta - a zone drawn on a book that thin is a level nobody can be filled
# in. Ranked every Delta perpetual by seven-day traded value (a single
# session misranks badly: TAC printed 6% of its weekly average that day)
# and kept the 31 that earn the scan.
#
# Every symbol not listed on Delta India came out on 2026-09-15, when Shiva
# stopped trading anywhere else; what is left is DELTA_LISTED_SYMBOLS's crypto half.
CRYPTO_WATCHLIST = [
    # 2026-10-16 (lakky): kept only coins averaging >= 100M USDT a day over
    # BOTH the last 7 and the last 30 days on CoinDCX or Delta, with a Bitunix
    # perp (research/volume_7d_30d_probe.py, part volume; research/out/volume/).
    # Removed 19: BCH, AKE, ARB, LTC, TRUMP, INJ, APT, MAGIC, GTC, ZRO, TIA,
    # OGN, W, S, BAT, CAP, RSR, CT, DOS. Added RLC. Delta alone passes only
    # BTC, ETH and SOL; CoinDCX decides the rest.
    # 2026-11-08 (lakky): same volume rule plus a pump/dump chart check - no
    # 40%+ day, no 10x volume day, listed 90+ days (research/coin_list_review.py,
    # part coin-list; research/out/coin_list/). Removed 9: QNT, RLC, STRK, BTW
    # (pump/dump and low volume), FIL, AVAX, TAO, AAVE, ONDO (under 100M).
    # No adds: PUMP has no Bitunix perp; JCT, AKE, AIN are pump/dump charts.
    # 2026-11-14 (lakky, "make sure top30 cryptos are available in coindcx and
    # delta"): the market's top 30 by 30-day CoinDCX volume that Delta lists too
    # (research/top30_brokers.py, part top30; research/out/top30/). The scanner's
    # 16 are all in it; of the other 14 lakky took the 6 with a Bitunix perp and
    # no pump/dump chart: AVAX, INJ, FIL, AAVE, TAO, ARB (82-115M a day, so under
    # the 100M rule above for all but AVAX). Left out: JCT, AKE, IRYS, BTW, AIN,
    # INIT, TRUMP (pump/dump charts) and PUMP (no Bitunix perp).
    "BTCUSD",
    "ETHUSD",
    "ZECUSD",
    "SOLUSD",
    "XRPUSD",
    "NEARUSD",
    "HYPEUSD",
    "DOGEUSD",
    "SUIUSD",
    "UNIUSD",
    "BNBUSD",
    "ENAUSD",
    "1000PEPEUSD",
    "WLDUSD",
    "ADAUSD",
    "LINKUSD",
    "AVAXUSD",
    "INJUSD",
    "AAVEUSD",
    "TAOUSD",
    # 2026-12-09 (lakky): trimmed to the top 30 by volume AND market cap on CoinDCX+Delta, plus TRX XMR XLM WLD INJ TRUMP;
    # removed FIL ARB BCH ONDO ZRO DOT ASTER PENGU APT SHIB ETHFI OP ETC FARTCOIN BONK.
    # 2026-11-29 (lakky, "add those"): volume CONSISTENCY, not the 100M average -
    # median day >= 10M over 30 and 90 days, >= 80% of the last 30 days and >= 70% of
    # the last 90 at that level (research/volume_consistency_audit.py, part
    # vol-consistency), a Bitunix perp, no pump/dump chart and no candles messier
    # than the worst live coin (research/candle_quality_audit.py, part candle-quality).
    # Added 22 (tier = median day, M USDT): 50M TRUMP; 25M BCH XMR ONDO TRX ZRO XLM
    # DOT; 10M ASTER PENGU APT SHIB ETHFI OP ETC FARTCOIN BONK FET ICP CRV AERO ATOM
    # (the last five not on Delta). Left out: AKE QNT BTW PONS STRK USELESS WLFI XPL
    # (messy candles / pump-dump), LTC HBAR TIA DASH VVV (a 10x+ volume day), PUMP LIT
    # (no Bitunix perp). No live coin removed: all 22 are steady at 25M+.
    "TRUMPUSD",
    # 2026-12-09 (lakky, top 50 audit part top50: in the volume AND market-cap top 50, steady, 180+ days, no pump/dump):
    "ASTERUSD",
    "BCHUSD",
    "VVVUSD",
    # 2026-12-09 (lakky, "okay do it"): the audit's safe picks - steady volume, 400+ days, no pump/dump.
    "DOTUSD",
    "FILUSD",
    "XMRUSD",
    "TRXUSD",
    "XLMUSD",
    # 2026-12-10 (lakky: "for now only coindcx ... top 50"): CoinDCX only, Delta not needed. Deeper audit of the
    # top 150 CoinDCX coins by volume or market cap (research/fill50_audit.py, part fill50): steady volume (median
    # day >= 10M), 180+ days, no 40%+ day, no 10x volume day, market cap, Bitunix perp, candles no messier than the
    # scanned ones. Clean 10: SHIB ZRO ICP APT FET ETHFI ATOM CRV OP BONK.
    "1000SHIBUSD",
    "ZROUSD",
    "ICPUSD",
    "APTUSD",
    "FETUSD",
    "ETHFIUSD",
    "OPUSD",
    # Near misses: one 11-14x volume day, but no big price day, steady volume, 400+ days old.
    "LTCUSD",
    "ONDOUSD",
    "ARBUSD",
    "ETCUSD",
    # 2026-12-26: BONK ATOM JUP CRV (volume not steady at 10M a day any more) and TIA (17x volume day 16 Oct) went out
    # by that day's fill50 audit and came back an hour later (lakky: "add those again which we removed"): taking them
    # out had also erased their past trades from the journal's backtest.
    "ATOMUSD",
    "CRVUSD",
    "JUPUSD",
    "1000BONKUSD",
    "TIAUSD",
    # 2026-12-26 (lakky: "if you find PUMP and LIT anywhere then take its data"): both pass the fill50 checks but have
    # no Bitunix perp, so their candles are CoinDCX's own (COINDCX_CANDLE_STARTS, coindcx_data.py).
    "PUMPUSD",
    "LITUSD",
    # 2026-12-10 (lakky, card "Add gold + silver (XAU, XAG)"): CoinDCX lists gold B-XAU_USDT and silver
    # B-XAG_USDT (research/coindcx_instruments.py, part dcx-list); the CoinDCX self-test on XAUUSD passed every
    # step (buy, stop, stop move, exit). Here so the bot trades them and their candles come from Bitunix
    # (XAUUSDT / XAGUSDT). Not crypto: COMMODITY_SYMBOLS keeps the crypto-only rules off them.
    "XAUUSD",
    "XAGUSD",
]
# Gold and silver inside CRYPTO_WATCHLIST: no crypto 24h-move / BTC-ETH-SOL warning, no crypto daily
# trend filter, and the reports class them "other" (daily_backtest_summary.OTHER_DISPLAY_SYMBOLS).
COMMODITY_SYMBOLS = {"XAUUSD", "XAGUSD"}

# Crypto Bitunix lists but Delta does not. The 2026-10-13 six (W, OGN, DOS,
# MAGIC, BAT, CT) all left in the 2026-10-16 volume cut, so it is empty.
# 2026-12-09 (lakky): FET ICP CRV AERO ATOM (the 2026-11-29 no-Delta five) dropped.
# 2026-12-10 (lakky, CoinDCX only): FET ICP CRV ATOM back (fill50 audit).
NOT_DELTA_LISTED_CRYPTO: set[str] = {"FETUSD", "ICPUSD", "CRVUSD", "ATOMUSD", "PUMPUSD", "LITUSD", "XAUUSD", "XAGUSD"}   # Delta has XAUT, not XAU / XAG

# Non-crypto contracts, kept apart from the crypto list.
# XAUT replaced PAXG here: both are gold, and XAUT traded $3.0B over seven days
# against PAXG's $749M.
OTHER_WATCHLIST: list[str] = []  # 2026-12-09 (lakky): XAUT and SLVON removed - crypto only

# NVDAXUSD is back. It was dropped with QQQX, EWYB, DRAMB and CBRSB for having
# no live data, but a re-audit on 2026-09-01 - two rounds 30s apart, the same
# method that removed them - had all five answering from delta_india. The
# fetch chain reaches Delta directly now, so that finding no longer holds.
#
# BZ, SAMSUNG, AXTI, SLX and MSFT dropped 2026-09-16: not listed on Delta.
XSTOCK_WATCHLIST: list[str] = []  # 2026-12-09 (lakky): TSLA, SNDK, QQQ removed - crypto only

WATCHLIST = CRYPTO_WATCHLIST + OTHER_WATCHLIST + XSTOCK_WATCHLIST

# Which venue each scanned symbol is actually traded on, so an alert can say
# where to go and place it. Delta India lists all 33.
#
# This is a static list on purpose. Delta's listings drift, but a live lookup
# on every run would make an alert depend on a third API being up, and the
# venue of a symbol is not something that should change mid-session. Re-audit
# it against /v2/products when the watchlist is next reviewed.
DELTA_LISTED_SYMBOLS = {
    "BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "HYPEUSD",
    "ZECUSD", "DOGEUSD", "UNIUSD", "LINKUSD",
    "BNBUSD",
    # 2026-10-13 CoinDCX 100M+ additions that Delta lists too (/v2/products).
    "NEARUSD", "SUIUSD", "ENAUSD", "WLDUSD",
    "1000PEPEUSD", "ADAUSD",
    # 2026-11-14 top-30 additions; all six are live Delta perps (part top30).
    "AVAXUSD", "INJUSD", "AAVEUSD", "TAOUSD",
    # 2026-11-29 consistency additions that are live Delta perps (part vol-consistency).
    "ASTERUSD", "BCHUSD", "VVVUSD",
    "DOTUSD", "FILUSD", "JUPUSD",
    "TRUMPUSD",
    "XMRUSD",
    "TRXUSD",
    "XLMUSD",
    # 2026-12-10 fill50 additions that are Delta perps (top50 audit's Delta list; 1000SHIB / 1000BONK as before).
    "1000SHIBUSD", "ZROUSD", "APTUSD", "ETHFIUSD", "OPUSD", "1000BONKUSD",
    "LTCUSD", "ONDOUSD", "ARBUSD", "ETCUSD", "TIAUSD",
}

DELTA_API_BASE_URL = "https://api.india.delta.exchange"
# Where the crypto alert candles come from: "bitunix" (default since
# 2026-10-05, Lakky's call) or "delta". Delta prints thin and zero-volume
# candles on the small coins (ZORA: 478 zero-volume 30m bars in 60 days) that
# TradingView's other books do not; Bitunix had none. Backtest in
# research/out/bitunix/: zone alerts -82R on Bitunix vs -87R on Delta, fib/TL
# ~100R better, both graded on Delta candles with Delta fees.
# Delta stays the venue the trades are taken on, so the backtest still grades
# on Delta candles and the fees stay Delta's whichever source draws the zones.
# Covers the zone scanners (4h and 30m), entry_confirm and the fib/trendline
# scanner. Since 2026-10-09 (Lakky) the xStocks too, off the stock futures
# Bitunix lists under the plain ticker (BITUNIX_XSTOCK_PAIRS). "Other" stays on
# Delta: SLVON is a silver ETF token Bitunix does not list (its XAG is spot
# silver, a different price), and XAUT is not an xStock.
CRYPTO_CANDLE_SOURCE = (os.getenv("VICTUS_CRYPTO_CANDLE_SOURCE", "bitunix").strip().lower() or "bitunix")
if CRYPTO_CANDLE_SOURCE not in {"delta", "bitunix"}:
    raise ValueError(f"VICTUS_CRYPTO_CANDLE_SOURCE must be delta or bitunix, not {CRYPTO_CANDLE_SOURCE!r}")
BITUNIX_API_BASE_URL = "https://fapi.bitunix.com"
# Bitunix allows 10 requests a second per IP; stay a little under it.
BITUNIX_MIN_REQUEST_GAP_SECONDS = env_float("VICTUS_BITUNIX_MIN_REQUEST_GAP_SECONDS", 0.12)
# Every crypto watchlist symbol, checked against Bitunix's trading_pairs on
# 2026-10-05 (all 23 listed as <base>USDT); the 27 CoinDCX additions all OPEN on
# 2026-10-13; RLC listed on 2026-10-16. Re-check when CRYPTO_WATCHLIST changes.
# The xStocks are not "<Delta name>T" on Bitunix but the stock's own ticker,
# so each has its pair here. All six listed and OPEN on 2026-10-09
# (research/xstock_bitunix_probe.py, research/out/xstock/).
BITUNIX_XSTOCK_PAIRS = {
    "TSLAXUSD": "TSLAUSDT",
    "SNDKBUSD": "SNDKUSDT",
    "QQQXUSD": "QQQUSDT",       # listed, 230 days of 1d candles (2026-11-08)
}
# Coins Bitunix does not list: their candles come from CoinDCX, from this day on (its first candle of the coin as it is
# now; LIT was another coin, Litentry, until Jan 2025 and those candles are still served under the name).
COINDCX_CANDLE_STARTS = {
    "PUMPUSDT": 1762300800,    # 2025-11-05
    "LITUSDT": 1773705600,     # 2026-03-17
}
BITUNIX_SYMBOLS = set(CRYPTO_WATCHLIST) | set(BITUNIX_XSTOCK_PAIRS)
USE_LIVE_TICKER = env_flag("VICTUS_USE_LIVE_TICKER")
PRIMARY_EXCHANGE_ID = "binance"
# Last-resort venues after Bitunix and Delta. Binance is geo-blocked from
# GitHub Actions runners, so the rest are what a CI scan actually reaches.
EXCHANGE_IDS = ["binance", "kucoin", "okx", "bybit", "mexc", "bitget", "lbank", "coinex"]
TIMEFRAME = os.getenv("VICTUS_TIMEFRAME", "4h").strip() or "4h"
# Crypto trades around the clock, so 500 30m candles is only ten days.
# A zone from three weeks ago was not being ignored - it was not in the
# data at all, and no amount of zone logic can find a candle that was
# never fetched. Measured over sixty days on ten majors: at 500 bars the
# oldest level price actually returned to was 6 days old and 65 zones
# were alertable; at 1500 it was 29 days and 76. Going further to 2880
# bought only three more, so this is where the curve flattens.
#
# Bitunix pages 200 candles per request, Delta 4000.
OHLCV_LIMIT = env_int("VICTUS_OHLCV_LIMIT", 1500)

SWING_LENGTH = 10
ATR_PERIOD = 50
BOX_WIDTH = 2.5
# Raised with the lookback above. The cap keeps the NEWEST zones, so at
# 20 it discarded precisely the old levels the longer window exists to
# find - every one of six majors produced 19-32 zones a side at 1500
# bars. 60 leaves headroom above that.
HISTORY_OF_ZONES_TO_KEEP = env_int("VICTUS_HISTORY_OF_ZONES_TO_KEEP", 60)
# Matches the Pine indicator's f_check_overlapping, which rejects a new zone
# whose midpoint sits within atr * 2 of an existing one.
OVERLAP_ATR = 2.0

# Distance is measured to the entry edge - the one price reaches first -
# so this is "how far is price from the level I would actually trade".
# Alert as soon as a symbol comes within MAX_DISTANCE_PCT of it.
MIN_DISTANCE_PCT = env_float("VICTUS_MIN_DISTANCE_PCT", 0.0)
MAX_DISTANCE_PCT = env_float("VICTUS_MAX_DISTANCE_PCT", 0.20)
REARM_FACTOR = 1.25
# 0 disables the over-touch veto. The Pine indicator counts no touches and
# never retires a zone for being revisited - only a close through it kills the
# zone - so any positive value here drops levels the chart still shows.
# Back-to-back candles sitting on a zone mean price is grinding through it
# rather than reacting to it - thin volume, no rejection. Two consecutive
# touching candles retire the zone. This is deliberately stricter than the
# Pine indicator, which has no touch veto at all: the indicator draws every
# level, this decides which are worth an alert.
# ---------------------------------------------------------------------------
# Zone construction. Backtested 2026-09-06 over 42 symbols / 187 days of 30m;
# see ZONE_GEOMETRY_BACKTEST_FINDINGS.md for the table behind each default.
#
# ZONE_GEOMETRY "atr"  the fixed atr * (BOX_WIDTH/10) band. Production, and still
#                      the best arm on total net R.
#              "wick"  Shiva_Indicator_v7.pine's geometry - the pivot candle's
#                      wick, with the near edge pulled to the nearest body edge
#                      within ZONE_BASE_EXTRA bars. LIVE since 2026-09-06, on
#                      Shiva's call after reading it on chart. The ATR band still
#                      shows more total R in backtest (67.5 vs 54.3 over 187 days
#                      of 30m) but the same net expectancy per trade, on ~15%
#                      fewer trades and with less than half the same-bar
#                      stop/target collisions - so its number rests on far less
#                      that bar data cannot verify.
#
# The wick geometry is NOT a drop-in. Flipping this flag alone, leaving the close
# break rule and OVERLAP_ATR 2.0 in place, was the single worst configuration
# measured - 0.020 net expectancy against 0.058 for the ATR band. It needs
# ZONE_BREAK_ON_WICK and the tighter overlap below to reach 0.055. Change these
# together or not at all.
ZONE_GEOMETRY = os.getenv("VICTUS_ZONE_GEOMETRY", "wick").strip().lower() or "wick"

# base_extra was tuned by eye on a 30m chart: 5 bars each side of the pivot. It
# was never re-derived for 4h - 5 bars means 2.5 hours on 30m and 20 hours on
# 4h, an 8x difference in what the window actually searches, and only the 30m
# figure has five worked examples behind it (EX1-EX5). EX6, the one 4h example,
# does not independently pin the count: its own base window holds exactly one
# real neighbouring candle, so anything from 1 to 10 reproduces it identically
# and the base=5 default was never actually exercised by that example either.
#
# Fix: derive the bar count from a fixed real-world window instead of a flat
# bar count, so every timeframe gets the same-DURATION search rather than the
# same bar count. The window is BASE_WINDOW_MINUTES = 150 - exactly what 5 bars
# on 30m already is (5 * 30 = 150), so the 30m default is unchanged: this is a
# re-derivation of the untested case, not a retuning of the tested one.
#
#   30m (30 min/bar):  round(150/30)  = 5   <- unchanged, still what EX1-EX5 pin
#   4h  (240 min/bar): round(150/240) = 1   <- was 5 (20h window), now 1 (2.5h)
#   15m:               round(150/15) = 10  (clamped at the ceiling)
#   1h:                round(150/60) = 3
#   1d:                round(150/1440) = 0 -> floored to 1
#
# Floored at 1, never 0: 0 is the one value proven wrong on 30m (misses EX5 by
# 0.18, see Shiva_Indicator_v7.pine) and EX6 needs at least 1 to find its own
# neighbouring candle. Ceiling at 10 matches the original manual input's range.
# This is a principled default, not a second independently-tuned constant - 4h
# has one worked example, not five, so treat it as a starting point rather than
# a measured value the way 30m's 5 is.
TIMEFRAME_MINUTES = {
    "1m": 1, "3m": 3, "5m": 5, "15m": 15, "30m": 30,
    "1h": 60, "2h": 120, "4h": 240, "6h": 360, "12h": 720,
    "1d": 1440, "d": 1440, "1w": 10080, "w": 10080,
}
BASE_WINDOW_MINUTES = 150  # = 5 bars * 30 min - the 30m default, unchanged


def auto_base_extra(timeframe_minutes):
    if not timeframe_minutes or timeframe_minutes <= 0:
        return 5
    bars = math.floor(BASE_WINDOW_MINUTES / timeframe_minutes + 0.5)  # round half up
    return max(1, min(10, int(bars)))


ZONE_BASE_EXTRA = env_int(
    "VICTUS_ZONE_BASE_EXTRA",
    auto_base_extra(TIMEFRAME_MINUTES.get(TIMEFRAME.strip().lower())),
)

# When the ring buffer is full, drop the weakest zone rather than the oldest.
# The original FIFO throws away exactly the old untouched zones the strategy
# calls strongest. Measured effect on P&L is nil - it evicts zones already spent
# - but it is what keeps long-dormant levels alive, which is the point.
# A wick through the far edge kills the zone, rather than a close through it.
# Essential to the wick geometry rather than cosmetic: with the close rule the
# wick construction nets 0.020 per trade, with this it nets 0.055. Zones die
# sooner and there are ~30% fewer of them, which is where the gain comes from.
# Meaningless under "atr", which is why it follows the geometry by default.
ZONE_BREAK_ON_WICK = env_flag("VICTUS_ZONE_BREAK_ON_WICK", ZONE_GEOMETRY == "wick")

ZONE_EVICT_WEAKEST = env_flag("VICTUS_ZONE_EVICT_WEAKEST", True)

# Restart the minimum-age clock on every touch, so MIN_ZONE_AGE_CANDLES means
# "untouched for this long" rather than "created this long ago". Worth +7% on net
# expectancy, and it gets there by removing trades on zones price is already
# working rather than by adding any.
ZONE_CLOCK_RESTARTS_ON_TOUCH = env_flag("VICTUS_ZONE_CLOCK_RESTARTS_ON_TOUCH", True)

# Wick zones are thinner than ATR bands, so their midpoints crowd this filter
# harder and real structure goes undrawn at the original 2.0. Measured over 187
# days: 1.0 gives 983 trades for 54.3 net R against 855 for 46.7 at 2.0, same
# expectancy per trade. Kept at 2.0 for the ATR band, which was tuned around it.
OVERLAP_ATR = env_float("VICTUS_OVERLAP_ATR", 1.0 if ZONE_GEOMETRY == "wick" else OVERLAP_ATR)

# ---------------------------------------------------------------------------
# Matching Shiva_Indicator_v7.pine exactly. The point of running the wick
# geometry live is to see its mistakes in the alerts, which only works if the
# alerts are the ones the chart would fire. Each value below tracks the
# indicator's own default when the geometry is "wick", and keeps the scanner's
# long-standing value when it is "atr".

# Pine's ta.atr is Wilder's RMA. This module used a simple rolling mean, which
# is a different number - it feeds the overlap filter, so the two disagreed
# about which zones to reject. "sma" restores the old behaviour.
ATR_METHOD = os.getenv("VICTUS_ATR_METHOD", "rma").strip().lower() or "rma"

# v7 keeps 50 per side; the scanner kept 60. v7 waits 15 untouched candles; the
# scanner waited 20. v7 has no over-touch veto at all - a zone that keeps being
# touched simply never matures, which the restarted clock already handles, so a
# second mechanism on top of it drops zones the chart still shows.
# v7 puts the stop a share of the ZONE HEIGHT beyond the far edge - measured at
# 30%, 17% and 25% of height on EX2, EX4 and EX3 - not a fixed share of price.
# On a wick zone those differ by a lot, because wick heights vary where an ATR
# band's do not. "price_pct" is the scanner's original 0.10%-of-price rule.
ZONE_SL_MODE = os.getenv(
    "VICTUS_ZONE_SL_MODE", "zone_pct" if ZONE_GEOMETRY == "wick" else "price_pct"
).strip().lower()
ZONE_SL_HEIGHT_PCT = env_float("VICTUS_ZONE_SL_HEIGHT_PCT", 25.0)

# v7 retires a broken zone and builds its replacement off a short pivot, so a
# new level appears within a few bars instead of waiting a full swing_length.
# Screenshot (44): "we retire the ZONE 1 and create a new and updated zone".
# The 30m ML rating gate (MIN_CRYPTO_ZONE_SCORE) was trained on the ATR band.
# Several of its inputs move with the wick geometry - distance_pct, distance_atr,
# atr_pct, zone_age_bars, touches_before_alert, max_touch_streak_before_alert -
# and its own success_definition says "reaches 1R before the configured stop",
# which is now a different stop. Both its features and its label have shifted, so
# on 30m it would be filtering v7's alerts by a model of a world that no longer
# exists - and filtering is exactly what you do not want when the whole point is
# to see the faults. The rating is still computed and still written to every
# alert record, so nothing is lost for later analysis; it just stops vetoing.
# Retrain on wick-geometry outcomes and turn this back on.
ZONE_RATING_GATE = env_flag("VICTUS_ZONE_RATING_GATE", ZONE_GEOMETRY != "wick")

# Daily trend filter, crypto only (Lakky, 2026-10-04). A demand zone alerts
# only while the last closed daily candle is above its EMA50, a supply zone
# only while it is below. Measured on 564 recorded crypto trades, 2026-08-11
# to 2026-10-04 (research/out/RESULTS.md): with-trend -8R, counter-trend
# -79R, and the gap held in both halves of the period. It did nothing for
# NSE or xStocks, so they are left alone. The zones themselves are not
# touched - this only decides which of them is worth a ping.
CRYPTO_TREND_FILTER = env_flag("VICTUS_CRYPTO_TREND_FILTER", True)
CRYPTO_TREND_EMA = env_int("VICTUS_CRYPTO_TREND_EMA", 50)

# EX 6, 2026-09-06. A zone can be right by the geometry and still untradeable:
# LTC 4h came out 54.446-55.559, which is 2.05% wide. "WE CAN NOT TAKE ANY TRADE
# WITH SL LIKE 2% SO WE NEED TO REDUCE THE LEVEL OF ZONE."
#
# The fix is not to shrink the box to a number. It is to re-anchor the near edge
# to a real level - "I USE CANDLE END" - the top of the neighbouring candle's
# wick, the highest point everything else in the base actually reached, leaving
# the origin candle's wick standing alone above it. On LTC that is 55.130, and
# the zone becomes 0.78%: "THE ZONE SIZE 0.78% WHICH I WANTED".
#
# Only fires when the zone is over the limit. Applied always it would contradict
# EX1-EX5, which are all under it already - it would give 0.26% on EX3 where
# 0.63% was drawn. 0 disables the rescue entirely.
#
# The limit is 0.80, not the 0.75 asked for, and the reason is EX5. That zone was
# drawn by hand at 0.777% and a 0.75 trigger re-cuts it to 0.57% - it would break
# one of the six worked examples. EX6's own accepted answer is 0.78%, so 0.78 is
# demonstrably a width that passes: it appears twice, once as a zone drawn from
# scratch and once as the fix for a zone that was too wide. 0.80 clears both and
# still fires on EX6's 2.05%. Set VICTUS_ZONE_MAX_WIDTH_PCT=0.75 for the strict
# reading, accepting that EX5 then gets re-cut.
ZONE_MAX_WIDTH_PCT = env_float("VICTUS_ZONE_MAX_WIDTH_PCT", 0.80)

# No alert - and no pre-alert watch row, so no GET READY / ENTRY NOW either - for
# a zone whose planned stop sits further than this from its entry. Asked for on
# 2026-09-20: a stop that wide makes the trade too big a risk per R to be worth
# an alert. Zone geometry is untouched (the chart still draws the zone); only the
# alert is withheld. Set VICTUS_MAX_ALERT_STOP_PCT=0 to switch it off.
MAX_ALERT_STOP_PCT = env_float("VICTUS_MAX_ALERT_STOP_PCT", 1.5)

ZONE_REBUILD_AFTER_BREAK = env_flag("VICTUS_ZONE_REBUILD_AFTER_BREAK", ZONE_GEOMETRY == "wick")

MAX_CONSECUTIVE_ZONE_TOUCHES = 2

# A zone has to stand before it means anything. A level confirmed a candle
# or two ago that price is already sitting on was never defended - it is
# just the recent high or low, and alerting on it produces the small, risky
# levels that are not worth a trade. Age is counted from confirmation, so a
# 30m zone must survive twenty candles - about ten hours - before it can
# raise an alert, and a 4h zone a little over three days.
# Twenty rather than fifteen because both markets said so: replayed on 5m
# candles, the alerts this blocks earned 0.054R on NSE and 0.389R on
# crypto, against 0.122R and 0.564R for the ones that survive it.
MIN_ZONE_AGE_CANDLES = env_int("VICTUS_MIN_ZONE_AGE_CANDLES", 20)

# These three are defined above with the scanner's own values, then overridden
# here when the wick geometry is running so the alerts track what v7 draws.
# Placed after their definitions on purpose - an override written before them
# is silently clobbered, which is exactly what happened the first time.
if ZONE_GEOMETRY == "wick":
    HISTORY_OF_ZONES_TO_KEEP = env_int("VICTUS_HISTORY_OF_ZONES_TO_KEEP", 50)
    MIN_ZONE_AGE_CANDLES = env_int("VICTUS_MIN_ZONE_AGE_CANDLES", 15)
    # v7 has no over-touch veto. The restarted age clock already stops a zone
    # price keeps working from maturing, so a second mechanism on top of it
    # only drops levels the chart still shows.
    MAX_CONSECUTIVE_ZONE_TOUCHES = env_int("VICTUS_MAX_CONSECUTIVE_ZONE_TOUCHES", 0)
# Shortest gap between two scans of the same timeframe. Every workflow is
# also dispatched by an external scheduler, so adding cron meant each scan
# ran twice - once on each trigger, minutes apart. Rather than depend on
# that scheduler being found and switched off, a scan that starts too soon
# after the last one steps aside. Zero disables the guard.
MIN_SCAN_INTERVAL_SECONDS = env_int("VICTUS_MIN_SCAN_INTERVAL_SECONDS", 8 * 60)

# How many candles a feed may be behind before it counts as dead. Some
# venues omit buckets with no trades or publish late, so two bars was too
# tight; four still catches a genuinely dead feed (VANRY was ten days behind).
STALE_BARS_ALLOWED = env_int("VICTUS_STALE_BARS_ALLOWED", 4)

# Crypto trades around the clock, but the user does not. Alerts are held
# outside 08:00-01:00 IST so nothing fires while nobody is awake to take
# it - an alert at 04:00 is not an opportunity, it is a missed trade in
# the morning's scrollback. The window wraps midnight, so the end hour is
# earlier than the start hour on the clock.
CRYPTO_ALERT_START = datetime_time(8, 0)
CRYPTO_ALERT_END = datetime_time(1, 0)
# Fib / trendline / 1D+ zone alerts run through the night too (lakky, 2026-11-15: the CoinDCX
# bot trades them, and XRP's lower 1D line was touched at 03:15 IST with the scanner asleep).
# Outside the window above they are recorded - the bot and the journal read the records -
# but not posted: the Discord alert channels stay quiet at night. The 4H zone scanner keeps
# its hold. VICTUS_FIB_TL_CRYPTO_NIGHT=0 brings the old hold back.
FIB_TL_CRYPTO_NIGHT = env_flag("VICTUS_FIB_TL_CRYPTO_NIGHT", True)

SCAN_SLEEP = 300
SCAN_WORKERS = 8
ALERT_COOLDOWN_SECONDS = env_int("VICTUS_ALERT_COOLDOWN_SECONDS", 4 * 60 * 60)
# Off since 2026-10-10 (lakky): alerts are S/R zones, fibs and trendlines only.
ALERT_RANGE_FILTER_SIGNALS = False

# Backtest cards on Discord are off (lakky, 2026-10-31: "remove backtest data from discord ...
# i use journal more"). The daily zone cards, the fib / trendline / 1D+ zone card, the weekly
# workbook and the paper table are still graded and stored exactly as before (the journal
# reads those files); only the Discord post is skipped. VICTUS_DISCORD_BACKTEST_CARDS=1
# turns them back on.
DISCORD_BACKTEST_CARDS = os.getenv("VICTUS_DISCORD_BACKTEST_CARDS", "").strip().lower() in {"1", "true", "yes", "on"}
# Money line on the daily backtest cards (lakky, 2026-10-18: "a budget of 10000 ... with
# 5x leverage"). Every trade is sized at the full budget x leverage (a 50,000 position),
# so a trade's money result = BUDGET x LEVERAGE x its net % move (net R x stop %).
# Display only: it changes no trade, grade or alert.
ACCOUNT_BUDGET = 10000
ACCOUNT_LEVERAGE = 5
# S/R zone timeframes that scan and alert, crypto and NSE. 30m off since 2026-10-16
# (lakky: "remove 30m for now"); 4h stays on (lakky, 2026-10-18: "keep 4h on for fib,
# trendline and support and resistance"). 1D / 1W / 1M zones: ZONE_HTF_TIMEFRAMES, below.
# A scanner whose timeframe is not listed exits at once and posts nothing; its workflow
# can stay dispatched. Add "30m" back to turn it on.
ZONE_ALERT_TIMEFRAMES = [
    tf.strip() for tf in os.getenv("VICTUS_ZONE_ALERT_TIMEFRAMES", "4h").split(",") if tf.strip()
]


def zone_timeframe_enabled(timeframe):
    return str(timeframe).strip() in ZONE_ALERT_TIMEFRAMES


# S/R zones on 1D / 1W / 1M (lakky, 2026-10-16: "add 1d, 1w and 1month ... in the 30m
# crypto and nse channels"). Scanned by fib_trendline_scanner.py on the same charts
# as fibs and trendlines, posted to the old 30m zone channels (DISCORD_30M_WEBHOOK_URL,
# DISCORD_NSE_30M_WEBHOOK_URL). Empty turns them off.
ZONE_HTF_TIMEFRAMES = [
    tf.strip() for tf in os.getenv("VICTUS_ZONE_HTF_TIMEFRAMES", "1d,1w,1M").split(",") if tf.strip()
]
SIGNAL_ALERT_COOLDOWN_SECONDS = env_int("VICTUS_SIGNAL_ALERT_COOLDOWN_SECONDS", 4 * 60 * 60)
# After a send that failed (Discord down, every retry spent), try again this
# soon rather than waiting out the full cooldown. The full cooldown after a
# failure muted a real level for four hours over one failed request; retrying
# every scan had no backoff at all. Ten minutes is the middle ground.
FAILED_ALERT_RETRY_SECONDS = env_int("VICTUS_FAILED_ALERT_RETRY_SECONDS", 10 * 60)
# The previous model was trained on the old ATR-strip zones. Keep ratings off
# until a model trained on the polished wick zones passes out-of-sample checks.
ENABLE_CRYPTO_ZONE_RATINGS = env_flag(
    "VICTUS_ENABLE_CRYPTO_ZONE_RATINGS",
    default=True,
)
# Only validated crypto zone ratings above 5/10 are eligible for live alerts.
MIN_CRYPTO_ZONE_SCORE = env_int("VICTUS_MIN_CRYPTO_ZONE_SCORE", 6)
# Show the transparent rule-based quality score on every 4h crypto/xstock zone.
SHOW_4H_ZONE_SCORES = env_flag("VICTUS_SHOW_4H_ZONE_SCORES", default=True)
ENABLE_XSTOCK_HYBRID_RATINGS = env_flag(
    "VICTUS_ENABLE_XSTOCK_HYBRID_RATINGS",
    default=True,
)
XSTOCK_REGULAR_MIN_SCORE = env_int("VICTUS_XSTOCK_REGULAR_MIN_SCORE", 5)
XSTOCK_EXTENDED_MIN_SCORE = env_int("VICTUS_XSTOCK_EXTENDED_MIN_SCORE", 5)

PRINT_SCAN_SUMMARY = True
PRINT_ALERTS_TO_CONSOLE = True

TELEGRAM_BOT_TOKEN = ""
TELEGRAM_CHAT_ID = ""
DISCORD_WEBHOOK_URL = ""
DISCORD_STATUS_WEBHOOK_URL = ""

# ---- Fib + trendline alerts (fib_trendline_scanner.py), added 2026-09-29 ----
# Their own two Discord channels, apart from the zone alerts: fib zone entries
# go to one webhook, trendline touches and breaks to the other. Leave empty
# here like the rest - the workflow reads them from repo secrets of the same
# name.
DISCORD_FIB_WEBHOOK_URL = ""
DISCORD_TRENDLINE_WEBHOOK_URL = ""
# Higher timeframes only. "1w" is Delta's own weekly candle (Monday 00:00
# UTC, like TradingView); "1M" has no Delta candle and is built from daily
# ones by calendar month.
#
# 30m is supported but off (Shiva, 2026-09-29): at the 1.5% band the history
# backtest counted ~530 30m alerts a day across crypto and NSE - 90% of all of
# them - against ~75 a day for 4H to 1M. It can come back with a tighter band;
# reports/FIB_TRENDLINE_BACKTEST.md still scores it.
FIB_TL_TIMEFRAMES = [
    tf.strip() for tf in os.getenv("VICTUS_FIB_TL_TIMEFRAMES", "4h,1d,1w,1M").split(",") if tf.strip()
]
# Which fib zones alert (Lakky, 2026-10-08, Notion 20): only Zone 2, the deeper
# one - the lower box for a buy, the upper box for a sell. Zone 1, the shallow
# box (upper for a buy, lower for a sell), no longer alerts on either market.
# Sep 1 - Oct 8 replay (research/fib_zone_preference.py): crypto both zones
# -33.8R / 131 trades, Zone 2 only -4.6R / 47; NSE -151.7R / 394 vs -71.7R / 151
# (NSE's Zone 2 is worse per trade, -0.49R vs -0.33R - kept on his call).
FIB_ALERT_ZONES = (2,)
# Which fib levels alert, per timeframe (lakky, 2026-10-20, "for testing"): L1/L2 are the weaker
# box's near/far edge, L3/L4 the stronger box's; each level alerts once, on its own entry, with
# the fib's one stop (FIB_SL_HEIGHT_PCT beyond L4). L3 is the old alert and keeps its key. Sep 1 -
# Oct 20 replay (research/fib_levels_all_backtest.py, part fib-levels-all): crypto 4H -0.03R -> -0.14R
# a trade, 1D +0.42R -> +0.07R; NSE worse; L4 and 1W/1M L1-L2 the weakest. Empty = L3 only.
FIB_ALERT_LEVELS = {
    "4h": ("L2", "L3", "L4"),
    "1d": ("L2", "L3", "L4"),
    "1w": ("L2", "L3", "L4"),
    "1M": ("L2", "L3", "L4"),
}
# L1 alerts are off everywhere (lakky, 2026-11-10: "ignore l1 and include l2-l4"). Sep 1 - Nov 10 replay
# (research/fib_l1_void_backtest.py, part fib-l1-void), per trade R / %: crypto 1D+ -0.057 / +0.10 with L1
# -> +0.003 / +0.67 without; NSE 1D+ -0.182 / -0.40 -> -0.173 / -0.39. L1 alone: crypto -0.17R, NSE -0.20R.
# Put "L1" back in a tuple to alert on it again; nothing else reads it.
# Fib stop = the support/resistance zone rule (Lakky, 2026-10-08, Notion 20):
# ZONE_SL_HEIGHT_PCT (25%) of the fib box's height beyond its far edge, in place
# of the inner fib's 0.55 line inside the box. Sep 1 - Oct 8, deeper zone only
# (research/fib_sr_logic_backtest.py): crypto -5.7R -> -3.1R, NSE -72.8R -> -30.5R,
# about the same number of alerts. The S/R 1.5% stop cap and daily trend filter
# were tested too and are not applied to fibs.
FIB_SL_HEIGHT_PCT = ZONE_SL_HEIGHT_PCT
# Each fib level its own stop (lakky, 2026-10-27, ENA 4H: "how is it possible to have all L1 to L4
# the same SL"). "next": a level's stop is just past the next deeper level (L1 -> past L2, L2 -> past
# L3, L3 -> past L4 = the old stop, L4 -> one box past L4), pad FIB_SL_HEIGHT_PCT of a box. "shared"
# is the old rule (every level on L3's stop). fib_trendline_scanner.fib_level_stops / check_level_stops.
FIB_LEVEL_SL_RULE = os.getenv("VICTUS_FIB_LEVEL_SL_RULE", "")       # set = one rule for every timeframe
# lakky's pick (2026-10-27): "next" on 4H / 1D (best R there), "body" (his chart lines) on 1W / 1M.
FIB_LEVEL_SL_RULE_BY_TF = {"4h": "next", "1d": "next", "1w": "body", "1M": "body"}
# "body" (lakky HYPE 1D, 2026-10-27; 1W / 1M): the nearest candle body edge (open/close, closed
# candles since the fib origin) at least this % past the level and short of the next level; "next" if none.
FIB_SL_MIN_GAP_PCT = 0.75
# The indicator's own lengths: fib_len 10, tl_len 10, tl_keep 6.
FIB_SWING_LENGTH = 10
TRENDLINE_SWING_LENGTH = 10
TRENDLINES_KEEP = 6
# Alert from 0.75% away down to touching, the same band on every timeframe and
# for both. Fib distance is to the near edge of a zone (0 once price is inside
# it); trendline distance is to the line, approach side only.
#
# Shiva set 1.5% first, then 0.75% (both 2026-09-29). The backtest at each:
# 79 -> 68 alerts a day on 4H-1M, filled 61-74% -> 76-84% of the time on
# 4H/1D, win rates 1-2 points lower - the band decides when he is told, not
# where the entry is. It is a preference, not an edge.
FIB_TL_MIN_DISTANCE_PCT = env_float("VICTUS_FIB_TL_MIN_DISTANCE_PCT", 0.0)
FIB_TL_MAX_DISTANCE_PCT = env_float("VICTUS_FIB_TL_MAX_DISTANCE_PCT", 0.75)
# 1W / 1M alert early (lakky, 2026-10-21: "alert space of 3% ... to get ready for big timeframe
# trades", crypto and NSE). Fibs, trendlines and S/R zones on these timeframes alert from
# EARLY_ALERT_BAND_PCT away instead of 0.75% (fib/TL) / MAX_DISTANCE_PCT (zones); the 0.75% alert
# often came after the candle had already touched the entry. Entry, stop and target are unchanged,
# and entry confirm's GET READY (0.50%) still follows. Backtest: research/early_band_backtest.py,
# part early-band.
EARLY_ALERT_BAND_PCT = env_float("VICTUS_EARLY_ALERT_BAND_PCT", 3.0)
EARLY_ALERT_TIMEFRAMES = tuple(
    tf.strip() for tf in os.getenv("VICTUS_EARLY_ALERT_TIMEFRAMES", "1w,1M").split(",") if tf.strip()
)


def alert_band_pct(tf, default):
    """The alert band (%) on timeframe tf: EARLY_ALERT_BAND_PCT on 1W / 1M, else default."""
    return EARLY_ALERT_BAND_PCT if tf in EARLY_ALERT_TIMEFRAMES else default


# Risk warning line (lakky, 2026-10-17), crypto fib + trendline touch alerts only:
# the title shows the coin's 24h % ("SOL -5.2% · FIB L3 · BUY"), and a 4th line
# "⚠️ **Big 24h move · Market down: BTC ↓ ETH ↓ SOL ↑**" when it moved this % either way
# and/or the market is against the trade (below). The alert still sends. Sep 1 - Oct 17 (research/risk_warning_backtest.py,
# part risk-warn): fib 4H unwarned +0.03R vs warned -0.16R, 1D+ +1.21R vs -0.20R;
# TL 4H -0.38R vs -0.46R. Zones were the other way round, so they get no warning.
# 2% (lakky, 2026-10-17, "for testing"): at 2% ~85% of fib/TL alerts warn vs ~65% at 4%, and the
# split is weaker (fib 4H +0.44% vs -0.42% a trade; 4%: +0.38% vs -0.65%). He watches it live.
RISK_WARN_MOVE_PCT = env_float("VICTUS_RISK_WARN_MOVE_PCT", 2.0)
# The market is judged on BTC, ETH and SOL (lakky, 2026-10-17): warn when this many of the three
# are against the trade. Fib 4H against / with: BTC alone -0.35% / -0.26% a trade, 2 of 3 -0.69% / -0.05%.
RISK_WARN_MARKET_SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD")
RISK_WARN_MARKET_MIN_AGAINST = 2
# Trade rules the alerts print and the backtests score (Shiva's choice,
# 2026-09-29). Fib: entry at the zone's near edge (his EX 2 ETH trades), SL
# FIB_SL_HEIGHT_PCT beyond the far edge (since 2026-10-08). Trendline: entry at the line, SL this % on the far side of it.
TRENDLINE_SL_PCT = {"30m": 0.5, "4h": 1.0, "1d": 1.5, "1w": 2.5, "1M": 3.0}
# Trendline trades, Lakky's way (2026-10-11, from his hand-marked charts): the
# stop sits on the most recent candle whose wick, or body, is at least this % past
# the entry - whichever of the two is closer; TRENDLINE_SL_PCT only when there is
# none. One target at 1R, no breakeven, no hold limit.
TRENDLINE_STOP_MIN_PCT = 0.75
# An alert that has not filled within ENTRY_WAIT_BARS candles of its own
# timeframe is "no fill"; a filled trade still open after MAX_HOLD_BARS is
# "timeout". Counted in trading candles, not clock time - an NSE 30m trade's
# clock stops overnight - so 1M waits five months.
FIB_TL_ENTRY_WAIT_BARS = 5
FIB_TL_MAX_HOLD_BARS = 20


# CoinDCX demo account (lakky, 2026-11-07: "i want to trade 1d fib ... for next week
# do a demo for testing and after that go with real money"). coindcx_demo.py trades
# every 1D crypto fib alert as a pretend CoinDCX order - no real order, no money -
# sized like the journal's Demo account in lakky's screenshot: start 1,000, fixed
# risk 75 a trade, leverage capped at 20x (2026-11-08, his "so far final strategy";
# it was 50 / 10x / exit at 1R on 2026-11-07).
COINDCX_DEMO_ENABLED = env_flag("VICTUS_COINDCX_DEMO", True)
COINDCX_DEMO_KINDS = ("fib",)
COINDCX_DEMO_TIMEFRAMES = ("1d",)
COINDCX_DEMO_LEVELS = tuple(
    level.strip() for level in os.getenv("VICTUS_COINDCX_DEMO_LEVELS", "L1,L2,L3,L4").split(",") if level.strip())
COINDCX_DEMO_START_BALANCE = env_float("VICTUS_COINDCX_DEMO_START_BALANCE", 1000.0)
COINDCX_DEMO_RISK = env_float("VICTUS_COINDCX_DEMO_RISK", 75.0)
COINDCX_DEMO_MAX_LEVERAGE = env_float("VICTUS_COINDCX_DEMO_MAX_LEVERAGE", 20.0)
# Exits, as the journal's Signals tab (lakky, 2026-11-08): Exit at 1.5R, Trail TP +0.25R
# with the stop 0.5R behind (TP locked), SL shift to +0.75R at +1R, held till the stop.
COINDCX_DEMO_TARGET_R = 1.5
COINDCX_DEMO_TRAIL_STEP_R = 0.25
COINDCX_DEMO_TRAIL_GAP_R = 0.5
COINDCX_DEMO_SHIFT_AT_R = 1.0
COINDCX_DEMO_SHIFT_TO_R = 0.75
# A limit not filled in this many days is cancelled (the journal's 20 candles of 1D).
COINDCX_DEMO_FILL_DAYS = 20
# A real account must hold every working order's margin (position / max leverage);
# one that does not fit is skipped. Off = take every alert, like the journal's demo.
COINDCX_DEMO_MARGIN_LIMIT = env_flag("VICTUS_COINDCX_DEMO_MARGIN_LIMIT", True)
# Round trip, % of the position. Delta's crypto number (daily_backtest_summary,
# CRYPTO_ROUND_TRIP_COST_PCT) until CoinDCX's own fees are checked.
COINDCX_DEMO_ROUND_TRIP_COST_PCT = env_float("VICTUS_COINDCX_DEMO_COST_PCT", 0.0826)

# CoinDCX LIVE account (lakky, 2026-11-13: "Real money, full setup as on screen" for a week).
# coindcx_live.py places REAL CoinDCX / Delta futures orders for 1D crypto trendline alerts: TL BROKEN
# only since 2026-11-22 (touches were traded 13-22 Nov), exit 1.5R + trail, SL shift +1R -> +0.75R.
# OFF unless the repository variable VICTUS_COINDCX_LIVE=1 AND the COINDCX_API_KEY /
# COINDCX_API_SECRET secrets are set (flag without a key = dry run). Exits reuse COINDCX_DEMO_*.
COINDCX_LIVE_ENABLED = env_flag("VICTUS_COINDCX_LIVE", False)
COINDCX_LIVE_MARGIN_CCY = os.getenv("VICTUS_COINDCX_MARGIN_CCY", "USDT") or "USDT"
COINDCX_LIVE_RISK = env_float("VICTUS_COINDCX_LIVE_RISK", 1.0)            # USDT of price move to the stop (about Rs 90)
COINDCX_LIVE_MAX_LEVERAGE = env_float("VICTUS_COINDCX_LIVE_MAX_LEVERAGE", 20.0)
# A coin whose smallest order risks more than the plan still trades up to this many times COINDCX_LIVE_RISK
# (lakky, 2026-11-23: "make sure no trade now misses"; BTC's 0.001 min risked 3.63 on 15 Nov and was skipped at 2x).
COINDCX_LIVE_MIN_ORDER_MAX_X = env_float("VICTUS_COINDCX_LIVE_MIN_ORDER_MAX_X", 5.0)
# No cap on open trades (lakky, 2026-11-23: "Stop this 5 trade limit"; it skipped ARB +1.49R and TAO on 15 Nov).
# N > 0 caps it again. One trade per coin and the kill switch still apply.
COINDCX_LIVE_MAX_OPEN = int(env_float("VICTUS_COINDCX_LIVE_MAX_OPEN", 0))
# At most N new trades one side (buy or sell) per UTC day (lakky, 2026-12-05, decision card "Max 5 new one side a day":
# on 5 Dec the bot opened 11 shorts off one daily candle). Counts orders sent to the exchange that UTC day.
# Replay Jan 2025 - Nov 2026 (research/open_risk_cap_replay.py): no cap +127R / max DD -50R / worst day -10.5R,
# 5 a day +102R / -26R / -7.3R. 0 = no limit.
COINDCX_LIVE_MAX_SIDE_PER_DAY = int(env_float("VICTUS_COINDCX_LIVE_MAX_SIDE_PER_DAY", 5))
# At most N new trades (either side) in the last hour / 4 hours / 24 hours (lakky, 2026-12-07: "add per day and per hour trade
# like 5 trade per day or 5 per hour or 5 per 4 hour"). Rolling windows over orders sent to the exchange; the journal's
# Settings -> Auto trade sets them. 0 = no limit (the default, so nothing changes until he sets one).
COINDCX_LIVE_MAX_PER_HOUR = int(env_float("VICTUS_COINDCX_LIVE_MAX_PER_HOUR", 0))
COINDCX_LIVE_MAX_PER_4H = int(env_float("VICTUS_COINDCX_LIVE_MAX_PER_4H", 0))
COINDCX_LIVE_MAX_PER_DAY = int(env_float("VICTUS_COINDCX_LIVE_MAX_PER_DAY", 0))
# No NEW order within N minutes before or after a US CPI / PPI / FOMC release (lakky, 2026-12-13, journal v.300 "News trades":
# "add it to the bot"). news_calendar.py has the times. Checked when the order is placed or a 1h-confirmed touch goes in at
# market; a limit already resting when news hits can still fill. 0 = off (the default: the bot trades through news).
COINDCX_LIVE_NEWS_MIN = int(env_float("VICTUS_COINDCX_LIVE_NEWS_MIN", 0))
# Kill switch (lakky, 2026-11-22, decision card "Breaks only + own SL + kill fix"): no new trade once the
# realized P&L is COINDCX_LIVE_MAX_DRAWDOWN_R x COINDCX_LIVE_RISK below its best point (0 at the start).
# Breaks only, Jan 2025 - Nov 2026 under the account rules: max drawdown 13.2R, worst run 7 losses, never
# tripped; 10R from the best point would have stopped it on 31 Mar 2026 (research/live_upgrade_replay.py). The old rule, a loss counted from the start
# (COINDCX_LIVE_MAX_LOSS, USDT; 10 until 22 Nov), is off unless that variable is set (> 0).
COINDCX_LIVE_MAX_DRAWDOWN_R = env_float("VICTUS_COINDCX_LIVE_MAX_DRAWDOWN_R", 15.0)
COINDCX_LIVE_MAX_LOSS = env_float("VICTUS_COINDCX_LIVE_MAX_LOSS", 0.0)
# Trades: TL BROKEN only (lakky, 2026-11-22). Jan 2025 - Nov 2026 under the bot's rules: breaks +0.17R a
# trade, touches -0.22R (0.00R with the 1h confirm). VICTUS_COINDCX_LIVE_TOUCHES=1 trades touches again.
COINDCX_LIVE_TOUCHES = env_flag("VICTUS_COINDCX_LIVE_TOUCHES", False)
# Break stop: "wick_body" (the touch rule, wick or body 0.75% past entry) or "alert" = the alert's own SL,
# past the candle before the break candle (lakky, 2026-10-31: "sl is above the previous candle"). "alert"
# is better a trade (+0.21R vs +0.18R) but its stops are wider (10.7% vs 6.5%), trades last longer and
# block the 5 slots: 277 trades / +58R / worst run 11 vs 393 / +69R / worst run 7 with "wick_body".
COINDCX_LIVE_BREAK_SL = os.getenv("VICTUS_COINDCX_LIVE_BREAK_SL", "wick_body") or "wick_body"
# What the live bot posts to Discord (lakky, 2026-11-23: "only ... buy or sell entry and exit thats it no
# other alert"): "trades" = entries and exits only; "warnings" = those plus failures that need a look
# (order FAILED / UNCONFIRMED, account read failed, bot STOPPED); "all" = every line, as before 23 Nov.
# Everything still goes to the run log.
COINDCX_LIVE_DISCORD = (os.getenv("VICTUS_COINDCX_LIVE_DISCORD", "trades") or "trades").strip().lower()
# 0 = no end date (lakky, 2026-11-21: "Keep trading, no end date" after the 13-20 Nov test week);
# N = trade alerts for N days from the first tick. The kill switch still holds.
COINDCX_LIVE_DAYS = env_float("VICTUS_COINDCX_LIVE_DAYS", 0)
COINDCX_LIVE_SL_GAP_PCT = env_float("VICTUS_COINDCX_LIVE_SL_GAP_PCT", 0.75)
# An alert older than this when first seen is not traded (a late tick never chases).
COINDCX_LIVE_MAX_ALERT_AGE = 6 * 3600     # GitHub's schedule can skip a few hours
# "": every BTC day. "so_far": only while BTC's move from today's 00:00 UTC open is within 1.5%.
COINDCX_LIVE_BTC_FILTER = os.getenv("VICTUS_COINDCX_LIVE_BTC_FILTER", "")
# Touch alerts: "confirm_1h" (lakky, 2026-11-16) waits for a closed 1h candle that trades the line and
# closes back, then enters at market; "limit" is the old limit order at the line's price.
COINDCX_LIVE_TOUCH_ENTRY = os.getenv("VICTUS_COINDCX_LIVE_TOUCH_ENTRY", "confirm_1h") or "confirm_1h"
# 1D crypto FIB alerts as real trades (lakky, 2026-11-24: journal v210 Signals setup, "no demo go with real
# account"). Only L2 / L4, only while BTC is flat (within 1.5% of its 00:00 UTC open at the alert, the journal's
# "BTC flat"), SL = the last daily body at least 1% past the alert's entry, limit 0.05% early (above the entry
# for a buy), exit 2R + Trail TP (+1R step, stop 1R behind, never under 2R), SL shift +1R -> +0.25R, closed at
# market 20 days after the fill. Replay Jan 2025 - Nov 2026 (research/journal_v210_fib_backtest.py, part
# journal-v210, news fills out): 306 trades, +0.11R / +0.80% a trade, max DD 13.9R. VICTUS_COINDCX_LIVE_FIB=0 = off.
COINDCX_LIVE_FIB = env_flag("VICTUS_COINDCX_LIVE_FIB", True)
COINDCX_LIVE_FIB_LEVELS = tuple(
    level.strip() for level in os.getenv("VICTUS_COINDCX_LIVE_FIB_LEVELS", "L2,L4").split(",") if level.strip())
COINDCX_LIVE_FIB_BTC_FLAT_PCT = 1.5
COINDCX_LIVE_FIB_SL_GAP_PCT = 1.0
COINDCX_LIVE_FIB_EARLY_PCT = 0.05
COINDCX_LIVE_FIB_TARGET_R = 2.0
COINDCX_LIVE_FIB_TRAIL_STEP_R = 1.0
COINDCX_LIVE_FIB_TRAIL_GAP_R = 1.0
COINDCX_LIVE_FIB_SHIFT_AT_R = 1.0
COINDCX_LIVE_FIB_SHIFT_TO_R = 0.25
COINDCX_LIVE_FIB_HOLD_DAYS = 20
# 1D TL "with the BTC trend" setup (lakky, 2026-12-04: journal v12-04.223 Signals screen, "i want both to run").
# Next to the rules above: a 1D TL touch or break on one of COINDCX_LIVE_TREND_COINS (the journal's Top 30 by 30-day
# volume on both CoinDCX and Delta, 14 Nov 2026) whose side goes with the BTC day (the journal's: at 00:00 UTC from
# closed BTC daily candles, close >= 0.75 ATR14 above a rising EMA20 = bullish, the mirror = bearish; a buy on a bullish
# day or a sell on a bearish one). Touch: limit 0.2% early (above the entry for a buy); break: market. SL wick or body
# 0.75% past the alert's entry; exit 1.5R + Trail TP (+0.5R step, stop 0.5R behind, never under 1.5R), SL shift +1R ->
# +0.5R, held till the stop. Breaks that fail the filter keep the old rules. Replay (research/tl_with_trend_backtest.py,
# part tl-with-trend, news fills out): journal alerts 1 Jun - 4 Dec +0.19R / +1.98% a trade (207), Sep 1 - now +0.16R,
# Jan 2025 - now +0.00R / +0.11% (771). VICTUS_COINDCX_LIVE_TREND_TL=0 = off.
COINDCX_LIVE_TREND_TL = env_flag("VICTUS_COINDCX_LIVE_TREND_TL", True)
# The BTC trend that setup reads (lakky, 2026-12-05, "go with 4h"): the same calc (EMA20, ATR14, 5-candle slope,
# 0.75 ATR) on Bitunix BTC 4h candles closed by the alert, not the BTC day fixed at 00:00 UTC. The day label is right
# but slow (bear ~6 days after a 10% top, bull ~11 after a bottom). Replay (research/btc_trend_audit.py, part
# btc-trend, news fills out): Jan 2025 - now 4h +0.16R / +1.54% a trade (832) vs day +0.00R / +0.11% (771); Sep 1 -
# now +0.21R vs +0.16R; 4h positive in 8 of 8 quarters, the day 3 of 8. VICTUS_COINDCX_LIVE_TREND_TF=1d = the day.
COINDCX_LIVE_TREND_TF = "1d" if os.environ.get("VICTUS_COINDCX_LIVE_TREND_TF", "4h").strip().lower() == "1d" else "4h"
COINDCX_LIVE_TREND_COINS = tuple(s + "USD" for s in (
    "BTC ETH ZEC SOL HYPE XRP NEAR 1000PEPE BNB DOGE ENA WLD UNI SUI ADA LINK AVAX INJ FIL AAVE TAO "
    "TRUMP ARB PENGU ONDO TRX ASTER ETHFI ETC OP").split())
COINDCX_LIVE_TREND_EARLY_PCT = 0.2
COINDCX_LIVE_TREND_TARGET_R = 1.5
COINDCX_LIVE_TREND_TRAIL_STEP_R = 0.5
COINDCX_LIVE_TREND_TRAIL_GAP_R = 0.5
COINDCX_LIVE_TREND_SHIFT_AT_R = 1.0
COINDCX_LIVE_TREND_SHIFT_TO_R = 0.5
# Strategies added in the journal from a Saved slot (bot_settings.json "custom", lakky 2026-12-11); none by default.
COINDCX_LIVE_CUSTOM = ()
# TL breaks on/off (lakky, 2026-12-06: change the bot's settings from the journal). Off = only the with-trend
# setup and fibs trade. VICTUS_COINDCX_LIVE_BREAKS=0 = off.
COINDCX_LIVE_BREAKS = env_flag("VICTUS_COINDCX_LIVE_BREAKS", True)
# Kill switch restart: only trades closed at or after this time (epoch seconds) count toward the drawdown.
# 0 = since the bot started. Set from the journal's "Restart kill switch" (bot_settings.json, killFrom).
COINDCX_LIVE_KILL_FROM = env_float("VICTUS_COINDCX_LIVE_KILL_FROM", 0.0)
# Exits of the TL trades that are not with-trend (breaks, and touches when on): the demo's unless the journal's
# bot settings say otherwise. Stored on each order when it is placed, so a change never touches an open trade.
COINDCX_LIVE_TL_TARGET_R = COINDCX_DEMO_TARGET_R
COINDCX_LIVE_TL_TRAIL_STEP_R = COINDCX_DEMO_TRAIL_STEP_R
COINDCX_LIVE_TL_TRAIL_GAP_R = COINDCX_DEMO_TRAIL_GAP_R
COINDCX_LIVE_TL_SHIFT_AT_R = COINDCX_DEMO_SHIFT_AT_R
COINDCX_LIVE_TL_SHIFT_TO_R = COINDCX_DEMO_SHIFT_TO_R
# Risk a trade per strategy (lakky, 2026-12-06: "fix the whole interface as it only shows or works on the single
# strategy"): USDT lost at the stop for the TL trades (breaks, touches), the 1D fibs and the with-trend TL setup.
# 0 = COINDCX_LIVE_RISK. The kill switch stays COINDCX_LIVE_MAX_DRAWDOWN_R x COINDCX_LIVE_RISK.
COINDCX_LIVE_TL_RISK = env_float("VICTUS_COINDCX_LIVE_TL_RISK", 0.0)
COINDCX_LIVE_FIB_RISK = env_float("VICTUS_COINDCX_LIVE_FIB_RISK", 0.0)
COINDCX_LIVE_TREND_RISK = env_float("VICTUS_COINDCX_LIVE_TREND_RISK", 0.0)
# Step up risk (lakky, 2026-12-25: "also add setup risk in live bot"): the journal's Demo account rule. Capital = START + what
# the trades closed since FROM made. Each STEP it grows over START, COINDCX_LIVE_RISK goes up by ADD ("add") or to PCT % of the
# step reached ("pct"); back under a step it goes down again, never under COINDCX_LIVE_RISK. All in USDT. "off" = one risk.
COINDCX_LIVE_UP_MODE = "off"
COINDCX_LIVE_UP_START = 0.0
COINDCX_LIVE_UP_STEP = 0.0
COINDCX_LIVE_UP_ADD = 0.0
COINDCX_LIVE_UP_PCT = 0.0
COINDCX_LIVE_UP_FROM = 0
# By growth (lakky, 2026-12-31: "if capital increase by certain percentage then how much to increase like in number as well %"):
# "growadd" / "growpct" = each time the capital has grown GROW % over the last step, the risk goes up by ADD USDT / by RISE %.
COINDCX_LIVE_UP_GROW = 0.0
COINDCX_LIVE_UP_RISE = 0.0
# Delta-listed coins trade on Delta India (lakky, 2026-11-15: lower fees) once DELTA_API_KEY /
# DELTA_API_SECRET reach the bot; VICTUS_LIVE_DELTA=0 keeps everything on CoinDCX.
# Off by default since 2026-12-10 (lakky: "for now only coindcx", Delta API issue): new trades go to CoinDCX,
# a trade still open on Delta is managed there until it closes. VICTUS_LIVE_DELTA=1 turns Delta back on.
LIVE_DELTA = env_flag("VICTUS_LIVE_DELTA", False)
# A position or order seen missing is only booked as gone when it is still missing this long after
# (Delta's positions can lag ~10 s behind a fill; one tick later is enough).
LIVE_GONE_GRACE_SECONDS = 60
