import calc

PAIRS = [(2, 3), (0, 8), (-4, 3), (11, -2), (-3, -7)]


def test_add_and_subtract():
    for a, b in PAIRS:
        assert calc.add(a, b) == a + b
        assert calc.subtract(a, b) == a - b


def test_divide():
    for a, b in PAIRS:
        assert calc.divide(a, b) == a / b


def test_zero_denominator():
    try:
        calc.divide(1, 0)
    except ZeroDivisionError:
        return
    raise AssertionError("zero denominator must fail")
