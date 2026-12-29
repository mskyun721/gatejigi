from shop.price import price_of


def order_total(items):
    return sum(price_of(item) for item in items)
