# DB 카탈로그

| 테이블 | 현재 행 수 | 3년 뒤 예상 | 인덱스 |
|---|---|---|---|
| orders | 5,000,000 | 20,000,000 | PK(id), idx_orders_member(member_id) |
| order_items | 15,000,000 | 60,000,000 | PK(id) |
