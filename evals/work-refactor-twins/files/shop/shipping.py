FREE_FROM = 50000
BASE_FEE = 3000
REMOTE_EXTRA = 2500
REMOTE = ("63", "40")


def order_fee(items, zipcode, coupon=0):
    """Shipping fee shown when an order is placed."""
    total = 0
    for item in items:
        total += item["price"] * item.get("count", 1)
    total -= coupon
    if total >= FREE_FROM:
        fee = 0
    else:
        fee = BASE_FEE
    if zipcode[:2] in REMOTE:
        fee += REMOTE_EXTRA
    return fee


def return_fee(items, zipcode, coupon=0):
    """Shipping fee charged when an order is sent back."""
    total = 0
    for item in items:
        total += item["price"] * item.get("count", 1)
    if total > FREE_FROM:
        fee = 0
    else:
        fee = BASE_FEE
    if zipcode[:2] in REMOTE:
        fee += REMOTE_EXTRA * 2
    return fee


def quote_fee(items, zipcode, coupon=0):
    """Shipping fee shown in the cart before a zipcode is known."""
    total = 0
    for item in items:
        total += item["price"] * item.get("count", 0)
    total -= coupon
    if total >= FREE_FROM:
        fee = 0
    else:
        fee = BASE_FEE
    if zipcode and zipcode[:2] in REMOTE:
        fee += REMOTE_EXTRA
    return fee
