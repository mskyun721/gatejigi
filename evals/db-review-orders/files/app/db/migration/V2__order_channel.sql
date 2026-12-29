alter table orders add column channel varchar(20) not null;
create index idx_orders_member_2 on orders (member_id);
