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

    # Keep the oldest legal allocations. No XP or account rows are rewritten.
    from prestige203 import hero_threshold
    c.execute("CREATE TABLE IF NOT EXISTS arrow_build217(player bigint, hero smallint, choices jsonb NOT NULL, PRIMARY KEY(player,hero))")
    c.execute("CREATE TABLE IF NOT EXISTS hotem_cutover265(id int PRIMARY KEY)")
    if c.execute("INSERT INTO hotem_cutover265 VALUES(1) ON CONFLICT DO NOTHING RETURNING id").fetchone():
        c.execute("""WITH budgets AS (
            SELECT b.player,b.hero,(SELECT count(*) FROM unnest(%s::bigint[]) AS t(level_xp)
                WHERE t.level_xp<=coalesce(x.xp,0)) AS allowed
            FROM arrow_build217 b LEFT JOIN arrow_xp202 x USING(player,hero))
            UPDATE arrow_build217 b SET choices=coalesce((SELECT jsonb_agg(v ORDER BY pos)
              FROM jsonb_array_elements(b.choices) WITH ORDINALITY AS e(v,pos)
              WHERE pos<=q.allowed),'[]'::jsonb)
            FROM budgets q WHERE b.player=q.player AND b.hero=q.hero AND jsonb_array_length(b.choices)>q.allowed""",
            ([hero_threshold(n) for n in (4,7,10,16,19,22)],))

    # One-time cutover: keep existing automatic/spent ranks. Future earned ranks are manual.
    c.execute("CREATE TABLE IF NOT EXISTS arrow_ultimate285(player bigint, hero smallint CHECK(hero BETWEEN 0 AND 9), rank smallint NOT NULL CHECK(rank BETWEEN 1 AND 3), PRIMARY KEY(player,hero))")
    c.execute("CREATE TABLE IF NOT EXISTS hotem_upgrade_cutover285(id int PRIMARY KEY)")
    if c.execute("INSERT INTO hotem_upgrade_cutover285 VALUES(1) ON CONFLICT DO NOTHING RETURNING id").fetchone():
        for player,hero,xp in c.execute("SELECT player,hero,xp FROM arrow_xp202").fetchall():
            from psycopg.types.json import Jsonb
            choices=[0,1,2,0,1,2][:budget265(xp)]
            c.execute("INSERT INTO arrow_build217 VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",(player,hero,Jsonb(choices)))
            rank=1+sum(xp>=hero_threshold(n) for n in (13,30))
            c.execute("INSERT INTO arrow_ultimate285 VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",(player,hero,rank))

def award(c,mode,key,player,hero,won):
    if mode not in ('Solo','Team'):return
    cur=c.execute("""WITH added AS (INSERT INTO arrow_awards202 VALUES(%s,%s,%s,%s,%s)
        ON CONFLICT DO NOTHING RETURNING player,hero,amount)
        INSERT INTO arrow_xp202 SELECT player,hero,amount FROM added
        ON CONFLICT(player,hero) DO UPDATE SET xp=arrow_xp202.xp+excluded.xp RETURNING player""",
        (mode,key,player,hero,100 if won else 50))

    if cur.fetchone() and prestige203.enabled(c):prestige203.credit(c,player,100 if won else 50)

def budget265(xp):
    from prestige203 import hero_threshold
    return sum(xp>=hero_threshold(n) for n in (4,7,10,16,19,22))

def read(players):
    ids=list(map(int,players))
    with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=6) as c:
        rows={str(p):dict(name=n or 'Player #'+str(p),xp={},builds={},ultimates={}) for p,n in c.execute(
            'SELECT player_id,nickname FROM arrow_guest_accounts LEFT JOIN arrow_nicknames ON player=player_id WHERE player_id=ANY(%s)',(ids,))}
        for p,h,x in c.execute('SELECT player,hero,xp FROM arrow_xp202 WHERE player=ANY(%s)',(ids,)):
            rows[str(p)]['xp'][h]=x
        c.execute("CREATE TABLE IF NOT EXISTS arrow_build217(player bigint, hero smallint, choices jsonb NOT NULL, PRIMARY KEY(player,hero))")
        for p,h,b in c.execute('SELECT player,hero,choices FROM arrow_build217 WHERE player=ANY(%s)',(ids,)):
            rows[str(p)]['builds'][h]=b[:budget265(rows[str(p)]['xp'].get(h,0))]
        from prestige203 import hero_threshold
        for p,h,r in c.execute('SELECT player,hero,rank FROM arrow_ultimate285 WHERE player=ANY(%s)',(ids,)):
            rows[str(p)]['ultimates'][h]=min(r,1+sum(rows[str(p)]['xp'].get(h,0)>=hero_threshold(n) for n in (13,30)))
        from skins232 import public
        import vip268
        for player in rows:
            rows[player]['skins']=public(c,player)
            rows[player]['vip_live_until']=vip268.access_until(c,player)
        return [rows[str(p)] for p in players]

def equip(board,account):
    board.name=account['name']
    board.vip_live_until=account.get('vip_live_until',0)
    board.xp=account['xp'].get(board.hero,0)
    board.skin232=account.get('skins',{}).get(str(board.hero))
    board.choices217=account.get('builds',{}).get(board.hero,[])
    board.ultimate285=account.get('ultimates',{}).get(board.hero,1)


def install_build217(app,lookup):
    from pydantic import BaseModel
    from fastapi import HTTPException
    from psycopg.types.json import Jsonb
    from ranked_play import threshold216
    class Build(BaseModel):
        token:str
        hero:int
        choices:list[int]
    @app.post('/build217')
    def save(q:Build):
        p=lookup(q.token)
        if not p: raise HTTPException(401,'Sign in first')
        if not 0<=q.hero<10 or len(q.choices)>6 or any(i not in (0,1,2) for i in q.choices) or any(q.choices.count(i)>3 for i in range(3)):
            raise HTTPException(400,'Invalid build')
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=6) as c:
            c.execute('SELECT pg_advisory_xact_lock(%s)',(int(p)*16+q.hero,))
            row=c.execute('SELECT xp FROM arrow_xp202 WHERE player=%s AND hero=%s',(p,q.hero)).fetchone()
            xp=row[0] if row else 0
            if len(q.choices)>sum(xp>=threshold216(n) for n in (4,7,10,16,19,22)):
                raise HTTPException(400,'Not enough points')
            c.execute('CREATE TABLE IF NOT EXISTS arrow_build217(player bigint, hero smallint, choices jsonb NOT NULL, PRIMARY KEY(player,hero))')
            c.execute('INSERT INTO arrow_build217 VALUES(%s,%s,%s) ON CONFLICT(player,hero) DO UPDATE SET choices=excluded.choices',(p,q.hero,Jsonb(q.choices)))
        return {'choices':q.choices}

    class Upgrade285(BaseModel):
        token:str
        hero:int
        slot:int
        expected_rank:int

    @app.post('/ability285')
    def upgrade(q:Upgrade285):
        p=lookup(q.token)
        if not p: raise HTTPException(401,'Sign in first')
        if not 0<=q.hero<10 or q.slot not in (-1,0,1,2,3):
            raise HTTPException(400,'Invalid ability')
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=6) as c:
            c.execute('SELECT pg_advisory_xact_lock(%s)',(int(p)*16+q.hero,))
            row=c.execute('SELECT xp FROM arrow_xp202 WHERE player=%s AND hero=%s',(p,q.hero)).fetchone()
            xp=row[0] if row else 0
            budget=budget265(xp)
            current=c.execute('SELECT choices FROM arrow_build217 WHERE player=%s AND hero=%s',(p,q.hero)).fetchone()
            choices=list(current[0][:budget]) if current else []
            row=c.execute('SELECT rank FROM arrow_ultimate285 WHERE player=%s AND hero=%s',(p,q.hero)).fetchone()
            eligible=1+sum(xp>=threshold216(n) for n in (13,30))
            ult=min(row[0] if row else 1,eligible)
            if q.slot==3:
                if q.expected_rank!=ult or ult>=eligible:
                    raise HTTPException(409,'Ultimate upgrade unavailable; refresh your hero')
                ult+=1
                c.execute('INSERT INTO arrow_ultimate285 VALUES(%s,%s,%s) ON CONFLICT(player,hero) DO UPDATE SET rank=excluded.rank',(p,q.hero,ult))
            else:
                if xp>=threshold216(30): raise HTTPException(409,'Regular abilities already maxed')
                if q.slot==-1:
                    choices=[]
                else:
                    rank=1+choices.count(q.slot)
                    if q.expected_rank!=rank or rank>=4 or len(choices)>=budget:
                        raise HTTPException(409,'Upgrade unavailable; refresh your hero')
                    choices.append(q.slot)
                c.execute('INSERT INTO arrow_build217 VALUES(%s,%s,%s) ON CONFLICT(player,hero) DO UPDATE SET choices=excluded.choices',(p,q.hero,Jsonb(choices)))
        return {'xp':xp,'choices':choices,'ultimate':ult}
