from shop.price import line_price


def order_total(items, member=False):
    return sum(line_price(item, member) for item in items)
