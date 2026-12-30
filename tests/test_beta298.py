"""V298 unit tests, and optional integration tests against a disposable PostgreSQL database."""
import os,secrets,unittest
from datetime import datetime,timezone
from unittest.mock import patch
from fastapi import HTTPException
import beta298

class UnitBeta298(unittest.TestCase):
    def test_email_and_csv(self):
        self.assertEqual(beta298.normalize_email(' Tester+beta@Example.COM '),'tester+beta@example.com')
        for email in ['bad','a@b','x\n@example.com','a..b@example.com','=1@example.com','a@b..com']:
            with self.assertRaises(HTTPException):beta298.normalize_email(email)
        self.assertEqual(beta298.csv_bytes(['b@example.com','a@example.com','a@example.com']),b'a@example.com\r\nb@example.com\r\n')
    def test_strict_consent(self):
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            beta298.Application(token='a'*64,email='a@example.com',consent='true',commitment=True,adult=True)
    def test_private_serialization(self):
        now=datetime.now(timezone.utc)
        out=beta298.serialize((6,'a@example.com','Android','pending',now,now,None,None,'',None))
        self.assertEqual(out['player'],'6')
        self.assertEqual(out['status'],'pending')
        self.assertNotIn('token',out)

@unittest.skipUnless(os.getenv('HOTEM_TEST_DATABASE_URL'),'Disposable PostgreSQL required')
class Beta298DB(unittest.TestCase):
    def test_full_lifecycle(self):
        import psycopg, main, administrator
        from fastapi.testclient import TestClient
        dsn=os.environ['HOTEM_TEST_DATABASE_URL']
        with patch.dict(os.environ,{'DATABASE_URL':dsn,'ARROW_ADMIN_GOOGLE_SUBS':'beta-admin'}):
            main.migrate187()
            with psycopg.connect(dsn) as c:
                admin=c.execute("INSERT INTO arrow_guest_accounts(credential_hash,google_sub) VALUES(%s,'beta-admin') RETURNING player_id",(secrets.token_hex(32),)).fetchone()[0]
                c.execute('INSERT INTO arrow_admin_sessions187(digest,player) VALUES(%s,%s)',(administrator.digest('beta-admin-test'),admin))
            with TestClient(main.app) as client:
                a,b=secrets.token_hex(32),secrets.token_hex(32)
                def post(path,body,expected=200):
                    r=client.post(path,json=body);self.assertEqual(r.status_code,expected,r.text);return r.json()
                for t in (a,b):post('/account/guest',{'token':t})
                prefix='/account/hotem/beta298/'
                form=dict(token=a,email='Beta298@example.com',device='Test android',consent=True,commitment=True,adult=True)
                post(prefix+'register',dict(form,consent=False),422)
                row=post(prefix+'register',form)['registration'];p=row['player'];self.assertEqual(row['status'],'pending')
                self.assertEqual(post(prefix+'register',form)['registration']['player'],p)
                post(prefix+'register',dict(form,token=b),409)
                self.assertIsNone(post(prefix+'status',{'token':b})['registration'])
                self.assertEqual(client.get('/admin/api/beta298').status_code,401)
                self.assertEqual(client.get('/admin/api/beta298/csv').status_code,401)
                client.cookies.set('arrow_admin187','beta-admin-test')
                self.assertEqual(client.get('/admin/api/beta298/csv').content,b'')
                post('/admin/api/beta298/manage',{'player':p,'action':'approved'})
                self.assertIn(b'beta298@example.com\r\n',client.get('/admin/api/beta298/csv').content)
                reward_path='/admin/api/beta298/reward299'
                post(reward_path,{'player':p,'genuine_participation':False},422)
                post(reward_path,{'player':p,'genuine_participation':True},409)
                with psycopg.connect(dsn) as c:
                    c.execute("UPDATE arrow_guest_accounts SET google_sub=%s WHERE player_id=%s",('beta-reward-tester',p))
                self.assertTrue(post(reward_path,{'player':p,'genuine_participation':True})['granted'])
                self.assertFalse(post(reward_path,{'player':p,'genuine_participation':True})['granted'])
                with psycopg.connect(dsn) as c:
                    self.assertEqual(c.execute('SELECT gold,gems FROM arrow_wallet157 WHERE player=%s',(p,)).fetchone(),(1000,100))
                    self.assertTrue(c.execute("SELECT 1 FROM arrow_owned157 WHERE player=%s AND item='founding_tester299'",(p,)).fetchone())
                post('/admin/api/beta298/manage',{'player':p,'action':'invited'})
                self.assertEqual(post(prefix+'status',{'token':a})['registration']['status'],'invited')
                post(prefix+'feedback',{'token':a,'feedback':'Test issue'})
                self.assertEqual(client.get('/admin/api/beta298').json()['rows'][0]['feedback'],'Test issue')
                post('/admin/api/beta298/manage',{'player':p,'action':'installed'})
                post(prefix+'withdraw',{'token':a})
                self.assertIsNone(post(prefix+'status',{'token':a})['registration'])
                self.assertTrue(post(prefix+'status',{'token':a})['reward299'])
                self.assertFalse(post(reward_path,{'player':p,'genuine_participation':True})['granted'])
                self.assertNotIn(b'beta298@example.com',client.get('/admin/api/beta298/csv').content)

if __name__=='__main__':unittest.main()
