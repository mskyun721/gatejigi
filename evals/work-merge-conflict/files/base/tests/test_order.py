from shop.order import order_total


def test_order_total():
    assert order_total([{"price": 1000, "count": 2}]) == 2000
