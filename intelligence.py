import combo234
import eternal259
import os
import mastery202
from collections import Counter
from datetime import datetime
from pathlib import Path
import psycopg
from psycopg.types.json import Jsonb
from fastapi import HTTPException
from pydantic import BaseModel,Field
from ranked import season
from ranked_play import RankBoard
from prestige203 import hero_threshold

def migrate(c):
    mastery202.migrate(c)
    combo234.migrate(c)
    c.execute(Path(__file__).with_name('migrations').joinpath('189.sql').read_text())
    eternal259.migrate(c)
    c.execute(Path(__file__).with_name("migrations").joinpath("261_recent_games.sql").read_text())

def connect():
    return psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=6)

def hero_level261(xp):
    lo,hi=1,2
    while hero_threshold(hi)<=xp:hi*=2
    while hi-lo>1:
        mid=(lo+hi)//2
        if hero_threshold(mid)<=xp:lo=mid
        else:hi=mid
    return lo

class MeasuredBoard(RankBoard):
    def __init__(self,*args):
        super().__init__(*args)
        self.stats=Counter(size=len(self.paths),difficulty=sum(bool(x) for x in self.blockers))
        self.hints=set()
        self.recovering=False
        self.behind=False
        self.warned=set()

    def compare(self,rival_left):
        gap=len(self.alive)-rival_left
        if gap>=10 and not self.behind:
            self.behind=True
            self.stats['setbacks']+=1
        elif self.behind and gap<=0:
            self.behind=False
            self.stats['comebacks']+=1

    def move(self,m,now):
        if type(m.get('seq')) is not int or m['seq']!=self.sequence+1:
            from security272 import record
            record('invalid_rank_move')
            return None
        active=self.pending
        old=self.alive.copy()
        before=set(self.safe(now))
        hp=self.lives
        used=self.used[:]
        collisions=len(self.collisions)
        result=super().move(m,now)
        if not result:return result
        notice,hints=result
        self.hints.update(self.vision)
        s=self.stats
        if len(self.collisions)>collisions:
            s['wrong']+=1
            if notice.startswith(('Protected','Shield')):s['protected']+=1
            else:
                s['lost']+=1
                self.recovering=True
                if notice.startswith('Phoenix'):s['recoveries']+=1;self.recovering=False
        if notice=='Void Portal destroyed an arrow':
            s['destroyed']+=1
            s['routes']+=len(set(self.safe(now))-before)
            s['assisted']+=len(old-self.alive)
        if notice=='Shadow Hunt destroyed an arrow':
            s['destroyed']+=1
            if not used[1]:
                s['casts']+=1
                self.warned.update(hints)
        if notice in ('Ability activated','Choose an arrow') or (not used[3] and self.used[3]):
            s['casts']+=1
            if self.hero==6 and m.get('value')==1:self.warned.update(hints)
            else:self.hints.update(hints)
            if notice.startswith('Phoenix'):s['healed']+=1
            if self.hero==5 and m.get('value')==2:s['reset']+=1
        if notice.startswith('Battery refreshed '):
            s['casts']+=1
            s['reset']+=1
        if self.lives>hp:s['healed']+=self.lives-hp
        removed=old-self.alive
        unlocked=set(self.safe(now))-before
        if self.warned and unlocked.intersection(self.warned):
            s['guided']+=1
            self.warned-=unlocked
        if notice=='Arrow released':
            s['correct']+=1
            s['tight']+=len(before)<=max(2,len(old)*.1)
            # Count strategically useful choices when more than one exit is available.
            if len(before)>1:
                s['choices']+=1
                s['useful']+=bool(unlocked) or any(m.get('value') in self.blockers[j] for j in self.alive)
            s['guided']+=m.get('value') in self.hints
        if active or m.get('action')=='skill' or (notice=='Arrow released' and m.get('value') not in before):
            s['routes']+=len(unlocked)
            s['assisted']+=len(removed)
            if active and active[0] in ('burn','judgement'):s['destroyed']+=len(removed)
        s['released']+=len(removed)-(len(removed) if active and active[0] in ('burn','judgement') else int(notice in ('Shadow Hunt destroyed an arrow','Void Portal destroyed an arrow')))
        s['opened']+=len(unlocked)
        s['blockers']+=sum(any(i in self.blockers[j] for j in self.alive) for i in removed)
        if removed and self.recovering:
            s['recoveries']+=1
            self.recovering=False
        return result

    def summary(self,seconds):
        return dict(self.stats,seconds=round(seconds,2),remaining=self.lives,clear=int(not self.alive),
                    hero_level=hero_level261(self.xp),
                    highest_combo=self.combo234.summary()['highest'])

def score(s):
    def cap(x):return max(0,min(100,x))
    taps=max(1,s['correct']+s['wrong'])
    progress=max(1,s['released']+s['destroyed'])
    difficulty=s['difficulty']/max(1,s['size'])
    benefit=s['protected']+s['healed']+s['guided']+s['reset']*.5+s['assisted']*.5+s['routes']*2
    strategy=35+45*(s['opened']+s['blockers'])/progress+20*s['tight']/taps
    if s['choices']:
        strategy=25+25*min(1,s['opened']/progress)+35*s['useful']/s['choices']+15*min(1,3*s['tight']/taps)
    return [cap(strategy),
            cap(80+20*benefit/s['casts']-10) if s['casts'] else 80,
            cap(100-25*s['lost']/s['rounds']+5*s['protected']),
            100*s['correct']/taps,cap(100*progress*(.65+difficulty)/max(1,s['seconds'])),
            cap(100*(s['recoveries']+s['comebacks'])/(s['lost']+s['setbacks'])) if s['lost']+s['setbacks'] else 100]

def record(c,p,mode,key,hero,won,rounds,rp_delta=None):
    s=sum((Counter(r) for r in rounds),Counter())
    # Metadata is not additive across rounds.
    s.pop('hero_level',None)
    s.pop('highest_combo',None)
    if 'hero_level' in rounds[-1]:s['hero_level']=rounds[-1]['hero_level']
    if any('highest_combo' in r for r in rounds):s['highest_combo']=max(r.get('highest_combo',0) for r in rounds)
    if rp_delta is not None:s['rp_delta']=rp_delta
    s['rounds']=len(rounds)
    s['one']=int(won and rounds[-1]['remaining']==1)
    s['unused']=int(won and not s['casts'])
    clears=[r['seconds'] for r in rounds if r['clear']]
    s['clearTime']=sum(clears)
    s['best']=min(clears,default=0)
    s['components']=list(map(lambda v:round(v,2),score(s)))
    c.execute('INSERT INTO arrow_performance189(player,mode,id,hero,won,stats) VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',(p,mode,key,hero,won,Jsonb(dict(s))))

def settle(key,players,heroes,history,winner,quitters=()):
    ids=list(map(int,players))
    if len(set(ids))!=4:return False
    with connect() as c:
        for p in sorted(ids):c.execute('SELECT pg_advisory_xact_lock(%s::bigint)',(p,))
        if c.execute('SELECT count(*) FROM arrow_guest_accounts WHERE player_id=ANY(%s) AND (google_sub IS NOT NULL OR EXISTS(SELECT 1 FROM arrow_hotem_auth291 h WHERE h.player_id=arrow_guest_accounts.player_id AND NOT h.disabled))',(ids,)).fetchone()[0]!=4:return False
        if not c.execute('INSERT INTO arrow_series189(id,players) VALUES(%s,%s) ON CONFLICT DO NOTHING RETURNING id',(key,ids)).fetchone():return False
        if not quitters:
            if winner not in (0,1) or not all(any(r.get('correct') for r in history[p]) for p in players):return False
            for a in ids[:2]:
                for b in ids[2:]:
                    if c.execute("SELECT count(*) FROM arrow_series189 WHERE played>now()-interval '24 hours' AND %s=ANY(players) AND %s=ANY(players)",(a,b)).fetchone()[0]>5:return False
        period=season()
        ratings=[]
        for p in ids:
            c.execute('INSERT INTO arrow_team189(player,season) VALUES(%s,%s) ON CONFLICT DO NOTHING',(p,period))
            ratings.append(c.execute('SELECT rating,wins+losses FROM arrow_team189 WHERE player=%s AND season=%s FOR UPDATE',(p,period)).fetchone())
        for i,p in enumerate(players):
            if quitters and p not in quitters:continue
            win=not quitters and i//2==winner
            r,n=ratings[i]
            rival=sum(v[0] for j,v in enumerate(ratings) if i//2!=j//2)/2
            delta=-16 if quitters else round((48 if n<10 else 32)*(win-1/(1+10**(max(-4000,min(4000,rival-r))/400))))
            c.execute('UPDATE arrow_team189 SET rating=greatest(0,rating+%s),wins=wins+%s,losses=losses+%s WHERE player=%s AND season=%s',(delta,int(win),int(not win),p,period))
            if not quitters:mastery202.award(c,'Team',key,p,heroes[p],win)
            if not quitters:
                record(c,p,'Team',key,heroes[p],win,history[p],max(0,r+delta)-r)
                eternal259.completed(c,p,'Team',heroes[p],win)
        return True

class Query(BaseModel):
    token:str=Field(max_length=64)

class ProfileQuery(Query):
    compact:bool=False

class HeroHistoryQuery(Query):
    mode:str=Field(pattern='^(Solo|Team|Battle AI|Unranked)$')
    hero:int=Field(strict=True,ge=0,le=9)

class HistoryCursor(BaseModel):
    played:datetime
    id:str=Field(min_length=1,max_length=160)

class RecentGamesQuery(Query):
    mode:str=Field(pattern='^(Solo|Team)$')
    cursor:HistoryCursor|None=None

def recent_games(c,p,mode,cursor=None):
    # Player ID comes exclusively from the authenticated session. Keyset ordering
    # prevents offset drift when a new result is recorded during browsing.
    p=int(p)
    args=[p,mode]
    boundary=''
    if cursor:
        if cursor.played.tzinfo is None:raise HTTPException(422,'Cursor timestamp must include timezone')
        boundary=' AND (h.played,h.id)<(%s,%s)'
        args.extend((cursor.played,cursor.id))
    rows=c.execute("""SELECT h.id,h.hero,h.won,h.stats,h.played,m.host,m.guest,t.players
            FROM arrow_performance189 h
            LEFT JOIN arrow_matches m ON h.mode='Solo' AND m.id=h.id
            LEFT JOIN arrow_series189 t ON h.mode='Team' AND t.id=h.id
            WHERE h.player=%s AND h.mode=%s"""+boundary+"""
            ORDER BY h.played DESC,h.id DESC LIMIT 11""",args).fetchall()
    participants=set()
    for _,_,_,_,_,a,b,team in rows[:10]:
        participants.update(v for v in (team or [a,b]) if v is not None and v!=p)
    names={}
    if participants:
        names=dict(c.execute('SELECT player,nickname FROM arrow_nicknames WHERE player=ANY(%s)',(list(participants),)).fetchall())
    def person(v):return {'id':str(v),'name':names.get(v) or 'Player #'+str(v)}
    matches=[]
    for key,hero,won,stats,played,a,b,team in rows[:10]:
        rival=[];ally=[]
        if mode=='Solo':
            rival=[person(v) for v in (a,b) if v is not None and v!=p]
        elif team and p in team:
            side=team.index(p)//2
            ally=[person(v) for i,v in enumerate(team) if i//2==side and v!=p]
            rival=[person(v) for i,v in enumerate(team) if i//2!=side]
        matches.append(dict(id=key,hero=hero,won=won,stats=stats,played=played,opponents=rival,teammates=ally))
    nxt=dict(played=rows[9][4],id=rows[9][0]) if len(rows)>10 else None
    return dict(matches=matches,next_cursor=nxt)

def install(app,lookup):
    @app.post('/mastery202')
    def mastery(q:Query):
        p=lookup(q.token)
        if not p:raise HTTPException(401,'Sign in first')
        return mastery202.read([p])[0]

    class HeroQuery(Query):
        mode: str=Field(pattern='^(Solo|Team)$')
        hero: int=Field(strict=True,ge=0,le=9)

    @app.post('/hero-rank259')
    def hero_rank(q:HeroQuery):
        p=lookup(q.token)
        if not p:raise HTTPException(401,'Sign in first')
        with connect() as c:
            result=eternal259.standings(c,p,q.mode,q.hero)
            from marketplace import profile_cards275
            result['profiles275']=profile_cards275(c,[r[0] for r in result['rows']]+[p],viewer=p,public_only=True)
            return result

    @app.post('/recent-games261')
    def recent(q:RecentGamesQuery):
        p=lookup(q.token)
        if not p:raise HTTPException(401,'Sign in first')
        with connect() as c:
            return recent_games(c,p,q.mode,q.cursor)

    @app.post('/hero-history261')
    def hero_history(q:HeroHistoryQuery):
        p=lookup(q.token)
        if not p:raise HTTPException(401,'Sign in first')
        with connect() as c:
            return c.execute("""SELECT mode,hero,won,stats,played,id FROM arrow_performance189
                        WHERE player=%s AND mode=%s AND hero=%s ORDER BY played DESC,id DESC LIMIT 200""",(p,q.mode,q.hero)).fetchall()

    @app.post('/profile189')
    def profile(q:ProfileQuery):
        p=lookup(q.token)
        if not p:raise HTTPException(401,'Sign in first')
        with connect() as c:
            linked,photo,name=c.execute('''SELECT (google_sub IS NOT NULL OR EXISTS(SELECT 1 FROM arrow_hotem_auth291 h WHERE h.player_id=arrow_guest_accounts.player_id AND NOT h.disabled)),picture,nickname FROM arrow_guest_accounts
                LEFT JOIN arrow_avatars ON player_id=arrow_avatars.player
                LEFT JOIN arrow_nicknames ON player_id=arrow_nicknames.player WHERE player_id=%s''',(p,)).fetchone()
            import vip268
            data=dict(linked=linked,season=season(),photo=photo,name=name,vip_live_until=vip268.access_until(c,p))
            for mode in ('Solo','Team'):
                data[mode]=eternal259.standings(c,p,mode)
            from marketplace import profile_cards275
            profiles=profile_cards275(c,[r[0] for mode in ('Solo','Team') for r in data[mode]['rows']+data[mode]['nearby']]+[p],viewer=p,public_only=True)
            for mode in ('Solo','Team'):
                ids={r[0] for r in data[mode]['rows']+data[mode]['nearby']}|{str(p)}
                data[mode]['profiles275']={k:v for k,v in profiles.items() if k in ids}
            data['eternal']=True
            data['records']=c.execute("""
            WITH series AS (
                SELECT mode,hero,won,stats,count(*) filter(where not won) over(
                 partition by mode,hero order by played DESC,id DESC) AS run
                FROM arrow_performance189 WHERE player=%s),
            streaks AS (
                SELECT mode,hero,run,count(*) filter(where won) AS wins,count(*) AS games
                FROM series GROUP BY mode,hero,run)
            SELECT mode,hero,sum(games),sum(wins),max(wins),coalesce(max(wins) filter(where run=0),0)
            FROM streaks GROUP BY mode,hero""",(p,)).fetchall()
            data['mastery']=dict(c.execute('SELECT hero,count(*) FROM arrow_performance189 WHERE player=%s GROUP BY hero',(p,)).fetchall())
            data['history']=[] if q.compact else c.execute("""SELECT mode,hero,won,stats,played,id FROM (
                SELECT *,row_number() over(partition by mode,hero order by played desc,id desc) AS n
                FROM arrow_performance189 WHERE player=%s) h WHERE n<=200 ORDER BY played DESC,id DESC""",(p,)).fetchall()
            return data

from typing import Annotated, Literal

class Practice(BaseModel):
    token:str=Field(max_length=64)
    mode:str=Field(pattern='^(Battle AI|Unranked)$')
    hero:int=Field(strict=True,ge=0,le=9)
    board:dict
    ticket:str=Field(default='',pattern=r'^(?:[0-9a-f]{40})?$')
    moves:list[tuple[Annotated[int,Field(strict=True,ge=0,le=3604000)],Literal['arrow','skill','cancel','shadow_drag','void_drag','nova_refresh'],Annotated[int,Field(strict=True,ge=0,le=500)]]]=Field(default_factory=list,max_length=500)
    won:bool=Field(default=False,strict=True)
    track_combo234:bool=Field(default=False,strict=True)

def practice(app,lookup):
    import hashlib,json,secrets
    from team import parse_puzzle
    from competitive224 import ARROWS, board as competitive_board
    import battle235
    import battle256
    approved=set(Path(__file__).with_name('practice189.sha256').read_text().splitlines())
    approved.update(Path(__file__).with_name('legends197.sha256').read_text().splitlines())
    approved.update(Path(__file__).with_name('shapes198.sha256').read_text().splitlines())
    @app.post('/practice189')
    def submit(q:Practice):
        p=lookup(q.token)
        if not p:raise HTTPException(401)
        if len(str(q.board))>130000:raise HTTPException(422)
        try:
            expected=100
            if q.mode=='Battle AI':
                expected=len(q.board.get('paths',[]))
                if expected not in (80,battle256.ARROWS,battle235.ARROWS,ARROWS,230,250):raise ValueError('Unknown practice size')
            puzzle,blocks=parse_puzzle(q.board,expected)
        except (TypeError,ValueError):raise HTTPException(422)
        layout=[puzzle['w'],puzzle['h'],[[path['dir'],path['cells'],path['ultra']] for path in puzzle['paths']]]
        signature=hashlib.sha256(json.dumps(layout,separators=(',',':')).encode()).hexdigest()
        if q.mode=='Battle AI':
            if expected in (battle256.ARROWS, battle235.ARROWS, ARROWS):
                try:
                    load_board = {battle256.ARROWS: battle256.board, battle235.ARROWS: battle235.board, ARROWS: competitive_board}[expected]
                    official, _ = load_board(q.board.get('boardId'))
                except ValueError:
                    raise HTTPException(422,'Unknown practice board')
                if any(puzzle[field]!=official[field] for field in ('w','h','paths')):
                    raise HTTPException(422,'Unknown practice board')
            elif signature not in approved:
                raise HTTPException(422,'Unknown practice board')
        digest=hashlib.sha256(json.dumps([q.mode,q.hero,signature]).encode()).hexdigest()
        with connect() as c:
            if not q.ticket:
                key=secrets.token_hex(20)
                c.execute("""INSERT INTO arrow_practice189(player,ticket,fingerprint) VALUES(%s,%s,%s)
                    ON CONFLICT(player) DO UPDATE SET ticket=excluded.ticket,fingerprint=excluded.fingerprint,started=now()""",(p,key,digest))
                return dict(ticket=key)
            row=c.execute("""DELETE FROM arrow_practice189 WHERE player=%s AND ticket=%s AND fingerprint=%s
                RETURNING extract(epoch from now()-started)""",(p,q.ticket,digest)).fetchone()
            if not row or not 1<=row[0]<=3600:raise HTTPException(409)
            b=MeasuredBoard(puzzle,blocks,q.hero)
            if q.mode=='Battle AI' or q.mode=='Unranked':
                mastery202.equip(b,mastery202.read([p])[0])
            b.ranked190=False
            b.last_input=0
            prev=0
            for seq,(ms,action,value) in enumerate(q.moves,1):
                if not prev<=ms<=float(row[0])*1000+4000 or (action in ('skill','nova_refresh') and value>3) or (action in ('arrow','shadow_drag','void_drag') and value>=len(b.paths)):raise HTTPException(422)
                prev=ms
                b.move(dict(seq=seq,action=action,value=value),ms/1000)
            competitive_ai = q.mode == 'Battle AI' and q.track_combo234
            participated = b.stats['correct'] or (competitive_ai and b.combo234.mistakes)
            if not participated or (q.won and q.mode=='Battle AI' and b.alive):raise HTTPException(422)
            if q.mode=='Battle AI' and not q.won and b.lives and (row[0]<10 or not b.alive):
                raise HTTPException(422,'Incomplete replay')
            if c.execute("""SELECT count(*) FROM arrow_performance189 WHERE player=%s AND mode=%s
                AND played>now()-interval '1 hour'""",(p,q.mode)).fetchone()[0]>=60:raise HTTPException(429)
            if not c.execute("""INSERT INTO arrow_attempt189(player,fingerprint) VALUES(%s,%s)
                       ON CONFLICT(player,fingerprint) DO UPDATE SET played=now()
                       WHERE arrow_attempt189.played<now()-interval '10 minutes' RETURNING player""",
                       (p,digest)).fetchone():raise HTTPException(409,'Repeated puzzle')
            record(c,p,q.mode,q.ticket,q.hero,q.won,[b.summary(max(prev/1000,float(row[0])))])
            stats=b.combo234.summary()
            if competitive_ai:
                combo234.save(c,p,'Battle AI',stats)
            return dict(saved=True,combo234=stats)
