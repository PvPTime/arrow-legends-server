ALTER TABLE arrow_royal182 ADD COLUMN IF NOT EXISTS reward_xp BIGINT NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS arrow_market_media187 (
    id TEXT PRIMARY KEY, mime TEXT NOT NULL, content BYTEA NOT NULL
);
CREATE TABLE IF NOT EXISTS arrow_market_items187 (
    id TEXT PRIMARY KEY, details JSONB NOT NULL, revision BIGINT NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS arrow_market_sales187 (
    player BIGINT NOT NULL, item TEXT NOT NULL, currency TEXT NOT NULL CHECK (currency IN ('gold','gems')),
    price INT NOT NULL CHECK (price > 0), purchased TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (player,item)
);
CREATE INDEX IF NOT EXISTS arrow_market_sales_date187 ON arrow_market_sales187(purchased);
CREATE TABLE IF NOT EXISTS arrow_market_activity187 (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, actor BIGINT NOT NULL, action TEXT NOT NULL,
    item TEXT, previous JSONB, current JSONB, changed TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS arrow_admin_sessions187 (
    digest TEXT PRIMARY KEY, player BIGINT NOT NULL, seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires TIMESTAMPTZ NOT NULL DEFAULT now() + interval '8 hours'
);
CREATE TABLE IF NOT EXISTS arrow_admin_challenges187 (
    digest TEXT PRIMARY KEY, expires TIMESTAMPTZ NOT NULL DEFAULT now() + interval '5 minutes'
);
CREATE TABLE IF NOT EXISTS arrow_market_orders187 (
    id TEXT PRIMARY KEY, player BIGINT NOT NULL, gold INT NOT NULL CHECK (gold > 0),
    amount INT NOT NULL CHECK (amount > 0), currency TEXT NOT NULL DEFAULT 'gbp',
    live BOOLEAN NOT NULL, stripe_session TEXT UNIQUE,
    paid TIMESTAMPTZ
);
