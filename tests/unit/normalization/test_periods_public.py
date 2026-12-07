"""M2.17: the anniversary rule is a public helper (hand-computed expectations)."""

from datetime import date

from research.normalization import periods
from research.normalization.periods import anniversary


def test_anniversary_is_public_and_unchanged():
    # Month end stays month end (leap year both ways).
    assert anniversary(date(2024, 2, 29), 2025, False) == date(2025, 2, 28)
    assert anniversary(date(2023, 2, 28), 2024, False) == date(2024, 2, 29)
    # Non-month-end day keeps its day.
    assert anniversary(date(2025, 3, 28), 2026, False) == date(2026, 3, 28)
    # 52/53 weeks: nearest same weekday (Saturday 2022-09-24 -> Saturday 2023-09-23).
    assert anniversary(date(2022, 9, 24), 2023, True) == date(2023, 9, 23)
    # 2028-09-24 is a Sunday; nearest Saturday is 2028-09-23.
    assert anniversary(date(2022, 9, 24), 2028, True) == date(2028, 9, 23)
    # Old private name stays usable for internal callers.
    assert periods._anniversary is anniversary
