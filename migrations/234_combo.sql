CREATE TABLE IF NOT EXISTS hotem_combo234 (
    player bigint NOT NULL REFERENCES arrow_guest_accounts(player_id) ON DELETE CASCADE,
    mode text NOT NULL CHECK (mode IN ('Battle AI', 'Ranked')),
    highest integer NOT NULL CHECK (highest >= 0),
    accuracy double precision CHECK (accuracy BETWEEN 0 AND 100),
    released integer NOT NULL CHECK (released >= 0),
    combos25 integer NOT NULL CHECK (combos25 >= 0),
    PRIMARY KEY (player, mode)
);
