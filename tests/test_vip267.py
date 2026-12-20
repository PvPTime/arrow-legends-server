"""V267 integration tests. Run with a DISPOSABLE PostgreSQL DATABASE_URL.

Stripe API requests are mocked at the transport boundary. No real or Stripe
sandbox requests are sent. Run with HOTEM_VIP_TEST_DISPOSABLE=1.
"""
import copy
import hashlib
import hmac
import json
import os
import secrets
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import psycopg
from fastapi.testclient import TestClient
import main
import vip267 as vip

OWNER_TOKEN='a'*64
OTHER_TOKEN='b'*64
KEY='rk_test_fixture'
SECRET='whsec_fixture_vip'

class StripeFixture:
    def __init__(self):
        self.sessions={};self.subs={};self.invoices={};self.keys={};self.posts=0
    def call(self,method,path,data=None,idem=None):
        if path.startswith('prices/'):
            pid=path.split('/')[1]
            plan=next(p for p in vip.PLANS.values() if p[0]==pid)
            return {'id':pid,'livemode':False,'active':True,'currency':'gbp','unit_amount':plan[1],
                    'recurring':{'interval':plan[2],'interval_count':plan[3]},'tax_behavior':'inclusive'}
        if method=='POST' and path=='checkout/sessions':
            if idem in self.keys:return copy.deepcopy(self.sessions[self.keys[idem]])
            assert data['managed_payments[enabled]']=='true'
            assert data['mode']=='subscription'
            assert data['line_items[0][quantity]']==1
            assert data['metadata[hotem_vip_attempt]']==data['subscription_data[metadata][hotem_vip_attempt]']
            sid='cs_test_'+secrets.token_hex(12);self.keys[idem]=sid;self.posts+=1
            self.sessions[sid]={'id':sid,'livemode':False,'status':'open','mode':'subscription',
                'url':'https://checkout.stripe.com/c/pay/'+sid,
                'metadata':{'hotem_vip_attempt':data['metadata[hotem_vip_attempt]']},
                'client_reference_id':data['client_reference_id'],'subscription':None,'price':data['line_items[0][price]']}
            return copy.deepcopy(self.sessions[sid])
        if path.startswith('checkout/sessions/'):
            sid=path.split('/')[2]
            if method=='POST':
                assert path.endswith('/expire') and self.sessions[sid]['status']=='open'
                self.sessions[sid]['status']='expired'
            return copy.deepcopy(self.sessions[sid])
        if path.startswith('subscriptions/'):
            return copy.deepcopy(self.subs[path.split('/')[1]])
        if path.startswith('invoices/'):
            return copy.deepcopy(self.invoices[path.split('/')[1]])
        if path=='billing_portal/sessions':
            assert data['customer']=='cus_test_owner'
            return {'url':'https://billing.stripe.com/p/session/test'}
        raise AssertionError(path)
    def complete(self,sess,paid=True):
        session=self.sessions[sess]
        sub='sub_'+secrets.token_hex(12)
        session.update(status='complete',subscription=sub,payment_status='paid' if paid else 'unpaid')
        self.subs[sub]={'id':sub,'livemode':False,'customer':'cus_test_owner','status':'active' if paid else 'incomplete',
          'metadata':session['metadata'],'items':{'has_more':False,'data':[{'price':{'id':session['price']},'quantity':1}]},
          'cancel_at_period_end':False}
        inv=self.invoice(sub,int(time.time())+86400*30,paid)
        return sub,inv
    def invoice(self,sub,end,paid):
        obj=self.subs[sub]
        iid='in_'+secrets.token_hex(12)
        inv={'id':iid,'livemode':False,'customer':obj['customer'],'status':'paid' if paid else 'open','currency':'gbp',
            'amount_paid':299 if paid else 0,'parent':{'subscription_details':{'subscription':sub,'metadata':obj['metadata']}},
            'lines':{'has_more':False,'data':[{'pricing':{'price_details':{'price':obj['items']['data'][0]['price']['id']}},
                'quantity':1,'amount':299,'period':{'start':end-86400*30,'end':end}}]}}
        self.invoices[iid]=copy.deepcopy(inv);obj['latest_invoice']=inv
        return inv

@unittest.skipUnless(os.getenv('HOTEM_VIP_TEST_DISPOSABLE')=='1','Requires disposable PostgreSQL')
class VIPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        main.migrate187()
        main.migrate187()
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            for pid,token,sub in [(6,OWNER_TOKEN,'test-owner'),(7,OTHER_TOKEN,'someone-else')]:
                c.execute("""INSERT INTO arrow_guest_accounts(player_id,credential_hash,google_sub) OVERRIDING SYSTEM VALUE
                    VALUES (%s,%s,%s)""",(pid,hashlib.sha256(token.encode()).hexdigest(),sub))
                c.execute('INSERT INTO arrow_wallet157(player,gold,gems) VALUES (%s,123,456)',(pid,))
    def setUp(self):
        self.addCleanup(patch.stopall)
        self.stripe=StripeFixture()
        patch.dict(os.environ,{'STRIPE_SECRET_KEY':KEY,'STRIPE_WEBHOOK_SECRET':SECRET,'ARROW_ADMIN_GOOGLE_SUBS':'test-owner'}).start()
        patch.object(vip,'stripe',side_effect=self.stripe.call).start()
        self.client=TestClient(main.app)
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            c.execute('TRUNCATE arrow_vip_invoice267,arrow_vip_event267,arrow_vip_attempt267')
    def post(self,path,token=OWNER_TOKEN,**data):
        return self.client.post('/vip267/'+path,json={'token':token,**data})
    def status(self,**data):
        r=self.post('status',**data);r.raise_for_status();return r.json()
    def event(self,typ,obj,valid=True,live=False,eid=None):
        body=json.dumps({'id':eid or 'evt_'+secrets.token_hex(12),'livemode':live,'type':typ,'data':{'object':obj}}).encode()
        now=str(int(time.time()));sig=hmac.new(SECRET.encode(),now.encode()+b'.'+body,hashlib.sha256).hexdigest()
        return self.client.post('/api/stripe/webhook',content=body,headers={'Stripe-Signature':f't={now},v1={sig if valid else "bad"}'})
    def buy(self,plan='monthly'):
        r=self.post('checkout',plan=plan);r.raise_for_status();return r.json()['url'].split('/')[-1]
    def test_lifecycle_and_duplicate_events(self):
        self.assertFalse(self.status()['active'])
        self.assertEqual(self.post('verify-prices').json()['verified'],list(vip.PLANS))
        session=self.buy('founding')
        self.assertFalse(self.status()['active'])
        sub,inv=self.stripe.complete(session,paid=False)
        self.event('checkout.session.completed',self.stripe.sessions[session]).raise_for_status()
        self.assertFalse(self.status()['active'])
        self.stripe.subs[sub]['status']='active'
        end=int(time.time())+86400*30
        inv=self.stripe.invoice(sub,end,True)
        self.assertEqual(self.event('invoice.paid',inv,False).status_code,400)
        self.assertEqual(self.event('invoice.paid',inv,live=True).status_code,400)
        eid='evt_duplicate'
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses=list(pool.map(lambda _:self.event('invoice.paid',inv,eid=eid).status_code,range(2)))
        self.assertEqual(statuses,[200,200])
        self.assertTrue(self.status()['active']);self.assertEqual(self.status()['paid_until'],end)
        self.assertTrue(self.status()['founding_used']);self.assertEqual(self.status()['founding_left'],99)
        self.assertEqual(self.post('checkout',plan='monthly').status_code,409)
        self.assertEqual(self.post('portal').json()['url'],'https://billing.stripe.com/p/session/test')
        self.stripe.subs[sub]['status']='past_due'
        failure=self.stripe.invoice(sub,end+86400*30,False)
        self.event('invoice.payment_failed',failure).raise_for_status()
        self.assertTrue(self.status()['active']);self.assertEqual(self.status()['paid_until'],end)
        # Payment failure cannot extend access, a paid renewal can.
        self.stripe.subs[sub]['status']='active'
        new=self.stripe.invoice(sub,end+86400*30,True)
        self.event('invoice.paid',new).raise_for_status()
        self.assertEqual(self.status()['paid_until'],end+86400*30)
        self.stripe.subs[sub]['cancel_at_period_end']=True
        self.event('customer.subscription.updated',self.stripe.subs[sub]).raise_for_status()
        self.assertTrue(self.status()['active']);self.assertTrue(self.status()['cancel_at_end'])
        self.stripe.subs[sub]['status']='canceled'
        self.event('customer.subscription.deleted',self.stripe.subs[sub]).raise_for_status()
        self.event('invoice.paid',inv).raise_for_status() # out-of-order old payment
        self.assertFalse(self.status()['active'])
        self.assertEqual(self.post('checkout',plan='founding').status_code,409)
        self.buy('monthly')
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            self.assertEqual(c.execute('SELECT count(*) FROM arrow_vip_invoice267').fetchone()[0],2)
            self.assertEqual(c.execute('SELECT gold,gems FROM arrow_wallet157 WHERE player=6').fetchone(),(123,456))
    def test_access_security_and_expiry(self):
        self.assertFalse(self.post('status',OTHER_TOKEN).json()['test_available'])
        self.assertEqual(self.post('checkout',OTHER_TOKEN,plan='monthly').status_code,403)
        self.assertEqual(self.post('portal',OTHER_TOKEN).status_code,403)
        self.assertEqual(self.post('checkout','unknown',plan='monthly').status_code,401)
        with patch.dict(os.environ,{'STRIPE_SECRET_KEY':'sk_live_never'}):
            self.assertEqual(self.post('checkout',plan='monthly').status_code,403)
        session=self.buy()
        sub,inv=self.stripe.complete(session)
        self.event('customer.subscription.created',self.stripe.subs[sub]).raise_for_status()
        self.assertTrue(self.status()['active'])
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            self.assertTrue(vip.active(c,6));self.assertFalse(vip.active(c,7))
            c.execute("UPDATE arrow_vip_attempt267 SET paid_until=%s WHERE player=6",(int(time.time())-1,))
        self.assertFalse(self.status()['active'])
    def test_checkout_concurrency_cancel(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            urls=list(pool.map(lambda _:self.buy('quarterly'),range(2)))
        self.assertEqual(urls[0],urls[1]);self.assertEqual(self.stripe.posts,1)
        self.assertTrue(self.status()['pending'])
        self.post('cancel-checkout').raise_for_status()
        self.assertFalse(self.status()['pending'])
        self.buy('annual')
        self.assertEqual(self.stripe.posts,2)
    def test_founding_cap(self):
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            c.execute("""INSERT INTO arrow_guest_accounts(player_id,credential_hash) OVERRIDING SYSTEM VALUE
              SELECT i,'fixture-'||i FROM generate_series(100,199) i ON CONFLICT DO NOTHING""")
            c.execute("""INSERT INTO arrow_vip_attempt267(id,player,plan,price,created,status,ever_paid)
                SELECT 'fixture-'||i,i,'founding',%s,1,'canceled',true FROM generate_series(100,199) i""",(vip.PLANS['founding'][0],))
        self.assertEqual(self.status()['founding_left'],0)
        self.assertEqual(self.post('checkout',plan='founding').status_code,409)
        self.buy('monthly')

if __name__=='__main__':unittest.main()
