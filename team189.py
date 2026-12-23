import security272
import combo234
"""One event loop per arena, as with the existing private rooms."""
import mastery202
import asyncio, secrets, logging, math
from itertools import combinations
from time import monotonic as clock
from fastapi import WebSocket, WebSocketDisconnect
import series279
import streak288
from intelligence import MeasuredBoard,settle

class Series:
    def __init__(self,seats,active):
        self.players=list(seats)
        self.ws={p:s[0] for p,s in seats.items()}
        self.heroes={p:s[1] for p,s in seats.items()}
        self.key=secrets.token_hex(16)
        self.active=active
        self.score=[0,0]
        self.history={p:[] for p in seats}
        self.combos279={p:[] for p in seats}
        self.accounts279={}
        self.round_results279=[]
        self.between279=False
        self.pool={}
        self.missing={}
        self.lock=asyncio.Lock()
        self.done=False
        self.started=False
        self.profiles275={}
        self.streaks288={}
        self.setup()

    def setup(self):
        self.puzzle,blocks=series279.board_for(self.pool,1+sum(self.score))
        self.boards={p:MeasuredBoard(self.puzzle,blocks,self.heroes[p]) for p in self.players}
        for p,b in self.boards.items():
            b.player278=str(p)
            b.streak288=self.streaks288.get(str(p),0)
            if p in self.accounts279:mastery202.equip(b,self.accounts279[p])
        self.ready=set()
        self.playing=False
        self.deadline=max([clock()+40,*[t+2 for t in self.missing.values()]])
        self.rid=secrets.token_hex(12)

    async def send(self,p,**event):
        ws=self.ws[p]
        if ws:
            try:await asyncio.wait_for(ws.send_json(dict(event,rank_id=self.rid)),2)
            except (OSError,RuntimeError,WebSocketDisconnect,asyncio.TimeoutError):
                self.disconnect(p,ws)

    def disconnect(self,p,ws):
        if self.ws[p] is ws:
            self.ws[p]=None
            self.missing[p]=clock()+30
            if not self.playing:self.deadline=max(self.deadline,self.missing[p]+2)

    async def board(self,p):
        await self.send(p,type='board',players=self.players,seat=self.players.index(p),puzzle=self.puzzle,
                        hero=self.heroes[p],xp=self.boards[p].xp,powers285=self.boards[p].powers285(),round=1+sum(self.score),score=self.score,timed=sum(self.score)==0,best_of=3,profiles275=self.profiles275 if not self.playing else {})
        b=self.boards[p]
        if b.sequence:await self.send(p,**b.snapshot(clock()),seq=b.sequence)

    def start_if_ready(self):
        if not self.between279 and not self.playing and len(self.ready)==4 and not self.missing:
            self.started=self.playing=True
            self.start=clock()
            self.times={}
            self.progress={p:0 for p in self.players}
            self.deadline=self.start+(60 if sum(self.score)==0 else 360)

    async def status(self):
        states=[dict(b.public(clock()),ready=p in self.ready,offline=p in self.missing)
                for p,b in self.boards.items()]
        for p in self.players:
            await self.send(p,type='status',states=states,playing=self.playing,
                            remaining=max(0,math.ceil(self.deadline-clock())),timed=sum(self.score)==0)

    async def finish(self,message,win=None,quitters=()):
        if self.done:return
        if win is not None:
            idle=[p for p in self.players if not any(row.get('correct') for row in self.history[p])]
            if idle:
                message='No participation · inactive players penalised'
                quitters=idle
                win=None
        self.done=True
        rated=False
        if win is not None or (self.started and quitters):
            try:rated=await asyncio.to_thread(settle,self.key,self.players,self.heroes,self.history,win,quitters)
            except Exception:
                logging.exception('Team settlement failed')
                message='Could not save this match'
        streaks={}
        if rated:
            try:streaks=await asyncio.to_thread(streak288.settle,self.key,'Team',{p:win is not None and i//2==win for i,p in enumerate(self.players)} if win is not None else {p:False for p in quitters})
            except Exception:logging.exception('Team streak save failed')
        combos=[series279.combine(self.combos279[p]) for p in self.players] if all(self.combos279.values()) else None
        if combos:
            await asyncio.to_thread(combo234.save_match,'Ranked',self.players,combos)
        for i,p in enumerate(self.players):
            payload={'combo234':combos[i]} if combos else {}
            await self.send(p,type='end',winner=win,message=message,score=self.score,rated=rated,round_details=self.round_results279[-1] if self.round_results279 else None,players288=self.players,cards288=self.profiles275,heroes288=self.heroes,names288={p:b.name for p,b in self.boards.items()},streaks288=streaks,**payload)
            self.active.pop(p,None)

    async def resolve(self,side,reason='standard'):
        if self.done or self.between279:return
        for p,b in self.boards.items():
            self.history[p].append(b.summary(self.times.get(p,clock())-self.start))
            self.combos279[p].append(series279.combo(b))
        counts=[sum(series279.released(self.boards[p]) for p in self.players[i:i+2]) for i in (0,2)]
        details=dict(reason=reason,released=counts,duration=round(clock()-self.start,2),round=1+sum(self.score),timed=sum(self.score)==0,winner=side)
        self.round_results279.append(details)
        if side is not None:self.score[side]+=1
        if max(self.score)>=2:
            await self.finish('Series complete',side)
            return
        self.between279=True
        self.playing=False
        self.deadline=clock()+45
        self.next_ready288=set();self.next_event288=asyncio.Event()
        for p in self.players:
            await self.send(p,type='round_result',score=self.score,remaining=10,players288=self.players,cards288=self.profiles275,heroes288=self.heroes,names288={p:b.name for p,b in self.boards.items()},streaks288=self.streaks288,**details)
        # Keep the room lock free for disconnects and leave requests.
        async def advance():
            try:await asyncio.wait_for(self.next_event288.wait(),10)
            except asyncio.TimeoutError:pass
            async with self.lock:
                if self.done:return
                self.between279=False
                self.setup()
                for p in self.players:await self.board(p)
                self.ready=set(self.players)
                self.start_if_ready()
                await self.status()
        asyncio.create_task(advance())

    async def tick(self):
        while not self.done:
            await asyncio.sleep(1)
            async with self.lock:
                if self.done:return
                absent=[p for p,t in self.missing.items() if t<=clock()]
                if absent:await self.finish('Player disconnected',quitters=absent)
                elif self.between279:continue
                elif clock()>self.deadline:
                    if not self.playing:
                        await self.finish('Ready check expired',quitters=set(self.players)-self.ready)
                    else:
                        if sum(self.score)==0:
                            counts={i:sum(series279.released(self.boards[p]) for p in self.players[i*2:i*2+2]) for i in (0,1)}
                            await self.resolve(series279.outcome(counts),'timeout')
                            continue
                        idle=[p for p in self.players if not self.progress[p] and self.boards[p].lives]
                        if idle:
                            await self.finish('Inactive player',quitters=idle)
                            return
                        left=[sum(len(self.boards[p].alive) for p in self.players[i:i+2]) for i in (0,2)]
                        await self.resolve(None if left[0]==left[1] else left.index(min(left)),'standard timeout')
                else:
                    if self.playing:
                        for p,b in self.boards.items():
                            if b.recovery_tick(clock()):
                                b.sequence+=1
                                await self.send(p,**b.snapshot(clock(),'One life restored'),seq=b.sequence)
                    await self.status()

    async def handle(self,p,ws,m):
        async with self.lock:
            if self.done or self.ws[p]!=ws or m.get('rank_id')!=self.rid:return
            if m.get('type')=='leave':
                await self.finish('Player left',quitters=[p])
                return
            if self.between279:
                if m.get("type")=="round_ready288":
                    self.next_ready288.add(p)
                    if len(self.next_ready288)==4:self.next_event288.set()
                return
            if not self.playing:
                if m.get('type')!='ready' or clock()>=self.deadline:return
                self.ready.add(p)
                self.start_if_ready()
                await self.status()
                return
            if m.get('type')!='rank_move':return
            b=self.boards[p]
            now=clock()
            if now>=self.deadline:
                if sum(self.score)==0:
                    counts={i:sum(series279.released(self.boards[p]) for p in self.players[i*2:i*2+2]) for i in (0,1)}
                    await self.resolve(series279.outcome(counts),'timeout')
                return
            before=len(b.alive)
            outcome=b.move(m,now)
            if len(b.alive)<before:self.progress[p]+=1
            if not outcome:return
            opponents=self.players[2:] if p in self.players[:2] else self.players[:2]
            b.compare(sum(len(self.boards[x].alive) for x in opponents)/2)
            await self.send(p,**b.snapshot(now,*outcome),seq=b.sequence)
            if not b.alive or (not b.lives and not b.recover_until):self.times[p]=now
            side=self.players.index(p)//2
            pair=[self.boards[x] for x in self.players[side*2:side*2+2]]
            if all(not x.alive for x in pair):await self.resolve(side,'clear')
            elif sum(self.score)==0:return
            elif all(not x.lives and not x.recover_until for x in pair):await self.resolve(1-side,'lives')
            elif len(self.times)==4:
                left=[sum(len(self.boards[x].alive) for x in self.players[i:i+2]) for i in (0,2)]
                await self.resolve(None if left[0]==left[1] else left.index(min(left)))

def install(app,lookup,party,compatible,profile_cards=None):
    queue={}
    active={}
    gate=asyncio.Lock()
    async def match():
        pairs=[]
        singles=[]
        for p,(_,_,mate) in queue.items():
            if not mate:singles.append(p)
            elif p<mate and mate in queue and queue[mate][2]==p:pairs.append((p,mate))
        def choose():
            # Avoid repeating the same database-backed block check for each
            # four-player combination. Bound work even if many players block each other.
            pairs_checked={}
            deadline=clock()+2
            def compatible_once(x,y):
                key=tuple(sorted((x,y)))
                if key not in pairs_checked:
                    if len(pairs_checked)>=64 or clock()>deadline:raise TimeoutError()
                    pairs_checked[key]=compatible(x,y)
                return pairs_checked[key]
            try:return choose_group(compatible_once,deadline)
            except TimeoutError:
                security272.record('match_search_limited')
                return None
        def choose_group(compatible_once,deadline):
            for a,b in combinations(pairs,2):
                if all(compatible_once(x,y) for x,y in combinations(a+b,2)):return a+b
            for a in pairs:
                for b in combinations(singles,2):
                    if all(compatible_once(x,y) for x,y in combinations(a+b,2)):return a+b
            for four in combinations(singles,4):
                if clock()>deadline:raise TimeoutError()
                if all(compatible_once(x,y) for x,y in combinations(four,2)):return four
        group=await asyncio.to_thread(choose)
        if not group:return
        accounts=await asyncio.to_thread(mastery202.read,group)
        room=Series({p:queue.pop(p) for p in group},active)
        for p,account in zip(group,accounts):
            room.accounts279[p]=account
            mastery202.equip(room.boards[p],account)
        if profile_cards:
            room.profiles275=await asyncio.to_thread(profile_cards,group,True)
        room.streaks288=await asyncio.to_thread(streak288.load,group,"Team")
        for p,b in room.boards.items():b.streak288=room.streaks288.get(str(p),0)
        active.update(dict.fromkeys(group,room))
        async with room.lock:
            for p in group:await room.board(p)
            await room.status()
        asyncio.create_task(room.tick())

    @app.websocket('/team189')
    async def endpoint(ws:WebSocket):
        await ws.accept()
        p=None
        try:
            m=await asyncio.wait_for(ws.receive_json(),15)
            p=await asyncio.to_thread(lookup,m.get('token'),True)
            hero=m.get('hero')
            async with gate:
                error=None
                if not p:error='Google-linked account required'
                elif m.get('rank_protocol')!=279:error='Refresh HOTEM: Arrows for Best of 3 Ranked'
                elif p in active:
                    r=active[p]
                    async with r.lock:
                        if not r.done and p in r.missing and r.missing[p]>clock():
                            r.ws[p]=ws
                            del r.missing[p]
                            r.start_if_ready()
                            await r.board(p)
                            await r.status()
                        else:error='Already connected'
                elif m.get('resume'):error='Match unavailable'
                elif len(queue)>=40: error='Matchmaking is busy. Try again shortly'
                elif p in queue or type(hero)!=int or not 0<=hero<10:error='Invalid hero or already searching'
                else:
                    mates=(await asyncio.to_thread(party,p))-{p} if m.get('party') else set()
                    if m.get('party') and len(mates)!=1:error='Form a two-player party in Friends first'
                    else:
                        queue[p]=(ws,hero,next(iter(mates),None))
                        await ws.send_json(dict(type='queued'))
                        await match()
                if error:
                    await ws.send_json(dict(type='error',message=error))
                    return
            while True:
                msg=await asyncio.wait_for(ws.receive_json(),400)
                if p in active:await active[p].handle(p,ws,msg)
                elif p not in queue:return
        except (WebSocketDisconnect,RuntimeError,asyncio.TimeoutError,ValueError,AttributeError):pass
        finally:
            async with gate:
                if queue.get(p,[None])[0] is ws:queue.pop(p,None)
                if p in active:active[p].disconnect(p,ws)
            try:await ws.close()
            except RuntimeError:pass
