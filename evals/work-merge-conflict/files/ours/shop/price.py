WRAP_FEE = 500


def price_of(item):
    """Price of one line of an order, with gift wrapping for each piece."""
    amount = item["price"] * item["count"]
    if item.get("wrap"):
        amount += WRAP_FEE * item["count"]
    return amount
