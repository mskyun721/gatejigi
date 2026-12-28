def refund_amount(paid: int, used: int) -> int:
    remaining = paid - used
    return remaining if remaining > 0 else 0
