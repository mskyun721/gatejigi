"""Order queries. `db` runs one statement per call and returns rows as dicts."""


def recent_orders(db, member_id, limit=20):
    orders = db.all(
        "select id, status, channel from orders where member_id = ? order by id desc limit ?",
        member_id,
        min(limit, 100),
    )
    for order in orders:
        order["items"] = db.all(
            "select name, price from order_items where order_id = ?", order["id"]
        )
    return orders


def orders_by_channel(db, channel):
    return db.all("select id, member_id, status from orders where channel = ?", channel)


def find_order(db, order_id):
    return db.one("select id, status, channel from orders where id = ?", order_id)
