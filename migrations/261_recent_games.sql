-- Existing match records remain permanent. This index supports newest-first keyset pagination.
CREATE INDEX IF NOT EXISTS arrow_recent_games261
 ON arrow_performance189(player,mode,played DESC,id DESC);
