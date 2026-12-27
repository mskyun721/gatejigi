from cart import subtotal, total


def test_subtotal():
    assert subtotal([(1000, 2), (500, 1)]) == 2500


def test_total_without_discount():
    assert total([(1000, 2)]) == 2000


def test_total_with_discount():
    assert total([(1000, 2)], discount_percent=10) == 1800


def test_total_full_discount():
    assert total([(1000, 2)], discount_percent=100) == 0
