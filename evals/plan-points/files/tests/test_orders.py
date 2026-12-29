from shop.orders import CANCELED, Order


def test_pay_takes_the_fee_without_fractions():
    order = Order(1, 1, 999)
    order.pay()
    assert order.fee == 29


def test_cancel_after_shipping():
    order = Order(1, 1, 1000)
    order.pay()
    order.ship()
    order.cancel()
    assert order.status == CANCELED
