import combo234
"""Unrated one- or two-human parties. One process owns the sockets and authoritative boards."""
import asyncio, json, random, secrets, logging, math
from time import monotonic as clock
from fastapi import WebSocket, WebSocketDisconnect
from team import AI_PROFILES, integer
from ranked_play import RankBoard, ranked_board
from competitive224 import draw
import battle235
import battle256
import mastery202

bots = ('ally', 'bot1', 'bot2')


def board(kind, pool):
    # Accept the existing selectors on older clients.
    if kind == 'battle256':
        return battle256.draw(pool)
    if kind == 'battle235':
        return battle235.draw(pool)
    return ranked_board(pool) if kind == 'ranked' else draw(pool)


def winner(boards,times):
    # A lone finisher must beat the other side's first finisher.
    live=[[i for i in pair if boards[i].lives or getattr(boards[i],"recover_until",0)] for pair in ((0,1),(2,3))]
    if not live[0]:return 1
    if not live[1]:return 0
    for side,pair in enumerate(live):
        if all(i in times for i in pair):
            if len(pair)==2:return side
            other=min((times.get(i,float('inf')) for i in live[1-side]))
            return side if times[pair[0]]<other else 1-side

class Party:
    def __init__(self,code,m):
        self.code=code
        self.kind=m.get('kind')
        self.diff=m.get('difficulty')
        self.ai=m.get('bots')
        if (self.kind not in ('story','new','legends','ranked','battle235','battle256') or self.diff not in AI_PROFILES or self.diff=='easy'
            or not isinstance(self.ai,list) or len(self.ai)!=2 or not all(integer(k,0,9) for k in self.ai)):raise ValueError
        self.humans=1 if m.get('solo') is True else 2
        if self.humans==1:
            if not integer(m.get('ally'),0,9):raise ValueError
            self.ai=[m['ally'],*self.ai]
        self.people=[]
        self.sockets={}
        self.missing={}
        self.heroes={}
        self.hero_levels237={}
        self.pool={}
        self.lock=asyncio.Lock()
        self.phase='lobby'
        self.deadline=clock()+600
        self.rid=secrets.token_hex(12)

    def drop(self,p,ws):
        if self.sockets.get(p) is ws:
            self.sockets[p]=None
            self.missing[p]=clock()+30

    async def send(self,p,**data):
        ws=self.sockets[p]
        if ws:
            try:await asyncio.wait_for(ws.send_json(dict(data,rank_id=self.rid)),2)
            except (RuntimeError,OSError,WebSocketDisconnect,asyncio.TimeoutError):self.drop(p,ws)

    async def broadcast(self,**data):
        await asyncio.gather(*(self.send(p,**data) for p in self.people))

    async def setup(self):
        profiles=await asyncio.to_thread(mastery202.read,self.people)
        self.puzzle,blocks=board(self.kind,self.pool)
        self.rid=secrets.token_hex(12)
        self.boards=[RankBoard(self.puzzle,blocks,h) for h in [self.heroes[p] for p in self.people]+self.ai]
        for b,a,p in zip(self.boards,profiles,self.people):
            mastery202.equip(b,a)
            b.player278=str(p)
            level=self.hero_levels237.get(p)
            if level in (1,30):
                b.battle_level237=level
                b.xp=0 if level==1 else 360000
                b.choices217=None
        for i,b in enumerate(self.boards[self.humans:],self.humans):
            b.xp=dict(normal=24000,hard=126000,expert=360000)[self.diff]
            b.name='AI teammate' if i==1 else self.diff.title()+' AI '+str(i-1)
        for b in self.boards:
            b.recover_until=0
            b.recoveries=0
        self.phase='ready'
        self.ready=set()
        self.times={}
        self.deadline=clock()+120
        self.votes=set()
        for p in self.people:await self.load(p)
        await self.status()

    async def load(self,p):
        i=self.people.index(p)
        b=self.boards[i]
        await self.send(p,type='board',seat=i,puzzle=self.puzzle,hero=b.hero,xp=b.xp,powers285=b.powers285(),round=1,score=[0,0],
                        difficulty=self.diff,code=self.code,battle_level237=b.battle_level237)
        if b.sequence:await self.send(p,**b.snapshot(clock()),seq=b.sequence)
        if self.phase=='end':await self.send(p,**self.result,combos234=self.combos234)

    async def status(self):
        states=[dict(b.public(clock()),recovery=max(0,b.recover_until-clock()),recoveries=b.recoveries,ai=i>=self.humans,diagnostics238=b.combo234.summary(),offline=p in self.missing,ready=i>=self.humans or p in self.ready)
                for i,(b,p) in enumerate(zip(self.boards,self.people+list(bots[self.humans-1:])))]
        await self.broadcast(type='status',category238=self.kind,states=states,playing=self.phase=='play',remaining=max(0,int(self.deadline-clock())))

    async def end(self,side,message):
        self.phase='end'
        self.deadline=clock()+90
        self.result=dict(type='end',winner=side,message=message,rated=False,score=[int(side==0),int(side==1)])
        self.combos234=[board.combo234.summary() for board in self.boards[:self.humans]]
        await asyncio.to_thread(combo234.save_match,'Battle AI',self.people,self.combos234)
        await self.broadcast(**self.result,combos234=self.combos234)

    async def move(self,i,m):
        b=self.boards[i]
        now=clock()
        if b.recover_until:
            return
        result=b.move(m,now)
        if result and not b.lives and not b.recover_until and b.recoveries<2:
            b.recoveries+=1
            b.recover_until=now+5
            result=('Hero recovery · 5 seconds',[])
        if not result:return
        if i<self.humans:await self.send(self.people[i],**b.snapshot(now,*result),seq=b.sequence)
        if not b.alive and b.lives:self.times[i]=now
        await self.status()
        win=winner(self.boards,self.times)
        if win is not None:await self.end(win,'Match complete')

    async def step(self,i):
        b=self.boards[i]
        if not b.alive or not b.lives:return
        low,high,error=AI_PROFILES[self.diff]
        size_factor=max(.90,min(1.30,1+math.log2(len(b.paths)/120)*.12))
        self.next[i]=clock()+random.uniform(low,high)*size_factor*dict(normal=1.08,hard=1,expert=1)[self.diff]
        safe=b.safe(clock())
        blocked=list(b.alive.difference(safe,b.red))
        slots=[j for j in range(4) if not b.used[j] and not ((b.hero==0 and j==3) or (b.hero==7 and j==0) or (b.hero==5 and j==2))]
        refresh=[j for j in (1,0) if b.hero==5 and b.used[j] and b.nova_charge247>=b.nova_threshold247()]
        action='arrow'
        if b.pending:
            candidates=list(b.alive-b.frozen) if b.pending[0]=="frozen212" else blocked or list(b.alive)
            if not candidates:return
            value=random.choice(candidates)
        elif b.void_charges237 and (not safe or random.random()<.3):action,value='void_drag',random.choice(blocked or list(b.alive))
        elif refresh and random.random()<.18:action,value='nova_refresh',refresh[0]
        elif slots and random.random()<.18:action,value='skill',random.choice(slots)
        elif blocked and (self.diff=="expert" or b.lives>1) and random.random()<error:value=random.choice(blocked)
        elif safe:
            if self.diff in ("hard","expert"):
                from collections import Counter
                hits=Counter(b.blocker(j,clock()) for j in b.alive)
                value=max(safe,key=lambda j:(bool(b.paths[j].get("ultra")),hits[j]+random.random()))
            else:value=random.choice(safe)
        elif self.diff=="expert" or b.lives>1:value=random.choice(list(b.alive))
        else:return
        await self.move(i,dict(seq=b.sequence+1,action=action,value=value))

    async def handle(self,p,m):
        if m.get('rank_id')!=self.rid:return
        op=m.get('type')
        if op=='leave':
            self.phase='closed'
            await self.broadcast(type='error',message='Party closed by a player')
        elif self.phase=='ready' and op=='ready':
            self.ready.add(p)
            if len(self.ready)==self.humans and not self.missing:
                self.phase='play'
                self.next={i:clock()+random.uniform(1,1.2) for i in range(self.humans,4)}
                self.deadline=clock()+900
            await self.status()
        elif self.phase=='play' and op=='rank_move':await self.move(self.people.index(p),m)
        elif self.phase=='end' and op=='rematch':
            self.votes.add(p)
            if len(self.votes)==self.humans and not self.missing:await self.setup()

    async def tick(self):
        refresh=0
        while self.phase!='closed':
            await asyncio.sleep(.1)
            async with self.lock:
                now=clock()
                if any(t<=now for t in self.missing.values()) or now>=self.deadline:
                    if self.phase=='play' and not self.missing:await self.end(None,'Time expired')
                    else:
                        self.phase='closed'
                        await self.broadcast(type='error',message='Party expired or player disconnected')
                elif self.phase=='play':
                    for i,b in enumerate(self.boards):
                        if b.recover_until and now>=b.recover_until:
                            b.recover_until=0
                            b.lives=1
                            if i<self.humans:
                                b.sequence+=1
                                await self.send(self.people[i],**b.snapshot(now,'One life restored'),seq=b.sequence)
                    for i in random.sample(range(self.humans,4),4-self.humans):
                        if self.phase=='play' and now>=self.next[i]:await self.step(i)
                if self.phase in ('play','ready') and now>=refresh:
                    await self.status()
                    refresh=now+1

def install(app,lookup,compatible):
    rooms={}
    active={}
    gate=asyncio.Lock()
    async def monitor(room):
        try:await room.tick()
        except Exception:logging.exception('Coop room failed')
        finally:
            async with gate:
                rooms.pop(room.code,None)
                for p,ws in room.sockets.items():
                    if active.get(p) is room:active.pop(p)
                    if ws:
                        try:await ws.close()
                        except Exception:pass

    @app.websocket('/coop203')
    async def endpoint(ws:WebSocket):
        await ws.accept()
        room=p=None
        try:
            m=await asyncio.wait_for(ws.receive_json(),15)
            if not isinstance(m,dict):raise ValueError
            p=await asyncio.to_thread(lookup,m.get('token'))
            if not p or not integer(m.get('hero'),0,9):raise ValueError
            level=m.get('battle_level237')
            if level is not None and (type(level) is not int or level not in (1,30)):raise ValueError
            async with gate:
                code=str(m.get('code','')).upper()
                if m.get('resume'):
                    room=active.get(p)
                    if not room or room.code!=code:raise ValueError
                elif p in active:raise ValueError
                elif code:
                    room=rooms.get(code)
                    if not room or room.humans!=2 or room.phase!='lobby' or len(room.people)!=1 or not await asyncio.to_thread(compatible,p,room.people[0]):raise ValueError
                else:
                    code=secrets.token_hex(5).upper()
                    while code in rooms:code=secrets.token_hex(5).upper()
                    room=rooms[code]=Party(code,m)
                    asyncio.create_task(monitor(room))
                async with room.lock:
                    if room.phase=='closed':raise ValueError
                    if p in room.people:
                        old=room.sockets[p]
                        if old:
                            try:await old.close()
                            except Exception:pass
                    else:
                        room.people.append(p)
                        room.heroes[p]=m['hero']
                        room.hero_levels237[p]=level
                    active[p]=room
                    room.sockets[p]=ws
                    room.missing.pop(p,None)
                    if len(room.people)<room.humans:await room.send(p,type='invite',code=code)
                    elif room.phase=='lobby':await room.setup()
                    else:
                        await room.load(p)
                        if room.phase=='ready' and len(room.ready)==room.humans:await room.handle(p,dict(type='ready',rank_id=room.rid))
                        elif room.phase=='end' and len(room.votes)==room.humans:await room.setup()
                        elif room.phase!='end':await room.status()
            while True:
                m=await ws.receive_json()
                if not isinstance(m,dict):raise ValueError
                async with room.lock:
                    if room.sockets.get(p)!=ws:return
                    await room.handle(p,m)
                    if room.phase=="closed":return
        except (ValueError,TypeError,asyncio.TimeoutError):
            await ws.send_json(dict(type='error',message='Check your invitation, active party and account.'))
            await ws.close()
        except (WebSocketDisconnect,OSError):pass
        except RuntimeError:
            if ws.application_state.name!="DISCONNECTED":raise
        finally:
            if room and p:room.drop(p,ws)
