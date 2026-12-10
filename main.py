import asyncio
from starlette.concurrency import run_in_threadpool
import json,secrets,time
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
app=FastAPI()
rooms={}
queue={}
assignments={}
@app.get('/')
def health(): return {'status':'Arrow Legends V144 ready'}
@app.websocket('/ws')
async def socket(ws:WebSocket):
    await ws.accept(); room=None; role=None; code=None
    try:
        while True:
            raw=await ws.receive_text()
            if len(raw)>2000000: await ws.close(1009); break
            try: m=json.loads(raw); t=m.get('type')
            except (ValueError,AttributeError): continue
            if room is None and ws in assignments:
                code,room,role=assignments[ws]
            if t=='cancel':
                queue.pop(ws,None)
                break
            if room is None:
                if t=='find':
                    if ws in queue: continue
                    player=await run_in_threadpool(lookup_player,m.get('token'))
                    hero=m.get('hero'); level=m.get('level',25)
                    if type(level) is not int or not 1<=level<=5000:
                        await ws.send_json({'type':'error','message':'Invalid level'});continue
                    if not player or type(hero) is not int or not 0<=hero<10:
                        await ws.send_json({'type':'error','message':'Guest account required'});continue
                    if any(v[0]==player for v in queue.values()) or any(player in r.get('players',[]) for r in rooms.values()):
                        await ws.send_json({'type':'error','message':'Account already searching or playing'});continue
                    peer=await run_in_threadpool(eligible_peer,player,[(w,v) for w,v in queue.items() if v[3]==level])
                    if peer is None or peer not in queue:
                        queue[ws]=(player,hero,False,level);await ws.send_json({'type':'searching'});continue
                    pid,ph,pa,_=queue.pop(peer)
                    code=str(secrets.randbelow(900000)+100000)
                    while code in rooms: code=str(secrets.randbelow(900000)+100000)
                    room={'host':peer,'guest':ws,'phase':'accepting','accept':set(),'players':[pid,player],'auto':True,'level':level};rooms[code]=room;role='guest'
                    assignments[peer]=(code,room,'host');assignments[ws]=(code,room,'guest')
                    room['timeout']=asyncio.create_task(accept_timeout(code,room))
                    await peer.send_json({'type':'found','host':True,'opponent':player,'hero':hero})
                    await ws.send_json({'type':'found','host':False,'opponent':pid,'hero':ph})
                    if len(room['accept'])==2:
                        room['phase']='paired'
                        await peer.send_json({'type':'auto_start','level':room['level']});await ws.send_json({'type':'auto_start','level':room['level']})
                    continue
                if ws in queue: continue
                if t=='create' and len(rooms)<1000:
                    code=str(secrets.randbelow(900000)+100000)
                    while code in rooms: code=str(secrets.randbelow(900000)+100000)
                    room={'host':ws,'guest':None,'phase':'waiting','players':[await run_in_threadpool(lookup_player,m.get('token')),None]};rooms[code]=room;role='host';await ws.send_json({'type':'room','code':code})
                elif t=='join' and isinstance(m.get('code'),str) and m['code'] in rooms and rooms[m['code']]['guest'] is None and rooms[m['code']]['phase']=='waiting':
                    code=m['code'];room=rooms[code];pid=await run_in_threadpool(lookup_player,m.get('token'))
                    if not pid or not room['players'][0] or not await run_in_threadpool(can_pair,pid,room['players'][0]) or room['guest'] is not None or rooms.get(code) is not room:
                        room=None;await ws.send_json({'type':'error','message':'Room unavailable'});continue
                    room['players'][1]=pid;room['guest']=ws;role='guest';room['phase']='paired';await ws.send_json({'type':'room','code':code});await room['host'].send_json({'type':'paired'});await ws.send_json({'type':'paired'})
                else: await ws.send_json({'type':'error','message':'Room unavailable. Go Back and try again.'})
                continue
            other=room['guest' if role=='host' else 'host']
            if other is None: continue
            phase=room['phase']
            if t=='accept' and phase=='accepting':
                room['accept'].add(role)
                if len(room['accept'])==2:
                    room['phase']='paired'
                    room['timeout'].cancel()
                    room['timeout']=asyncio.create_task(preparation_timeout(room))
                    await room['host'].send_json({'type':'auto_start','level':room['level']});await room['guest'].send_json({'type':'auto_start','level':room['level']})
            elif t=='start' and role=='host' and phase=='paired' and isinstance(m.get('puzzle'),dict) and isinstance(m.get('level'),int) and 1<=m['level']<=5000 and (not room.get('auto') or m['level']==room['level']): room['phase']='preparing';room['level']=m['level'];await other.send_json(m)
            elif t=='prepared' and role=='guest' and phase=='preparing': room['phase']='prepared';await other.send_json(m)
            elif t=='go' and role=='host' and phase=='prepared':
                room['phase']='ready';room['ready']=set()
                if room.get('timeout'): room['timeout'].cancel()
                room['timeout']=asyncio.create_task(ready_timeout(room))
                for peer in (room['host'],room['guest']):
                    await peer.send_json({'type':'ready_stage','seconds':10})
            elif t=='battle_ready' and phase=='ready':
                room['ready'].add(role)
                for peer in (room['host'],room['guest']):
                    await peer.send_json({'type':'ready_status','count':len(room['ready'])})
                if len(room['ready'])==2: await begin_battle(room)
            elif t=='progress' and phase=='playing':
                room.setdefault('progress',{})[role]={k:m.get(k) for k in ('hero','left','lives')};await other.send_json(m)
            elif t=='finish' and phase=='playing' and isinstance(m.get('success'),bool):
                room['phase']='finished';room['replay']=set();winner=role if m['success'] else ('guest' if role=='host' else 'host');result={'type':'result','winner':winner};await run_in_threadpool(save_match,room,winner);await ws.send_json(result);await other.send_json(result)
            elif t=='replay' and phase=='finished':
                room['replay'].add(role)
                if len(room['replay'])==2:
                    room['phase']='playing';room['replay'].clear();room['started']=time.time();room['progress']={};room['match_id']=secrets.token_hex(16)
                    event={'type':'replay_go','seed':secrets.randbits(32)}
                    await room['host'].send_json(event);await room['guest'].send_json(event)
                else: await ws.send_json({'type':'replay_wait'})
    except (WebSocketDisconnect,RuntimeError): pass
    finally:
        queue.pop(ws,None)
        assigned=assignments.pop(ws,None)
        if room is None and assigned: code,room,role=assigned
        if room is not None:
            if room.get('timeout'): room['timeout'].cancel()
            if room['phase']=='playing': await run_in_threadpool(save_match,room,'guest' if role=='host' else 'host')
            rooms.pop(code,None);room['phase']='closed';other=room['guest' if role=='host' else 'host']
            if other:
                assignments.pop(other,None)
                try: await other.send_json({'type':'left'});await other.close()
                except Exception: pass


# Guest identity: only a hash of the browser credential is stored.
import os, hashlib, re
import psycopg
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
app.add_middleware(CORSMiddleware, allow_origins=['https://spring-queen-3987.kgilaitis.workers.dev'], allow_methods=['POST','GET'], allow_headers=['Content-Type'])
def ensure_accounts(conn):
    # Serialize schema migration and credential registration across workers.
    conn.execute('SELECT pg_advisory_xact_lock(124122)')
    conn.execute('CREATE TABLE IF NOT EXISTS arrow_guest_accounts (player_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, credential_hash TEXT UNIQUE NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), google_sub TEXT UNIQUE)')
    conn.execute('ALTER TABLE arrow_guest_accounts ADD COLUMN IF NOT EXISTS google_sub TEXT UNIQUE')
    conn.execute('CREATE TABLE IF NOT EXISTS arrow_device_sessions (credential_hash TEXT PRIMARY KEY, player_id BIGINT NOT NULL REFERENCES arrow_guest_accounts(player_id) ON DELETE CASCADE, created_at TIMESTAMPTZ NOT NULL DEFAULT now())')

def find_account(conn,digest):
    return conn.execute('SELECT a.player_id, a.google_sub IS NOT NULL FROM arrow_guest_accounts a WHERE a.credential_hash=%s OR a.player_id=(SELECT player_id FROM arrow_device_sessions WHERE credential_hash=%s)',(digest,digest)).fetchone()

class GuestRequest(BaseModel):
    token: str
@app.post('/account/guest')
def guest_account(body: GuestRequest):
    if not re.fullmatch(r'[0-9a-f]{64}',body.token):
        raise HTTPException(400,'Invalid credential')
    dsn=os.environ.get('DATABASE_URL')
    if not dsn: raise HTTPException(503,'Account database not configured')
    digest=hashlib.sha256(body.token.encode()).hexdigest()
    try:
        with psycopg.connect(dsn,connect_timeout=10) as conn:
            ensure_accounts(conn)
            row=find_account(conn,digest)
            if not row:
                row=conn.execute('INSERT INTO arrow_guest_accounts (credential_hash) VALUES (%s) RETURNING player_id, false',(digest,)).fetchone()
            return {'player_id':str(row[0]),'linked':row[1]}
    except psycopg.Error:
        raise HTTPException(503,'Account database unavailable')

async def begin_battle(room):
    if room['phase']!='ready': return
    room['phase']='playing';room['started']=time.time();room['progress']={};room['match_id']=secrets.token_hex(16)
    task=room.get('timeout')
    if task and task is not asyncio.current_task(): task.cancel()
    for peer in (room['host'],room['guest']): await peer.send_json({'type':'go'})

async def ready_timeout(room):
    await asyncio.sleep(10)
    await begin_battle(room)

async def preparation_timeout(room):
    await asyncio.sleep(30)
    if room['phase'] in ('paired','preparing','prepared'):
        for peer in (room['host'],room['guest']):
            try: await peer.send_json({'type':'error','message':'Preparation expired'});await peer.close()
            except Exception: pass

async def accept_timeout(code,room):
    await asyncio.sleep(20)
    if room['phase']=='accepting':
        room['phase']='expired'
        for role,peer in (('host',room['host']),('guest',room['guest'])):
            try: await peer.send_json({'type':'error','message':'Acceptance expired' if role in room['accept'] else 'You did not accept in time'});await peer.close()
            except Exception: pass

def lookup_player(token):
    if not isinstance(token,str) or not re.fullmatch(r'[0-9a-f]{64}',token): return None
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as conn:
            ensure_accounts(conn)
            row=find_account(conn,hashlib.sha256(token.encode()).hexdigest())
            return str(row[0]) if row else None
    except Exception: return None

@app.get('/account/config')
def config(): return {'google_client_id':os.getenv('GOOGLE_CLIENT_ID','')}

class GoogleRequest(BaseModel):
    token:str
    credential:str
    mode:str='link'

@app.post('/account/google')
def google_account(body:GoogleRequest):
    from google.oauth2 import id_token
    from google.auth.transport import requests
    client=os.getenv('GOOGLE_CLIENT_ID')
    if not client: raise HTTPException(503,'Google not configured')
    try: claims=id_token.verify_oauth2_token(body.credential,requests.Request(),client)
    except Exception: raise HTTPException(401,'Invalid Google credential')
    sub=claims['sub']
    if body.mode not in ('link','signin'): raise HTTPException(400,'Invalid mode')
    player=lookup_player(body.token)
    if not player: raise HTTPException(401,'Guest credential required')
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as conn:
            ensure_accounts(conn)
            if body.mode=='link':
                row=conn.execute('UPDATE arrow_guest_accounts SET google_sub=%s WHERE player_id=%s AND (google_sub IS NULL OR google_sub=%s) RETURNING player_id',(sub,player,sub)).fetchone()
                if not row: raise HTTPException(409,'Account already linked to another Google account')
                return {'player_id':str(row[0]),'linked':True}
            token=secrets.token_hex(32)
            row=conn.execute('SELECT player_id FROM arrow_guest_accounts WHERE google_sub=%s',(sub,)).fetchone()
            if not row: raise HTTPException(404,'Google account not linked yet')
            conn.execute('INSERT INTO arrow_device_sessions (credential_hash,player_id) VALUES (%s,%s)',(hashlib.sha256(token.encode()).hexdigest(),row[0]))
            return {'player_id':str(row[0]),'token':token,'linked':True}
    except psycopg.errors.UniqueViolation: raise HTTPException(409,'Google already linked to another player; use sign in')
    except psycopg.Error: raise HTTPException(503,'Database unavailable')

# V141: additive social schema; existing account credentials are untouched.
def social_schema(c):
    ensure_accounts(c)
    c.execute('CREATE TABLE IF NOT EXISTS arrow_friends (sender BIGINT REFERENCES arrow_guest_accounts(player_id), receiver BIGINT REFERENCES arrow_guest_accounts(player_id), accepted BOOLEAN NOT NULL DEFAULT false, PRIMARY KEY(sender,receiver))')
    c.execute('CREATE TABLE IF NOT EXISTS arrow_blocks (owner BIGINT REFERENCES arrow_guest_accounts(player_id), target BIGINT REFERENCES arrow_guest_accounts(player_id), PRIMARY KEY(owner,target))')
    c.execute('CREATE TABLE IF NOT EXISTS arrow_presence (player BIGINT PRIMARY KEY REFERENCES arrow_guest_accounts(player_id), seen TIMESTAMPTZ DEFAULT now())')
    c.execute('CREATE TABLE IF NOT EXISTS arrow_matches (id TEXT PRIMARY KEY, host BIGINT REFERENCES arrow_guest_accounts(player_id), guest BIGINT REFERENCES arrow_guest_accounts(player_id), winner TEXT, level INT, duration INT, details JSONB, played TIMESTAMPTZ DEFAULT now())')
def blocked(c,a,b):
    return c.execute('SELECT 1 FROM arrow_blocks WHERE (owner=%s AND target=%s) OR (owner=%s AND target=%s)',(a,b,b,a)).fetchone() is not None
def can_pair(a,b):
    if not a or not b or a==b:return False
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as c:
            social_schema(c);return not blocked(c,a,b)
    except Exception:return False
def eligible_peer(player,entries):
    for ws,v in entries:
        if can_pair(player,v[0]):return ws
    return None
def save_match(room,winner):
    a,b=room.get('players',[None,None])
    if not a or not b or not room.get('match_id'):return
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as c:
            social_schema(c);c.execute('INSERT INTO arrow_matches(id,host,guest,winner,level,duration,details) VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING',(room['match_id'],a,b,winner,room.get('level'),max(0,int(time.time()-room['started'])),json.dumps(room.get('progress',{}))))
    except Exception:
        import logging;logging.exception('Match history write failed')
class SocialRequest(BaseModel):
    token:str
    action:str='list'
    target:str=''
@app.post('/social')
def social(body:SocialRequest):
    me=lookup_player(body.token)
    if not me:raise HTTPException(401,'Account required')
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as c:
            social_schema(c)
            c.execute('INSERT INTO arrow_presence(player) VALUES (%s) ON CONFLICT(player) DO UPDATE SET seen=now()',(me,))
            action=body.action;t=body.target
            if action not in ('list','heartbeat'):
                if not re.fullmatch('[0-9]{1,18}',t) or int(t)==int(me) or not c.execute('SELECT 1 FROM arrow_guest_accounts WHERE player_id=%s',(t,)).fetchone():raise HTTPException(400,'Invalid player ID')
                if action=='request':
                    if blocked(c,me,t):raise HTTPException(403,'Player unavailable')
                    if not c.execute('SELECT 1 FROM arrow_friends WHERE (sender=%s AND receiver=%s) OR (sender=%s AND receiver=%s)',(me,t,t,me)).fetchone():c.execute('INSERT INTO arrow_friends(sender,receiver) VALUES (%s,%s)',(me,t))
                elif action=='accept':
                    if blocked(c,me,t):raise HTTPException(403,'Player unavailable')
                    c.execute('UPDATE arrow_friends SET accepted=true WHERE sender=%s AND receiver=%s',(t,me))
                elif action in ('remove','block'):
                    c.execute('DELETE FROM arrow_friends WHERE (sender=%s AND receiver=%s) OR (sender=%s AND receiver=%s)',(me,t,t,me))
                    if action=='block':c.execute('INSERT INTO arrow_blocks VALUES (%s,%s) ON CONFLICT DO NOTHING',(me,t))
                elif action=='unblock':c.execute('DELETE FROM arrow_blocks WHERE owner=%s AND target=%s',(me,t))
                else:raise HTTPException(400,'Unknown action')
            if action=='heartbeat':return {'ok':True}
            friends=c.execute("SELECT sender,receiver,accepted, EXISTS(SELECT 1 FROM arrow_presence WHERE player=CASE WHEN sender=%s THEN receiver ELSE sender END AND seen>now()-interval '90 seconds') FROM arrow_friends WHERE sender=%s OR receiver=%s",(me,me,me)).fetchall()
            history=c.execute('SELECT host,guest,winner,level,duration,details,played FROM arrow_matches WHERE host=%s OR guest=%s ORDER BY played DESC LIMIT 100',(me,me)).fetchall()
            return {'friends':[{'id':str(b if str(a)==me else a),'accepted':ok,'incoming':str(b)==me,'online':online} for a,b,ok,online in friends],'blocked':[str(r[0]) for r in c.execute('SELECT target FROM arrow_blocks WHERE owner=%s',(me,))],'history':[{'opponent':str(b if str(a)==me else a),'result':'Win' if winner==('host' if str(a)==me else 'guest') else 'Loss','level':level,'duration':duration,'details':details,'date':played.isoformat()} for a,b,winner,level,duration,details,played in history]}
    except psycopg.Error:raise HTTPException(503,'Social database unavailable')

# V143 isolated party channel; existing 1v1 protocol remains unchanged.
party_clients={}
parties={}
party_invites={}

def party_friend(a,b):
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as c:
            social_schema(c)
            return not blocked(c,a,b) and bool(c.execute('SELECT 1 FROM arrow_friends WHERE accepted AND ((sender=%s AND receiver=%s) OR (sender=%s AND receiver=%s))',(a,b,b,a)).fetchone())
    except Exception:return False

async def party_send(p,event):
    for member in list(p['members']):
        ws=party_clients.get(member)
        if ws:
            try:await ws.send_json(event)
            except Exception:pass

async def party_state(p):
    await party_send(p,{'type':'party','members':p['members'],'ready':list(p['ready']),'phase':p['phase']})

def party_save(p,result):
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as c:
            social_schema(c)
            c.execute('CREATE TABLE IF NOT EXISTS arrow_team_matches (id TEXT PRIMARY KEY, leader BIGINT, teammate BIGINT, result TEXT, difficulty INT, duration INT, played TIMESTAMPTZ DEFAULT now())')
            c.execute('INSERT INTO arrow_team_matches(id,leader,teammate,result,difficulty,duration) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',(p['id'],*p['members'],result,p['difficulty'],int(time.time()-p['started'])))
    except Exception:pass

async def party_result(p,result):
    if p['phase']!='playing':return
    p['phase']='finished';p['ready'].clear()
    await run_in_threadpool(party_save,p,result)
    await party_send(p,{'type':'result','result':result})

def party_safe(puzzle,alive):
    paths=puzzle['paths'];w=puzzle['w'];h=puzzle['h'];occ={tuple(cell):i for i in alive for cell in paths[i]['cells']};out=[]
    for i in alive:
        path=paths[i];x,y=path['cells'][0];dx,dy={'R':(1,0),'L':(-1,0),'U':(0,-1),'D':(0,1)}[path['dir']];x+=dx;y+=dy
        while 0<=x<w and 0<=y<h and (occ.get((x,y),i)==i):x+=dx;y+=dy
        if not(0<=x<w and 0<=y<h):out.append(i)
    return out

async def party_ai(p,match):
    import random
    while p['phase']=='playing' and p['id']==match:
        await asyncio.sleep([1.6,1.1,.7,.45,.275][p['difficulty']-1])
        if p['phase']!='playing' or p['id']!=match:return
        for k in ('AI1','AI2'):
            s=p['boards'][k];choices=party_safe(p['puzzle'],s['alive'])
            if choices:s['alive'].remove(random.choice(choices))
            s['left']=len(s['alive'])
        await party_send(p,{'type':'boards','boards':p['boards']})
        if all(not p['boards'][k]['alive'] for k in ('AI1','AI2')):await party_result(p,'Loss')
        elif time.time()-p['started']>600:
            a=sum(p['boards'][k]['left'] for k in p['members']);b=sum(p['boards'][k]['left'] for k in ('AI1','AI2'));await party_result(p,'Win' if a<b else 'Loss' if a>b else 'Draw')

@app.websocket('/party')
async def party_socket(ws:WebSocket):
    await ws.accept();me=None
    try:
        auth=await asyncio.wait_for(ws.receive_json(),15);me=await run_in_threadpool(lookup_player,auth.get('token'))
        if not me or me in party_clients:await ws.close(1008);return
        party_clients[me]=ws;await ws.send_json({'type':'identity','id':me})
        while True:
            m=await ws.receive_json();t=m.get('type');p=parties.get(me)
            if t=='invite' and not p:
                target=str(m.get('target',''))
                if target not in party_clients or target in parties or not await run_in_threadpool(party_friend,me,target):await ws.send_json({'type':'error','message':'Friend must be online in My Party and available'});continue
                party_invites[target]=me;await party_clients[target].send_json({'type':'invite','from':me});await ws.send_json({'type':'info','message':'Invitation sent'})
            elif t=='accept' and not p:
                leader=party_invites.pop(me,None)
                if not leader or leader not in party_clients or leader in parties or not await run_in_threadpool(party_friend,me,leader):continue
                p={'members':[leader,me],'ready':set(),'heroes':{},'phase':'lobby'};parties[leader]=parties[me]=p;await party_state(p)
            elif t=='decline':party_invites.pop(me,None)
            elif p and t=='ready' and p['phase'] in ('lobby','finished'):
                hero=m.get('hero');
                if type(hero) is not int or not 0<=hero<10:continue
                p['heroes'][me]=hero;p['ready'].add(me);await party_state(p)
            elif p and t=='start' and me==p['members'][0] and p['phase'] in ('lobby','finished') and len(p['ready'])==2:
                if not await run_in_threadpool(party_friend,*p['members']):continue
                puzzle=m.get('puzzle');difficulty=m.get('difficulty')
                if not isinstance(puzzle,dict) or difficulty not in range(1,6):continue
                try:
                    paths=puzzle['paths'];assert 1<=len(paths)<=450 and 1<=puzzle['w']<=1000 and 1<=puzzle['h']<=1000
                    assert all(x['dir'] in ('R','L','U','D') and 1<=len(x['cells'])<=1000 for x in paths)
                    party_safe(puzzle,list(range(len(paths))))
                except Exception:continue
                p.update(phase='playing',id=secrets.token_hex(16),puzzle=puzzle,difficulty=difficulty,started=time.time(),boards={k:{'hero':p['heroes'].get(k,3 if k=='AI1' else 0),'alive':list(range(len(paths))),'left':len(paths),'lives':3,'shield':0} for k in [*p['members'],'AI1','AI2']});p['ready'].clear()
                await party_send(p,{'type':'start','puzzle':puzzle,'boards':p['boards'],'members':p['members']});asyncio.create_task(party_ai(p,p['id']))
            elif p and p['phase']=='playing' and t in ('progress','finish'):
                s=p['boards'][me]
                if t=='progress' and not s.get('done'):
                    alive=m.get('alive');life=m.get('lives');sh=m.get('shield',0)
                    if isinstance(alive,list) and all(type(i) is int and i in s['alive'] for i in alive) and len(set(alive))==len(alive) and type(life) is int and 0<=life<=3:s.update(alive=alive,left=len(alive),lives=life,shield=sh if type(sh) is int else 0)
                elif t=='finish':
                    s['done']=True
                    if m.get('success') is True:s.update(alive=[],left=0)
                    else:s['lives']=0
                await party_send(p,{'type':'boards','boards':p['boards']})
                humans=[p['boards'][k] for k in p['members']]
                if all(not s['alive'] for s in humans):await party_result(p,'Win')
                elif all(s.get('done') for s in humans):await party_result(p,'Loss')
            elif t=='leave':break
    except (WebSocketDisconnect,RuntimeError,asyncio.TimeoutError,ValueError):pass
    finally:
        if me and party_clients.get(me) is ws:
            party_clients.pop(me,None);p=parties.get(me)
            if p:
                if p['phase']=='playing':await party_result(p,'Loss')
                for k in p['members']:parties.pop(k,None)
                await party_send(p,{'type':'closed'})
            party_invites.pop(me,None)
