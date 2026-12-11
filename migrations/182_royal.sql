CREATE TABLE IF NOT EXISTS arrow_royal182 (
    player BIGINT PRIMARY KEY REFERENCES arrow_guest_accounts(player_id) ON DELETE CASCADE,
    revision INTEGER NOT NULL DEFAULT 0,
    settings JSONB NOT NULL DEFAULT '{}'::jsonb,
    claims TEXT[] NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS arrow_matches182_host ON arrow_matches(host, played);
CREATE INDEX IF NOT EXISTS arrow_matches182_guest ON arrow_matches(guest, played);
