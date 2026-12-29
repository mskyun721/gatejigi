def line_price(item, member=False):
    """Price of one line of an order. Members pay 10% less."""
    amount = item["price"] * item["count"]
    return amount * 90 // 100 if member else amount
