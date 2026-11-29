"""Shared agent utilities."""

from datetime import datetime, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))


def get_current_datetime() -> dict[str, str]:
    """Return the current Vietnam (UTC+7) date and time."""
    now = datetime.now(VN_TZ)
    return {
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "datetime": now.isoformat(timespec="seconds"),
        "timezone": "Asia/Ho_Chi_Minh (UTC+07:00)",
    }
