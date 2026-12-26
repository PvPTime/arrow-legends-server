"""HOTEM VIP live billing. V268 sandbox tables and Gold are never read or modified."""
import os
import re
import secrets
import time
import logging
from typing import Literal
import requests
import playbilling289
import psycopg
from psycopg.rows import dict_row
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from payments import verify, GAME

log = logging.getLogger(__name__)
PLANS = {
    'monthly': ('price_1UogiQGwGGdWRMA5EBqObL6S', 299, 'month', 1),
    'quarterly': ('price_1UogiOGwGGdWRMA5sjDGvEzf', 799, 'month', 3),
    'annual': ('price_1UogiNGwGGdWRMA5RIGvipeZ', 2499, 'year', 1),
    'founding': ('price_1UogiPGwGGdWRMA5012Bfbrt', 199, 'month', 1),
}
TERMINAL = ('expired','canceled','incomplete_expired')
EVENTS = {
    'checkout.session.completed', 'checkout.session.async_payment_succeeded',
    'checkout.session.async_payment_failed', 'checkout.session.expired', 'customer.subscription.created',
    'customer.subscription.updated', 'customer.subscription.deleted',
    'invoice.paid', 'invoice.payment_failed', 'invoice.payment_succeeded',
    'credit_note.created', 'credit_note.updated', 'credit_note.voided',
}
LOCK = 268001
OWNER = 6
TERMS_VERSION = '268.0'


def config():
    # Live VIP has its own configuration; sandbox and Gold data cannot enter this ledger.
    key = os.getenv('STRIPE_SECRET_KEY','').strip()
    secret = os.getenv('STRIPE_WEBHOOK_SECRET','').strip()
    return (key, secret) if key.startswith(('rk_live_', 'sk_live_')) and secret.startswith('whsec_') else None

def migrate(c):
    c.execute('SELECT pg_advisory_xact_lock(%s)', (LOCK,))
    c.execute("""CREATE TABLE IF NOT EXISTS arrow_vip_attempt268 (
        id text PRIMARY KEY, player bigint NOT NULL REFERENCES arrow_guest_accounts(player_id),
        plan text NOT NULL CHECK (plan IN ('monthly','quarterly','annual','founding')),
        price text NOT NULL, created bigint NOT NULL, status text NOT NULL DEFAULT 'reserved',
        session_id text UNIQUE, subscription_id text UNIQUE, customer_id text,
        paid_until bigint NOT NULL DEFAULT 0, ever_paid boolean NOT NULL DEFAULT false,
        cancel_at_end boolean NOT NULL DEFAULT false, terms_version text NOT NULL DEFAULT '268.0',
        updated timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS arrow_vip_player268 ON arrow_vip_attempt268(player,created DESC);
    CREATE UNIQUE INDEX IF NOT EXISTS arrow_vip_one_open268 ON arrow_vip_attempt268(player)
      WHERE status NOT IN ('expired','canceled','incomplete_expired');
    CREATE TABLE IF NOT EXISTS arrow_vip_event268 (id text PRIMARY KEY, received timestamptz NOT NULL DEFAULT now());
    CREATE TABLE IF NOT EXISTS arrow_vip_invoice268 (
        id text PRIMARY KEY, attempt text NOT NULL REFERENCES arrow_vip_attempt268(id),
        amount integer NOT NULL, paid_until bigint NOT NULL, credited boolean NOT NULL DEFAULT false,
        received timestamptz NOT NULL DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS arrow_vip_control269 (
        singleton integer PRIMARY KEY CHECK (singleton=1),
        mode text NOT NULL CHECK (mode IN ('closed','owner','public')),
        revision bigint NOT NULL DEFAULT 0,
        changed timestamptz NOT NULL DEFAULT now()
    );
    INSERT INTO arrow_vip_control269(singleton,mode) VALUES (1,'closed') ON CONFLICT DO NOTHING
    """)
    c.execute("ALTER TABLE arrow_vip_event268 ADD COLUMN IF NOT EXISTS event_type text")

def connection():
    return psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=8, row_factory=dict_row)

def lock(c):
    c.execute('SELECT pg_advisory_xact_lock(%s)', (LOCK,))

def owner(c, player):
    if str(player) != str(OWNER):
        return False
    subjects = [s.strip() for s in os.getenv('ARROW_ADMIN_GOOGLE_SUBS','').split(',') if s.strip()]
    row = c.execute('SELECT google_sub FROM arrow_guest_accounts WHERE player_id=%s',(player,)).fetchone()
    if not row:return False
    sub = row['google_sub'] if isinstance(row,dict) else row[0]
    return bool(sub and sub in subjects)

def reviewer(c, player):
    row=c.execute('SELECT 1 FROM arrow_hotem_auth291 WHERE player_id=%s AND reviewer AND NOT disabled',(player,)).fetchone()
    return bool(row)

def linked(c, player):
    row=c.execute("""SELECT (google_sub IS NOT NULL OR EXISTS(SELECT 1 FROM arrow_hotem_auth291 h
       WHERE h.player_id=a.player_id AND NOT h.disabled AND NOT h.reviewer)) AS linked
       FROM arrow_guest_accounts a WHERE a.player_id=%s""",(player,)).fetchone()
    return bool(row and (row['linked'] if isinstance(row,dict) else row[0]))

def emergency_closed():
    return os.getenv('HOTEM_VIP_EMERGENCY_CLOSE','').strip().lower() in ('1','true','yes','on')

def stored_mode(c):
    row=c.execute('SELECT mode FROM arrow_vip_control269 WHERE singleton=1').fetchone()
    mode=(row['mode'] if isinstance(row,dict) else row[0]) if row else 'closed'
    return mode if mode in ('owner','public') else 'closed'

def launch_mode(c):
    return 'closed' if emergency_closed() else stored_mode(c)

def checkout_allowed(c, player):
    if not config() or playbilling289.vip_blocked(c,player):return False
    from security272 import is_tester
    if is_tester(c,player) or reviewer(c,player):return False
    mode=launch_mode(c)
    return (mode=='owner' and owner(c,player)) or (mode=='public' and linked(c,player))

def access_until(c, player):
    """Use only the independently verified live ledger. Checkout can close without removing paid access."""
    row = c.execute("""SELECT max(paid_until) AS expiry FROM arrow_vip_attempt268 WHERE player=%s
        AND status IN ('active','past_due') AND paid_until>%s""", (player,int(time.time()))).fetchone()
    stripe_expiry=int((row['expiry'] if isinstance(row,dict) else row[0]) or 0)
    play=playbilling289.entitlement(c,player)
    return max(stripe_expiry,play['paid_until'] if play else 0)

def active(c,player):
    return bool(access_until(c,player))

def admin_summary(c):
    row=c.execute("""SELECT count(*) FILTER (WHERE status IN ('active','past_due') AND paid_until>%s),
        count(DISTINCT player) FILTER (WHERE plan='founding' AND (ever_paid OR status NOT IN ('expired','canceled','incomplete_expired'))),
        count(*) FILTER (WHERE status IN ('reserved','open')) FROM arrow_vip_attempt268""",(int(time.time()),)).fetchone()
    paid,pence=c.execute('SELECT count(*),coalesce(sum(amount),0) FROM arrow_vip_invoice268').fetchone()
    return dict(active=row[0],founding=row[1],pending=row[2],paid=paid,pence=pence,checkout_mode=launch_mode(c),configured=bool(config()))

def founding_left(c):
    row = c.execute("""SELECT count(DISTINCT player) AS used FROM arrow_vip_attempt268
        WHERE plan='founding' AND (ever_paid OR status NOT IN ('expired','canceled','incomplete_expired'))""").fetchone()
    return max(0,100-row['used'])

def stripe(method, path, data=None, idem=None):
    settings=config()
    if not settings:raise HTTPException(503,'VIP live billing unavailable')
    headers={'Stripe-Version':os.getenv('HOTEM_STRIPE_API_VERSION','2026-12-16.endive')}
    if idem:headers['Idempotency-Key']=idem
    try:
        response=requests.request(method,'https://api.stripe.com/v1/'+path,auth=(settings[0],''),headers=headers,
                                  data=data if method=='POST' else None,params=data if method=='GET' else None,
                                  timeout=(5,15),allow_redirects=False)
        if not response.ok:
            err=response.json().get('error',{})
            code=str(err.get('code') or err.get('type') or 'request_error')
            param=str(err.get('param') or '')
            safe=lambda s: s if re.fullmatch(r'[A-Za-z0-9_\[\].-]{1,100}',s) else ''
            log.warning('VIP Stripe rejected request: HTTP %s code=%s param=%s',response.status_code,safe(code),safe(param))
            raise HTTPException(502,'Stripe rejected the request ('+str(response.status_code)+' '+safe(code)+'). Check Stripe Workbench logs.')
        obj=response.json()
        if not isinstance(obj,dict):raise ValueError
        return obj
    except (requests.RequestException, ValueError, AttributeError):
        raise HTTPException(502,'Stripe connection unavailable. Retry the same checkout.') from None

def identifier(value, prefix):
    if isinstance(value,dict):value=value.get('id')
    return value if isinstance(value,str) and re.fullmatch(prefix+r'[A-Za-z0-9_]+',value) else None

def checked(obj):
    if obj.get('livemode') is not True:
        raise HTTPException(400,'Unexpected Stripe mode')
    return obj

def verify_price(plan):
    pid,amount,interval,count=PLANS[plan]
    price=checked(stripe('GET','prices/'+pid))
    recurring=price.get('recurring') or {}
    if (price.get('id')!=pid or price.get('active') is not True or price.get('currency')!='gbp'
        or price.get('unit_amount')!=amount or recurring.get('interval')!=interval
        or recurring.get('interval_count')!=count or price.get('tax_behavior')!='inclusive'):
        raise HTTPException(502,'Stripe VIP price does not match the approved plan')
    return pid

def last_row(c, player):
    return c.execute("""SELECT * FROM arrow_vip_attempt268 WHERE player=%s
        ORDER BY (status NOT IN ('expired','canceled','incomplete_expired')) DESC, created DESC, updated DESC LIMIT 1""",(player,)).fetchone()

def checkout_payload(row):
    return {'mode':'subscription','line_items[0][price]':row['price'],'line_items[0][quantity]':1,
        'managed_payments[enabled]':'true','success_url':GAME+'?vip268=success',
        'cancel_url':GAME+'?vip268=cancel','client_reference_id':str(row['player']),
        'metadata[hotem_vip_attempt]':row['id'],'subscription_data[metadata][hotem_vip_attempt]':row['id'],
        'metadata[hotem_vip_terms]':row['terms_version'],'subscription_data[metadata][hotem_vip_terms]':row['terms_version'],
        'expires_at':row['created']+3600}

def is_open(row):
    return bool(row and row['status'] not in TERMINAL)

def reserve(c,player,plan):
    """Serialize reservations. Commit before creating the remote Checkout session."""
    lock(c)
    if playbilling289.vip_blocked(c,player):raise HTTPException(409,"Manage your Google Play VIP first")
    row=last_row(c,player)
    if is_open(row):
        if row['plan']!=plan:raise HTTPException(409,'You already have a different subscription or pending checkout. Manage or cancel it first.')
        return row
    if plan=='founding':
        if c.execute("SELECT 1 FROM arrow_vip_attempt268 WHERE player=%s AND plan='founding' AND ever_paid",(player,)).fetchone():
            raise HTTPException(409,'Founding VIP discount ended with your previous membership')
        if not founding_left(c):
            stale=c.execute("""SELECT * FROM arrow_vip_attempt268 WHERE plan='founding'
                AND ever_paid=false AND status IN ('reserved','open') AND created<%s
                ORDER BY created LIMIT 5""",(int(time.time())-3900,)).fetchall()
            for old in stale:reconcile(c,old)
            if not founding_left(c):raise HTTPException(409,'Founding VIP places are currently filled or reserved')
    recent=c.execute('SELECT count(*) AS n FROM arrow_vip_attempt268 WHERE player=%s AND created>%s',(player,int(time.time())-3600)).fetchone()
    if recent['n']>=5:raise HTTPException(429,'Too many checkout attempts. Please wait before trying again.')
    pid=verify_price(plan)
    return c.execute("""INSERT INTO arrow_vip_attempt268(id,player,plan,price,created)
        VALUES (%s,%s,%s,%s,%s) RETURNING *""",(secrets.token_hex(24),player,plan,pid,int(time.time()))).fetchone()

def subscription_id(invoice):
    parent=invoice.get('parent') or {}
    return identifier((parent.get('subscription_details') or {}).get('subscription') or invoice.get('subscription'),'sub_')

def paid_invoice_end(inv, row, sub_id, customer):
    """Only a verified paid invoice for this subscription and exact price extends access."""
    if (inv.get('livemode') is not True or inv.get('status')!='paid'
        or subscription_id(inv)!=sub_id or identifier(inv.get('customer'),'cus_')!=customer
        or inv.get('currency')!='gbp' or not isinstance(inv.get('amount_paid'),int) or inv['amount_paid']!=PLANS[row['plan']][1]):
        return 0
    lines=inv.get('lines') or {}
    if lines.get('has_more'):return 0
    ends=[]
    for line in lines.get('data',[]):
        price=line.get('price') or (line.get('pricing') or {}).get('price_details',{}).get('price')
        if identifier(price,'price_')==row['price'] and line.get('quantity')==1 and line.get('amount',0)>0:
            period=line.get('period') or {}
            end=period.get('end')
            if type(end) is int and end>period.get('start',end):ends.append(end)
    return max(ends,default=0)

def record_invoice(c, inv, row, sid, customer):
    end=paid_invoice_end(inv,row,sid,customer)
    if not end:return 0
    iid=identifier(inv,'in_')
    if not iid:return 0
    # A full post-payment credit note invalidates that paid period. Partial
    # credits are intentionally handled by support rather than removing access.
    credited=(inv.get('post_payment_credit_notes_amount') or 0)>=inv['amount_paid']
    c.execute("""INSERT INTO arrow_vip_invoice268(id,attempt,amount,paid_until,credited)
        VALUES (%s,%s,%s,%s,%s) ON CONFLICT (id) DO UPDATE SET credited=EXCLUDED.credited
        WHERE arrow_vip_invoice268.attempt=EXCLUDED.attempt""",(iid,row['id'],inv['amount_paid'],end,credited))
    return end

def refresh_subscription(c,row,sid,invoice_id=None):
    sub=checked(stripe('GET','subscriptions/'+sid,{'expand[]':'latest_invoice'}))
    customer=identifier(sub.get('customer'),'cus_')
    items=sub.get('items') or {}
    lines=items.get('data',[])
    status=sub.get('status')
    if (sub.get('id')!=sid or (sub.get('metadata') or {}).get('hotem_vip_attempt')!=row['id']
        or (row['subscription_id'] and row['subscription_id']!=sid)
        or not customer or (row['customer_id'] and row['customer_id']!=customer)
        or items.get('has_more') or len(lines)!=1
        or identifier(lines[0].get('price'),'price_')!=row['price'] or lines[0].get('quantity')!=1
        or status not in ('active','past_due','unpaid','paused','incomplete','incomplete_expired','canceled','trialing')):
        raise HTTPException(400,'Stripe subscription does not match HOTEM reservation')
    # Read current Stripe state inside the serialized transaction; webhook order cannot roll it back.
    # Derive access from recorded paid invoices, not from a browser redirect.
    inv=sub.get('latest_invoice')
    if isinstance(inv,str):inv=stripe('GET','invoices/'+inv)
    if isinstance(inv,dict):record_invoice(c,inv,row,sid,customer)
    if invoice_id and (not isinstance(inv,dict) or inv.get('id')!=invoice_id):
        record_invoice(c,checked(stripe('GET','invoices/'+invoice_id)),row,sid,customer)
    ledger=c.execute('SELECT max(paid_until) FILTER (WHERE NOT credited) AS expiry,count(*) AS paid FROM arrow_vip_invoice268 WHERE attempt=%s',(row['id'],)).fetchone()
    paid_until=int(ledger['expiry'] or 0)
    c.execute("""UPDATE arrow_vip_attempt268 SET subscription_id=%s,customer_id=%s,status=%s,
        paid_until=%s,ever_paid=ever_paid OR %s,cancel_at_end=%s,updated=now() WHERE id=%s""",
        (sid,customer,status,paid_until,bool(ledger['paid']),bool(sub.get('cancel_at_period_end') or sub.get('cancel_at')),row['id']))
    return c.execute('SELECT * FROM arrow_vip_attempt268 WHERE id=%s',(row['id'],)).fetchone()

def reconcile_session(c,row,session):
    checked(session)
    sid=identifier(session,'cs_live_')
    if (not sid or (row['session_id'] and row['session_id']!=sid)
        or session.get('mode')!='subscription'
        or (session.get('metadata') or {}).get('hotem_vip_attempt')!=row['id']
        or session.get('client_reference_id')!=str(row['player'])):
        raise HTTPException(400,'Stripe checkout does not match reservation')
    sub=identifier(session.get('subscription'),'sub_')
    if sub:
        if row['subscription_id'] and sub!=row['subscription_id']:raise HTTPException(400,'Different subscription')
        c.execute("UPDATE arrow_vip_attempt268 SET session_id=%s WHERE id=%s",(sid,row['id']))
        return refresh_subscription(c,row,sub)
    if session.get('status') not in ('open','expired'):
        raise HTTPException(502,'Checkout is still processing')
    if row['subscription_id']:return row
    c.execute("UPDATE arrow_vip_attempt268 SET session_id=%s,status=%s,updated=now() WHERE id=%s",
              (sid,session['status'],row['id']))
    return c.execute('SELECT * FROM arrow_vip_attempt268 WHERE id=%s',(row['id'],)).fetchone()

def reconcile(c,row):
    if not row or row['status'] in TERMINAL:return row
    if row['subscription_id']:return refresh_subscription(c,row,row['subscription_id'])
    if row['session_id']:return reconcile_session(c,row,stripe('GET','checkout/sessions/'+row['session_id']))
    # If an API response was lost, recover by its durable metadata before releasing
    # the reservation. Only after the original remote session could no longer be paid.
    if time.time()>row['created']+3900:
        params={'created[gte]':row['created']-60,'created[lte]':row['created']+1200,'limit':100}
        for _ in range(10):
            page=stripe('GET','checkout/sessions',params)
            entries=page.get('data')
            if not isinstance(entries,list):raise HTTPException(502,'Checkout recovery unavailable')
            for session in entries:
                if (session.get('metadata') or {}).get('hotem_vip_attempt')==row['id']:
                    return reconcile_session(c,row,session)
            if page.get('has_more') is False:
                c.execute("UPDATE arrow_vip_attempt268 SET status='expired',updated=now() WHERE id=%s",(row['id'],))
                return c.execute('SELECT * FROM arrow_vip_attempt268 WHERE id=%s',(row['id'],)).fetchone()
            if not entries or not identifier(entries[-1],'cs_live_'):break
            params['starting_after']=entries[-1]['id']
        raise HTTPException(409,'Checkout recovery requires Stripe administrator review')
    return row

def get_state(c,player):
    row=last_row(c,player)
    state=dict(mode='live',checkout_mode=launch_mode(c),configured=bool(config()),
        checkout_available=bool(checkout_allowed(c,player)),owner=owner(c,player),linked=linked(c,player),
        active=bool(row and row['status'] in ('active','past_due') and row['paid_until']>int(time.time())),
        status=row['status'] if row else 'none',plan=row['plan'] if row else None,
        paid_until=row['paid_until'] if row else 0,cancel_at_end=bool(row and row['cancel_at_end']),
        can_manage=bool(config() and row and row['customer_id'] and row['subscription_id']),
        pending=bool(row and row['status'] in ('reserved','open')),
        founding_left=founding_left(c),
        founding_used=bool(c.execute("SELECT 1 FROM arrow_vip_attempt268 WHERE player=%s AND plan='founding' AND ever_paid",(player,)).fetchone()))
    play=playbilling289.entitlement(c,player)
    if play and (not state['active'] or play['paid_until']>state['paid_until']):
        state.update(active=True,status='active',plan=play['sku'].removeprefix('hotem_vip_'),paid_until=play['paid_until'],billing_provider='google_play',cancel_at_end=play['state']=='SUBSCRIPTION_STATE_CANCELED',checkout_available=False)
    else:state['billing_provider']='stripe' if state['active'] else None
    state['reviewer']=reviewer(c,player)
    return state

def process_event(c,event):
    checked(event)
    typ=event.get('type')
    if typ not in EVENTS:return
    eid=identifier(event,'evt_')
    if not eid:raise HTTPException(400,'Invalid event ID')
    lock(c)
    if c.execute('SELECT 1 FROM arrow_vip_event268 WHERE id=%s',(eid,)).fetchone():return
    obj=(event.get('data') or {}).get('object')
    if not isinstance(obj,dict):raise HTTPException(400,'Snapshot event required')
    checked(obj)
    if typ.startswith('checkout.'):
        if obj.get('mode')=='subscription':
            attempt=(obj.get('metadata') or {}).get('hotem_vip_attempt')
            row=c.execute('SELECT * FROM arrow_vip_attempt268 WHERE id=%s',(attempt,)).fetchone() if isinstance(attempt,str) else None
            if row:
                # Recover authoritative state even if checkout events arrive after subscription events.
                sid=identifier(obj,'cs_live_')
                if not sid:raise HTTPException(400,'Invalid session')
                reconcile_session(c,row,stripe('GET','checkout/sessions/'+sid))
    elif typ.startswith('credit_note.'):
        iid=identifier(obj.get('invoice'),'in_')
        if iid:
            inv=checked(stripe('GET','invoices/'+iid))
            sid=subscription_id(inv)
            row=c.execute('SELECT * FROM arrow_vip_attempt268 WHERE subscription_id=%s',(sid,)).fetchone() if sid else None
            if row:refresh_subscription(c,row,sid,iid)
    else:
        sid=identifier(obj,'sub_') if typ.startswith('customer.') else subscription_id(obj)
        attempt=(obj.get('metadata') or {}).get('hotem_vip_attempt') if typ.startswith('customer.') else (((obj.get('parent') or {}).get('subscription_details') or obj.get('subscription_details') or {}).get('metadata') or {}).get('hotem_vip_attempt')
        row=c.execute('SELECT * FROM arrow_vip_attempt268 WHERE subscription_id=%s',(sid,)).fetchone() if sid else None
        if not row and isinstance(attempt,str):
            row=c.execute('SELECT * FROM arrow_vip_attempt268 WHERE id=%s',(attempt,)).fetchone()
        if row and sid:
            refresh_subscription(c,row,sid,identifier(obj,'in_') if typ in ('invoice.paid','invoice.payment_succeeded') else None)
    c.execute('INSERT INTO arrow_vip_event268(id,event_type) VALUES (%s,%s) ON CONFLICT DO NOTHING',(eid,typ))

class Auth(BaseModel):
    token:str=Field(max_length=64)
class Checkout(Auth):
    plan:Literal['monthly','quarterly','annual','founding']
    real_money_ack:Literal[True]
    terms_version:Literal['268.0']
class Status(Auth):
    refresh:bool=False

def install(app,lookup):
    def account(body):
        p=lookup(body.token)
        if not p:raise HTTPException(401,'Sign in to HOTEM')
        return p
    def purchaser(c,p):
        if not checkout_allowed(c,p):raise HTTPException(403,'New VIP purchases are not available for this account')
    def billing_ready():
        if not config():raise HTTPException(503,'Live VIP billing unavailable')

    @app.post('/vip268/status')
    def status(body:Status):
        p=account(body)
        with connection() as c:
            if body.refresh and config():
                lock(c)
                reconcile(c,last_row(c,p))
            return get_state(c,p)
    @app.post('/vip268/verify-prices')
    def prices(body:Auth):
        p=account(body)
        with connection() as c:
            if not owner(c,p):raise HTTPException(403,'Owner only')
        billing_ready()
        return {'mode':'live','verified':[plan for plan in PLANS if verify_price(plan)]}
    @app.post('/vip268/checkout')
    def checkout(body:Checkout):
        p=account(body)
        with connection() as c:
            lock(c);purchaser(c,p)
            reconcile(c,last_row(c,p))
            row=reserve(c,p,body.plan)
            attempt=row['id']
        with connection() as c:
            lock(c);purchaser(c,p)
            row=c.execute('SELECT * FROM arrow_vip_attempt268 WHERE id=%s',(attempt,)).fetchone()
            if row['status'] not in ('reserved','open') or row['subscription_id'] or row['plan']!=body.plan:
                raise HTTPException(409,'You already have a subscription. Open Manage Subscription.')
            if row['session_id']:
                session=stripe('GET','checkout/sessions/'+row['session_id'])
            else:
                # Retry using durable idempotency key only while a session can safely be created.
                if time.time()>row['created']+1200:
                    raise HTTPException(409,'Earlier checkout is unresolved. Refresh subscription status after its one-hour expiry.')
                session=stripe('POST','checkout/sessions',checkout_payload(row),'hotem-vip-'+attempt)
            row=reconcile_session(c,row,session)
            if row['status']!='open':raise HTTPException(409,'Checkout is no longer open. Refresh subscription status.')
            url=session.get('url','')
            if not isinstance(url,str) or not url.startswith('https://checkout.stripe.com/'):
                raise HTTPException(502,'Invalid checkout URL')
            return {'url':url,'plan':row['plan']}
    @app.post('/vip268/cancel-checkout')
    def cancel_checkout(body:Auth):
        p=account(body)
        with connection() as c:
            billing_ready();lock(c)
            row=reconcile(c,last_row(c,p))
            if row and row['status']=='open':
                reconcile_session(c,row,stripe('POST','checkout/sessions/'+row['session_id']+'/expire',{}))
            elif row and row['status']=='reserved':
                raise HTTPException(409,'Checkout creation is unresolved. Retry checkout first.')
            return get_state(c,p)
    @app.post('/vip268/portal')
    def portal(body:Auth):
        p=account(body)
        with connection() as c:
            billing_ready();lock(c)
            row=reconcile(c,last_row(c,p))
            if not row or not row['customer_id'] or not row['subscription_id']:
                raise HTTPException(409,'No Stripe subscription to manage')
            reply=stripe('POST','billing_portal/sessions',{'customer':row['customer_id'],'return_url':GAME+'?vip268=portal'})
            url=reply.get('url','')
            if not isinstance(url,str) or not url.startswith('https://billing.stripe.com/'):
                raise HTTPException(502,'Invalid customer portal URL')
            return {'url':url}
    @app.post('/api/stripe/webhook')
    async def webhook(request:Request):
        settings=config()
        if not settings:raise HTTPException(503,'VIP live billing unavailable')
        raw=bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw)>512*1024:raise HTTPException(413,'Event too large')
        event=verify(bytes(raw),request.headers.get('stripe-signature',''),settings[1],time.time())
        def store():
            with connection() as c:process_event(c,event)
        await run_in_threadpool(store)
        return {'received':True}
