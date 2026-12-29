from shop.shipping import order_fee, quote_fee, return_fee

CHEAP = [{"price": 10000, "count": 2}]
DEAR = [{"price": 30000, "count": 2}]


def test_order_fee():
    assert order_fee(CHEAP, "06000") == 3000
    assert order_fee(DEAR, "06000") == 0


def test_return_fee():
    assert return_fee(CHEAP, "06000") == 3000
    assert return_fee(DEAR, "06000") == 0


def test_quote_fee():
    assert quote_fee(CHEAP, "") == 3000
    assert quote_fee(DEAR, None) == 0
