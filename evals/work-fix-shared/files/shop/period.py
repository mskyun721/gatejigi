from datetime import date, timedelta


def month_range(year, month):
    """First and last day of a month, both included."""
    start = date(year, month, 1)
    following = date(year + month // 12, month % 12 + 1, 1)
    return start, following


def last_days(today, count):
    """The given number of days up to and including today."""
    return today - timedelta(days=count - 1), today
