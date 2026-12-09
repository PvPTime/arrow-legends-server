import json,secrets
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
app=FastAPI()
rooms={}
@app.get('/')
def health(): return {'status':'Arrow Legends V122 ready'}
@app.websocket('/ws')
async def socket(ws:WebSocket):
    await ws.accept(); room=None; role=None; code=None
    try:
        while True:
            raw=await ws.receive_text()
            if len(raw)>2000000: await ws.close(1009); break
            try: m=json.loads(raw); t=m.get('type')
            except (ValueError,AttributeError): continue
            if room is None:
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
            if t=='start' and role=='host' and phase=='paired' and isinstance(m.get('puzzle'),dict) and isinstance(m.get('level'),int) and 1<=m['level']<=5000: room['phase']='preparing';await other.send_json(m)
            elif t=='prepared' and role=='guest' and phase=='preparing': room['phase']='prepared';await other.send_json(m)
            elif t=='go' and role=='host' and phase=='prepared': room['phase']='playing';await other.send_json(m)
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
        if room is not None:
            rooms.pop(code,None);room['phase']='closed';other=room['guest' if role=='host' else 'host']
            if other:
                try: await other.send_json({'type':'left'});await other.close()
                except Exception: pass


# Guest identity: only a hash of the browser credential is stored.
import os, hashlib, re
import psycopg
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
app.add_middleware(CORSMiddleware, allow_origins=['https://spring-queen-3987.kgilaitis.workers.dev'], allow_methods=['POST'], allow_headers=['Content-Type'])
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
            with conn.cursor() as cur:
                cur.execute('CREATE TABLE IF NOT EXISTS arrow_guest_accounts (player_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, credential_hash TEXT UNIQUE NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())')
                cur.execute('INSERT INTO arrow_guest_accounts (credential_hash) VALUES (%s) ON CONFLICT (credential_hash) DO UPDATE SET credential_hash=EXCLUDED.credential_hash RETURNING player_id',(digest,))
                return {'player_id':str(cur.fetchone()[0])}
    except psycopg.Error:
        raise HTTPException(503,'Account database unavailable')
