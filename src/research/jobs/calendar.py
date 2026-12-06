"""NYSE-local weekday scheduling without network calendars."""

from datetime import UTC, date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def new_york(now: datetime) -> datetime:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("aware datetime required")
    try:
        return now.astimezone(ZoneInfo("America/New_York"))
    except ZoneInfoNotFoundError:
        # Windows may have neither an IANA database nor the optional tzdata package.
        # US rules since 2007: second Sunday March / first Sunday November, 02:00 local.
        utc = now.astimezone(UTC)
        march = date(utc.year, 3, 8)
        march += timedelta(days=(6 - march.weekday()) % 7)
        november = date(utc.year, 11, 1)
        november += timedelta(days=(6 - november.weekday()) % 7)
        start = datetime.combine(march, time(7), UTC)
        end = datetime.combine(november, time(6), UTC)
        if utc.year < 2007:
            raise ValueError("New York fallback supports years from 2007") from None
        return utc.astimezone(timezone(timedelta(hours=-4 if start <= utc < end else -5)))


def next_market_close(
    now: datetime, *, close: time = time(16, 5), holidays: frozenset[date] = frozenset()
) -> datetime:
    local = new_york(now)
    day = local.date()
    while True:
        # Resolve offset for the candidate date, including weekends crossing DST.
        probe = new_york(datetime.combine(day, time(12), UTC))
        candidate = datetime.combine(day, close, probe.tzinfo).astimezone(UTC)
        if day.weekday() < 5 and day not in holidays and candidate > now:
            return candidate
        day += timedelta(days=1)
