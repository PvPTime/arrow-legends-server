"""Permanent, independent account and hero rated-match standings."""
TABLES={'Solo':'arrow_rank157','Team':'arrow_team189'}
PERIOD=-1
def migrate(c):
    c.execute('SELECT pg_advisory_xact_lock(259001)')
    c.execute("""CREATE TABLE IF NOT EXISTS arrow_migration259 (name text PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS arrow_activity259 (
          player bigint NOT NULL, mode text NOT NULL, hero int NOT NULL,
          wins int NOT NULL DEFAULT 0, losses int NOT NULL DEFAULT 0,
          last_played timestamptz NOT NULL DEFAULT now(), return_games int NOT NULL DEFAULT 10,
          PRIMARY KEY(player,mode,hero));
        CREATE INDEX IF NOT EXISTS arrow_activity259_board ON arrow_activity259(mode,hero,last_played)""")
    if not c.execute("INSERT INTO arrow_migration259 VALUES ('eternal') ON CONFLICT DO NOTHING RETURNING name").fetchone():return
    for mode,table in TABLES.items():
        streak=',streak' if mode=='Solo' else ''
        latest=',latest.streak' if mode=='Solo' else ''
        c.execute(f"""INSERT INTO {table}(player,season,rating,wins,losses{streak})
          SELECT t.player,-1,latest.rating,t.wins,t.losses{latest}
          FROM (SELECT player,sum(wins) wins,sum(losses) losses FROM {table} WHERE season<>-1 GROUP BY player) t
          JOIN (SELECT player,rating{streak},row_number() OVER(PARTITION BY player ORDER BY season DESC) AS n FROM {table} WHERE season<>-1) latest ON latest.player=t.player AND latest.n=1
          WHERE true ON CONFLICT DO NOTHING""")
        # Only completed rated matches with a recorded result count towards hero qualification.
        filter_sql=" AND EXISTS (SELECT 1 FROM arrow_rank_events157 e WHERE e.id=p.id)" if mode=='Solo' else ""
        c.execute(f"""INSERT INTO arrow_activity259(player,mode,hero,wins,losses,last_played)
          SELECT player,%s,hero,count(*) FILTER (WHERE won),count(*) FILTER (WHERE NOT won),max(played)
          FROM arrow_performance189 p WHERE mode=%s AND hero BETWEEN 0 AND 9 {filter_sql}
          GROUP BY player,hero ON CONFLICT DO NOTHING""",(mode,mode))
        c.execute(f"""INSERT INTO arrow_activity259(player,mode,hero,last_played,wins,losses)
          SELECT t.player,%s,-1,coalesce(max(a.last_played),now()),t.wins,t.losses FROM {table} t
          LEFT JOIN arrow_activity259 a ON a.player=t.player AND a.mode=%s AND a.hero>=0
          WHERE t.season=-1 AND t.wins+t.losses>0 GROUP BY t.player,t.wins,t.losses ON CONFLICT DO NOTHING""",(mode,mode))

def completed(c,p,mode,hero,won):
    for h in (-1,hero) if hero!=-1 else (-1,):
        if h!=-1 and (not isinstance(h,int) or not 0<=h<=9):continue
        c.execute("""INSERT INTO arrow_activity259(player,mode,hero,wins,losses)
          VALUES (%s,%s,%s,%s,%s)
          ON CONFLICT(player,mode,hero) DO UPDATE SET
          wins=arrow_activity259.wins+excluded.wins,losses=arrow_activity259.losses+excluded.losses,
          return_games=CASE WHEN arrow_activity259.last_played<=now()-interval '60 days' THEN 1
            ELSE least(10,arrow_activity259.return_games+1) END,last_played=now()""",(p,mode,h,int(won),int(not won)))

def standings(c,p,mode,hero=-1):
    if hero==-1:
        table=TABLES[mode]
        source=f"""SELECT t.player,t.rating,t.wins,t.losses,a.last_played,a.return_games,coalesce(a.wins+a.losses,0) completed
          FROM {table} t LEFT JOIN arrow_activity259 a ON a.player=t.player AND a.mode=%s AND a.hero=-1 WHERE t.season=-1"""
        params=[mode]
    else:
        source="""SELECT player,greatest(0,1000+16*(wins-losses)) rating,wins,losses,last_played,return_games,wins+losses completed
          FROM arrow_activity259 WHERE mode=%s AND hero=%s"""
        params=[mode,hero]
    rows=c.execute(f"""WITH base AS ({source}), qualified AS (
        SELECT *,row_number() OVER(ORDER BY rating DESC,player) pos,count(*) OVER() total
        FROM base WHERE completed>=10 AND return_games>=10 AND last_played>now()-interval '60 days'),
      mine AS (SELECT pos FROM qualified WHERE player=%s)
      SELECT b.player,b.rating,b.wins,b.losses,q.pos,n.nickname,q.total,
        (b.last_played<=now()-interval '30 days') warning,
        (b.last_played<=now()-interval '60 days') inactive,b.return_games,b.completed
      FROM base b LEFT JOIN qualified q USING(player) LEFT JOIN arrow_nicknames n USING(player)
      WHERE b.player=%s OR q.pos<=100 OR (%s AND abs(q.pos-(SELECT pos FROM mine))<=2)
      ORDER BY q.pos NULLS LAST""",(*params,p,p,hero==-1)).fetchall()
    def row(r):return [str(r[0]),*r[1:6]]
    top=[row(r) for r in rows if r[4] and r[4]<=100]
    me=next((r for r in rows if str(r[0])==str(p)),None)
    total=next((int(r[6]) for r in rows if r[6]),0)
    personal=row(me) if me else [str(p),1000,0,0,None,None]
    status='placement'
    progress=min(10,me[10]) if me else 0
    if me and me[8]:status='inactive';progress=0
    elif me and me[9] is not None and me[9]<10:status='returning';progress=me[9]
    elif personal[4]:status='warning' if me[7] else 'active'
    elif progress==10:status='placement';progress=0
    nearby=[row(r) for r in rows if personal[4] and r[4] and abs(r[4]-personal[4])<=2] if hero==-1 else []
    # The public top 100 stays free. Enhanced personal rank is server-authorized.
    if hero>=0:
        import vip268
        reviewer=vip268.reviewer(c,p)
        vip=vip268.active(c,p) or reviewer
        if not vip:personal[4]=None
    else:vip=False;reviewer=False
    return dict(rows=top,me=personal,lifetime=personal[2:4],total=total,status=status,progress=progress,nearby=nearby,vip_live=vip,reviewer_preview=reviewer)
