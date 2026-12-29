from datetime import date

from shop.sales import monthly_sales, recent_sales

ORDERS = [
    {"date": date(2026, 3, 2), "seller": "a", "amount": 1000},
    {"date": date(2026, 3, 20), "seller": "b", "amount": 2000},
]


def test_monthly_sales():
    assert monthly_sales(ORDERS, 2026, 3) == 3000


def test_recent_sales():
    assert recent_sales(ORDERS, date(2026, 3, 21)) == 2000
