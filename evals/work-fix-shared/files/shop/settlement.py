from shop.period import month_range

FEE_PERCENT = 3


def settle(orders, seller, year, month):
    """What the seller is paid for a month, after the fee."""
    start, end = month_range(year, month)
    total = 0
    for order in orders:
        if order["seller"] == seller and start <= order["date"] <= end:
            total += order["amount"]
    return total - total * FEE_PERCENT // 100


def pay_day(year, month):
    """Sellers are paid on the last day of the month."""
    return month_range(year, month)[1]
