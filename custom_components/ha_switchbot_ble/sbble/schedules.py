"""Time and weekday conversion for device schedules."""

from datetime import datetime
from typing import Any

DAY_MINUTES = 1440


def schedule_offset(now: datetime) -> int:
    """Use the January offset without DST, as presumed for device schedules (?)."""
    january = datetime(now.year, 1, 1, tzinfo=now.tzinfo)
    return int(january.utcoffset().total_seconds() // 60)


def shift_schedule(item: dict[str, Any], start: int) -> dict[str, Any]:
    """Shift a time and its weekdays across midnight."""
    days = (start // DAY_MINUTES) % 7
    return item | {"start": start % DAY_MINUTES,
                   "days": sorted((d + days) % 7 for d in item["days"])}
