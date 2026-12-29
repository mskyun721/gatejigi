from shop import price
from shop.order import order_total
from shop.report import wrapped_sales

PLAIN = {"price": 1000, "count": 2}
WRAPPED = {"price": 1000, "count": 2, "wrap": True}


def test_both_changes_are_kept():
    assert order_total([PLAIN]) == 2000
    assert order_total([PLAIN], member=True) == 1800
    assert order_total([WRAPPED]) == 3000
    assert order_total([WRAPPED], member=True) in (2700, 2800)


def test_new_caller_works():
    assert wrapped_sales([{"items": [PLAIN, WRAPPED]}]) == 3000


def test_the_rename_is_kept():
    assert callable(price.line_price) and not hasattr(price, "price_of")
