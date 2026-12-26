"""V270 Gold purchases. Independent live Stripe checkout and wallet ledger.

A verified Checkout session, not a browser redirect, settles an order.
The existing arrow_market_orders187 table and paid markers are preserved.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from urllib.parse import urlparse
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field
import psycopg
from psycopg.rows import dict_row
import requests
from starlette.concurrency import run_in_threadpool

PACKS = {500: 99, 2600: 499, 5500: 999, 11500: 1999, 30000: 4999, 65000: 9999}
GAME = 'https://spring-queen-3987.kgilaitis.workers.dev/'
WEBHOOK = 'https://arrow-legends-server.onrender.com/market187/stripe-webhook'
EVENTS = {'checkout.session.completed','checkout.session.async_payment_succeeded',
          'checkout.session.async_payment_failed','checkout.session.expired',
          'charge.refunded','refund.created','refund.updated'}
LOCK = 270001
TERMS = '270.0'


def migrate(c):
    c.execute('SELECT pg_advisory_xact_lock(%s)', (LOCK,))
    c.execute("""CREATE TABLE IF NOT EXISTS arrow_gold_control270 (
      singleton int PRIMARY KEY CHECK(singleton=1), mode text NOT NULL CHECK(mode IN ('closed','owner','public')),
      revision bigint NOT NULL DEFAULT 0, changed timestamptz NOT NULL DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS arrow_gold_packs270 (
      gold int PRIMARY KEY CHECK(gold BETWEEN 1 AND 1000000),
      amount int NOT NULL CHECK(amount BETWEEN 50 AND 100000),
      price text UNIQUE, enabled boolean NOT NULL DEFAULT true
    );
    CREATE TABLE IF NOT EXISTS arrow_gold_setup270 (id int PRIMARY KEY);
    ALTER TABLE arrow_market_orders187 ADD COLUMN IF NOT EXISTS state text NOT NULL DEFAULT 'legacy';
    ALTER TABLE arrow_market_orders187 ADD COLUMN IF NOT EXISTS created timestamptz NOT NULL DEFAULT now();
    ALTER TABLE arrow_market_orders187 ADD COLUMN IF NOT EXISTS stripe_price text;
    ALTER TABLE arrow_market_orders187 ADD COLUMN IF NOT EXISTS request_key text;
    ALTER TABLE arrow_market_orders187 ADD COLUMN IF NOT EXISTS stripe_intent text;
    ALTER TABLE arrow_market_orders187 ADD COLUMN IF NOT EXISTS refunded_pence int NOT NULL DEFAULT 0;
    ALTER TABLE arrow_market_orders187 ADD COLUMN IF NOT EXISTS revoked_gold int NOT NULL DEFAULT 0;
    ALTER TABLE arrow_market_orders187 ADD COLUMN IF NOT EXISTS accepted_terms text;
    CREATE UNIQUE INDEX IF NOT EXISTS arrow_gold_request270 ON arrow_market_orders187(player,request_key) WHERE request_key IS NOT NULL;
    CREATE UNIQUE INDEX IF NOT EXISTS arrow_gold_intent270 ON arrow_market_orders187(stripe_intent) WHERE stripe_intent IS NOT NULL;
    CREATE INDEX IF NOT EXISTS arrow_gold_player270 ON arrow_market_orders187(player,created DESC);
    CREATE TABLE IF NOT EXISTS arrow_gold_event270(id text PRIMARY KEY,event_type text NOT NULL,received timestamptz NOT NULL DEFAULT now());
    INSERT INTO arrow_gold_control270(singleton,mode) VALUES(1,'closed') ON CONFLICT DO NOTHING
    """)
    if c.execute('INSERT INTO arrow_gold_setup270 VALUES(1) ON CONFLICT DO NOTHING RETURNING id').fetchone():
        for gold,amount in PACKS.items():
            c.execute('INSERT INTO arrow_gold_packs270(gold,amount) VALUES(%s,%s) ON CONFLICT DO NOTHING',(gold,amount))


def connection():
    return psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10,row_factory=dict_row)


def config():
    key=os.getenv('ARROW_STRIPE_SECRET_KEY','').strip()
    secret=os.getenv('ARROW_STRIPE_WEBHOOK_SECRET','').strip()
    # Gold deliberately has a separate signing secret from VIP. Closing new
    # purchases (including emergency closure) MUST NOT stop settlement.
    if not key.startswith(('rk_live_','sk_live_')) or not secret.startswith('whsec_'):
        return None
    if secret == os.getenv('STRIPE_WEBHOOK_SECRET','').strip():
        return None
    if os.getenv('ARROW_STRIPE_MODE','live').strip()!='live':
        return None
    return True,key,secret


def emergency_closed():
    return os.getenv('HOTEM_GOLD_EMERGENCY_CLOSE','').strip().lower() in ('1','true','yes','on')


def lock(c): c.execute('SELECT pg_advisory_xact_lock(%s)',(LOCK,))

def state(c):
    row=c.execute('SELECT mode,revision,changed FROM arrow_gold_control270 WHERE singleton=1').fetchone()
    return row or dict(mode='closed',revision=0,changed=None)

def packs(c):
    return c.execute('SELECT gold,amount,price,enabled FROM arrow_gold_packs270 ORDER BY gold').fetchall()

def allowed(c,player):
    # Shared owner/link checks, not shared billing state or keys.
    from vip268 import owner,linked,reviewer
    if not config() or emergency_closed() or not player:return False
    from security272 import is_tester
    if is_tester(c,player) or reviewer(c,player):return False
    mode=state(c)['mode']
    return (mode=='owner' and owner(c,player)) or (mode=='public' and linked(c,player))


class Auth(BaseModel):
    token: str = Field(pattern=r'^[0-9a-f]{64}$')

class Checkout(Auth):
    gold: int = Field(strict=True,ge=1,le=1000000)
    expected_amount: int = Field(strict=True,ge=50,le=100000)
    request_key: str = Field(pattern=r'^[a-f0-9]{32}$')
    real_money_ack: Literal[True]
    adult_confirmed: Literal[True]
    terms_accepted: Literal[True]
    immediate_supply_ack: Literal[True]
    terms_version: Literal['270.0']

class Order(Auth):
    order: str = Field(pattern=r'^[a-f0-9]{48}$')


def verify(raw, header, secret, now):
    """Shared with VIP; the appropriate endpoint secret is supplied by caller."""
    try:
        fields = [part.split('=', 1) for part in header.split(',')]
        timestamp = next(value for key, value in fields if key == 't')
        if abs(now - int(timestamp)) > 300:raise ValueError()
        expected = hmac.new(secret.encode(), timestamp.encode()+b'.'+raw, hashlib.sha256).hexdigest()
        if not any(hmac.compare_digest(expected, value) for key,value in fields if key=='v1'):raise ValueError()
        event=json.loads(raw)
        if not isinstance(event,dict):raise ValueError()
        return event
    except (StopIteration,ValueError,TypeError):
        raise HTTPException(400,'Invalid Stripe event') from None


def ident(value,prefix):
    if isinstance(value,dict):value=value.get('id')
    return value if isinstance(value,str) and re.fullmatch(re.escape(prefix)+r'[A-Za-z0-9_]{1,180}',value) else None


def stripe(method,path,data=None,idem=None):
    settings=config()
    if not settings:raise HTTPException(503,'Gold live Stripe configuration missing')
    headers={'Stripe-Version':os.getenv('HOTEM_STRIPE_API_VERSION','2026-12-16.endive')}
    if idem:headers['Idempotency-Key']=idem
    try:
        r=requests.request(method,'https://api.stripe.com/v1/'+path,auth=(settings[1],''),headers=headers,
          data=data if method=='POST' else None,params=data if method=='GET' else None,
          timeout=(5,15),allow_redirects=False)
        if not r.ok:
            raise HTTPException(502,'Gold Stripe request rejected (HTTP '+str(r.status_code)+'). Check Workbench and key permissions.')
        obj=r.json()
        if not isinstance(obj,dict):raise ValueError()
        return obj
    except (requests.RequestException,ValueError):
        raise HTTPException(502,'Gold Stripe connection unavailable. Retry the same purchase.') from None


def verify_price(row):
    pid=ident(row.get('price') or row.get('stripe_price'),'price_')
    if not pid:raise HTTPException(409,'Add a live Stripe Price ID')
    p=stripe('GET','prices/'+pid,{'expand[]':'product'})
    product=p.get('product')
    if (p.get('id')!=pid or p.get('livemode') is not True or p.get('active') is not True
        or p.get('currency')!='gbp' or p.get('unit_amount')!=row['amount'] or p.get('type')!='one_time'
        or p.get('recurring') is not None or p.get('billing_scheme')!='per_unit'
        or p.get('tax_behavior')!='inclusive' or not isinstance(product,dict)
        or product.get('active') is not True or product.get('livemode') is not True):
        raise HTTPException(409,'Price must be active, live, GBP, one-time, tax-inclusive, with matching amount and active product')
    # Price identity also binds quantity via admin configuration; quantities are
    # always taken from the immutable local order, not from Stripe metadata.
    return True


def diagnostics(rows):
    key=os.getenv('ARROW_STRIPE_SECRET_KEY','').strip()
    secret=os.getenv('ARROW_STRIPE_WEBHOOK_SECRET','').strip()
    d=dict(key_live=key.startswith(('rk_live_','sk_live_')),secret_present=secret.startswith('whsec_'),
      separate_secret=bool(secret and secret!=os.getenv('STRIPE_WEBHOOK_SECRET','').strip()),configured=bool(config()),
      prices=[],webhook=dict(status='unavailable',detail='Gold Stripe configuration required'))
    for row in rows:
        result=dict(gold=row['gold'],amount=row['amount'],price=row['price'],enabled=row['enabled'],ok=False,detail='Disabled')
        if row['enabled']:
            try:verify_price(row);result.update(ok=True,detail='Verified live one-time GBP price')
            except HTTPException as e:result['detail']=str(e.detail)
        d['prices'].append(result)
    enabled=[p for p in d['prices'] if p['enabled']]
    d['prices_ok']=bool(enabled) and all(p['ok'] for p in enabled)
    if config():
        try:
            params={'limit':100}; matches=[]
            for _ in range(5):
                page=stripe('GET','webhook_endpoints',params)
                entries=page.get('data')
                if not isinstance(entries,list):raise HTTPException(502,'Invalid endpoint listing')
                matches.extend(e for e in entries if e.get('url')==WEBHOOK and e.get('livemode') is True)
                if page.get('has_more') is False:break
                if not entries or not ident(entries[-1],'we_'):raise HTTPException(502,'Incomplete endpoint listing')
                params['starting_after']=entries[-1]['id']
            else:raise HTTPException(502,'Incomplete endpoint listing')
            complete=any(e.get('status')=='enabled' and ('*' in e.get('enabled_events',[]) or EVENTS<=set(e.get('enabled_events',[]))) for e in matches)
            d['webhook']=dict(status='verified' if complete else 'incomplete' if matches else 'missing',
                detail='Live endpoint and events verified; signing-secret match and successful delivery are not proven.' if complete else 'Create or correct the separate Gold snapshot webhook.')
        except HTTPException as e:d['webhook']=dict(status='unavailable',detail=str(e.detail)+' Confirm in Workbench.')
    return d


def order_row(c,order):
    return c.execute('SELECT * FROM arrow_market_orders187 WHERE id=%s FOR UPDATE',(order,)).fetchone()

def validate_session(row,session):
    if (session.get('livemode') is not True or session.get('mode')!='payment' or
        session.get('currency')!=row['currency'] or session.get('amount_total')!=row['amount'] or
        (session.get('metadata') or {}).get('arrow_order')!=row['id'] or
        not ident(session,'cs_live_') or (row['stripe_session'] and row['stripe_session']!=session['id'])):
        raise HTTPException(409,'Stripe session does not match the Gold order')
    if row['stripe_price']:
        lines=session.get('line_items') or {}
        items=lines.get('data') or []
        if (session.get('client_reference_id')!=str(row['player']) or lines.get('has_more') is not False
            or len(items)!=1 or ident(items[0].get('price'),'price_')!=row['stripe_price'] or items[0].get('quantity')!=1):
            raise HTTPException(409,'Stripe package does not match the Gold order')
    elif not row['stripe_session']:
        raise HTTPException(409,'Unbound legacy order requires manual support')


def refunded_total(charge,amount):
    if not charge:return 0
    if not ident(charge,'ch_') or charge.get('livemode') is not True or charge.get('currency')!='gbp' or charge.get('amount')!=amount:
        raise HTTPException(409,'Charge does not match Gold order')
    if not charge.get('amount_refunded'):return 0
    params={'charge':charge['id'],'limit':100};total=0
    for _ in range(5):
        page=stripe('GET','refunds',params)
        entries=page.get('data')
        if not isinstance(entries,list):raise HTTPException(502,'Invalid refund listing')
        for r in entries:
            if r.get('charge')!=charge['id'] or r.get('currency')!='gbp' or r.get('livemode') is False:
                raise HTTPException(409,'Refund does not match Gold charge')
            if r.get('status')=='succeeded':
                if type(r.get('amount')) is not int or r['amount']<=0:raise HTTPException(409,'Invalid refund amount')
                total+=r['amount']
        if page.get('has_more') is False:break
        if not entries or not ident(entries[-1],'re_'):raise HTTPException(502,'Incomplete refund listing')
        params['starting_after']=entries[-1]['id']
    else:raise HTTPException(502,'Incomplete refund listing')
    if type(total) is not int or not 0<=total<=amount:raise HTTPException(409,'Invalid refund total')
    return total


def revoke_wallet(c,row,refunded):
    # Only successful, provider-verified refunds count. Never make Gold negative;
    # uncollected reversals remain visible to the owner for manual reconciliation.
    refunded=max(refunded,row['refunded_pence'])
    target=row['gold']*refunded//row['amount']
    remaining=max(0,target-row['revoked_gold'])
    if remaining:
        wallet=c.execute('SELECT gold FROM arrow_wallet157 WHERE player=%s FOR UPDATE',(row['player'],)).fetchone()
        debit=min(remaining,max(0,wallet['gold'] if wallet else 0))
        if debit:
            c.execute('UPDATE arrow_wallet157 SET gold=gold-%s WHERE player=%s',(debit,row['player']))
            c.execute('UPDATE arrow_market_orders187 SET revoked_gold=revoked_gold+%s WHERE id=%s',(debit,row['id']))
    c.execute('UPDATE arrow_market_orders187 SET refunded_pence=%s WHERE id=%s',(refunded,row['id']))


def settle(c,row,session,event_type=None,reconcile_refund=False):
    validate_session(row,session)
    intent=session.get('payment_intent')
    pi=ident(intent,'pi_')
    if row['stripe_intent'] and pi and row['stripe_intent']!=pi:raise HTTPException(409,'Payment intent mismatch')
    c.execute('UPDATE arrow_market_orders187 SET stripe_session=%s,stripe_intent=coalesce(stripe_intent,%s) WHERE id=%s',(session['id'],pi,row['id']))
    if session.get('payment_status')=='paid':
        if not isinstance(intent,dict) or intent.get('livemode') is not True or intent.get('status')!='succeeded' or intent.get('amount_received')!=row['amount'] or intent.get('currency')!='gbp':
            raise HTTPException(409,'Gold payment is not independently confirmed')
        charge=intent.get('latest_charge')
        if not isinstance(charge,dict) or charge.get('payment_intent')!=pi or charge.get('paid') is not True:
            raise HTTPException(409,'Gold payment charge is not confirmed')
        refunded=refunded_total(charge,row['amount'])
        if not row['paid']:
            c.execute('INSERT INTO arrow_wallet157(player) VALUES(%s) ON CONFLICT DO NOTHING',(row['player'],))
            c.execute('UPDATE arrow_wallet157 SET gold=gold+%s WHERE player=%s',(row['gold'],row['player']))
            c.execute("UPDATE arrow_market_orders187 SET paid=now(),state='paid' WHERE id=%s",(row['id'],))
        # A duplicate paid event does not take Gold again after the initial
        # reversal; only a new refund or explicit owner reconciliation can.
        if refunded>row['refunded_pence'] or reconcile_refund:
            revoke_wallet(c,row,refunded)
    elif not row['paid']:
        status=session.get('status')
        new='expired' if status=='expired' else 'failed' if event_type=='checkout.session.async_payment_failed' else 'pending' if status=='complete' else 'open'
        if row['state'] not in ('failed','expired') or new=='expired':
            c.execute('UPDATE arrow_market_orders187 SET state=%s WHERE id=%s',(new,row['id']))
    return order_row(c,row['id'])


def fetch_session(sid):
    if not ident(sid,'cs_live_'):raise HTTPException(409,'Invalid live checkout session')
    return stripe('GET','checkout/sessions/'+sid,{'expand[]':['line_items','payment_intent.latest_charge']})


def snapshot_order(row):
    return dict(id=row['id'],gold=row['gold'],amount=row['amount'],currency=row['currency'],
        state='refunded' if row['refunded_pence']==row['amount'] else 'partially_refunded' if row['refunded_pence'] else 'paid' if row['paid'] else row['state'],
        paid=row['paid'],created=row['created'],refunded_pence=row['refunded_pence'],revoked_gold=row['revoked_gold'],
        outstanding_gold=max(0,row['gold']*row['refunded_pence']//row['amount']-row['revoked_gold']))


def reserve(c,p,body):
    lock(c)
    if not allowed(c,p):raise HTTPException(403,'Gold checkout is not available for this account')
    row=c.execute('SELECT * FROM arrow_market_orders187 WHERE player=%s AND request_key=%s FOR UPDATE',(p,body.request_key)).fetchone()
    if row:
        if row['gold']!=body.gold or row['amount']!=body.expected_amount:raise HTTPException(409,'Purchase changed. Refresh Gold packages.')
        return row
    package=c.execute('SELECT * FROM arrow_gold_packs270 WHERE gold=%s AND enabled',(body.gold,)).fetchone()
    if not package or not package['price'] or package['amount']!=body.expected_amount:
        raise HTTPException(409,'Gold package changed or is unavailable. Refresh packages.')
    order=secrets.token_hex(24)
    c.execute("""INSERT INTO arrow_market_orders187(id,player,gold,amount,live,state,stripe_price,request_key,accepted_terms)
        VALUES(%s,%s,%s,%s,true,'reserved',%s,%s,%s)""",
        (order,p,package['gold'],package['amount'],package['price'],body.request_key,TERMS))
    return order_row(c,order)


def create_session(row):
    verify_price(row)
    # Managed Payments one-time Checkout (not a VIP subscription).
    # Stripe requires Adaptive Pricing for Managed Payments; omit the override.
    # The immutable order and settlement checks still use the integration GBP amount.
    return stripe('POST','checkout/sessions',{
        'mode':'payment','line_items[0][price]':row['stripe_price'],'line_items[0][quantity]':1,
        'success_url':GAME+'?gold270=success&order='+row['id'],
        'cancel_url':GAME+'?gold270=cancel&order='+row['id'],
        'metadata[arrow_order]':row['id'],'metadata[hotem_gold_terms]':TERMS,
        'payment_intent_data[metadata][arrow_order]':row['id'],
        'client_reference_id':str(row['player']),'managed_payments[enabled]':'true',
        'expires_at':int(row['created'].timestamp())+3600
    },'hotem-gold-'+row['id'])


def handle_event(c,event):
    if event.get('type') not in EVENTS:return
    if event.get('livemode') is not True:raise HTTPException(400,'Unexpected Stripe mode')
    eid=ident(event,'evt_')
    if not eid:raise HTTPException(400,'Invalid event')
    if not c.execute('INSERT INTO arrow_gold_event270(id,event_type) VALUES(%s,%s) ON CONFLICT DO NOTHING RETURNING id',(eid,event['type'])).fetchone():return
    obj=(event.get('data') or {}).get('object') or {}
    if obj.get('livemode') is False or (not event['type'].startswith('refund.') and obj.get('livemode') is not True):raise HTTPException(400,'Unexpected Stripe object mode')
    if event['type'].startswith('checkout.session.'):
        order=(obj.get('metadata') or {}).get('arrow_order')
        if not isinstance(order,str) or not re.fullmatch(r'[a-f0-9]{48}',order):return
        row=order_row(c,order)
        if not row or row['live'] is not True:return
        settle(c,row,fetch_session(obj.get('id')),event['type'])
    else:
        pi=ident(obj.get('payment_intent'),'pi_')
        if not pi and event['type'].startswith('refund.'):
            charge_id=ident(obj.get('charge'),'ch_')
            if charge_id:pi=ident(stripe('GET','charges/'+charge_id).get('payment_intent'),'pi_')
        if not pi:return
        row=c.execute('SELECT * FROM arrow_market_orders187 WHERE stripe_intent=%s AND live FOR UPDATE',(pi,)).fetchone()
        if not row:
            intent=stripe('GET','payment_intents/'+pi)
            order=(intent.get('metadata') or {}).get('arrow_order')
            if not isinstance(order,str) or not re.fullmatch(r'[a-f0-9]{48}',order):return
            row=order_row(c,order)
        if not row or row['live'] is not True:return
        if not row['stripe_session']:
            # Return retryable failure; session-completion webhook binds it.
            raise HTTPException(503,'Gold order is awaiting Checkout session')
        session=fetch_session(row['stripe_session'])
        if ident(session.get('payment_intent'),'pi_')!=pi:raise HTTPException(409,'Refund payment intent mismatch')
        settle(c,row,session)


def install(app,lookup):
    def account(body):
        p=lookup(body.token)
        if not p:raise HTTPException(401,'Connect your HOTEM account')
        return p

    @app.get('/market187/payment-config')
    def old_config():
        # Old versions have no real-money acknowledgement or price quote.
        return {'enabled':False,'packs':PACKS}

    @app.post('/market187/payment-config')
    def payment_config(body:Auth):
        p=account(body)
        with connection() as c:
            from vip268 import linked,reviewer
            rows=packs(c)
            records=c.execute('SELECT * FROM arrow_market_orders187 WHERE player=%s AND live ORDER BY created DESC,id DESC LIMIT 30',(p,)).fetchall()
            return dict(enabled=allowed(c,p),linked=linked(c,p),reviewer=reviewer(c,p),mode='closed' if emergency_closed() or not config() else state(c)['mode'],
                packs=[dict(gold=r['gold'],amount=r['amount'],available=bool(r['price'])) for r in rows if r['enabled']],
                orders=[snapshot_order(r) for r in records])

    @app.post('/market187/checkout')
    def checkout(body:Checkout):
        p=account(body)
        with connection() as c:row=reserve(c,p,body)
        with connection() as c:
            lock(c)
            if not allowed(c,p):raise HTTPException(403,'Gold checkout is closed')
            row=order_row(c,row['id'])
            if row['paid'] or row['state'] in ('failed','expired'):raise HTTPException(409,'This purchase is already settled or expired. Refresh Gold.')
            if row['stripe_session']:
                session=fetch_session(row['stripe_session'])
            else:
                if time.time()>row['created'].timestamp()+1200:raise HTTPException(409,'Earlier checkout is unresolved. Contact support with your order reference.')
                created=create_session(row)
                session=fetch_session(created.get('id'))
            row=settle(c,row,session)
            url=session.get('url')
            if row['state']!='open' or not isinstance(url,str) or urlparse(url).scheme!='https' or urlparse(url).netloc!='checkout.stripe.com':
                # Commit any settlement first, rather than rolling it back on a
                # closed/paid session. Return no redirect.
                return {'order':row['id'],'url':None,'status':snapshot_order(row)['state']}
            return {'url':url,'order':row['id']}

    @app.post('/market187/order-status')
    def order_status(body:Order):
        p=account(body)
        with connection() as c:
            row=order_row(c,body.order)
            if not row or str(row['player'])!=str(p) or row['live'] is not True:raise HTTPException(404,'Gold order not found')
            if config() and row['stripe_session'] and not row['paid']:
                row=settle(c,row,fetch_session(row['stripe_session']))
            return snapshot_order(row)

    @app.post('/market187/stripe-webhook')
    async def webhook(request:Request):
        settings=config()
        if not settings:raise HTTPException(503,'Gold Stripe configuration unavailable')
        raw=bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw)>256*1024:raise HTTPException(413,'Event too large')
        event=verify(bytes(raw),request.headers.get('stripe-signature',''),settings[2],time.time())
        def store():
            with connection() as c:handle_event(c,event)
        await run_in_threadpool(store)
        return {'received':True}
