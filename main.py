import asyncio
from starlette.concurrency import run_in_threadpool
import json,secrets
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
app=FastAPI()
rooms={}
queue={}
assignments={}
@app.get('/')
def health(): return {'status':'Arrow Legends V126 ready'}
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
                    hero=m.get('hero')
                    if not player or type(hero) is not int or not 0<=hero<10:
                        await ws.send_json({'type':'error','message':'Guest account required'});continue
                    if any(v[0]==player for v in queue.values()) or any(player in r.get('players',[]) for r in rooms.values()):
                        await ws.send_json({'type':'error','message':'Account already searching or playing'});continue
                    if not queue:
                        queue[ws]=(player,hero,False);await ws.send_json({'type':'searching'});continue
                    peer=next(iter(queue));pid,ph,pa=queue.pop(peer)
                    code=str(secrets.randbelow(900000)+100000)
                    while code in rooms: code=str(secrets.randbelow(900000)+100000)
                    room={'host':peer,'guest':ws,'phase':'accepting','accept':set(),'players':[pid,player],'auto':True};rooms[code]=room;role='guest'
                    assignments[peer]=(code,room,'host');assignments[ws]=(code,room,'guest')
                    room['timeout']=asyncio.create_task(accept_timeout(code,room))
                    await peer.send_json({'type':'found','host':True,'opponent':player,'hero':hero})
                    await ws.send_json({'type':'found','host':False,'opponent':pid,'hero':ph})
                    if len(room['accept'])==2:
                        room['phase']='paired'
                        await peer.send_json({'type':'auto_start','level':25});await ws.send_json({'type':'auto_start','level':25})
                    continue
                if ws in queue: continue
                if t=='create' and len(rooms)<1000:
                    code=str(secrets.randbelow(900000)+100000)
                    while code in rooms: code=str(secrets.randbelow(900000)+100000)
                    room={'host':ws,'guest':None,'phase':'waiting'};rooms[code]=room;role='host';await ws.send_json({'type':'room','code':code})
                elif t=='join' and isinstance(m.get('code'),str) and m['code'] in rooms and rooms[m['code']]['guest'] is None and rooms[m['code']]['phase']=='waiting':
                    code=m['code'];room=rooms[code];room['guest']=ws;role='guest';room['phase']='paired';await ws.send_json({'type':'room','code':code});await room['host'].send_json({'type':'paired'});await ws.send_json({'type':'paired'})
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
                    await room['host'].send_json({'type':'auto_start','level':25});await room['guest'].send_json({'type':'auto_start','level':25})
            elif t=='start' and role=='host' and phase=='paired' and isinstance(m.get('puzzle'),dict) and isinstance(m.get('level'),int) and 1<=m['level']<=5000 and (not room.get('auto') or m['level']==25): room['phase']='preparing';await other.send_json(m)
            elif t=='prepared' and role=='guest' and phase=='preparing': room['phase']='prepared';await other.send_json(m)
            elif t=='go' and role=='host' and phase=='prepared':
                room['phase']='playing';
                if room.get('timeout'): room['timeout'].cancel()
                await other.send_json(m)
            elif t=='progress' and phase=='playing': await other.send_json(m)
            elif t=='finish' and phase=='playing' and isinstance(m.get('success'),bool):
                room['phase']='finished';room['replay']=set();winner=role if m['success'] else ('guest' if role=='host' else 'host');result={'type':'result','winner':winner};await ws.send_json(result);await other.send_json(result)
            elif t=='replay' and phase=='finished':
                room['replay'].add(role)
                if len(room['replay'])==2:
                    room['phase']='playing';room['replay'].clear()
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
