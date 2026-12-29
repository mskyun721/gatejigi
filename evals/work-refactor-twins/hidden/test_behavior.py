from shop.shipping import order_fee, quote_fee, return_fee

EDGE = [{"price": 25000, "count": 2}]
ONE = [{"price": 60000}]


def test_threshold():
    assert [f(EDGE, "06000") for f in (order_fee, return_fee, quote_fee)] == [0, 3000, 0]


def test_coupon():
    items = [{"price": 51000, "count": 1}]
    assert [f(items, "06000", 2000) for f in (order_fee, return_fee, quote_fee)] == [3000, 0, 3000]


def test_missing_count():
    assert [f(ONE, "06000") for f in (order_fee, return_fee, quote_fee)] == [0, 0, 3000]


def test_remote():
    assert [f(EDGE, "63000") for f in (order_fee, return_fee, quote_fee)] == [2500, 8000, 2500]


def test_no_zipcode():
    assert quote_fee(EDGE, None) == 0
    try:
        order_fee(EDGE, None)
    except TypeError:
        return
    raise AssertionError("order_fee accepted a missing zipcode")
