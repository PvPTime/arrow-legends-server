import play273
import playbilling289
import security272
import combo234
import vip268
import intelligence, team189, mastery202
import asyncio
from starlette.concurrency import run_in_threadpool
import json,secrets,time
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from ranked import award, install as install_ranked
from team import install as install_team_routes
from royal import install as install_royal, migrate as migrate_royal
from ranked import schema as ranked_schema
from marketplace import migrate as migrate_market, profile_cards275, migrate_mastery_rewards282
from administrator import install as install_admin
from payments import install as install_payments, migrate as migrate_gold
from ranked_play import RankBoard, ranked_board
import series279
import streak288
from competitive224 import check_catalog
app=FastAPI()
rooms={}
queue={}
assignments={}
@app.get('/')
def health(): return {'status':'HOTEM: Arrows V299 ready'}
async def prepare_rank_round(room, winner=None, replay=False):
    if room.get('timeout'):
        if room['timeout'] is not asyncio.current_task():
            room['timeout'].cancel()
    if replay:
        room.update(unranked_replay=True, round=1, score={'host': 0, 'guest': 0},
                    match_id=secrets.token_hex(16), rank_participated=set(), rank_cleared=set(), analytics={}, series_combos={}, series_results=[], series_started=None, settled279=False)
    room['phase']='preparing'
    puzzle, blockers = series279.board_for(room,room['round'])
    room['rank_id'] = secrets.token_hex(12)
    room['boards'] = {role: intelligence.MeasuredBoard(puzzle, blockers, hero) for role, hero in room['heroes'].items()}
    if room['round']==1 or not room.get('profiles285'):
        room['profiles285']=await run_in_threadpool(mastery202.read,room['players'])
        room['streaks288']=await run_in_threadpool(streak288.load,room['players'],'Solo')
        room['cards288']=await run_in_threadpool(match_profiles275,room['players'],True)
    profiles=room['profiles285']
    for role,account,player in zip(('host','guest'),profiles,room['players']):
        mastery202.equip(room['boards'][role],account)
        room['boards'][role].player278=str(player)
        room['boards'][role].streak288=room.get('streaks288',{}).get(str(player),0)
    if room.get('phase')=='closed':return
    room.update(phase='ready', ready=set(), deadline=time.time()+30)
    room['timeout'] = asyncio.create_task(ready_timeout(room))
    event = dict(type='rank_board', level=room['level'], round=room['round'], score=room['score'],
                 puzzle=puzzle, rank_id=room['rank_id'], winner=winner,
                 remaining=max(0, room['deadline']-time.time()), timed=room['round']==1, best_of=3,unranked_replay=bool(room.get('unranked_replay')),cards288=room.get('cards288',{}),streaks288=room.get('streaks288',{}),players288=room['players'])
    for role in ('host', 'guest'):
        await room[role].send_json(dict(event, hero=room['heroes'][role],xp=room['boards'][role].xp,powers285=room['boards'][role].powers285(), rival=room['boards']['guest' if role=='host' else 'host'].public(time.monotonic())))


async def start_round288(room):
    room['phase']='playing';room['started']=time.time();room['progress']={}
    if room.get('timeout') and room['timeout'] is not asyncio.current_task(): room['timeout'].cancel()
    room.setdefault('match_id',secrets.token_hex(16))
    if room.get('auto'):
        if not room.get('series_started'):room['series_started']=room['started']
        if room['round']==1:
            room['round_deadline279']=time.monotonic()+60
            room['timeout']=asyncio.create_task(timed_round279(room,room['rank_id']))
    for seat,rival in (('host','guest'),('guest','host')):
        event={'type':'go','round':room.get('round',1),'score':room.get('score')}
        if room.get('auto'):
            event.update(timed=room['round']==1,remaining=max(0,room.get('round_deadline279',0)-time.monotonic()) if room['round']==1 else None,rank_id=room['rank_id'],opponent=room['boards'][rival].public(time.monotonic()))
        await room[seat].send_json(event)

async def finish_round(room, winner, forfeit=False, reason='standard'):
    if room.get('settled279') or room.get('phase')=='closed':return
    if room.get('timeout') and room['timeout'] is not asyncio.current_task():
        room['timeout'].cancel()
    ranked=room.get('auto')
    room['phase']='settling'
    details={}
    if ranked and not forfeit and room.get('boards'):
        elapsed=max(0,time.time()-room['started'])
        counts={seat:series279.released(board) for seat,board in room['boards'].items()}
        details=dict(reason=reason,released=counts,duration=round(elapsed,2),timed=room['round']==1, winner=winner,round=room['round'])
        room.setdefault('series_results',[]).append(details)
        for seat,board in room['boards'].items():
            row=board.summary(elapsed)
            room.setdefault('analytics',{}).setdefault(seat,[]).append(row)
            room.setdefault('series_combos',{}).setdefault(seat,[]).append(series279.combo(board))
        if winner is not None:room['score'][winner]+=1
        complete=max(room['score'].values())>=2
        if not complete:
            event=dict(type='round_result',winner=winner,score=room['score'],**{k:v for k,v in details.items() if k!='winner'})
            room['phase']='between'
            room['between288']=asyncio.Event();room['next_ready288']=set()
            event.update(remaining=10,rank_id=room['rank_id'],players288=room['players'],cards288=room.get('cards288',{}),streaks288=room.get('streaks288',{}),heroes288=room['heroes'],names288={seat:board.name for seat,board in room['boards'].items()})
            for seat in ('host','guest'):
                try:await room[seat].send_json(event)
                except (WebSocketDisconnect,RuntimeError,OSError):pass
            async def advance288():
                try:await asyncio.wait_for(room['between288'].wait(),10)
                except asyncio.TimeoutError:pass
                if room['phase']!='between':return
                if winner is not None:room['round']+=1
                await prepare_rank_round(room,winner)
                if room['phase']=='ready':
                    room['ready']={'host','guest'}
                    await start_round288(room)
            room['timeout']=asyncio.create_task(advance288())
            return
    room['settled279']=True
    room.setdefault('match_id',secrets.token_hex(16))
    room.setdefault('started',time.time())
    if forfeit:room['rank_forfeit']=True
    if ranked:
        room['progress']=dict(room.get('progress',{}),series279=room.get('series_results',[]),score279=room['score'])
        room['started']=room.get('series_started') or room['started']
    result=dict(type='result',winner=winner,score=room.get('score'),double_loss=winner is None,forfeit=forfeit,unranked_replay=bool(room.get('unranked_replay')),**{k:v for k,v in details.items() if k!='winner'})
    saved=await run_in_threadpool(save_match,dict(room),winner or 'both_loss')
    if ranked:result.update(players288=room['players'],cards288=room.get('cards288',{}),heroes288=room['heroes'],names288={seat:board.name for seat,board in room.get('boards',{}).items()},streaks288=(saved or {}).get('streaks',{}),rated=bool((saved or {}).get('rated')))
    combos={}
    if ranked and not room.get('unranked_replay') and room.get('series_combos'):
        combos={seat:series279.combine(rows) for seat,rows in room['series_combos'].items()}
        if len(combos)==2:await run_in_threadpool(combo234.save_match,'Ranked',room['players'],[combos['host'],combos['guest']])
    if room['phase']=='settling':room.update(phase='finished',replay=set())
    for seat in ('host','guest'):
        try:await room[seat].send_json(dict(result,combo234=combos[seat]) if seat in combos else result)
        except (WebSocketDisconnect,RuntimeError,OSError):pass

async def timed_round279(room,rid):
    await asyncio.sleep(max(0,room['round_deadline279']-time.monotonic()))
    if room['phase']=='playing' and room['rank_id']==rid:
        room['phase']='settling'
        await finish_round(room,series279.outcome({s:series279.released(b) for s,b in room['boards'].items()}),reason='timeout')


@app.websocket('/ws')
async def socket(ws:WebSocket):
    await ws.accept(); room=None; role=None; code=None
    try:
        while True:
            raw=await asyncio.wait_for(ws.receive_text(), timeout=600 if room is not None or ws in queue or ws in assignments else 60)
            if len(raw)>(4096 if room and room.get('auto') else 2000000): await ws.close(1009); break
            try: m=json.loads(raw); t=m.get('type')
            except (ValueError,AttributeError,RecursionError):
                security272.record("invalid_game_message"); continue
            if room is None and ws in assignments:
                code,room,role=assignments[ws]
            if t=='cancel':
                queue.pop(ws,None)
                break
            if room is None:
                if t=='find':
                    if ws in queue: continue
                    player=await run_in_threadpool(lookup_play,m.get('token'),True)
                    if not player:
                        await ws.send_json({'type':'error','message':'Link Google and check online beta access to play HOTEM League'});continue
                    if m.get('rank_protocol') != 279:
                        await ws.send_json({'type':'error','message':'Refresh HOTEM: Arrows to play verified HOTEM League'});continue
                    hero=m.get('hero')
                    if not player or type(hero) is not int or not 0<=hero<10:
                        await ws.send_json({'type':'error','message':'Guest account required'});continue
                    if any(v[0]==player for v in queue.values()) or any(player in r.get('players',[]) for r in rooms.values()):
                        await ws.send_json({'type':'error','message':'Account already searching or playing'});continue
                    peer=await run_in_threadpool(eligible_peer,player,list(queue.items()))
                    if any(v[0] == player for v in queue.values()) or any(player in r.get('players', []) for r in rooms.values()):
                        await ws.send_json({'type':'error','message':'Account already searching or playing'});continue
                    if peer is None or peer not in queue:
                        if len(queue)>=128:
                            await ws.send_json({'type':'error','message':'Matchmaking is busy. Try again shortly'});continue
                        queue[ws]=(player,hero,False);await ws.send_json({'type':'searching'});continue
                    pid,ph,pa=queue.pop(peer)
                    code=str(secrets.randbelow(900000)+100000)
                    while code in rooms: code=str(secrets.randbelow(900000)+100000)
                    room={'host':peer,'guest':ws,'phase':'accepting','accept':set(),'players':[pid,player],'auto':True,'rank_verified':True,'heroes':{'host':ph,'guest':hero},'level':102,'score':{'host':0,'guest':0},'round':1};rooms[code]=room;role='guest'
                    assignments[peer]=(code,room,'host');assignments[ws]=(code,room,'guest')
                    names=await run_in_threadpool(match_names154,pid,player)
                    avatars=await run_in_threadpool(match_avatars156,pid,player)
                    profiles=await run_in_threadpool(match_profiles275,[pid,player])
                    room['accept_deadline']=time.monotonic()+30
                    room['timeout']=asyncio.create_task(accept_timeout(code,room))
                    for sock,is_host,own,opp,h in ((peer,True,pid,player,hero),(ws,False,player,pid,ph)):
                        await sock.send_json({'type':'found','host':is_host,'opponent':opp,'own_avatar':avatars.get(own),'opponent_avatar':avatars.get(opp),'own_frame275':profiles.get(own,{}).get('frame'),'opponent_frame275':profiles.get(opp,{}).get('frame'),'own_name':names.get(own,'Player #'+own),'opponent_name':names.get(opp,'Player #'+opp),'level':room['level'],'remaining':max(0,room['accept_deadline']-time.monotonic())})
                    continue
                if ws in queue: continue
                if t=='create' and len(rooms)<1000:
                    player=await run_in_threadpool(lookup_play,m.get('token'))
                    if not player:
                        await ws.send_json({'type':'error','message':'Connect your HOTEM account and check beta access'});continue
                    code=str(secrets.randbelow(900000)+100000)
                    while code in rooms: code=str(secrets.randbelow(900000)+100000)
                    room={'host':ws,'guest':None,'phase':'waiting','players':[player,None]};rooms[code]=room;role='host';await ws.send_json({'type':'room','code':code})
                elif t=='join' and isinstance(m.get('code'),str) and m['code'] in rooms and rooms[m['code']]['guest'] is None and rooms[m['code']]['phase']=='waiting':
                    code=m['code'];room=rooms[code];pid=await run_in_threadpool(lookup_play,m.get('token'))
                    if not pid or not room['players'][0] or not await run_in_threadpool(can_pair,pid,room['players'][0]) or room['guest'] is not None or rooms.get(code) is not room:
                        room=None;await ws.send_json({'type':'error','message':'Room unavailable'});continue
                    room['players'][1]=pid;room['guest']=ws;role='guest';room['phase']='paired';await ws.send_json({'type':'room','code':code});await room['host'].send_json({'type':'paired'});await ws.send_json({'type':'paired'})
                else: await ws.send_json({'type':'error','message':'Room unavailable. Go Back and try again.'})
                continue
            other=room['guest' if role=='host' else 'host']
            if other is None: continue
            phase=room['phase']
            if t=='accept' and role not in room.get('accept',()) and phase=='accepting' and time.monotonic()<room['accept_deadline']:
                room['accept'].add(role)
                for sock in (room['host'],room['guest']):
                    await sock.send_json({'type':'accept_status','host':'host' in room['accept'],'guest':'guest' in room['accept']})
                if len(room['accept'])==2 and room['phase']=='accepting':
                    await prepare_rank_round(room)
            elif t=='start' and not room.get('auto') and role=='host' and phase=='paired' and isinstance(m.get('puzzle'),dict) and type(m.get('level')) is int and 1<=m['level']<=5000 and isinstance(m['puzzle'].get('paths'),list) and len(m['puzzle']['paths'])==100:
                try:
                    from team import parse_puzzle
                    await run_in_threadpool(parse_puzzle,m['puzzle'],100)
                except (ValueError,TypeError):
                    security272.record('invalid_game_message')
                    await ws.send_json({'type':'error','message':'Invalid friendly puzzle'});continue
                room['phase']='preparing';room['level']=m['level'];await other.send_json(m)
            elif t=='prepared' and role=='guest' and phase=='preparing':
                room['phase']='ready';room['ready']=set();room['deadline']=time.time()+30
                if room.get('timeout'): room['timeout'].cancel()
                room['timeout']=asyncio.create_task(ready_timeout(room))
                await broadcast_ready(room)
            elif t=='round_ready288' and phase=='between' and m.get('rank_id')==room.get('rank_id'):
                room['next_ready288'].add(role)
                if len(room['next_ready288'])==2:room['between288'].set()
            elif t=='ready' and phase=='ready' and time.time()<room['deadline'] and (not room.get('auto') or m.get('rank_id')==room['rank_id']):
                room['ready'].add(role)
                if len(room['ready'])==2:
                    await start_round288(room)
                else: await broadcast_ready(room)
            elif t=='rank_move' and room.get('auto') and phase=='playing' and m.get('rank_id')==room['rank_id']:
                board=room['boards'][role]
                now=time.monotonic()
                if room['round']==1 and now>=room['round_deadline279']:
                    room['phase']='settling'
                    await finish_round(room,series279.outcome({s:series279.released(b) for s,b in room['boards'].items()}),reason='timeout')
                    continue
                outcome=board.move(m,now)
                if outcome is None:
                    continue
                rival='guest' if role=='host' else 'host'
                board.compare(len(room['boards'][rival].alive))
                notice,hints=outcome
                if len(board.alive)<len(board.paths):
                    room.setdefault('rank_participated',set()).add(role)
                status=board.public(now)
                room['progress'][role]={key:status[key] for key in ('hero','left','lives')}
                winner=None
                if not board.alive:
                    room.setdefault('rank_cleared',set()).add(role)
                    winner=role
                elif room['round']!=1 and not board.lives and not board.recover_until:
                    winner='guest' if role=='host' else 'host'
                rank_id=room['rank_id']
                if board.recover_until:
                    async def restore208(room=room, board=board, role=role, rank_id=rank_id):
                        await asyncio.sleep(max(0,board.recover_until-time.monotonic()))
                        if room.get('phase')!='playing' or room.get('rank_id')!=rank_id:return
                        if board.recovery_tick(time.monotonic()):
                            board.sequence+=1
                            try:
                                await room[role].send_json(dict(board.snapshot(time.monotonic(),'One life restored'),rank_id=rank_id,seq=board.sequence))
                                await room['guest' if role=='host' else 'host'].send_json(dict(board.public(time.monotonic()),type='progress',rank_id=rank_id))
                            except Exception: pass
                    asyncio.create_task(restore208())
                if winner:
                    # An already-decided match settles even if a socket closes during delivery.
                    room['phase']='settling'
                try:
                    await ws.send_json(dict(board.snapshot(now,notice,hints),rank_id=rank_id,seq=board.sequence))
                    await other.send_json(dict(status,type='progress',rank_id=rank_id))
                finally:
                    if winner:
                        await finish_round(room,winner,reason='clear' if not board.alive else 'lives')
            elif t=='progress' and phase=='playing' and not room.get('auto'):
                room['progress'][role]={k:m.get(k) for k in ('hero','left','lives')}
                appearances=room.setdefault('skins232',{})
                if role not in appearances:
                    try:
                        account=(await run_in_threadpool(mastery202.read,[room['players'][0 if role=='host' else 1]]))[0]
                        appearances[role]=account.get('skins',{})
                    except (KeyError, ValueError, psycopg.Error):
                        appearances[role]={}
                m['skin232']=appearances[role].get(str(m.get('hero')))
                m['player278']=str(room['players'][0 if role=='host' else 1])
                await other.send_json(m)
            elif t=='finish' and phase=='playing' and not room.get('auto') and type(m.get('success')) is bool:
                await finish_round(room,role if m['success'] else ('guest' if role=='host' else 'host'))
            elif t=='replay' and phase=='finished':
                room['replay'].add(role)
                if len(room['replay'])==2:
                    if room.get('auto'):
                        await prepare_rank_round(room,replay=True)
                        continue
                    room['phase']='playing';room['settled279']=False;room['replay'].clear();room['started']=time.time();room['progress']={};room['match_id']=secrets.token_hex(16)
                    event={'type':'replay_go','seed':secrets.randbelow(100000)+1}
                    await room['host'].send_json(event);await room['guest'].send_json(event)
                else: await ws.send_json({'type':'replay_wait'})
    except (WebSocketDisconnect,RuntimeError,asyncio.TimeoutError,ValueError,RecursionError): pass
    finally:
        queue.pop(ws,None)
        assigned=assignments.pop(ws,None)
        if room is None and assigned: code,room,role=assigned
        if room is not None:
            if room.get('timeout') and room.get('phase')!='settling': room['timeout'].cancel()
            if not room.get('settled279') and (room['phase'] in ('playing','resolving','between') or (room.get('auto') and room.get('series_started') and room['phase'] in ('ready','preparing'))):
                room['abandoned']=role
                room['settled279']=True
                room['phase']='closed'
                if room.get('series_started'):
                    room['started']=room['series_started']
                    room['progress']=dict(room.get('progress',{}),series279=room.get('series_results',[]),score279=room['score'])
                await run_in_threadpool(save_match,dict(room),'guest' if role=='host' else 'host')
            rooms.pop(code,None);room['phase']='closed';other=room['guest' if role=='host' else 'host']
            if other:
                assignments.pop(other,None)
                try: await other.send_json({'type':'left'});await other.close()
                except Exception: pass


# Guest identity: only a hash of the browser credential is stored.
import os, hashlib, re
import psycopg
from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
app.add_middleware(security272.SecurityMiddleware)
app.add_middleware(play273.PlayChannelMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=play273.origins(), allow_methods=['POST','GET'], allow_headers=['Content-Type'])
@app.exception_handler(RequestValidationError)
async def invalid_payload272(request, exc):
    # Do not echo authentication tokens, checkout acknowledgements or supplied values.
    security272.record('invalid_http_request')
    return JSONResponse(status_code=422,content={'detail':'Invalid request data'},headers={'Cache-Control':'no-store'})

import auth291
import beta298
import founding299

def ensure_accounts(conn):
    # Serialize schema migration and credential registration across workers.
    conn.execute('SELECT pg_advisory_xact_lock(124122)')
    conn.execute('CREATE TABLE IF NOT EXISTS arrow_guest_accounts (player_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, credential_hash TEXT UNIQUE NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), google_sub TEXT UNIQUE)')
    conn.execute('ALTER TABLE arrow_guest_accounts ADD COLUMN IF NOT EXISTS google_sub TEXT UNIQUE')
    conn.execute('CREATE TABLE IF NOT EXISTS arrow_device_sessions (credential_hash TEXT PRIMARY KEY, player_id BIGINT NOT NULL REFERENCES arrow_guest_accounts(player_id) ON DELETE CASCADE, created_at TIMESTAMPTZ NOT NULL DEFAULT now())')

def find_account(conn,digest):
    return conn.execute(f"""SELECT a.player_id, {auth291.permanent()} FROM arrow_guest_accounts a
        WHERE a.credential_hash=%s OR a.player_id=(SELECT player_id FROM arrow_device_sessions WHERE credential_hash=%s)
        OR a.player_id=(SELECT s.player_id FROM arrow_hotem_sessions291 s JOIN arrow_hotem_auth291 h USING(player_id)
        WHERE s.digest=%s AND NOT s.revoked AND s.expires>now() AND NOT h.disabled)""",(digest,digest,digest)).fetchone()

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
            row=find_account(conn,digest)
            if not row:
                if conn.execute("SELECT 1 FROM arrow_hotem_sessions291 WHERE digest=%s",(digest,)).fetchone(): raise HTTPException(401,"Session expired; sign in again")
                # Startup owns schema changes. Concurrent registrations for the
                # same credential return the same existing or newly created account.
                row=conn.execute('''INSERT INTO arrow_guest_accounts (credential_hash)
                    VALUES (%s) ON CONFLICT (credential_hash) DO NOTHING
                    RETURNING player_id, false''',(digest,)).fetchone()
                if not row:
                    row=find_account(conn,digest)
            return auth291.identity(conn,row[0])
    except psycopg.Error:
        raise HTTPException(503,'Account database unavailable')

async def accept_timeout(code,room):
    await asyncio.sleep(30)
    if room['phase']=='accepting':
        room['phase']='expired'
        for role,peer in (('host',room['host']),('guest',room['guest'])):
            try: await peer.send_json({'type':'error','message':'Acceptance expired' if role in room['accept'] else 'You did not accept in time'});await peer.close()
            except Exception: pass

def lookup_player(token, linked=False, play=False):
    if not isinstance(token,str) or not re.fullmatch(r'[0-9a-f]{64}',token): return None
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as conn:
            row=find_account(conn,hashlib.sha256(token.encode()).hexdigest())
            return str(row[0]) if row and (not linked or row[1]) and (not play or security272.play_allowed(conn,row[0])) else None
    except Exception: return None

def lookup_play(token, linked=False):
    return lookup_player(token,linked,play=True)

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
            bound=conn.execute('SELECT google_sub FROM arrow_guest_accounts WHERE player_id=%s',(player,)).fetchone()
            if bound and bound[0] and bound[0]!=sub:
                raise HTTPException(409,'ACCOUNT_PROTECTED')
            if body.mode=='link':
                if auth291.identity(conn,player)['reviewer']: raise HTTPException(403,'Reviewer cannot link Google')
                row=conn.execute('UPDATE arrow_guest_accounts SET google_sub=%s WHERE player_id=%s AND (google_sub IS NULL OR google_sub=%s) RETURNING player_id',(sub,player,sub)).fetchone()
                if not row: raise HTTPException(409,'Account already linked to another Google account')
                return auth291.identity(conn,row[0])
            token=secrets.token_hex(32)
            row=conn.execute('SELECT player_id FROM arrow_guest_accounts WHERE google_sub=%s',(sub,)).fetchone()
            if not row: raise HTTPException(404,'Google account not linked yet')
            conn.execute('INSERT INTO arrow_device_sessions (credential_hash,player_id) VALUES (%s,%s)',(hashlib.sha256(token.encode()).hexdigest(),row[0]))
            return dict(**auth291.identity(conn,row[0]),token=token)
    except psycopg.errors.UniqueViolation: raise HTTPException(409,'Google already linked to another player; use sign in')
    except psycopg.Error: raise HTTPException(503,'Database unavailable')

# V141: additive social schema; existing account credentials are untouched.
def social_schema(c):
    ensure_accounts(c)
    c.execute('CREATE TABLE IF NOT EXISTS arrow_nicknames (player BIGINT PRIMARY KEY REFERENCES arrow_guest_accounts(player_id), nickname TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS arrow_avatars (player BIGINT PRIMARY KEY REFERENCES arrow_guest_accounts(player_id), picture TEXT NOT NULL)')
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
            # The existing wallet/rating API settles a single match. Translate a
            # completed, server-decided series to that legacy contract only here;
            # stored history and any round diagnostics retain the real 2–x score.
            reward_room=dict(room)
            if room.get('auto') and room.get('settled279') and winner in ('host','guest') and room.get('score',{}).get(winner)==2 and not room.get('rank_forfeit') and not room.get('abandoned'):
                reward_room['score']={seat:int(seat==winner) for seat in ('host','guest')}
                reward_room['rank_cleared']=set(room.get('rank_cleared',()))|{winner}
            changes=award(c,reward_room,winner) or {}
            rated=bool(c.execute('SELECT 1 FROM arrow_rank_events157 WHERE id=%s',(room['match_id'],)).fetchone())
            streaks={}
            if rated and not room.get('unranked_replay') and not room.get('abandoned'):
                streaks=streak288.record(c,room['match_id'],'Solo',{a:winner=='host',b:winner=='guest'})
            if room.get('analytics') and not room.get('abandoned') and rated:
                for role,p in zip(('host','guest'),(a,b)):
                    intelligence.record(c,p,'Solo',room['match_id'],room['heroes'][role],role==winner,room['analytics'][role],changes.get(role))
            return {'rated':rated,'streaks':streaks}
    except Exception:
        import logging;logging.exception('Match history write failed')
class SocialRequest(BaseModel):
    token:str
    action:str='list'
    target:str=''
    playing:bool=False
@app.post('/social')
def social(body:SocialRequest):
    me=lookup_player(body.token)
    if not me:raise HTTPException(401,'Account required')
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as c:
            social_schema(c)
            c.execute('INSERT INTO arrow_presence(player) VALUES (%s) ON CONFLICT(player) DO UPDATE SET seen=now()',(me,))
            action=body.action;t=body.target
            if action in ('battle_profile278','battle_friend278'):
                if not re.fullmatch('[0-9]{1,18}',t) or int(t)==int(me) or not c.execute('SELECT 1 FROM arrow_guest_accounts WHERE player_id=%s',(t,)).fetchone():
                    raise HTTPException(400,'Invalid player ID')
                t=str(int(t))
                if blocked(c,me,t):raise HTTPException(404,'Player unavailable')
                # Serialize the pair to avoid simultaneous cross-requests.
                if action=='battle_friend278':
                    c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,278))',(':'.join(sorted((str(me),t))),))
                    if blocked(c,me,t):raise HTTPException(404,'Player unavailable')
                relation=c.execute('SELECT sender,receiver,accepted FROM arrow_friends WHERE (sender=%s AND receiver=%s) OR (sender=%s AND receiver=%s)',(me,t,t,me)).fetchone()
                if action=='battle_friend278' and not relation:
                    c.execute('INSERT INTO arrow_friends(sender,receiver) VALUES (%s,%s) ON CONFLICT DO NOTHING',(me,t))
                    relation=(me,t,False)
                friend='none' if not relation else 'friends' if relation[2] else 'incoming' if str(relation[1])==str(me) else 'sent'
                if action=='battle_friend278':return {'friend':friend}
                row=c.execute('SELECT settings FROM arrow_royal182 WHERE player=%s',(t,)).fetchone()
                if not row or not row[0].get('public'):return {'public':False,'friend':friend}
                n=c.execute('SELECT nickname FROM arrow_nicknames WHERE player=%s',(t,)).fetchone()
                pic=c.execute('SELECT picture FROM arrow_avatars WHERE player=%s',(t,)).fetchone()
                frame=profile_cards275(c,[t],viewer=me,public_only=True).get(t,{}).get('frame')
                ranks={}
                for mode,table in (('Solo','arrow_rank157'),('Team','arrow_team189')):
                    rating,wins,losses=c.execute(f'SELECT rating,wins,losses FROM {table} WHERE player=%s AND season=-1',(t,)).fetchone() or (1000,0,0)
                    ranks[mode]={'rating':rating,'wins':wins,'losses':losses}
                import vip268
                return {'public':True,'friend':friend,'picture':pic[0] if pic else None,'frame':frame,'name':n[0] if n else 'Player #'+t,'ranks':ranks,'vip_live_until':vip268.access_until(c,t)}
            if action=='avatar':
                if t:
                    import base64, io
                    from PIL import Image
                    try:
                        if len(t)>100000 or not t.startswith('data:image/jpeg;base64,'):raise ValueError()
                        raw=base64.b64decode(t.split(',',1)[1],validate=True)
                        with Image.open(io.BytesIO(raw)) as im:
                            if im.format!='JPEG' or max(im.size)>256:raise ValueError()
                            im.load()
                            out=io.BytesIO();im.convert('RGB').save(out,format='JPEG',quality=80)
                        t='data:image/jpeg;base64,'+base64.b64encode(out.getvalue()).decode()
                    except Exception:raise HTTPException(400,'Invalid profile picture')
                    c.execute('INSERT INTO arrow_avatars VALUES (%s,%s) ON CONFLICT(player) DO UPDATE SET picture=excluded.picture',(me,t))
                else:c.execute('DELETE FROM arrow_avatars WHERE player=%s',(me,))
            if action=='nickname':
                t=t.strip()
                if not 2<=len(t)<=24 or not all(ch.isprintable() for ch in t):raise HTTPException(400,'Nickname must contain 2–24 printable characters')
                c.execute('INSERT INTO arrow_nicknames VALUES (%s,%s) ON CONFLICT(player) DO UPDATE SET nickname=excluded.nickname',(me,t))
            if action not in ('list','heartbeat','avatar','nickname'):
                if not re.fullmatch('[0-9]{1,18}',t) or int(t)==int(me) or not c.execute('SELECT 1 FROM arrow_guest_accounts WHERE player_id=%s',(t,)).fetchone():raise HTTPException(400,'Invalid player ID')
                if action in ('request','accept','remove','block','unblock'):
                    t=str(int(t))
                    c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,278))',(':'.join(sorted((str(me),t))),))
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
            ids={int(me)} | {int(b if str(a)==me else a) for a,b,*_ in friends+history}
            ids.update(int(r[0]) for r in c.execute('SELECT target FROM arrow_blocks WHERE owner=%s',(me,)))
            nicknames={str(i):name for i,name in c.execute('SELECT player,nickname FROM arrow_nicknames WHERE player=ANY(%s)',(list(ids),))}
            avatars={str(i):pic for i,pic in c.execute('SELECT player,picture FROM arrow_avatars WHERE player=ANY(%s)',(list(ids),))}
            frames={p:card['frame'] for p,card in profile_cards275(c,ids,viewer=me).items()}
            return {'me':str(me),'avatars':avatars,'frames275':frames,'nicknames':nicknames,'friends':[{'id':str(b if str(a)==me else a),'accepted':ok,'incoming':str(b)==me,'online':online} for a,b,ok,online in friends],'blocked':[str(r[0]) for r in c.execute('SELECT target FROM arrow_blocks WHERE owner=%s',(me,))],'history':[{'opponent':str(b if str(a)==me else a),'result':'Win' if winner==('host' if str(a)==me else 'guest') else 'Loss','level':level,'duration':duration,'details':details,'date':played.isoformat()} for a,b,winner,level,duration,details,played in history]}
    except psycopg.Error:raise HTTPException(503,'Social database unavailable')

async def broadcast_ready(room):
    event={'type':'ready_check','level':room['level'],'round':room.get('round',1),'score':room.get('score'),'ready':list(room['ready']),'remaining':max(0,room['deadline']-time.time()),'timed':room.get('auto') and room.get('round')==1,'best_of':3 if room.get('auto') else 1}
    for peer in (room['host'],room['guest']): await peer.send_json(event)

async def ready_timeout(room):
    await asyncio.sleep(max(0,room['deadline']-time.time()))
    if room['phase']!='ready': return
    ready=room['ready']
    winner=next(iter(ready)) if len(ready)==1 else None
    await finish_round(room,winner,forfeit=True)

@app.post('/party')
def party150(body:SocialRequest):
    me=lookup_player(body.token)
    if not me: raise HTTPException(401,'Account required')
    me=int(me)
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as c:
            social_schema(c)
            c.execute('CREATE TABLE IF NOT EXISTS arrow_party_invites (id TEXT PRIMARY KEY, sender BIGINT NOT NULL, receiver BIGINT NOT NULL, expires DOUBLE PRECISION NOT NULL, status TEXT NOT NULL DEFAULT \'pending\')')
            c.execute('CREATE TABLE IF NOT EXISTS arrow_party_members (player BIGINT PRIMARY KEY, party TEXT NOT NULL)')
            c.execute('SELECT pg_advisory_xact_lock(149149)')
            c.execute('ALTER TABLE arrow_party_invites ADD COLUMN IF NOT EXISTS presented BOOLEAN NOT NULL DEFAULT TRUE')
            c.execute('CREATE TABLE IF NOT EXISTS arrow_party_activity (player BIGINT PRIMARY KEY, playing BOOLEAN NOT NULL, seen DOUBLE PRECISION NOT NULL)')
            now=time.time(); action=body.action; target=body.target
            c.execute('INSERT INTO arrow_party_activity VALUES (%s,%s,%s) ON CONFLICT(player) DO UPDATE SET playing=EXCLUDED.playing,seen=EXCLUDED.seen',(me,body.playing,now))
            c.execute("UPDATE arrow_party_invites SET status='expired' WHERE status='pending' AND expires<=%s",(now,))
            def membership(p): return c.execute('SELECT party FROM arrow_party_members WHERE player=%s',(p,)).fetchone()
            def friends(a,b): return not blocked(c,a,b) and bool(c.execute('SELECT 1 FROM arrow_friends WHERE accepted AND ((sender=%s AND receiver=%s) OR (sender=%s AND receiver=%s))',(a,b,b,a)).fetchone())
            if action=='invite':
                if not re.fullmatch('[0-9]{1,18}',target): raise HTTPException(400,'Invalid player ID')
                other=int(target)
                if other==me or not friends(me,other): raise HTTPException(403,'Friend unavailable')
                if membership(me) or membership(other): raise HTTPException(409,'A player is already in a party')
                if c.execute("SELECT 1 FROM arrow_party_invites WHERE status='pending' AND (sender IN (%s,%s) OR receiver IN (%s,%s))",(me,other,me,other)).fetchone(): raise HTTPException(409,'Invitation already pending')
                c.execute('INSERT INTO arrow_party_invites(id,sender,receiver,expires,presented) VALUES (%s,%s,%s,%s,FALSE)',(secrets.token_hex(16),me,other,now+86400))
            elif action=='present':
                if not body.playing:
                    c.execute("UPDATE arrow_party_invites SET presented=TRUE,expires=%s WHERE id=%s AND receiver=%s AND status='pending' AND NOT presented AND expires>%s",(now+30,target,me,now))
            elif action in ('accept','decline'):
                row=c.execute("SELECT sender FROM arrow_party_invites WHERE id=%s AND receiver=%s AND status='pending' AND presented AND expires>%s",(target,me,now)).fetchone()
                if not row: raise HTTPException(409,'Invitation expired or unavailable')
                sender=row[0]
                if action=='accept':
                    if not friends(me,sender) or membership(me) or membership(sender): raise HTTPException(409,'Party unavailable')
                    c.execute('INSERT INTO arrow_party_members VALUES (%s,%s),(%s,%s)',(me,target,sender,target))
                c.execute('UPDATE arrow_party_invites SET status=%s WHERE id=%s',('accepted' if action=='accept' else 'declined',target))
            elif action=='leave':
                p=membership(me)
                if p:c.execute('DELETE FROM arrow_party_members WHERE party=%s',(p[0],))
            elif action!='poll': raise HTTPException(400,'Unknown action')
            incoming=c.execute("SELECT i.id,i.sender,i.expires,n.nickname,a.picture,i.presented FROM arrow_party_invites i LEFT JOIN arrow_nicknames n ON n.player=i.sender LEFT JOIN arrow_avatars a ON a.player=i.sender WHERE i.receiver=%s AND i.status='pending' ORDER BY i.expires LIMIT 1",(me,)).fetchone()
            outgoing=c.execute('SELECT id,receiver,status,expires,presented FROM arrow_party_invites WHERE sender=%s ORDER BY expires DESC LIMIT 1',(me,)).fetchone()
            activity=c.execute('SELECT playing FROM arrow_party_activity WHERE player=%s AND seen>%s',(outgoing[1],now-15)).fetchone() if outgoing else None
            p=membership(me); members=[]
            if p: members=[{'id':str(i),'name':n or 'Player #'+str(i)} for i,n in c.execute('SELECT m.player,n.nickname FROM arrow_party_members m LEFT JOIN arrow_nicknames n ON n.player=m.player WHERE m.party=%s',(p[0],))]
            profiles=profile_cards275(c,[m['id'] for m in members]+([incoming[1]] if incoming else []),viewer=me)
            for member in members:
                member['profile275']=profiles.get(member['id'])
            return {'incoming':{'id':incoming[0],'sender':str(incoming[1]),'remaining':max(0,incoming[2]-now),'name':incoming[3] or 'Player #'+str(incoming[1]),'picture':incoming[4],'frame275':profiles.get(str(incoming[1]),{}).get('frame'),'presented':incoming[5]} if incoming else None,'outgoing':{'id':outgoing[0],'receiver':str(outgoing[1]),'status':outgoing[2],'presented':outgoing[4],'playing':bool(activity and activity[0])} if outgoing else None,'members':members}
    except psycopg.Error: raise HTTPException(503,'Party database unavailable')


def match_names154(a,b):
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=5) as c:
            return {str(i):n for i,n in c.execute('SELECT player,nickname FROM arrow_nicknames WHERE player IN (%s,%s)',(a,b))}
    except (psycopg.Error,KeyError):
        return {}


def match_avatars156(a,b):
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=5) as c:
            return {str(i):pic for i,pic in c.execute('SELECT player,picture FROM arrow_avatars WHERE player IN (%s,%s)',(a,b))}
    except (psycopg.Error,KeyError):
        return {}


def match_profiles275(players, public_only=False):
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=5) as c:
            cards=profile_cards275(c,players,public_only=public_only)
            for p,pic in c.execute("SELECT a.player,a.picture FROM arrow_avatars a JOIN arrow_royal182 r ON r.player=a.player WHERE a.player=ANY(%s) AND (NOT %s OR r.settings->>'public'='true')",(list(map(int,players)),public_only)):
                cards.setdefault(str(p),{})['picture']=pic
            return cards
    except (psycopg.Error,KeyError):
        return {}


def team_party_players(player):
    """Use current party membership for the same-team join shortcut."""
    try:
        with psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=5) as conn:
            return {
                str(row[0]) for row in conn.execute(
                    'SELECT player FROM arrow_party_members WHERE party='
                    '(SELECT party FROM arrow_party_members WHERE player=%s)', (player,)
                )
            }
    except (psycopg.Error, KeyError):
        return set()


install_team_routes(app, lookup_play, can_pair, match_names154, team_party_players, match_profiles275)

install_ranked(app,lookup_player)

install_royal(app, lookup_player, blocked)


@app.on_event('startup')
def migrate187():
    check_catalog()
    if not os.getenv('DATABASE_URL'):
        return
    with psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=10) as conn:
        ensure_accounts(conn)
        auth291.migrate(conn)
        beta298.migrate(conn)
        security272.migrate(conn)
        social_schema(conn)
        ranked_schema(conn)
        migrate_royal(conn)
        migrate_market(conn)
        intelligence.migrate(conn)
        vip268.migrate(conn)
        playbilling289.migrate(conn)
        migrate_gold(conn)
        migrate_mastery_rewards282(conn)
        founding299.migrate(conn)

install_admin(app)

# Lightweight authenticated dashboard bootstrap, independent of the item catalogue.
# Uses the existing allowlist/session check, not a browser-supplied player identity.
from fastapi import Cookie, Response
from administrator import connection as admin_connection, require_admin
@app.get('/admin/api/session2781')
def admin_session2781(response: Response, arrow_admin187: str = Cookie(default='')):
    response.headers['Cache-Control'] = 'no-store'
    try:
        with admin_connection() as conn:
            actor = require_admin(conn, arrow_admin187)
            return {'player': str(actor)}
    except psycopg.Error:
        raise HTTPException(503, 'Administrator service temporarily unavailable') from None

@app.middleware('http')
async def hotem_no_cache291(request,call_next):
    response=await call_next(request)
    if request.url.path.startswith('/account/hotem/'):
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
    return response

auth291.install(app,find_account)
beta298.install(app,find_account)
security272.install(app, lookup_player)
install_payments(app, lookup_player)
vip268.install(app, lookup_player)
playbilling289.install(app, lookup_player)
intelligence.install(app, lookup_player)
team189.install(app, lookup_play, team_party_players, can_pair, match_profiles275)
intelligence.practice(app,lookup_play)

import coop203
coop203.install(app,lookup_play,can_pair)

mastery202.install_build217(app,lookup_player)

from skins232 import install as install_skins232
install_skins232(app,lookup_player)

combo234.install(app,lookup_player)
