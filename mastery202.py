import prestige203
"""Account hero XP. Only called from authenticated ranked settlements."""
import os
import psycopg

def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS arrow_xp202(
        player bigint NOT NULL, hero smallint NOT NULL CHECK(hero BETWEEN 0 AND 9),
        xp bigint NOT NULL DEFAULT 0 CHECK(xp>=0), PRIMARY KEY(player,hero));
        CREATE TABLE IF NOT EXISTS arrow_awards202(
        mode text NOT NULL, match_id text NOT NULL, player bigint NOT NULL,
        hero smallint NOT NULL, amount smallint NOT NULL, PRIMARY KEY(mode,match_id,player))""")

def award(c,mode,key,player,hero,won):
    if mode not in ('Solo','Team'):return
    cur=c.execute("""WITH added AS (INSERT INTO arrow_awards202 VALUES(%s,%s,%s,%s,%s)
        ON CONFLICT DO NOTHING RETURNING player,hero,amount)
        INSERT INTO arrow_xp202 SELECT player,hero,amount FROM added
        ON CONFLICT(player,hero) DO UPDATE SET xp=arrow_xp202.xp+excluded.xp RETURNING player""",
        (mode,key,player,hero,100 if won else 50))

    if cur.fetchone() and prestige203.enabled(c):prestige203.credit(c,player,100 if won else 50)

def read(players):
    ids=list(map(int,players))
    with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=6) as c:
        rows={str(p):dict(name=n or 'Player #'+str(p),xp={}) for p,n in c.execute(
            'SELECT player_id,nickname FROM arrow_guest_accounts LEFT JOIN arrow_nicknames ON player=player_id WHERE player_id=ANY(%s)',(ids,))}
        for p,h,x in c.execute('SELECT player,hero,xp FROM arrow_xp202 WHERE player=ANY(%s)',(ids,)):
            rows[str(p)]['xp'][h]=x
        return [rows[str(p)] for p in players]

def equip(board,account):
    board.name=account['name']
    board.xp=account['xp'].get(board.hero,0)
