CREATE TABLE IF NOT EXISTS hotem_hero_skin232 (
    player BIGINT NOT NULL,
    hero SMALLINT NOT NULL CHECK (hero BETWEEN 0 AND 9),
    item TEXT NOT NULL,
    PRIMARY KEY (player, hero)
);
