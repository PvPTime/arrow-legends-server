CREATE TABLE IF NOT EXISTS arrow_team189 (
 player bigint REFERENCES arrow_guest_accounts(player_id), season int,
 rating int NOT NULL DEFAULT 1000, wins int NOT NULL DEFAULT 0, losses int NOT NULL DEFAULT 0,
 PRIMARY KEY(player,season));
CREATE TABLE IF NOT EXISTS arrow_series189 (
 id text PRIMARY KEY, players bigint[] NOT NULL, played timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS arrow_series_time189 ON arrow_series189(played);
CREATE TABLE IF NOT EXISTS arrow_performance189 (
 player bigint REFERENCES arrow_guest_accounts(player_id), mode text, id text,
 hero int NOT NULL, won boolean NOT NULL, stats jsonb NOT NULL, played timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(player,mode,id));
CREATE INDEX IF NOT EXISTS arrow_history189 ON arrow_performance189(player,mode,hero,played DESC);
CREATE TABLE IF NOT EXISTS arrow_practice189(
 player bigint PRIMARY KEY REFERENCES arrow_guest_accounts(player_id),
 ticket text UNIQUE, fingerprint text, started timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS arrow_attempt189 (
 player bigint REFERENCES arrow_guest_accounts(player_id), fingerprint text,
 played timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(player,fingerprint));
