"""Offline fixtures only: no production database, API keys or Stripe calls."""
import json, os, sqlite3, sys, types, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI, Request, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import security272 as sec

class Transport(unittest.TestCase):
    def setUp(self):
        sec._buckets.clear();sec._counts.clear()
        app=FastAPI()
        app.add_middleware(sec.SecurityMiddleware)
        @app.post('/echo')
        @app.post('/market187/stripe-webhook')
        @app.post('/market187/checkout')
        async def echo(request:Request):return {'length':len(await request.body())}
        @app.websocket('/team189')
        async def socket(ws:WebSocket):
            await ws.accept()
            try:
                while True:await ws.send_text(await ws.receive_text())
            except WebSocketDisconnect:pass
        self.client=TestClient(app)
    def test_valid_body_and_size(self):
        r=self.client.post('/echo',json={'token':'a'*64});self.assertEqual(r.status_code,200)
        r=self.client.post('/echo',content=b'x'*262145);self.assertEqual(r.status_code,413)
        self.assertEqual(self.client.post('/echo',content=b'{',headers={'Content-Type':'application/json'}).status_code,400)
    def test_chunked_size_limit(self):
        self.assertEqual(self.client.post('/echo',content=iter([b'x'*150000,b'y'*150000])).status_code,413)
    def test_credential_rate_and_webhook_independent(self):
        with patch.object(sec.time,'monotonic',return_value=0):
            for i in range(4):
                self.assertEqual(self.client.post('/market187/checkout',json={'token':'b'*64}).status_code,200)
            r=self.client.post('/market187/checkout',json={'token':'b'*64})
            self.assertEqual(r.status_code,429);self.assertEqual(r.headers.get('retry-after'),'10')
            # signed verification is performed by the actual webhook route; this test checks raw transfer.
            self.assertEqual(self.client.post('/market187/stripe-webhook',content=b'raw body').json()['length'],8)
    def test_socket_origin_and_size(self):
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect('/team189',headers={'Origin':'https://invalid.example'}):pass
        with self.client.websocket_connect('/team189',headers={'Origin':sec.GAME_ORIGIN}) as ws:
            ws.send_text('test');self.assertEqual(ws.receive_text(),'test')
            ws.send_text('x'*65537)
            with self.assertRaises(WebSocketDisconnect) as cm:ws.receive_text()
            self.assertEqual(cm.exception.code,1009)
        self.assertFalse(sec._sockets)

# Use fixture database for policy checks, including owner identity by verified subject.
class DB:
    def __init__(self):
        self.c=sqlite3.connect(':memory:',check_same_thread=False)
        self.c.row_factory=lambda cur,row:dict(zip([x[0] for x in cur.description],row))
        self.c.execute('CREATE TABLE arrow_guest_accounts(player_id INTEGER PRIMARY KEY, google_sub TEXT)')
        self.c.execute('CREATE TABLE arrow_hotem_auth291(player_id INTEGER PRIMARY KEY, disabled BOOLEAN DEFAULT false, reviewer BOOLEAN DEFAULT false)')
        self.c.executemany('INSERT INTO arrow_guest_accounts VALUES (?,?)',[(6,'owner'),(7,'tester'),(8,'other'),(9,None)])
        sec.migrate(self);self.c.commit()
    def execute(self,sql,args=()):
        if "pg_advisory_xact_lock" in sql:return None
        return self.c.execute(sql.replace('%s','?').replace('DEFAULT now()','DEFAULT CURRENT_TIMESTAMP').replace(' FOR UPDATE',''),args)
    def __enter__(self):return self
    def __exit__(self,*args):return self.c.__exit__(*args)

class Beta(unittest.TestCase):
    def setUp(self):
        self.db=DB();self.addCleanup(self.db.c.close)
        self.audit=[]
        # Real owner policy is small and depends on administrator import; use an
        # explicit stand-in for the existing verified Google admin session in this fixture.
        self.module=types.ModuleType('administrator')
        self.module.connection=lambda:self.db
        self.module.owner_menu_allowed260=lambda p,s:str(p)=='6' and s=='owner'
        def require(c,token):
            from fastapi import HTTPException
            if token=='owner-cookie':return 6
            if token=='other-cookie':return 8
            raise HTTPException(401,'Administrator sign-in required')
        self.module.require_admin=require
        self.module.audit=lambda c,p,action,**kw:self.audit.append((p,action,kw))
        self.enterContext(patch.dict(sys.modules,{'administrator':self.module}))
        app=FastAPI();sec.install(app,lambda t:{'a'*64:6,'b'*64:7,'c'*64:8,'d'*64:9}.get(t))
        self.client=TestClient(app)
        self.owner={'arrow_admin187':'owner-cookie'}
    def post(self,path,body,cookies=None):
        self.client.cookies.clear()
        return self.client.post('/admin/api/security272/'+path,json=body,headers={'Cookie':'arrow_admin187='+ (cookies or self.owner)['arrow_admin187']})
    def test_open_default_and_invite_only(self):
        self.assertTrue(sec.play_allowed(self.db,8))
        self.assertEqual(self.post('tester',{'player':'7','enabled':True,'expected_revision':0}).status_code,200)
        self.assertTrue(sec.is_tester(self.db,7))
        self.assertFalse(sec.is_tester(self.db,8))
        self.assertEqual(self.post('mode',{'mode':'invite_only','confirmation':'INVITE ONLY','expected_revision':1}).status_code,200)
        self.assertTrue(sec.play_allowed(self.db,6));self.assertTrue(sec.play_allowed(self.db,7));self.assertFalse(sec.play_allowed(self.db,8))
        stat=self.client.post('/security272/status',json={'token':'b'*64}).json()
        self.assertEqual(stat,{'mode':'invite_only','tester':True,'online_allowed':True})
        self.assertEqual(self.post('tester',{'player':'7','enabled':False,'expected_revision':2}).status_code,200)
        self.assertFalse(sec.play_allowed(self.db,7))
        self.assertEqual(len(self.audit),3)
        # Reopening never removes progress, memberships, or the tester list.
        self.assertEqual(self.post('mode',{'mode':'open','confirmation':'OPEN','expected_revision':3}).status_code,200)
        self.assertTrue(sec.play_allowed(self.db,8))
        sec.migrate(self.db);self.assertEqual(sec.state(self.db)['revision'],4)
    def test_rejects_unauthorized_stale_and_unlinked(self):
        body={'player':'7','enabled':True,'expected_revision':0}
        self.assertEqual(self.post('tester',body,{'arrow_admin187':'bad'}).status_code,401)
        self.assertEqual(self.post('tester',body,{'arrow_admin187':'other-cookie'}).status_code,403)
        self.assertEqual(self.post('tester',{**body,'player':'9'}).status_code,422)
        self.assertEqual(self.post('tester',{**body,'player':'6'}).status_code,422)
        self.assertEqual(self.post('tester',{**body,'expected_revision':1}).status_code,409)
        self.assertEqual(self.post('mode',{'mode':'invite_only','confirmation':'OPEN','expected_revision':0}).status_code,422)
        self.assertFalse(sec.is_tester(self.db,7))

if __name__=='__main__':unittest.main()
