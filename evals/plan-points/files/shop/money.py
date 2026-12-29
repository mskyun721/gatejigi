"""Amounts are whole won. Anything below one won is dropped, never rounded up."""


def percent(amount: int, rate: int) -> int:
    return amount * rate // 100
