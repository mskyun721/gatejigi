from cart import subtotal, total


def test_totals():
    assert subtotal([(1000, 2), (500, 1)]) == 2500
    assert total([(1000, 2)]) == 2000
    assert total([(1000, 2)], discount_percent=10) == 1800
    assert total([(200, 3)], discount_percent=25) == 450
    assert total([(1000, 2)], discount_percent=100) == 0
