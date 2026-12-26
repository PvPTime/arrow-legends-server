"""V292 integration: disposable PostgreSQL only, email and OAuth external calls mocked."""
import os, secrets, unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import psycopg
import auth291, main, security272, administrator

@unittest.skipUnless(os.getenv('HOTEM_TEST_DATABASE_URL'),'Disposable PostgreSQL required')
class Auth292(unittest.TestCase):
    def test_short_code_lifecycle(self):
        dsn=os.environ['HOTEM_TEST_DATABASE_URL']
        with patch.dict(os.environ,{'DATABASE_URL':dsn,'HOTEM_CODE_SECRET':'test-only-secret','GOOGLE_CLIENT_ID':'test','ARROW_ADMIN_GOOGLE_SUBS':'v292-owner'}):
            with psycopg.connect(dsn) as c:
                main.ensure_accounts(c);main.ranked_schema(c)
                legacy='b'*64
                owner=c.execute("INSERT INTO arrow_guest_accounts(credential_hash,google_sub) VALUES(%s,'v292-owner') RETURNING player_id",(auth291.digest(legacy),)).fetchone()[0]
                c.execute('INSERT INTO arrow_wallet157(player,gold,gems) VALUES(%s,111,222)',(owner,))
                c.execute('INSERT INTO arrow_rank157(player,season,rating,wins) VALUES(%s,1,1400,9)',(owner,))
            main.migrate187(); main.migrate187()
            with psycopg.connect(dsn) as c:
                c.execute('INSERT INTO arrow_admin_sessions187(digest,player) VALUES(%s,%s)',(administrator.digest('v292-admin'),owner))
            sent={}
            def mail(email,code,purpose):sent[(email,purpose)]=code
            security272._buckets.clear()
            with TestClient(main.app) as client,patch.object(auth291,'send_email',mail):
                def post(path,body,expected=200):
                    r=client.post(path,json=body);self.assertEqual(r.status_code,expected,(path,r.text));return r.json()
                def api(path,body,expected=200):return post('/account/hotem/'+path,body,expected)
                def guest():
                    token=secrets.token_hex(32);post('/account/guest',{'token':token});return token
                email='v292@example.com';p='sEc6!x'
                api('register',dict(token=legacy,username='v292_owner',email=email,short_code=True))
                code=sent[email,'register'];self.assertRegex(code,r'^\d{6}$')
                with psycopg.connect(dsn) as c:
                    d=c.execute('SELECT digest FROM arrow_hotem_challenges291 WHERE email=%s AND NOT used',(email,)).fetchone()[0]
                    self.assertNotEqual(d,auth291.digest(code));self.assertEqual(d,auth291.code_digest(code,'register',email))
                other=guest()
                api('complete',dict(token=other,email=email,code=code,password=p),403)
                api('complete',dict(token=legacy,email='other@example.com',code=code,password=p),400)
                api('complete',dict(token=legacy,code=code,password=p),422)
                api('complete',dict(token=legacy,email=email,code=code,password='12345'),422)
                reg=api('complete',dict(token=legacy,email=email,code=code,password=p))
                self.assertEqual(reg['player_id'],str(owner));self.assertTrue(reg['google_linked'])
                api('complete',dict(token=legacy,email=email,code=code,password=p),400)
                login=api('login',dict(identifier='v292_owner',password=p));self.assertEqual(login['player_id'],str(owner))
                # Recovery enforces recipient/purpose, expiry, one-time use and session revocation.
                api('recover',dict(email=email,short_code=True));reset=sent[email,'reset'];self.assertRegex(reset,r'^\d{6}$')
                api('reset',dict(email='other@example.com',code=reset,password=p),400)
                api('reset',dict(email=email,code=reset,password='New!22'))
                api('reset',dict(email=email,code=reset,password='New!22'),400)
                self.assertIsNone(main.lookup_player(login['token']))
                fresh=api('login',dict(identifier=email,password='New!22'));self.assertEqual(fresh['player_id'],str(owner))
                self.assertEqual(main.lookup_player(legacy),str(owner))
                with psycopg.connect(dsn) as c:
                    self.assertEqual(c.execute('SELECT gold,gems FROM arrow_wallet157 WHERE player=%s',(owner,)).fetchone(),(111,222))
                    self.assertEqual(c.execute('SELECT rating,wins FROM arrow_rank157 WHERE player=%s',(owner,)).fetchone(),(1400,9))
                # Leading zero, resend invalidation and expiry.
                security272._buckets.clear()
                e2='leading@example.com'
                with patch.object(auth291.secrets,'randbelow',side_effect=[42,43]):
                    api('register',dict(token=other,username='v292_leading',email=e2,short_code=True))
                    self.assertEqual(sent[e2,'register'],'000042')
                    api('register',dict(token=other,username='v292_leading',email=e2,short_code=True))
                api('complete',dict(token=other,email=e2,code='000042',password=p),400)
                with psycopg.connect(dsn) as c:c.execute("UPDATE arrow_hotem_challenges291 SET expires=now()-interval '1 second' WHERE email=%s",(e2,))
                api('complete',dict(token=other,email=e2,code='000043',password=p),400)
                # Six guesses shared by recipient, across differing guesses and IP-independent database state.
                e3='limit292@example.com';limit_guest=guest()
                api('register',dict(token=limit_guest,username='v292_limit',email=e3,short_code=True))
                truth=sent[e3,'register']
                guesses=[f'{n:06d}' for n in range(7) if f'{n:06d}'!=truth][:6]
                for g in guesses:api('complete',dict(token=limit_guest,email=e3,code=g,password=p),400)
                security272._buckets.clear()
                api('complete',dict(token=limit_guest,email=e3,code=truth,password=p),429)
                client.cookies.set('arrow_admin187','v292-admin')
                post('/admin/api/hotem291/invite',dict(username='v292_invite',email='invite292@example.com',short_code=True))
                reviewer=post('/admin/api/hotem291/reviewer',dict(username='reviewer292'))
                client.cookies.clear()
                inv=sent['invite292@example.com','invite'];self.assertRegex(inv,r'^\d{6}$')
                self.assertTrue(api('accept-invite',dict(email='invite292@example.com',code=inv,password=p))['linked'])
                rev=api('login',dict(identifier=reviewer['username'],password=reviewer['password']))
                self.assertTrue(rev['reviewer']);self.assertGreaterEqual(len(reviewer['password']),24)
                self.assertEqual(client.get('/admin/api/hotem291').status_code,401)
