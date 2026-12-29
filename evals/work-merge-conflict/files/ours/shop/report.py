def wrapped_sales(orders):
    """Sales of gift-wrapped lines, over all orders."""
    from shop.price import price_of

    return sum(price_of(i) for order in orders for i in order["items"] if i.get("wrap"))
