from shop.period import last_days, month_range


def _between(orders, start, end):
    return [o for o in orders if start <= o["date"] <= end]


def monthly_sales(orders, year, month):
    start, end = month_range(year, month)
    return sum(o["amount"] for o in _between(orders, start, end))


def recent_sales(orders, today, days=7):
    start, end = last_days(today, days)
    return sum(o["amount"] for o in _between(orders, start, end))
