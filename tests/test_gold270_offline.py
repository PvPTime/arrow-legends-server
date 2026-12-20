"""Fixture-only tests: no actual Stripe contact or production DB access."""
from datetime import datetime, timezone
import copy, hashlib, hmac, json, os, sys, sqlite3, time, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_vip268_offline import DB
import payments as g

class Memory:
    def __init__(self):
        self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row
        self.c.create_function('now',0,lambda:'fixture')
        self.c.executescript('''
        CREATE TABLE arrow_market_orders187(id TEXT PRIMARY KEY, player INT,gold INT,amount INT,currency TEXT,live BOOLEAN,stripe_session TEXT,paid TEXT, state TEXT,created TEXT,stripe_price TEXT,request_key TEXT,stripe_intent TEXT,refunded_pence INT,revoked_gold INT,accepted_terms TEXT);
        CREATE TABLE arrow_wallet157(player INT PRIMARY KEY,gold INT DEFAULT 0);
        CREATE TABLE arrow_gold_event270(id TEXT PRIMARY KEY,event_type TEXT);
        INSERT INTO arrow_wallet157 VALUES(6,275);
        ''')
        self.c.execute("INSERT INTO arrow_market_orders187 VALUES(?,6,500,99,'gbp',1,NULL,NULL,'reserved','fixture','price_gold','request',NULL,0,0,'270.0')",('a'*48,))
    def execute(self,sql,args=()):
        return Cursor(self.c.execute(sql.replace('%s','?').replace(' FOR UPDATE',''),args))
class Cursor:
    def __init__(self,c):self.c=c
    def fetchone(self):
        r=self.c.fetchone()
        return dict(r) if r else None

class GoldTests(unittest.TestCase):
    def setUp(self):
        self.db=Memory();self.order='a'*48;self.refunded=0
        self.session=dict(id='cs_live_fixture',livemode=True,mode='payment',currency='gbp',amount_total=99,
            status='complete',payment_status='paid',client_reference_id='6',metadata={'arrow_order':self.order},
            line_items={'data':[{'price':{'id':'price_gold'},'quantity':1}],'has_more':False},
            payment_intent=dict(id='pi_fixture',livemode=True,status='succeeded',amount_received=99,currency='gbp',
                latest_charge=dict(id='ch_fixture',payment_intent='pi_fixture',paid=True,livemode=True,currency='gbp',amount=99,amount_refunded=0)))
        def mock_stripe(method,path,data=None,idem=None):
            if path.startswith('checkout/sessions/'):return copy.deepcopy(self.session)
            if path=='refunds':return dict(data=[dict(id='re_fixture',charge='ch_fixture',currency='gbp',status='succeeded',amount=self.refunded)],has_more=False)
            raise AssertionError(path)
        self.enterContext(patch.object(g,'stripe',side_effect=mock_stripe))
    def settle(self):return g.settle(self.db,g.order_row(self.db,self.order),self.session)
    def balance(self):return self.db.execute('SELECT gold FROM arrow_wallet157 WHERE player=6').fetchone()['gold']
    def refund(self,amount):
        self.refunded=amount;self.session['payment_intent']['latest_charge']['amount_refunded']=amount
    def test_beta_tester_blocks_new_checkout(self):
        self.db.c.execute('CREATE TABLE arrow_beta272 (player INTEGER PRIMARY KEY)')
        self.db.c.execute('INSERT INTO arrow_beta272 VALUES(6)')
        with patch.object(g,'config',return_value=True),patch.object(g,'emergency_closed',return_value=False):
            self.assertFalse(g.allowed(self.db,6))
        # Already-created paid orders and refunds still settle normally.
        self.settle()
        self.assertEqual(self.balance(),775)
        self.refund(99);self.settle()
        self.assertEqual(self.balance(),275)
    def test_paid_once_and_partial_refund(self):
        self.settle();self.settle()
        self.assertEqual(self.balance(),775)
        self.refund(33);r=self.settle();self.settle()
        self.assertEqual(r['revoked_gold'],166);self.assertEqual(self.balance(),609)
        self.refund(99);r=self.settle()
        self.assertEqual(self.balance(),275);self.assertEqual(g.snapshot_order(r)['state'],'refunded')
    def test_pending_and_mismatch(self):
        self.session.update(payment_status='unpaid')
        self.assertEqual(self.settle()['state'],'pending');self.assertEqual(self.balance(),275)
        self.session.update(payment_status='paid',amount_total=100)
        with self.assertRaises(HTTPException):self.settle()
        self.assertEqual(self.balance(),275)
    def test_unverified_intent(self):
        self.session['payment_intent']['status']='processing'
        with self.assertRaises(HTTPException):self.settle()
        self.assertEqual(self.balance(),275)
    def test_shortfall(self):
        self.settle();self.db.execute('UPDATE arrow_wallet157 SET gold=10 WHERE player=6')
        self.refund(99);r=self.settle()
        self.assertEqual(self.balance(),0);self.assertEqual(g.snapshot_order(r)['outstanding_gold'],490)
        self.db.execute('UPDATE arrow_wallet157 SET gold=500 WHERE player=6')
        self.settle();self.assertEqual(self.balance(),500)
        g.settle(self.db,g.order_row(self.db,self.order),self.session,reconcile_refund=True)
        self.assertEqual(self.balance(),10)
    def test_managed_checkout_payload(self):
        row=g.order_row(self.db,self.order)
        row['created']=datetime(2026,12,20,tzinfo=timezone.utc)
        with patch.object(g,'verify_price') as verify, patch.object(g,'stripe',return_value={'id':'cs_live_fixture'}) as stripe:
            self.assertEqual(g.create_session(row)['id'],'cs_live_fixture')
            verify.assert_called_once_with(row)
            method,path,data,idem=stripe.call_args.args
            self.assertEqual((method,path,idem),('POST','checkout/sessions','hotem-gold-'+self.order))
            self.assertEqual(data['managed_payments[enabled]'],'true')
            self.assertNotIn('adaptive_pricing[enabled]',data)
            self.assertNotIn('automatic_tax[enabled]',data)
            self.assertEqual(data['mode'],'payment')
            self.assertEqual(data['line_items[0][price]'],'price_gold')
            self.assertEqual(data['line_items[0][quantity]'],1)
            self.assertEqual(data['metadata[arrow_order]'],self.order)
            self.assertEqual(data['payment_intent_data[metadata][arrow_order]'],self.order)
            self.assertEqual(data['expires_at'],int(row['created'].timestamp())+3600)
    def test_presentment_does_not_change_gbp_validation(self):
        self.session['presentment_details']={'presentment_currency':'eur','presentment_amount':120}
        self.session['payment_intent']['presentment_details']=copy.deepcopy(self.session['presentment_details'])
        self.settle();self.settle()
        self.assertEqual(self.balance(),775)
    def test_wrong_gbp_amount_with_presentment_rejected(self):
        self.session['presentment_details']={'presentment_currency':'eur','presentment_amount':120}
        self.session['payment_intent']['amount_received']=100
        with self.assertRaises(HTTPException):self.settle()
        self.assertEqual(self.balance(),275)
    def test_signature(self):
        t=str(int(time.time()));payload=b'{"id":"evt_fixture"}';sig=hmac.new(b'whsec_fixture',t.encode()+b'.'+payload,hashlib.sha256).hexdigest()
        self.assertEqual(g.verify(payload,'t='+t+',v1='+sig,'whsec_fixture',int(t))['id'],'evt_fixture')
        with self.assertRaises(HTTPException):g.verify(payload,'t='+t+',v1=wrong','whsec_fixture',int(t))
    def test_config_independence(self):
        with patch.dict(os.environ,{'ARROW_STRIPE_MODE':'live','ARROW_STRIPE_SECRET_KEY':'rk_live_fixture','ARROW_STRIPE_WEBHOOK_SECRET':'whsec_fixture','STRIPE_WEBHOOK_SECRET':'whsec_fixture'}):
            self.assertIsNone(g.config())
            with patch.dict(os.environ,{'STRIPE_WEBHOOK_SECRET':'whsec_vip'}):self.assertTrue(g.config())
    def test_checkout_requires_consent(self):
        from pydantic import ValidationError
        body=dict(token='a'*64,gold=500,expected_amount=99,request_key='b'*32,real_money_ack=True,terms_version='270.0')
        with self.assertRaises(ValidationError):g.Checkout(**body)
        self.assertTrue(g.Checkout(**body,adult_confirmed=True,terms_accepted=True,immediate_supply_ack=True).terms_accepted)
if __name__=='__main__':unittest.main()
