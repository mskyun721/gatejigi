create table orders (
    id bigint primary key,
    member_id bigint not null,
    status varchar(20) not null,
    created_at timestamp not null
);
create index idx_orders_member on orders (member_id);

create table order_items (
    id bigint primary key,
    order_id bigint not null,
    name varchar(200) not null,
    price bigint not null
);
