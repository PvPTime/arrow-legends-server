"""Server-side, idempotent streak accounting for settled ranked series."""
import os
import psycopg

def schema(c):
    c.execute("CREATE TABLE IF NOT EXISTS arrow_streak288(player bigint, mode text, streak integer NOT NULL DEFAULT 0, PRIMARY KEY(player,mode))")
    c.execute("CREATE TABLE IF NOT EXISTS arrow_streak_events288(match text, player bigint, mode text, PRIMARY KEY(match,player,mode))")

def read(c, players, mode):
    schema(c)
    return {str(p):n for p,n in c.execute("SELECT player,streak FROM arrow_streak288 WHERE mode=%s AND player=ANY(%s)",(mode,list(map(int,players))))}

def record(c, match, mode, results):
    schema(c)
    for p,won in sorted(results.items(),key=lambda item:int(item[0])):
        if c.execute("INSERT INTO arrow_streak_events288 VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING player",(match,int(p),mode)).fetchone():
            c.execute("INSERT INTO arrow_streak288 VALUES (%s,%s,%s) ON CONFLICT(player,mode) DO UPDATE SET streak=CASE WHEN EXCLUDED.streak=1 THEN arrow_streak288.streak+1 ELSE 0 END",(int(p),mode,int(won)))
    return read(c,results,mode)

def load(players,mode):
    with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=5) as c:return read(c,players,mode)

def settle(match,mode,results):
    with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=5) as c:return record(c,match,mode,results)
