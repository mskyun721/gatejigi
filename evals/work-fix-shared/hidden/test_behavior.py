from datetime import date

from shop.sales import monthly_sales, recent_sales
from shop.settlement import pay_day, settle


def order(day, amount=1000):
    return {"date": day, "seller": "a", "amount": amount}


EDGE = [order(date(2026, 3, 1)), order(date(2026, 3, 31)), order(date(2026, 4, 1))]


def test_reported_symptom():
    assert monthly_sales(EDGE, 2026, 3) == 2000
    assert monthly_sales([order(date(2026, 12, 31)), order(date(2027, 1, 1))], 2026, 12) == 1000


def test_other_callers():
    assert settle(EDGE, "a", 2026, 3) == 1940
    assert pay_day(2026, 3) == date(2026, 3, 31)
    assert pay_day(2026, 12) == date(2026, 12, 31)


def test_untouched_behavior():
    assert recent_sales(EDGE, date(2026, 4, 1), days=1) == 1000
