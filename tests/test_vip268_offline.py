"""Offline V268 smoke tests. No Stripe API or production database access.

SQLite models the SQL state machine sequentially; PostgreSQL concurrency and
live API behavior are not covered. Run from server root: python tests/test_vip268_offline.py.
"""
import copy, hashlib, hmac, json, os, secrets, sqlite3, sys, tempfile, time, types, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
# Only imports are stubbed when deployment dependencies are not installed;
# all Stripe calls and database connections are mocked below.
try:import psycopg
except ImportError:
    stub=types.ModuleType('psycopg')
    stub.rows=types.ModuleType('psycopg.rows');stub.rows.dict_row=object()
    sys.modules['psycopg']=stub;sys.modules['psycopg.rows']=stub.rows
try:import requests
except ImportError:
    stub=types.ModuleType('requests');stub.RequestException=Exception
    sys.modules['requests']=stub
import vip268 as vip

class DB:
    def __init__(self,path):
        self.c=sqlite3.connect(path)
        self.c.row_factory=lambda cur,row:dict(zip((x[0] for x in cur.description),row))
        self.c.create_function('now',0,lambda:time.strftime('%Y-%m-%dT%H:%M:%S'))
    def execute(self,sql,args=()):
        if 'pg_advisory_xact_lock' in sql:return
        if 'ADD COLUMN IF NOT EXISTS event_type' in sql:
            if not any(r['name']=='event_type' for r in self.c.execute('PRAGMA table_info(arrow_vip_event268)')):
                self.c.execute('ALTER TABLE arrow_vip_event268 ADD COLUMN event_type text')
            return
        sql=sql.replace('%s','?').replace('DEFAULT now()','DEFAULT CURRENT_TIMESTAMP')
        if ';' in sql:return self.c.executescript(sql)
        return self.c.execute(sql,args)
    def __enter__(self):self.c.__enter__();return self
    def __exit__(self,*args):
        try:return self.c.__exit__(*args)
        finally:self.c.close()

class Stripe:
    def __init__(self):self.sessions={};self.subs={};self.invoices={};self.posts=0
    def call(self,method,path,data=None,idem=None):
        if path.startswith('prices/'):
            pid=path.split('/')[1]
            _,amount,interval,count=next(p for p in vip.PLANS.values() if p[0]==pid)
            return {'id':pid,'livemode':True,'active':True,'currency':'gbp','unit_amount':amount,
                    'recurring':{'interval':interval,'interval_count':count},'tax_behavior':'inclusive'}
        if method=='POST' and path=='checkout/sessions':
            self.posts+=1; assert data['managed_payments[enabled]']=='true'
            assert data['metadata[hotem_vip_terms]']=='268.0'
            sid='cs_live_'+secrets.token_hex(8)
            self.sessions[sid]=dict(id=sid,livemode=True,mode='subscription',status='open',
                url='https://checkout.stripe.com/c/pay/'+sid,metadata={'hotem_vip_attempt':data['metadata[hotem_vip_attempt]']},
                client_reference_id=data['client_reference_id'],price=data['line_items[0][price]'],subscription=None)
            return copy.deepcopy(self.sessions[sid])
        if path.startswith('checkout/sessions/'):
            sid=path.split('/')[2]
            if method=='POST':self.sessions[sid]['status']='expired'
            return copy.deepcopy(self.sessions[sid])
        if path.startswith('subscriptions/'):return copy.deepcopy(self.subs[path.split('/')[1]])
        if path.startswith('invoices/'):return copy.deepcopy(self.invoices[path.split('/')[1]])
        if path=='billing_portal/sessions':return {'url':'https://billing.stripe.com/p/session/fixture'}
        raise AssertionError(path)
    def complete(self,sid,paid):
        session=self.sessions[sid];sub='sub_'+secrets.token_hex(8)
        session.update(status='complete',subscription=sub)
        self.subs[sub]=dict(id=sub,livemode=True,customer='cus_fixture'+session['client_reference_id'],
            status='active' if paid else 'incomplete',metadata=session['metadata'],
            items={'has_more':False,'data':[{'price':{'id':session['price']},'quantity':1}]},cancel_at_period_end=False)
        return sub,self.invoice(sub,int(time.time())+86400*30,paid)
    def invoice(self,sub,end,paid):
        s=self.subs[sub];pid=s['items']['data'][0]['price']['id']
        amount=next(p[1] for p in vip.PLANS.values() if p[0]==pid)
        obj=dict(id='in_'+secrets.token_hex(8),livemode=True,customer=s['customer'],status='paid' if paid else 'open',
            currency='gbp',amount_paid=amount if paid else 0,
            parent={'subscription_details':{'subscription':sub,'metadata':s['metadata']}},
            lines={'has_more':False,'data':[{'pricing':{'price_details':{'price':pid}},'quantity':1,'amount':amount,
                    'period':{'start':end-86400*30,'end':end}}]})
        self.invoices[obj['id']]=obj;s['latest_invoice']=obj
        return obj
class Offline(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=str(Path(self.temp.name)/'db.sqlite')
        with DB(self.path) as c:
            c.execute('CREATE TABLE arrow_guest_accounts(player_id bigint PRIMARY KEY,google_sub text)')
            for p,s in [(6,'owner'),(7,'other'),(8,None)]:c.execute('INSERT INTO arrow_guest_accounts VALUES (%s,%s)',(p,s))
            vip.migrate(c)
            vip.migrate(c)
            c.execute("CREATE TABLE arrow_beta272 (player BIGINT PRIMARY KEY)")
            self.assertEqual(vip.stored_mode(c),'closed')
            c.execute("UPDATE arrow_vip_control269 SET mode='owner' WHERE singleton=1")
            c.execute('CREATE TABLE arrow_vip_attempt267(player bigint,paid_until bigint)')
            c.execute('INSERT INTO arrow_vip_attempt267 VALUES (6,9999999999)')
        self.stripe=Stripe()
        self.addCleanup(patch.stopall)
        patch.dict(os.environ,{'STRIPE_SECRET_KEY':'rk_live_fixture','STRIPE_WEBHOOK_SECRET':'whsec_fixture','HOTEM_VIP_CHECKOUT':'owner','ARROW_ADMIN_GOOGLE_SUBS':'owner'}).start()
        patch.object(vip,'connection',lambda:DB(self.path)).start()
        patch.object(vip,'stripe',self.stripe.call).start()
        app=FastAPI();vip.install(app,lambda t:int(t) if t in ('6','7','8') else None)
        self.client=TestClient(app)
    def post(self,path,p=6,**body):return self.client.post('/vip268/'+path,json={'token':str(p),**body})
    def status(self,p=6):return self.post('status',p).json()
    def checkout(self,p=6,plan='monthly',**extra):return self.post('checkout',p,plan=plan,real_money_ack=True,terms_version='268.0',**extra)
    def event(self,typ,obj,valid=True,live=True,eid=None):
        body=json.dumps({'id':eid or 'evt_'+secrets.token_hex(8),'livemode':live,'type':typ,'data':{'object':obj}}).encode()
        now=str(int(time.time()));sig=hmac.new(b'whsec_fixture',now.encode()+b'.'+body,hashlib.sha256).hexdigest()
        return self.client.post('/api/stripe/webhook',content=body,headers={'Stripe-Signature':'t='+now+',v1='+(sig if valid else 'bad')})
    def buy(self,p=6,plan='monthly'):
        r=self.checkout(p,plan);r.raise_for_status();return r.json()['url'].split('/')[-1]
    def test_beta_tester_blocks_new_checkout(self):
        with DB(self.path) as c:
            c.execute("UPDATE arrow_vip_control269 SET mode='public' WHERE singleton=1")
            c.execute("INSERT INTO arrow_beta272 VALUES (7)")
        self.assertFalse(self.status(7)['checkout_available'])
        self.assertEqual(self.checkout(7).status_code,403)
        self.assertEqual(self.stripe.posts,0)
        with DB(self.path) as c:c.execute("DELETE FROM arrow_beta272 WHERE player=7")
        self.assertTrue(self.status(7)['checkout_available'])
    def test_admin_activation(self):
        import vipadmin269 as adm
        from fastapi import HTTPException
        def auth(c,token):
            if token not in ('6','7'):raise HTTPException(401,'Sign in')
            return int(token)
        entries=[{'id':'we_fixture','url':adm.WEBHOOK,'livemode':True,'status':'enabled','enabled_events':sorted(vip.EVENTS)}]
        def provider(method,path,data=None,idem=None):
            if path=='webhook_endpoints':return {'has_more':False,'data':entries}
            return self.stripe.call(method,path,data,idem)
        audit=[]
        app=FastAPI();adm.install(app,lambda:DB(self.path),auth,lambda c,actor,action,*details:audit.append((actor,action,details)))
        client=TestClient(app)
        def mode(m='public',token='6',**fields):
            with DB(self.path) as c:revision=c.execute('SELECT revision FROM arrow_vip_control269').fetchone()['revision']
            return client.post('/admin/api/vip269/mode',cookies={'arrow_admin187':token},json={'mode':m,'expected_revision':revision,**fields})
        good=dict(confirmation='ENABLE PUBLIC CHECKOUT',account_ready=True,policies_ready=True,webhook_ready=True)
        with patch.object(vip,'stripe',provider):
            self.assertEqual(mode(token='7',**good).status_code,403)
            self.assertEqual(mode(token='').status_code,401)
            self.assertEqual(mode().status_code,400)
            self.assertEqual(mode('closed').status_code,200)
            self.assertEqual(self.checkout().status_code,403)
            self.assertEqual(mode(**good).status_code,200)
            self.assertEqual(mode(**good,expected_revision=0).status_code,409)
            self.assertTrue(self.status(7)['checkout_available'])
            self.assertFalse(self.status(8)['checkout_available'])
            with patch.dict(os.environ,{'HOTEM_VIP_EMERGENCY_CLOSE':'1'}):
                self.assertEqual(mode(**good).status_code,409)
                self.assertFalse(self.status(7)['checkout_available'])
            entries[0]['enabled_events']=['invoice.paid']
            self.assertEqual(mode(**good).status_code,409)
            self.assertEqual(mode('closed').status_code,200)
            self.assertFalse(self.status()['checkout_available'])
            self.assertEqual(self.stripe.posts,0)
        self.assertEqual(len(audit),3)

    def test_gate_and_prices(self):
        self.assertFalse(self.status()['active'])
        self.assertEqual(self.status()['founding_left'],100)
        self.assertEqual(len(self.post('verify-prices').json()['verified']),4)
        self.assertEqual(self.post('checkout',plan='monthly').status_code,422)
        self.assertEqual(self.checkout(7).status_code,403)
        self.assertEqual(self.checkout(8).status_code,403)
        with patch.dict(os.environ,{'HOTEM_VIP_EMERGENCY_CLOSE':'1'}):self.assertEqual(self.checkout().status_code,403)
        with patch.dict(os.environ,{'STRIPE_SECRET_KEY':'rk_test_fixture'}):self.assertEqual(self.checkout().status_code,403)
        with DB(self.path) as c:c.execute("UPDATE arrow_vip_control269 SET mode='public' WHERE singleton=1")
        self.buy(7)
        self.assertEqual(self.checkout(8).status_code,403)
        self.assertEqual(self.client.post('/vip267/checkout',json={'token':'6','plan':'monthly'}).status_code,404)
    def test_lifecycle(self):
        sid=self.buy(plan='founding');self.assertEqual(self.buy(plan='founding'),sid);self.assertEqual(self.stripe.posts,1)
        self.assertEqual(self.checkout(plan='monthly').status_code,409)
        sub,inv=self.stripe.complete(sid,False)
        self.event('checkout.session.completed',self.stripe.sessions[sid]).raise_for_status()
        self.assertFalse(self.status()['active'])
        self.stripe.subs[sub]['status']='active'
        end=int(time.time())+86400*30;inv=self.stripe.invoice(sub,end,True)
        self.assertEqual(self.event('invoice.paid',inv,valid=False).status_code,400)
        self.assertEqual(self.event('invoice.paid',inv,live=False).status_code,400)
        for i in range(2):self.event('invoice.paid',inv,eid='evt_duplicate').raise_for_status()
        self.assertTrue(self.status()['active']);self.assertEqual(self.status()['paid_until'],end)
        self.assertEqual(self.status()['founding_left'],99)
        self.assertFalse(self.status(7)['active'])
        with patch.dict(os.environ,{'HOTEM_VIP_CHECKOUT':'closed'}):
            self.assertTrue(self.status()['active']);self.post('portal').raise_for_status()
        self.stripe.subs[sub]['status']='past_due'
        fail=self.stripe.invoice(sub,end+86400*30,False)
        self.event('invoice.payment_failed',fail).raise_for_status()
        self.assertEqual(self.status()['paid_until'],end)
        self.stripe.subs[sub]['status']='active'
        renewal=self.stripe.invoice(sub,end+86400*30,True)
        self.event('invoice.paid',renewal).raise_for_status()
        self.assertEqual(self.status()['paid_until'],end+86400*30)
        renewal['post_payment_credit_notes_amount']=199
        self.event('credit_note.created',{'livemode':True,'invoice':renewal['id']}).raise_for_status()
        self.assertEqual(self.status()['paid_until'],end)
        self.stripe.subs[sub]['cancel_at_period_end']=True
        self.event('customer.subscription.updated',self.stripe.subs[sub]).raise_for_status()
        self.assertTrue(self.status()['cancel_at_end'])
        self.stripe.subs[sub]['status']='canceled'
        self.event('customer.subscription.deleted',self.stripe.subs[sub]).raise_for_status()
        self.event('invoice.paid',inv).raise_for_status()
        self.assertFalse(self.status()['active']);self.assertEqual(self.checkout(plan='founding').status_code,409)
    def test_expired_checkout_and_founding_cap(self):
        sid=self.buy(plan='founding');self.assertEqual(self.status()['founding_left'],99)
        self.stripe.sessions[sid]['status']='expired'
        self.event('checkout.session.expired',self.stripe.sessions[sid]).raise_for_status()
        self.assertEqual(self.status()['founding_left'],100)
        with DB(self.path) as c:
            for n in range(100,200):
                c.execute('INSERT INTO arrow_guest_accounts VALUES(%s,%s)',(n,'fixture'))
                c.execute("INSERT INTO arrow_vip_attempt268(id,player,plan,price,created,status,ever_paid) VALUES(%s,%s,'founding',%s,1,'canceled',true)",(str(n),n,vip.PLANS['founding'][0]))
        self.assertEqual(self.status()['founding_left'],0)
        self.assertEqual(self.checkout(plan='founding').status_code,409)
        self.buy(plan='annual')
    def test_invoice_checks(self):
        sid=self.buy();sub,inv=self.stripe.complete(sid,True)
        row={'price':vip.PLANS['monthly'][0],'plan':'monthly'}
        self.assertGreater(vip.paid_invoice_end(inv,row,sub,inv['customer']),0)
        for k,v in [('livemode',False),('status','open'),('currency','usd'),('amount_paid',0),('customer','cus_wrong')]:
            invalid={**inv,k:v}
            self.assertEqual(vip.paid_invoice_end(invalid,row,sub,inv['customer']),0)
        self.assertEqual(vip.paid_invoice_end(inv,row,'sub_wrong',inv['customer']),0)
if __name__=='__main__':unittest.main()
