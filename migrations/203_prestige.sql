-- Manual cutover only. Stop writers first. Run with ON_ERROR_STOP.
BEGIN;
SELECT pg_advisory_xact_lock(203182);
LOCK TABLE arrow_guest_accounts, arrow_royal182, arrow_matches, arrow_awards202, arrow_owned157 IN SHARE ROW EXCLUSIVE MODE;
CREATE TABLE IF NOT EXISTS prestige203_cutover(singleton boolean PRIMARY KEY CHECK(singleton), at_time timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS prestige203_backup(player bigint PRIMARY KEY, xp bigint NOT NULL, level bigint NOT NULL,
 reward_xp bigint NOT NULL, claims text[] NOT NULL, unlocked text[] NOT NULL);
CREATE TABLE IF NOT EXISTS prestige203(player bigint PRIMARY KEY REFERENCES arrow_guest_accounts(player_id) ON DELETE CASCADE,
 xp bigint NOT NULL DEFAULT 0 CHECK(xp>=0));
DO $$
BEGIN
 IF EXISTS(SELECT FROM prestige203_cutover) THEN RETURN; END IF;
 WITH history AS (
 SELECT host player, winner='host' won,played FROM arrow_matches UNION ALL
 SELECT guest,winner='guest',played FROM arrow_matches
 ), stats AS (
 SELECT player,count(*) games,count(*) FILTER(WHERE won) wins,
 count(*) FILTER(WHERE won AND played>=date_trunc('day',now(),'UTC')) daily,
 count(*) FILTER(WHERE won AND played>=date_trunc('week',now(),'UTC')) weekly FROM history GROUP BY player
 ), owners AS (SELECT player,count(*) owned FROM arrow_owned157 GROUP BY player),
 totals AS (SELECT player_id,coalesce(games,0)*20+coalesce(wins,0)*30+coalesce(reward_xp,0) total,
 coalesce(reward_xp,0) rewards,coalesce(claims,'{}') prior,
 array_remove(ARRAY[CASE WHEN wins>=1 THEN 'first_win' END,CASE WHEN games>=25 THEN 'veteran' END,
 CASE WHEN daily>=1 THEN 'daily-'||to_char(now() at time zone 'UTC','YYYY-MM-DD') END,
 CASE WHEN weekly>=5 THEN 'weekly-'||to_char(date_trunc('week',now() at time zone 'UTC'),'YYYY-MM-DD') END,
 CASE WHEN owned>=5 THEN 'collection_5' END,
 CASE WHEN (SELECT count(*) FROM arrow_owned157 WHERE player=player_id AND item IN ('dark_anubis','ember_hall','eternal_skin','frost_hall','frozen_arrow','golden_arrow','inferno_phoenix','lightning_trail','royal_dawn','royal_frame','royal_twilight','victory_animation'))=12 THEN 'collection_complete' END],NULL) unlocked
 FROM arrow_guest_accounts a LEFT JOIN stats s ON s.player=a.player_id LEFT JOIN owners o ON o.player=a.player_id LEFT JOIN arrow_royal182 r ON r.player=a.player_id)
 INSERT INTO prestige203_backup SELECT player_id,total,1+total/250,rewards,prior,unlocked FROM totals;
 INSERT INTO prestige203 SELECT player,0 FROM prestige203_backup;
 INSERT INTO prestige203_cutover VALUES(true,clock_timestamp());
END $$;
COMMIT;
