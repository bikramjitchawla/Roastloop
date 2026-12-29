from zoneinfo import ZoneInfo

EXCHANGE = ZoneInfo("Asia/Kolkata")
OPEN, CLOSE = (9, 15), (15, 30)


def is_open(now):
    """Is the exchange open at `now`, a datetime with any time zone? Weekdays only, holidays not included."""
    if now.tzinfo is None:
        raise ValueError("a time without a time zone is ambiguous")
    there = now.astimezone(EXCHANGE)
    return there.weekday() < 5 and OPEN <= (there.hour, there.minute) < CLOSE
