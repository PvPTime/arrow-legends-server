"""Owner shortcut tests at the HTTP boundary using an isolated database fixture.

The production database and Google OAuth remain separately deployed; the fixture
checks that the route relies on the server-resolved credential and allowlist,
not on IDs or flags in the browser.
"""
import hashlib
from contextlib import nullcontext
import psycopg
import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import administrator as admin

OWNER='a'*64
DEVICE='b'*64
OTHER='c'*64
UNKNOWN='d'*64
GUEST='e'*64
PORTAL='p'*64
PORTAL_OTHER='q'*64

class Rows:
    def __init__(self, rows): self.rows=rows
    def fetchone(self): return self.rows[0] if self.rows else None
    def fetchall(self): return self.rows

class FixtureDB:
    def __init__(self):
        self.accounts={6:'owner-google',7:'other-google',8:None}
        self.credentials={admin.digest(OWNER):6,admin.digest(DEVICE):6,admin.digest(OTHER):7,admin.digest(GUEST):8}
        self.sessions={admin.digest(PORTAL):6,admin.digest(PORTAL_OTHER):7}
        self.diagnostic_reads=0
        self.presence_reads=0
        self.presence_exists=True
        self.presence_failure=False
        self.presence_count=3
    def __enter__(self): return self
    def __exit__(self,*_): pass
    def transaction(self): return nullcontext()
    def execute(self,sql,params=()):
        if "to_regclass('arrow_presence')" in sql:
            self.presence_reads+=1
            if self.presence_failure: raise psycopg.OperationalError("fixture failure")
            return Rows([('arrow_presence' if self.presence_exists else None,)])
        if "SELECT count(*) FROM arrow_presence" in sql:
            assert "seen > now() - interval '90 seconds'" in sql
            return Rows([(self.presence_count,)])
        if 'SELECT a.player_id,a.google_sub FROM' in sql:
            owner,digest,device_digest=params
            assert digest==device_digest and len(digest)==64
            player=self.credentials.get(digest)
            return Rows([(player,self.accounts[player])] if player==owner else [])
        if 'UPDATE arrow_admin_sessions187' in sql:
            digest,allowed=params
            player=self.sessions.get(digest)
            return Rows([(player,)] if player and self.accounts[player] in allowed else [])
        if 'count(*) FILTER (WHERE google_sub IS NOT NULL)' in sql:
            self.diagnostic_reads+=1
            return Rows([(3,2)])
        if 'SELECT mode,count(DISTINCT id)' in sql:return Rows([('Solo',4),('Team',2)])
        if 'SELECT count(*) FROM arrow_market_items187' in sql:return Rows([(9,)])
        if 'SELECT count(*) FROM arrow_market_activity187' in sql:return Rows([(7,)])
        if 'SELECT a.player_id::text' in sql:
            after,player,again,search,*_=params
            assert player==again
            return Rows([(str(p),'Player',bool(g),0,0) for p,g in self.accounts.items()
                         if p>after and (player is None or p==player)])
        raise AssertionError(sql)

class Owner260(unittest.TestCase):
    def setUp(self):
        self.db=FixtureDB()
        self.enterContext(patch.dict(os.environ,{'ARROW_ADMIN_GOOGLE_SUBS':'owner-google,other-google'}))
        self.enterContext(patch.object(admin,'connection',return_value=self.db))
        app=FastAPI()
        admin.install(app)
        self.http=self.enterContext(TestClient(app,base_url='https://testserver'))
    def status(self, token, **extra):
        return self.http.post('/account/admin260',json={'token':token,**extra})
    def test_owner_and_device(self):
        for token in (OWNER,DEVICE):
            r=self.status(token)
            self.assertEqual(r.json(),{'admin':True})
            self.assertEqual(r.headers['Cache-Control'],'no-store')
            self.assertNotIn('set-cookie',r.headers)
    def test_online_count_only_owner_opt_in(self):
        for token in (OWNER, DEVICE):
            r=self.status(token, include_online=True)
            self.assertEqual(r.json(),{'admin':True,'online_players':3})
            self.assertEqual(r.headers['Cache-Control'],'no-store')
            self.assertNotIn('set-cookie',r.headers)
        reads=self.db.presence_reads
        for token in (OTHER,UNKNOWN,GUEST):
            self.assertEqual(self.status(token,include_online=True,player_id=6,admin=True).json(),{'admin':False})
        self.assertEqual(self.db.presence_reads,reads)
        self.assertEqual(self.status(OWNER).json(),{'admin':True})
        self.assertEqual(self.db.presence_reads,reads)
        self.db.presence_count=0
        self.assertEqual(self.status(OWNER,include_online=True).json()['online_players'],0)
        self.db.presence_exists=False
        self.assertEqual(self.status(OWNER,include_online=True).json()['online_players'],0)
        self.db.presence_failure=True
        self.assertEqual(self.status(OWNER,include_online=True).json(),{'admin':True,'online_players':None})
        with patch.dict(os.environ,{'ARROW_ADMIN_GOOGLE_SUBS':'other-google'}):
            self.assertEqual(self.status(OWNER,include_online=True).json(),{'admin':False})
    def test_forgery_and_non_owner(self):
        for token in (OTHER,UNKNOWN,GUEST):
            self.assertEqual(self.status(token,player_id=6,admin=True).json(),{'admin':False})
        for token in ('6','bad','a'*63,'A'*64):
            self.assertEqual(self.status(token).status_code,422)
    def test_unlinked_and_revocation(self):
        self.db.accounts[6]=None
        self.assertFalse(self.status(OWNER).json()['admin'])
        self.db.accounts[6]='owner-google'
        with patch.dict(os.environ,{'ARROW_ADMIN_GOOGLE_SUBS':'other-google'}):
            self.assertFalse(self.status(OWNER).json()['admin'])
            self.http.cookies.set(admin.COOKIE,PORTAL)
            self.assertEqual(self.http.get('/admin/api/diagnostics260').status_code,401)
    def test_visibility_does_not_create_admin_session(self):
        self.assertTrue(self.status(OWNER).json()['admin'])
        self.assertEqual(self.http.get('/admin/api/diagnostics260').status_code,401)
        self.assertEqual(self.http.get('/admin/api/players?player=6').status_code,401)
        self.assertEqual(self.db.diagnostic_reads,0)
        self.http.cookies.set(admin.COOKIE,PORTAL)
        self.assertEqual(self.http.get('/admin/api/diagnostics260').json()['recorded_matches_24h'],{'Solo':4,'Team':2})
        self.assertEqual(self.http.get('/admin/api/players?player=6').json()[0][0],'6')
        self.assertEqual(self.http.get('/admin/api/players?player=9223372036854775808').status_code,422)
    def test_preserve_existing_allowlisted_admin(self):
        self.assertFalse(self.status(OTHER).json()['admin'])
        self.http.cookies.set(admin.COOKIE,PORTAL_OTHER)
        self.assertEqual(self.http.get('/admin/api/diagnostics260').status_code,200)

if __name__=='__main__':unittest.main()
