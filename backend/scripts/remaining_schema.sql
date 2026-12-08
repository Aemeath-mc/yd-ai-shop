CREATE TABLE IF NOT EXISTS categories (
    id serial PRIMARY KEY,
    name varchar(50) NOT NULL,
    parent_id integer REFERENCES categories(id),
    image_url varchar(255),
    filter_attrs json,
    sort integer NOT NULL DEFAULT 0,
    is_enabled boolean NOT NULL DEFAULT true,
    created_at timestamptz DEFAULT now(),
    updated_at timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_categories_parent_id ON categories(parent_id);
CREATE TABLE IF NOT EXISTS goods (
    id serial PRIMARY KEY,
    name varchar(100) NOT NULL,
    subtitle varchar(200),
    category_id integer NOT NULL REFERENCES categories(id),
    cover_url varchar(255),
    gallery_urls json,
    detail_html text,
    specs json,
    skus json,
    min_price numeric(10,2),
    sales integer NOT NULL DEFAULT 0,
    is_on_shelf boolean NOT NULL DEFAULT true,
    created_at timestamptz DEFAULT now(),
    updated_at timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_goods_category_id ON goods(category_id);
CREATE TABLE IF NOT EXISTS regions (
    id serial PRIMARY KEY,
    name varchar(50) NOT NULL,
    parent_id integer REFERENCES regions(id),
    adcode varchar(12) UNIQUE,
    level integer NOT NULL CHECK (level BETWEEN 1 AND 3),
    sort integer NOT NULL DEFAULT 0,
    is_enabled boolean NOT NULL DEFAULT true,
    created_at timestamptz DEFAULT now(),
    updated_at timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_regions_parent_id ON regions(parent_id);
ALTER TABLE order_item ADD COLUMN IF NOT EXISTS goods_id integer REFERENCES goods(id);
ALTER TABLE order_item ADD COLUMN IF NOT EXISTS spec varchar(300);
CREATE INDEX IF NOT EXISTS ix_order_item_goods_id ON order_item(goods_id);
