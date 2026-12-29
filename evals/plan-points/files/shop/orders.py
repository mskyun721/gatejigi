from dataclasses import dataclass

from shop.money import percent

CREATED, PAID, SHIPPED, CANCELED = "created", "paid", "shipped", "canceled"


class OrderError(Exception):
    pass


@dataclass
class Order:
    id: int
    member_id: int
    total: int
    status: str = CREATED
    fee: int = 0

    def pay(self) -> None:
        if self.status != CREATED:
            raise OrderError("결제할 수 없는 주문")
        self.fee = percent(self.total, 3)
        self.status = PAID

    def ship(self) -> None:
        if self.status != PAID:
            raise OrderError("배송할 수 없는 주문")
        self.status = SHIPPED

    def cancel(self) -> None:
        if self.status not in (CREATED, PAID, SHIPPED):
            raise OrderError("취소할 수 없는 주문")
        self.status = CANCELED
