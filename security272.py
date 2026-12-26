"""V272 defence in depth. Limits are local to each worker, not a substitute for edge protection."""
import play273
import hashlib
import json
import re
import threading
import time
from collections import Counter, OrderedDict
from fastapi import Cookie, HTTPException, Response
from pydantic import BaseModel, Field
from typing import Literal

GAME_ORIGIN = 'https://spring-queen-3987.kgilaitis.workers.dev'
WEBHOOKS = {'/api/stripe/webhook', '/market187/stripe-webhook'}
_guard = threading.Lock()
_counts = Counter()
_buckets = OrderedDict()
_sockets = Counter()

def record(kind):
    with _guard:
        _counts[kind] += 1

def counters():
    with _guard:
        return dict(_counts)

def allow(key, rate, burst):
    now = time.monotonic()
    with _guard:
        available, last = _buckets.pop(key, (burst, now))
        available = min(burst, available + max(0, now-last)*rate)
        accepted = available >= 1
        _buckets[key] = (available-int(accepted), now)
        while len(_buckets) > 8192:
            _buckets.popitem(last=False)
        return accepted

class SecurityMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        kind = scope['type']
        if kind not in ('http', 'websocket'):
            return await self.app(scope, receive, send)
        path = scope.get('path', '')
        peer = (scope.get('client') or ('unknown',))[0]
        headers = dict(scope.get('headers', ()))
        if kind == 'websocket':
            origin = headers.get(b'origin')
            # Native clients and protocol tests may omit Origin. Authentication is still required.
            if origin and origin not in [allowed.encode() for allowed in play273.origins()]:
                record('socket_origin_rejected')
                return await send({'type':'websocket.close','code':1008})
            if not allow(('socket',peer), 2, 30):
                record('socket_rate_limited')
                return await send({'type':'websocket.close','code':1008})
            with _guard:
                admitted = _sockets[peer] < 64 and sum(_sockets.values()) < 1024
                if admitted:
                    _sockets[peer] += 1
            if not admitted:
                record('socket_capacity_limited')
                return await send({'type':'websocket.close','code':1013})
            budget, last, closed = 100., time.monotonic(), False
            async def bounded_receive():
                nonlocal budget,last,closed
                if closed:
                    return {'type':'websocket.disconnect','code':1008}
                message = await receive()
                if message['type'] == 'websocket.receive':
                    payload = message.get('text')
                    size = len(payload.encode('utf-8')) if isinstance(payload,str) else len(message.get('bytes') or b'')
                    now = time.monotonic()
                    budget = min(100., budget + (now-last)*30)
                    last = now
                    code = 1009 if size > (2_000_000 if path in ('/ws','/ws/team') else 65536) else 1008 if budget < 1 or payload is None else None
                    if code:
                        record('socket_message_rejected')
                        closed = True
                        await send({'type':'websocket.close','code':code})
                        return {'type':'websocket.disconnect','code':code}
                    budget -= 1
                return message
            async def safe_send(message):
                if not closed:
                    await send(message)
            try:
                return await self.app(scope, bounded_receive, safe_send)
            finally:
                with _guard:
                    _sockets[peer] -= 1
                    if not _sockets[peer]:
                        del _sockets[peer]

        # Stripe signature verification, raw bodies, and its retry policy stay independent.
        method=scope.get('method')
        if path in WEBHOOKS or (method not in ('POST','PUT','PATCH','DELETE') and not (method=='GET' and (path.startswith('/admin/api/') or path.startswith('/admin/oauth/')))):
            return await self.app(scope,receive,send)
        async def reject(code, category, detail):
            record(category)
            body=json.dumps({'detail':detail}).encode()
            hs=[(b'content-type',b'application/json'),(b'content-length',str(len(body)).encode()),(b'cache-control',b'no-store')]
            if code==429: hs.append((b'retry-after',b'10'))
            await send({'type':'http.response.start','status':code,'headers':hs})
            await send({'type':'http.response.body','body':body})
        auth=path.startswith('/account/hotem/') or path in ('/account/guest','/account/google','/admin/api/login','/admin/api/challenge')
        checkout=path in ('/vip268/checkout','/market187/checkout','/vip268/portal','/vip268/cancel-checkout')
        group='auth' if auth else 'checkout' if checkout else 'general'
        rate,burst=(1.5,30) if auth else (1,12) if checkout else (10,100)
        if not allow(('ip',peer,group),rate,burst):
            return await reject(429,'http_rate_limited','Too many requests. Please wait and retry.')
        if method=='GET':return await self.app(scope,receive,send)
        cap=8*1024*1024 if path=='/admin/api/upload' else 512*1024 if path=='/practice189' else 256*1024
        try:
            length=int(headers.get(b'content-length',b'0'))
            if length<0:raise ValueError()
        except ValueError:
            return await reject(400,'invalid_http_request','Invalid content length')
        if length>cap:
            return await reject(413,'http_size_limited','Request too large')
        body=bytearray()
        while True:
            message=await receive()
            if message['type']=='http.disconnect':return
            if message['type']!='http.request':return
            body.extend(message.get('body',b''))
            if len(body)>cap:
                return await reject(413,'http_size_limited','Request too large')
            if not message.get('more_body'):break
        if b'application/json' in headers.get(b'content-type',b''):
            try:
                payload=json.loads(body)
                token=payload.get('token') if isinstance(payload,dict) else None
            except (ValueError,RecursionError,UnicodeError):
                return await reject(400,'invalid_http_request','Invalid JSON')
            if isinstance(token,str) and re.fullmatch(r'[0-9a-f]{64}',token):
                digest=hashlib.sha256(token.encode()).digest()
                r,b=(.2,4) if checkout else (3,50)
                if not allow(('credential',digest,group),r,b):
                    return await reject(429,'credential_rate_limited','Too many requests. Please wait and retry.')
        forwarded=False
        async def replay():
            nonlocal forwarded
            if not forwarded:
                forwarded=True
                return {'type':'http.request','body':bytes(body),'more_body':False}
            return await receive()
        return await self.app(scope,replay,send)

def migrate(c):
    c.execute('''CREATE TABLE IF NOT EXISTS arrow_security272 (
        singleton INT PRIMARY KEY CHECK(singleton=1),
        mode TEXT NOT NULL DEFAULT 'open' CHECK(mode IN ('open','invite_only')),
        revision BIGINT NOT NULL DEFAULT 0
    )''')
    c.execute("INSERT INTO arrow_security272(singleton,mode) VALUES(1,'open') ON CONFLICT DO NOTHING")
    c.execute('''CREATE TABLE IF NOT EXISTS arrow_beta272 (
        player BIGINT PRIMARY KEY REFERENCES arrow_guest_accounts(player_id) ON DELETE CASCADE,
        added TIMESTAMPTZ NOT NULL DEFAULT now()
    )''')

def value(row,key,index=0):
    return row[key] if isinstance(row,dict) else row[index]

def state(c, locked=False):
    row=c.execute('SELECT mode,revision FROM arrow_security272 WHERE singleton=1'+(' FOR UPDATE' if locked else '')).fetchone()
    if not row: raise HTTPException(503,'Security configuration unavailable')
    return dict(mode=value(row,'mode'),revision=int(value(row,'revision',1)))

def is_tester(c, player):
    return bool(c.execute('SELECT player FROM arrow_beta272 WHERE player=%s',(player,)).fetchone())

def owner(c,player):
    from administrator import owner_menu_allowed260
    row=c.execute('SELECT google_sub FROM arrow_guest_accounts WHERE player_id=%s',(player,)).fetchone()
    return bool(row and owner_menu_allowed260(player,value(row,'google_sub')))

def play_allowed(c, player):
    return (not play273.PLAY_CONTEXT.get() and state(c)['mode']=='open') or owner(c,player) or is_tester(c,player)

class Auth(BaseModel):
    token:str=Field(pattern=r'^[0-9a-f]{64}$')

class Change(BaseModel):
    expected_revision:int=Field(strict=True,ge=0,le=9007199254740991)

class Mode(Change):
    mode:Literal['open','invite_only']
    confirmation:Literal['OPEN','INVITE ONLY']

class Tester(Change):
    player:str=Field(pattern=r'^[1-9][0-9]{0,18}$')
    enabled:bool=Field(strict=True)

def install(app, lookup):
    from administrator import connection, require_admin, audit
    def admin(c,token):
        actor=require_admin(c,token)
        if not owner(c,actor):
            raise HTTPException(403,'Verified owner required')
        return actor
    def check(c,q):
        existing=state(c,True)
        if existing['revision']!=q.expected_revision:
            raise HTTPException(409,'Security settings changed. Refresh before saving.')
        return existing
    @app.post('/security272/status')
    def status(q:Auth,response:Response):
        response.headers['Cache-Control']='no-store'
        p=lookup(q.token)
        if not p:raise HTTPException(401,'Connect your account')
        with connection() as c:
            s=state(c)
            return dict(mode='invite_only' if play273.PLAY_CONTEXT.get() else s['mode'],tester=is_tester(c,p),online_allowed=play_allowed(c,p))
    @app.get('/admin/api/security272')
    def read(arrow_admin187:str=Cookie(default='')):
        with connection() as c:
            admin(c,arrow_admin187)
            return dict(**state(c),testers=[str(value(r,'player')) for r in c.execute('SELECT player FROM arrow_beta272 ORDER BY player LIMIT 1000').fetchall()],counters=counters())
    @app.post('/admin/api/security272/mode')
    def change(q:Mode,arrow_admin187:str=Cookie(default='')):
        with connection() as c:
            actor=admin(c,arrow_admin187); old=check(c,q)
            if q.confirmation!=('OPEN' if q.mode=='open' else 'INVITE ONLY'):
                raise HTTPException(422,'Type the requested confirmation')
            if q.mode!=old['mode']:
                c.execute('UPDATE arrow_security272 SET mode=%s,revision=revision+1 WHERE singleton=1',(q.mode,))
                audit(c,actor,'security272_mode',old=old,new=state(c))
            return state(c)
    @app.post('/admin/api/security272/tester')
    def tester(q:Tester,arrow_admin187:str=Cookie(default='')):
        p=int(q.player)
        if p>9223372036854775807:raise HTTPException(422,'Invalid player ID')
        with connection() as c:
            actor=admin(c,arrow_admin187);check(c,q)
            if str(actor)==q.player:raise HTTPException(422,'Owner is not a beta tester')
            prior=is_tester(c,p)
            if q.enabled and not prior:
                # Serialize the tester switch with both pre-existing live
                # checkout locks so new sessions cannot be created mid-switch.
                # Previously issued Checkout links and subscriptions are untouched.
                c.execute('SELECT pg_advisory_xact_lock(%s)',(268001,))
                c.execute('SELECT pg_advisory_xact_lock(%s)',(270001,))
                row=c.execute('SELECT (google_sub IS NOT NULL OR EXISTS(SELECT 1 FROM arrow_hotem_auth291 h WHERE h.player_id=arrow_guest_accounts.player_id AND NOT h.disabled)) AS google_sub FROM arrow_guest_accounts WHERE player_id=%s',(p,)).fetchone()
                if not row or not value(row,'google_sub'):raise HTTPException(422,'Player must have a permanent account')
                count=c.execute('SELECT count(*) AS total FROM arrow_beta272').fetchone()
                if value(count,'total')>=1000:raise HTTPException(409,'Beta list is full')
                c.execute('INSERT INTO arrow_beta272(player) VALUES(%s)',(p,))
            elif not q.enabled and prior:
                if c.execute('SELECT 1 FROM arrow_hotem_auth291 WHERE player_id=%s AND reviewer',(p,)).fetchone(): raise HTTPException(409,'Disable reviewer credentials instead')
                c.execute('DELETE FROM arrow_beta272 WHERE player=%s',(p,))
            if q.enabled!=prior:
                c.execute('UPDATE arrow_security272 SET revision=revision+1 WHERE singleton=1')
                audit(c,actor,'security272_tester',old={'player':q.player,'enabled':prior},new={'player':q.player,'enabled':q.enabled})
            return state(c)
