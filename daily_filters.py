"""The journal's EMA, BTC volatility and ADX rows, for the live bot's added strategies.

lakky, 2026-12-23 ("fix this", a screenshot of Trendline slot 1): the slot read "Backtest only ... the EMA filter, the
BTC volatility filter, the ADX filter: the bot has no live version". These are the same rules as the journal's backtest
(sigEmaPass, sigVolPass and sigAdxPass in its index.html): change both together. tests/test_live_daily_filters.py
holds values worked out by the journal's own code.

Daily candles are [open_ts, open, high, low, close, ...], oldest first, and a filter reads only the ones closed by the
alert. A row is written as the journal keeps it:

  EMA    "with|coin|50"      a buy only above the EMA, a sell only below it
         "against|btc|21"    the other way round
         "ext|coin|50|20"    not over 20% past the EMA in the trade's direction
         "stack|coin"        price > EMA9 > EMA21 > EMA50 for a buy, the mirror for a sell
         "cross|coin|9-21"   EMA9 over EMA21 for a buy, under it for a sell
         "nochop|coin"       not while the fast Guppy EMAs (3 to 15) overlap the slow ones (30 to 60)
  volatility  1.2            not while BTC's ATR14, in % of its price, is over 1.2x its average of the last 100 days
  ADX    "gt|40", "lt|20"    not while the coin's ADX14 is over 40 / under 20

A coin with too few daily candles has no value yet: with, against, stack and cross then leave the alert out, the others
keep it. Every check returns (passes, value read, the reading in words for the skip reason).
"""
import re

DAY = 86400
STACK = (9, 21, 50)
GUPPY_FAST, GUPPY_SLOW = (3, 5, 8, 10, 12, 15), (30, 35, 40, 45, 50, 60)
MAX_LENGTH = 300            # days: HISTORY_DAYS is long enough to settle an EMA this long
HISTORY_DAYS = (320, 1000)  # daily candles to read behind an alert: at least, at most
MIN_CANDLES = 111           # before this many, no volatility ratio and no ADX (the journal's SIG_IND_MIN)
WILDER, SWING_DAYS = 14, 100
# rule -> what follows "rule|source" in its key
EMA_KEYS = {"with": r"(\d+)", "against": r"(\d+)", "ext": r"(\d+)\|(\d+)", "cross": r"(\d+)-(\d+)", "stack": "", "nochop": ""}
NEEDS_VALUE = ("with", "against", "stack", "cross")


def parse_ema(key):
    """(rule, "coin" or "btc", EMA lengths, limit in %) of an EMA row, or ValueError."""
    rule, source, rest = (str(key).split("|", 2) + ["", ""])[:3]
    found = re.fullmatch(EMA_KEYS[rule], rest) if rule in EMA_KEYS and source in ("coin", "btc") else None
    if not found:
        raise ValueError(f"ema {key!r}")
    numbers = tuple(int(x) for x in found.groups())
    lengths = {"stack": STACK, "nochop": GUPPY_FAST + GUPPY_SLOW, "ext": numbers[:1]}.get(rule, numbers)
    limit = numbers[1] if rule == "ext" else 0
    if not all(2 <= n <= MAX_LENGTH for n in lengths) or (rule == "ext" and not 1 <= limit <= 100) \
            or (rule == "cross" and lengths[0] >= lengths[1]):
        raise ValueError(f"ema {key!r}")
    return rule, source, lengths, limit


def parse_adx(key):
    """("gt" or "lt", level) of an ADX row, or ValueError."""
    found = re.fullmatch(r"(gt|lt)\|([1-9]\d?)", str(key))
    if not found:
        raise ValueError(f"adx {key!r}")
    return found[1], int(found[2])


def days_needed(specs):
    """Days of candles that settle every row of these strategies: 8 lengths of the longest EMA (what is left of the first
    candle is then under a millionth). A coin costs a request for every 200 days, in the minute the daily close is
    traded, so slot 1's EMA50 reads 400 days and not the most an EMA can need."""
    keys = [spec["ema"] for spec in specs if spec.get("ema")]
    keys += [value for spec in specs for row, value in (spec.get("lp") or {}).get("tests", ()) if row == "ema"]
    longest = max([0] + [max(parse_ema(key)[2]) for key in keys])
    return max(HISTORY_DAYS[0], min(HISTORY_DAYS[1], 8 * longest))


def closed_by(candles, ts):
    """The daily candles closed by ts."""
    return [row for row in candles if row[0] + DAY <= ts]


def up_to_date(candles, ts):
    """False when the day before ts is missing from them: just after 00:00 UTC the source may not serve it yet."""
    return bool(candles) and candles[-1][0] >= (int(ts) // DAY - 1) * DAY


def ema(closes, n):
    """The n-day EMA at the last close, seeded with the first one."""
    a, value = 2 / (n + 1), closes[0]
    for close in closes[1:]:
        value = close * a + value * (1 - a)
    return value


def wilder(values, n=WILDER):
    """Wilder's average for every value from the n-th on, seeded with the mean of the first n."""
    out = [sum(values[:n]) / n]
    for value in values[n:]:
        out.append((out[-1] * (n - 1) + value) / n)
    return out


def swing_and_adx(candles):
    """(ATR14% over its average of the last 100 days, ADX14) at the last candle, or (None, None) with too few."""
    if len(candles) < MIN_CANDLES:
        return None, None
    true_range, rises, falls = [], [], []
    for i, row in enumerate(candles):
        _, _, high, low, _ = row[:5]
        _, _, last_high, last_low, last_close = candles[i - 1][:5] if i else row[:5]
        rise, fall = high - last_high, last_low - low
        true_range.append(max(high - low, abs(high - last_close), abs(low - last_close)))
        rises.append(rise if rise > fall and rise > 0 else 0.0)
        falls.append(fall if fall > rise and fall > 0 else 0.0)
    atr, plus, minus = wilder(true_range), wilder(rises), wilder(falls)
    dx = [100 * abs(p - m) / (p + m) if p + m > 0 else 0.0 for p, m in zip(plus, minus)]
    # The journal starts the ADX average on the days before DX has a value, as zeros.
    adx = wilder([0.0] * (WILDER - 1) + dx)[-1]
    swing = [a / row[4] * 100 for a, row in zip(atr, candles[WILDER - 1:])][-SWING_DAYS:]
    average = sum(swing) / len(swing)
    return (swing[-1] / average if average > 0 else None), adx


def check_ema(key, side, candles, name):
    """An EMA row on the candles closed by the alert, of the coin or of BTC (parse_ema's source)."""
    rule, _, lengths, limit = parse_ema(key)
    closes, buy = [row[4] for row in candles], side != "short"
    trade = "buy" if buy else "sell"
    if len(closes) <= max(lengths):
        return rule not in NEEDS_VALUE, None, f"{name} has no EMA{max(lengths)} yet"
    price, lines = closes[-1], [ema(closes, n) for n in lengths]
    if rule == "stack":
        steps = list(zip([price, *lines], lines))
        ok = all(a > b for a, b in steps) if buy else all(a < b for a, b in steps)
        return ok, int(ok), f"{name} price and EMA{'/'.join(map(str, lengths))} not in line for a {trade}"
    if rule == "cross":
        ok = lines[0] > lines[1] if buy else lines[0] < lines[1]
        return ok, int(ok), (f"{name} EMA{lengths[0]} is {'under' if buy else 'over'} EMA{lengths[1]}, "
                             f"a {trade} needs it {'over' if buy else 'under'}")
    if rule == "nochop":
        fast, slow = lines[:len(GUPPY_FAST)], lines[len(GUPPY_FAST):]
        choppy = min(fast) <= max(slow) and max(fast) >= min(slow)
        return not choppy, int(choppy), f"{name} EMAs are choppy"
    past = (price / lines[0] - 1) * 100 * (1 if buy else -1)        # + = past the EMA in the trade's direction
    ok = past > 0 if rule == "with" else past < 0 if rule == "against" else past <= limit
    where = f"{name} is {abs(past):.1f}% {'above' if (past >= 0) == buy else 'below'} its EMA{lengths[0]}"
    if rule == "ext":
        return ok, past, f"{where}, limit {limit}%"
    return ok, past, f"{where}, a {trade} needs it {'above' if (rule == 'with') == buy else 'below'}"


def check_volatility(limit, side, candles, name):
    """The BTC volatility row: candles are BTC's."""
    swing = swing_and_adx(candles)[0]
    if swing is None:
        return True, None, f"{name} has too few daily candles"
    return swing <= limit, swing, f"{name} swings {swing:.2f}x its usual day, limit {limit:g}x"


def check_adx(key, side, candles, name):
    """The ADX row: candles are the coin's."""
    rule, level = parse_adx(key)
    adx = swing_and_adx(candles)[1]
    if adx is None:
        return True, None, f"{name} has too few daily candles"
    return (adx <= level if rule == "gt" else adx >= level), adx, f"{name} ADX {adx:.1f} is {'over' if rule == 'gt' else 'under'} {level}"
