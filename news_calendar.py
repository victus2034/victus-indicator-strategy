"""US CPI / PPI / FOMC release times for the live bot's news rule (lakky, 2026-12-13: journal v.300 "News trades").

CPI / PPI come out at 08:30 and FOMC decisions at 14:00 New York time (BLS release calendar with its 2025 shutdown
changes, Fed calendar). The same dates as research/zone_rebuild.py (NEWS_TS, which the backtests use) and the journal's
NEWS_CPI / NEWS_PPI / NEWS_FOMC; tests/test_news_calendar.py holds the three together. Standard library only, so the
bot can import it (zone_rebuild pulls in the whole research stack). Extend the lists each year: tests/test_news_calendar.py fails once any list ends within 45 days
(audit 2026-12-16: FOMC stopped at 2026-12-09 and PPI at 2027-01-14, so the rule would have gone quiet in 2027).
"""
from __future__ import annotations

from bisect import bisect_left
from datetime import datetime
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
CPI = ["2023-01-12", "2023-02-14", "2023-03-14", "2023-04-12", "2023-05-10", "2023-06-13", "2023-07-12",
    "2023-08-10", "2023-09-13", "2023-10-12", "2023-11-14", "2023-12-12", "2024-01-11", "2024-02-13", "2024-03-12",
    "2024-04-10", "2024-05-15", "2024-06-12", "2024-07-11", "2024-08-14", "2024-09-11", "2024-10-10", "2024-11-13",
    "2024-12-11", "2025-01-15", "2025-02-12", "2025-03-12", "2025-04-10", "2025-05-13", "2025-06-11", "2025-07-15",
    "2025-08-12", "2025-09-11", "2025-10-24", "2025-12-18", "2026-01-13", "2026-02-13", "2026-03-11", "2026-04-10",
    "2026-05-12", "2026-06-10", "2026-07-14", "2026-08-12", "2026-09-11", "2026-10-14", "2026-11-10", "2026-12-10",
    "2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13", "2027-05-12", "2027-06-10", "2027-07-14", "2027-08-11",
    "2027-09-14", "2027-10-14", "2027-11-10", "2027-12-10"]
PPI = ["2023-01-18", "2023-02-16", "2023-03-15", "2023-04-13", "2023-05-11", "2023-06-14", "2023-07-13",
    "2023-08-11", "2023-09-14", "2023-10-11", "2023-11-15", "2023-12-13", "2024-01-12", "2024-02-16", "2024-03-14",
    "2024-04-11", "2024-05-14", "2024-06-13", "2024-07-12", "2024-08-13", "2024-09-12", "2024-10-11", "2024-11-14",
    "2024-12-12", "2025-01-14", "2025-02-13", "2025-03-13", "2025-04-11", "2025-05-15", "2025-06-12", "2025-07-16",
    "2025-08-14", "2025-09-10", "2025-11-25", "2026-01-14", "2026-01-30", "2026-02-27", "2026-03-18", "2026-04-14",
    "2026-05-13", "2026-06-11", "2026-07-15", "2026-08-13", "2026-09-10", "2026-10-15", "2026-11-13", "2026-12-15",
    "2027-01-14", "2027-02-12", "2027-03-12", "2027-04-14", "2027-05-13", "2027-06-11", "2027-07-15", "2027-08-10",
    "2027-09-10", "2027-10-15", "2027-11-12", "2027-12-15"]
FOMC = ["2023-02-01", "2023-03-22", "2023-05-03", "2023-06-14", "2023-07-26", "2023-09-20", "2023-11-01",
    "2023-12-13", "2024-01-31", "2024-03-20", "2024-05-01", "2024-06-12", "2024-07-31", "2024-09-18", "2024-11-07",
    "2024-12-18", "2025-01-29", "2025-03-19", "2025-05-07", "2025-06-18", "2025-07-30", "2025-09-17", "2025-10-29",
    "2025-12-10", "2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17", "2026-07-29", "2026-09-16", "2026-10-28",
    "2026-12-09",
    # 2027: the Fed's revised tentative schedule (press release 12 Nov 2026), decision on the meeting's second day
    "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28", "2027-09-15", "2027-10-27", "2027-11-17"]


def _ts(day: str, hh: int, mm: int) -> int:
    y, m, d = (int(v) for v in day.split("-"))
    return int(datetime(y, m, d, hh, mm, tzinfo=NY).timestamp())


NEWS_TS = sorted([_ts(d, 8, 30) for d in CPI + PPI] + [_ts(d, 14, 0) for d in FOMC])


def minutes_to_news(now: float) -> float | None:
    """Minutes from `now` (epoch seconds) to the nearest release, either side; None when the list does not reach it."""
    if not NEWS_TS or now < NEWS_TS[0] - 86400 or now > NEWS_TS[-1] + 86400:
        return None
    i = bisect_left(NEWS_TS, now)
    return min(abs(now - NEWS_TS[j]) for j in (i - 1, i) if 0 <= j < len(NEWS_TS)) / 60


def near_news(now: float, minutes: float) -> bool:
    """True within `minutes` before or after a release."""
    gap = minutes_to_news(now)
    return gap is not None and gap <= minutes
