"""The journal's Losing phase, for the live bot's added strategies.

lakky, 2026-12-25 ("yes make live bot to do it"): the Saved slots trade differently for a while after a losing run, and
the bot had no such rule. These are the journal's own steps (lpNorm, botLpClock and lpAltPatch in its index.html): change
both together. tests/test_live_losing_phase.py holds a run worked out by the journal's own code.

A strategy's phase, as the journal sends it ("lp" of its bot spec):

  by, n    starts after n losses in a row ("trades") or n losing days in a row ("days": India days, their closed trades
           added up; a day with no close is passed over)
  hold     how long it lasts: "win" (the first trade that closes in profit) or "1d" to "14d"
  keep     the trendline types / fib levels traded in it (None = all, [] = none)
  tests    more filters a trade must pass in it: [["ema" | "vol" | "adx", value]], written as daily_filters reads them
  ex       its own target and trail {target, step, gap}, or None (step 0 = no trail)
  sl       its own stop move {mode: off | be | shift | follow, at, to, gap, hold}, or None. hold "phase" = as long as the
           phase; a time of its own counts from the phase's start and can go on after it

A phase counts only the trades this bot took with this strategy, so a strategy starts with a clean count.
"""
import math

import daily_filters

DAY, IST_SHIFT = 86400, 19800
TL_KINDS = ("support", "resistance", "spbr", "rsbr")
LEVELS = ("L1", "L2", "L3", "L4")
HOLDS = ("win", "1d", "2d", "3d", "4d", "5d", "6d", "7d", "14d")
MOST = {"trades": 15, "days": 10}
SL_MODES = ("off", "be", "shift", "follow")
EPS = 1e-9


def _num(box, key, low, high):
    value = box.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"losing phase {key} {value!r}")
    return float(value)


def _known(box, keys, what):
    if not isinstance(box, dict):
        raise ValueError(f"losing phase {what}")
    odd = sorted(str(k) for k in box if k not in keys)
    if odd:
        raise ValueError(f"losing phase {', '.join(odd)[:60]}: a rule this bot does not know")


def parse(box, kind):
    """The phase of one strategy checked, None when it has none, or ValueError."""
    if box is None:
        return None
    _known(box, ("by", "n", "hold", "keep", "tests", "ex", "sl"), "not readable")
    by, n, hold, keep = box.get("by"), box.get("n"), box.get("hold"), box.get("keep")
    if by not in ("trades", "days") or isinstance(n, bool) or not isinstance(n, int) or not 2 <= n <= MOST[by]:
        raise ValueError(f"losing phase start {n!r} {by!r}")
    if not isinstance(hold, str) or hold not in HOLDS:
        raise ValueError(f"losing phase hold {hold!r}")
    allowed = LEVELS if kind == "fib" else TL_KINDS
    if keep is not None:
        if not isinstance(keep, (list, tuple)) or any(not isinstance(k, str) or k not in allowed for k in keep):
            raise ValueError(f"losing phase keep {keep!r}")
        keep = tuple(k for k in allowed if k in keep)
    tests = []
    for test in box.get("tests") or ():
        if not isinstance(test, (list, tuple)) or len(test) != 2 or test[0] not in ("ema", "vol", "adx"):
            raise ValueError(f"losing phase filter {test!r}")
        row, value = test
        if row == "ema":
            daily_filters.parse_ema(value)
        elif row == "adx":
            daily_filters.parse_adx(value)
        else:
            value = _num({"vol": value}, "vol", 1.0, 5.0)
        tests.append((row, value))
    ex, sl = box.get("ex"), box.get("sl")
    if ex is not None:
        _known(ex, ("target", "step", "gap"), "exits")
        ex = {"target": _num(ex, "target", 0.5, 10.0), "step": _num(ex, "step", 0.0, 5.0), "gap": _num(ex, "gap", 0.0, 5.0)}
        if 0 < ex["step"] < 0.05:
            raise ValueError("losing phase step")
    if sl is not None:
        _known(sl, ("mode", "at", "to", "gap", "hold"), "stop")
        if sl.get("mode") not in SL_MODES or sl.get("hold") not in ("phase", *HOLDS):
            raise ValueError(f"losing phase stop {sl!r}")
        mode = sl["mode"]
        sl = {"mode": mode, "hold": sl["hold"], "at": 0.0 if mode == "off" else _num(sl, "at", 0.05, 10.0),
              "to": _num(sl, "to", -0.9, 10.0) if mode == "shift" else 0.0,
              "gap": _num(sl, "gap", 0.05, 5.0) if mode == "follow" else 0.0}
        if mode == "shift" and not sl["to"] < sl["at"]:
            raise ValueError("losing phase stop: to is not under at")
    return {"by": by, "n": n, "hold": hold, "keep": keep, "tests": tuple(tests), "ex": ex, "sl": sl}


def closed_trades(orders, strategy):
    """[(close time, R)] of the trades the bot took with this strategy, oldest first."""
    return sorted((int(o["exit_ts"]), float(o["r"])) for o in orders
                  if o.get("custom_id") == strategy and o.get("status") == "closed" and o.get("exit_ts") and o.get("r") is not None)


def _india_day(ts):
    return (int(ts) + IST_SHIFT) // DAY


def _trigger(lp, done, since, t):
    """(start time, why) of a phase the trades closed after `since` and by t call for, or None."""
    late = [(end, r) for end, r in done if since < end <= t]
    late.reverse()
    if lp["by"] == "trades":
        count, start = 0, None
        for end, r in late:
            if r > 0:
                return None
            if r < 0:
                start = end if start is None else start
                count += 1
                if count >= lp["n"]:
                    return start, f"{lp['n']} losses in a row"
        return None
    today, days = _india_day(t), {}
    for end, r in late:
        if _india_day(end) < today:                      # only days that are over; newest first
            days[_india_day(end)] = days.get(_india_day(end), 0.0) + r
    run = list(days.items())[:lp["n"]]
    if len(run) < lp["n"] or any(total >= -EPS for _, total in run):
        return None
    return (run[0][0] + 1) * DAY - IST_SHIFT, f"{lp['n']} losing days in a row"


def _over(hold, start, done, t):
    """When a time `hold` that began at start ended, or None while it runs at t."""
    if hold == "win":
        return next((end for end, r in done if start < end <= t and r > 0), None)
    end = start + int(hold[:-1]) * DAY
    return end if end <= t else None


def at(lp, clock, done, t):
    """The strategy's clock moved on to an alert at t: {"on": {"start", "why"} or None, "last": start of the newest
    phase or None, "since": trades up to here no longer count}. clock = what the last alert left ({} at first)."""
    on, last, since = clock.get("on"), clock.get("last"), clock.get("since") or 0
    while True:
        if on:
            end = _over(lp["hold"], on["start"], done, t)
            if end is None:
                break
            since, on = end, None
        found = _trigger(lp, done, since, t)
        if not found:
            break
        on = {"start": max(found[0], since), "why": found[1]}
        last = on["start"]
    return {"on": on, "last": last, "since": since}


def stop_rule_on(lp, clock, done, t):
    """Whether the phase's own stop move counts for an alert at t (it can outlast the phase)."""
    if not lp["sl"] or clock.get("last") is None:
        return False
    if lp["sl"]["hold"] == "phase":
        return bool(clock.get("on"))
    return _over(lp["sl"]["hold"], clock["last"], done, t) is None


def play(lp, rules, in_phase, own_stop):
    """A trade's exit rules with the phase's own target / trail and stop move put in."""
    rules = dict(rules)
    if in_phase and lp["ex"]:
        rules.update(lp["ex"])
    if own_stop:
        sl = lp["sl"]
        rules.update(shift_at=0.0, shift_to=0.0)
        rules.pop("follow_at", None), rules.pop("follow_gap", None)
        if sl["mode"] in ("be", "shift"):
            rules.update(shift_at=sl["at"], shift_to=sl["to"])
        elif sl["mode"] == "follow":
            rules.update(follow_at=sl["at"], follow_gap=sl["gap"])
    return rules
