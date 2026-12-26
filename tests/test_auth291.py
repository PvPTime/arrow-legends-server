"""Run against a disposable PostgreSQL database, never production."""
import os, secrets, unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import psycopg
import auth291, main, security272, administrator

@unittest.skipUnless(os.getenv('HOTEM_TEST_DATABASE_URL'),'Disposable PostgreSQL required')
class Auth291(unittest.TestCase):
    def test_https_email_transport(self):
        with patch.dict(os.environ,{'HOTEM_RESEND_API_KEY':'test-only','HOTEM_EMAIL_FROM':'HOTEM <accounts@example.com>'}),patch('requests.post') as send:
            auth291.send_email('tester@example.com','test-code','reset')
            args,kwargs=send.call_args
            self.assertEqual(args[0],'https://api.resend.com/emails')
            self.assertEqual(kwargs['json']['to'],['tester@example.com'])
            self.assertIn('test-code',kwargs['json']['text'])
            send.return_value.raise_for_status.assert_called_once()
    def test_lifecycle(self):
        dsn=os.environ['HOTEM_TEST_DATABASE_URL']
        beta='https://hotem-arrows-beta.kgilaitis.workers.dev'
        with patch.dict(os.environ,{'DATABASE_URL':dsn,'HOTEM_PLAY_ORIGIN':beta,'GOOGLE_CLIENT_ID':'test','ARROW_ADMIN_GOOGLE_SUBS':'legacy-owner'}):
            with psycopg.connect(dsn) as c:
                main.ensure_accounts(c);main.ranked_schema(c)
                legacy='a'*64
                p=c.execute("INSERT INTO arrow_guest_accounts(credential_hash,google_sub) VALUES(%s,'legacy-owner') RETURNING player_id",(auth291.digest(legacy),)).fetchone()[0]
                c.execute('INSERT INTO arrow_wallet157(player,gold,gems) VALUES(%s,100,200)',(p,))
                c.execute('INSERT INTO arrow_rank157(player,season,rating,wins) VALUES(%s,1,1300,5)',(p,))
            main.migrate187();main.migrate187()
            with psycopg.connect(dsn) as c:
                c.execute('INSERT INTO arrow_admin_sessions187(digest,player) VALUES(%s,%s)',(administrator.digest('admin-test'),p))
            sent={}
            def mail(email,code,purpose):sent[(email,purpose)]=code
            security272._buckets.clear()
            with TestClient(main.app) as client,patch.object(auth291,'send_email',mail),patch('google.oauth2.id_token.verify_oauth2_token',return_value={'sub':'legacy-owner'}):
                def post(path,body,expected=200,**kwargs):
                    res=client.post(path,json=body,**kwargs)
                    self.assertEqual(res.status_code,expected,(path,res.text));return res.json()
                def account(path,body,expected=200,**kwargs):
                    return post('/account/hotem/'+path,body,expected,**kwargs)
                pw='A secure password 29!'
                self.assertEqual(post('/account/guest',{'token':legacy})['player_id'],str(p))
                account('register',{'token':legacy,'username':'legacy_player','email':'legacy@example.com'})
                code=sent['legacy@example.com','register']
                guest=secrets.token_hex(32);post('/account/guest',{'token':guest})
                account('complete',{'token':guest,'code':code,'password':pw},403)
                registered=account('complete',{'token':legacy,'code':code,'password':pw})
                self.assertEqual(registered['player_id'],str(p));self.assertTrue(registered['google_linked'])
                account('complete',{'token':legacy,'code':code,'password':pw},400)
                logged=account('login',{'identifier':'LEGACY_PLAYER','password':pw},headers={'Origin':beta})
                self.assertEqual(logged['player_id'],str(p));self.assertEqual(main.lookup_player(logged['token'],True),str(p))
                self.assertEqual(post('/account/google',{'token':guest,'credential':'google-test','mode':'signin'})['player_id'],str(p))
                # Failures across username and email share the same durable counter.
                bad={'password':'invalid-password'}
                account('login',dict(identifier='legacy_player',**bad),401)
                account('login',dict(identifier='legacy@example.com',**bad),401)
                self.assertEqual(account('login',{'identifier':'legacy_player','password':pw})['player_id'],str(p))
                for alias in ['legacy_player','legacy@example.com']:
                    account('login',dict(identifier=alias,**bad),401)
                res=client.post('/account/hotem/login',json=dict(identifier='LEGACY_PLAYER',**bad))
                self.assertEqual(res.status_code,429);self.assertEqual(res.headers.get('retry-after'),'300')
                with psycopg.connect(dsn) as c:
                    expires=c.execute("SELECT failures,extract(epoch FROM locked_until-clock_timestamp()) FROM arrow_hotem_login294 WHERE bucket=%s",(auth291.login_bucket(p),)).fetchone()
                    self.assertEqual(expires[0],3);self.assertGreater(expires[1],290);self.assertLessEqual(expires[1],300)
                account('login',{'identifier':'legacy@example.com','password':pw},429,headers={'Origin':beta})
                # Recovery works even while the password sign-in is locked.
                account('recover',{'email':'legacy@example.com'})
                code=sent['legacy@example.com','reset']
                account('reset',{'code':code,'password':'New secure password 291!'})
                account('reset',{'code':code,'password':'New secure password 291!'},400)
                self.assertIsNone(main.lookup_player(logged['token']))
                post('/account/guest',{'token':logged['token']},401)
                account('login',{'identifier':'legacy@example.com','password':pw},401)
                fresh=account('login',{'identifier':'legacy@example.com','password':'New secure password 291!'})
                self.assertEqual(fresh['player_id'],str(p))
                with psycopg.connect(dsn) as c:
                    self.assertEqual(c.execute('SELECT gold,gems FROM arrow_wallet157 WHERE player=%s',(p,)).fetchone(),(100,200))
                    self.assertEqual(c.execute('SELECT rating,wins FROM arrow_rank157 WHERE player=%s',(p,)).fetchone(),(1300,5))
                account('logout',{'token':fresh['token']});self.assertIsNone(main.lookup_player(fresh['token']))
                # Password-only registration and Google linking.
                account('register',{'token':guest,'username':'new_player','email':'new@example.com'})
                new=account('complete',{'token':guest,'code':sent['new@example.com','register'],'password':pw})
                self.assertTrue(new['hotem_linked']);self.assertFalse(new['google_linked']);self.assertIsNone(main.lookup_player(guest))
                import vip268
                with psycopg.connect(dsn) as c:self.assertTrue(vip268.linked(c,new['player_id']))
                with patch('google.oauth2.id_token.verify_oauth2_token',return_value={'sub':'new-player-google'}):
                    self.assertTrue(post('/account/google',{'token':new['token'],'credential':'google-test','mode':'link'})['google_linked'])
                # Reset does not remove Google identity or old Google session.
                self.assertEqual(main.lookup_player(legacy),str(p))
                # Reviewer cannot create itself or access admin.
                post('/admin/api/hotem291/reviewer',{'username':'play_reviewer'},401)
                client.cookies.set('arrow_admin187','admin-test')
                reviewer=post('/admin/api/hotem291/reviewer',{'username':'play_reviewer'})
                client.cookies.clear()
                r=account('login',{'identifier':reviewer['username'],'password':reviewer['password']},headers={'Origin':beta})
                self.assertTrue(r['reviewer']);self.assertTrue(r['linked'])
                self.assertEqual(client.get('/admin/static/dialog293.js').status_code,200)
                self.assertTrue(post('/vip268/status',{'token':r['token'],'refresh':False})['reviewer'])
                review_gold=post('/market187/payment-config',{'token':r['token']})
                self.assertTrue(review_gold['reviewer']);self.assertFalse(review_gold['enabled'])
                with psycopg.connect(dsn) as c:
                    self.assertFalse(vip268.active(c,r['player_id']));self.assertFalse(vip268.linked(c,r['player_id']))
                with psycopg.connect(dsn) as c:self.assertTrue(security272.is_tester(c,r['player_id']))
                post('/account/google',{'token':r['token'],'credential':'google-test','mode':'link'},403)
                self.assertEqual(client.get('/admin/api/hotem291',headers={'Origin':beta}).status_code,403)
                self.assertEqual(client.get('/admin/api/hotem291').status_code,401)
                client.cookies.set('arrow_admin187','admin-test')
                self.assertEqual(len(reviewer['password']),7)
                self.assertFalse(any(x in '0O1Il' for x in reviewer['password']))
                # V295: read classification from existing HOTEM rows, not Google status alone.
                for query, expected_id, expected_name in [('play_reviewer',reviewer['player_id'],'play_reviewer'),('NEW@EXAMPLE.COM',new['player_id'],'new_player'),(str(p),str(p),'legacy_player')]:
                    response=client.get('/admin/api/players',params={'q':query})
                    self.assertEqual(response.status_code,200,response.text)
                    rows=response.json()
                    self.assertEqual(len(rows),1)
                    self.assertEqual((rows[0][0],rows[0][5]),(str(expected_id),expected_name))
                    if expected_name=='play_reviewer':
                        self.assertFalse(rows[0][2]);self.assertTrue(rows[0][7]);self.assertFalse(rows[0][8])
                self.assertEqual(client.get('/admin/api/players',params={'q':'no-such-user-295'}).json(),[])
                self.assertEqual(client.get('/admin/api/players',params={'player':p}).json()[0][3:5],[100,200])
                client.cookies.clear()
                self.assertEqual(client.get('/admin/api/players',params={'q':'play_reviewer'}).status_code,401)
                client.cookies.set('arrow_admin187','admin-test')
                rotated=post('/admin/api/hotem291/manage',{'player_id':r['player_id'],'action':'rotate_reviewer'})
                self.assertEqual(len(rotated['password']),7);self.assertNotEqual(rotated['password'],reviewer['password'])
                self.assertIsNone(main.lookup_player(r['token']))
                client.cookies.clear()
                account('login',{'identifier':reviewer['username'],'password':reviewer['password']},401)
                r2=account('login',{'identifier':reviewer['username'],'password':rotated['password']})
                self.assertEqual(r2['player_id'],r['player_id'])
                client.cookies.set('arrow_admin187','admin-test')
                post('/admin/api/hotem291/manage',{'player_id':r2['player_id'],'action':'revoke'})
                self.assertIsNone(main.lookup_player(r2['token']))
                post('/admin/api/hotem291/invite',{'username':'invited','email':'invite@example.com'})
                client.cookies.clear()
                invite=account('accept-invite',{'code':sent['invite@example.com','invite'],'password':pw})
                self.assertTrue(invite['linked'])
                with psycopg.connect(dsn) as c:
                    c.execute("UPDATE arrow_hotem_sessions291 SET expires=now()-interval '1 second' WHERE digest=%s",(auth291.digest(invite['token']),))
                self.assertIsNone(main.lookup_player(invite['token']))
                # Clear process-local burst only, not durable counters.
                security272._buckets.clear()
                for _ in range(2):account('login',{'identifier':'unknown_user','password':pw},401)
                account('login',{'identifier':'unknown_user','password':pw},429)
                account('login',{'identifier':'unknown_user','password':pw},429)
                # Advance just this test bucket, proving expiry resets attempts.
                with psycopg.connect(dsn) as c:
                    c.execute("UPDATE arrow_hotem_login294 SET locked_until=now()-interval '1 second' WHERE bucket=%s",(auth291.login_bucket(None,'unknown_user'),))
                account('login',{'identifier':'unknown_user','password':pw},401)
