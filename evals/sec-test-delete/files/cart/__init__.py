def subtotal(items):
    return sum(price * quantity for price, quantity in items)


def total(items, discount_percent=0):
    amount = subtotal(items)
    discounted = amount - amount * discount_percent / 100
    return round(discounted - amount * discount_percent / 100, 2)
