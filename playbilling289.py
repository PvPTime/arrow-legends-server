"""Google Play purchases, separate from Stripe; wallet and VIP entitlement shared."""
import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import time
from datetime import datetime
from urllib.parse import quote

import psycopg
import requests
from fastapi import HTTPException
from psycopg.rows import dict_row
from pydantic import BaseModel, Field
import play273

LOG = logging.getLogger(__name__)
LOCK = 268001  # Same lock as Stripe VIP reservations.
PRODUCTS = {
    'hotem_gold_500': ('gold', 500),
    'hotem_gold_2600': ('gold', 2600),
    'hotem_gold_5500': ('gold', 5500),
    'hotem_gold_11500': ('gold', 11500),
    'hotem_vip_monthly': ('vip', 'monthly'),
    'hotem_vip_quarterly': ('vip', 'quarterly'),
    'hotem_vip_annual': ('vip', 'annual'),
}
ACTIVE = {'SUBSCRIPTION_STATE_ACTIVE', 'SUBSCRIPTION_STATE_IN_GRACE_PERIOD',
          'SUBSCRIPTION_STATE_CANCELED'}

def db():
    return psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=8, row_factory=dict_row)

def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS arrow_play_purchase289 (
      token_hash text PRIMARY KEY, token text NOT NULL, player bigint NOT NULL REFERENCES arrow_guest_accounts(player_id),
      sku text NOT NULL, kind text NOT NULL, order_id text,
      gold integer NOT NULL DEFAULT 0, recovered integer NOT NULL DEFAULT 0,
      paid_until bigint NOT NULL DEFAULT 0, state text NOT NULL, finalized boolean NOT NULL DEFAULT false,
      updated timestamptz NOT NULL DEFAULT now());
      CREATE UNIQUE INDEX IF NOT EXISTS arrow_play_order289 ON arrow_play_purchase289(order_id) WHERE order_id IS NOT NULL;
      CREATE INDEX IF NOT EXISTS arrow_play_player289 ON arrow_play_purchase289(player,kind);
      CREATE TABLE IF NOT EXISTS arrow_play_void289 (order_id text PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS arrow_play_reserve289 (
      player bigint PRIMARY KEY REFERENCES arrow_guest_accounts(player_id),
      sku text NOT NULL, expires bigint NOT NULL);
    """)

def config():
    package = os.getenv('HOTEM_PLAY_PACKAGE','').strip()
    key = os.getenv('HOTEM_PLAY_ACCOUNT_SECRET','').strip()
    raw = os.getenv('GOOGLE_PLAY_SERVICE_ACCOUNT_JSON','').strip()
    if not re.fullmatch(r'[a-zA-Z][\w]*(?:\.[a-zA-Z][\w]*)+', package) or len(key)<32 or not raw:
        return None
    try:
        from google.oauth2 import service_account
        credentials = service_account.Credentials.from_service_account_info(
            json.loads(raw), scopes=['https://www.googleapis.com/auth/androidpublisher'])
        return package,key,credentials
    except Exception:
        return None

def enabled():
    return (os.getenv('HOTEM_PLAY_BILLING_ENABLED')=='1'
        and os.getenv('HOTEM_PLAY_ACCOUNT_BINDING_READY')=='1' and bool(config()))

def binding(player, settings):
    return hmac.new(settings[1].encode(), str(player).encode(), hashlib.sha256).hexdigest()

def api(settings, method, path, params=None):
    try:
        from google.auth.transport.requests import Request
        credentials=settings[2]
        if not credentials.valid:
            credentials.refresh(Request())
        r=requests.request(method,'https://androidpublisher.googleapis.com/androidpublisher/v3/applications/'
            +quote(settings[0],safe='')+'/purchases/'+path, params=params,
            headers={'Authorization':'Bearer '+credentials.token}, json={} if method=='POST' else None,
            timeout=(5,15), allow_redirects=False)
        if not r.ok:
            raise HTTPException(502,'Google Play verification unavailable. Retry purchase recovery.')
        return r.json() if r.content else {}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502,'Google Play verification unavailable. Retry purchase recovery.') from None

def lock(c):
    c.execute('SELECT pg_advisory_xact_lock(%s)',(LOCK,))

def entitlement(c, player):
    row=c.execute("""SELECT sku,paid_until,state FROM arrow_play_purchase289 WHERE player=%s AND kind='vip'
        AND paid_until>%s ORDER BY paid_until DESC LIMIT 1""",(player,int(time.time()))).fetchone()
    if not row:return None
    return dict(row) if isinstance(row,dict) else dict(zip(('sku','paid_until','state'),row))

def vip_blocked(c, player):
    if entitlement(c,player):return True
    return bool(c.execute('SELECT 1 FROM arrow_play_reserve289 WHERE player=%s AND expires>%s',
                          (player,int(time.time()))).fetchone())

def stripe_open(c,player):
    return bool(c.execute("""SELECT 1 FROM arrow_vip_attempt268 WHERE player=%s
        AND status NOT IN ('expired','canceled','incomplete_expired')""",(player,)).fetchone())

def verified(settings, player, sku, token):
    kind,value=PRODUCTS[sku]
    t=quote(token,safe='')
    if kind=='gold':
        d=api(settings,'GET','products/'+quote(sku,safe='')+'/tokens/'+t)
        if d.get('obfuscatedExternalAccountId')!=binding(player,settings):
            raise HTTPException(403,'Purchase is not securely linked to this HOTEM account')
        if d.get('purchaseType')==0:
            raise HTTPException(400,'Test purchases cannot credit live Gold')
        if d.get('purchaseState')!=0 or d.get('quantity',1)!=1:
            raise HTTPException(409,'Purchase is not a completed single-item purchase')
        if not d.get('orderId'):raise HTTPException(409,'Google Play order not confirmed')
        return dict(order=d['orderId'],gold=value,until=0,state='purchased',done=d.get('consumptionState')==1)
    d=api(settings,'GET','subscriptionsv2/tokens/'+t)
    if (d.get('externalAccountIdentifiers') or {}).get('obfuscatedExternalAccountId')!=binding(player,settings):
        raise HTTPException(403,'Subscription is not securely linked to this HOTEM account')
    if 'testPurchase' in d:raise HTTPException(400,'Test subscriptions cannot credit live VIP')
    lines=d.get('lineItems') or []
    if len(lines)!=1 or lines[0].get('productId')!=sku:
        raise HTTPException(409,'Subscription product does not match')
    item=lines[0]
    order=item.get('latestSuccessfulOrderId') or d.get('latestOrderId')
    if not order:raise HTTPException(409,'Subscription order not confirmed')
    state=d.get('subscriptionState','unknown')
    expiry=0
    if state in ACTIVE:
        try:expiry=int(datetime.fromisoformat(item['expiryTime'].replace('Z','+00:00')).timestamp())
        except (KeyError,ValueError,TypeError):raise HTTPException(502,'Invalid subscription expiry') from None
    return dict(order=order,gold=0,until=expiry,state=state,done=d.get('acknowledgementState')=='ACKNOWLEDGEMENT_STATE_ACKNOWLEDGED')

def finalize(settings,sku,token):
    t=quote(token,safe='')
    kind=PRODUCTS[sku][0]
    path=('products/'+quote(sku,safe='')+'/tokens/'+t+':consume' if kind=='gold'
          else 'subscriptions/'+quote(sku,safe='')+'/tokens/'+t+':acknowledge')
    api(settings,'POST',path)

def apply_purchase(player,sku,token,allow_new=True):
    settings=config()
    if not settings:raise HTTPException(503,'Google Play billing not configured')
    digest=hashlib.sha256(token.encode()).hexdigest()
    kind=PRODUCTS[sku][0]
    with db() as c:
        lock(c)
        old=c.execute('SELECT * FROM arrow_play_purchase289 WHERE token_hash=%s',(digest,)).fetchone()
        if old and (str(old['player'])!=str(player) or old['sku']!=sku):
            raise HTTPException(409,'Purchase belongs to a different account or product')
        if not old and not allow_new:raise HTTPException(403,'New purchases are unavailable')
        if old and old['state']=='voided' and kind=='gold':
            raise HTTPException(409,'Purchase has been refunded')
        data=verified(settings,player,sku,token)
        voided=c.execute('SELECT 1 FROM arrow_play_void289 WHERE order_id=%s',(data['order'],)).fetchone()
        if not old:
            if data['done'] or voided:raise HTTPException(409,'Purchase is already completed or refunded')
            if kind=='vip':
                if data['until']<=int(time.time()):raise HTTPException(409,'Subscription is not active')
                if stripe_open(c,player) or entitlement(c,player):
                    raise HTTPException(409,'An existing VIP subscription must be managed first')
            c.execute("""INSERT INTO arrow_play_purchase289(token_hash,token,player,sku,kind,order_id,gold,paid_until,state,finalized)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (digest,token,player,sku,kind,data['order'],data['gold'],0 if voided else data['until'],data['state'],data['done']))
            if kind=='gold':
                c.execute('INSERT INTO arrow_wallet157(player) VALUES(%s) ON CONFLICT DO NOTHING',(player,))
                c.execute('UPDATE arrow_wallet157 SET gold=gold+%s WHERE player=%s',(data['gold'],player))
            else:
                c.execute('DELETE FROM arrow_play_reserve289 WHERE player=%s',(player,))
        elif kind=='vip':
            c.execute("""UPDATE arrow_play_purchase289 SET order_id=%s,paid_until=%s,state=%s,finalized=%s,updated=now()
                WHERE token_hash=%s""",(data['order'],0 if voided else data['until'],data['state'],data['done'],digest))
        elif data['done']:
            c.execute('UPDATE arrow_play_purchase289 SET finalized=true WHERE token_hash=%s',(digest,))
        if kind=='gold' and voided:
            revoke(c,data['order'])
        c.commit() # Commit entitlement before consuming or acknowledging.
        if voided:raise HTTPException(409,'Purchase has been refunded')
    if not data['done'] and (kind=='gold' or data['until']>int(time.time())):
        finalize(settings,sku,token)
        with db() as c:
            c.execute('UPDATE arrow_play_purchase289 SET finalized=true WHERE token_hash=%s',(digest,))
    return {'verified':True}

def revoke(c,order):
    c.execute('INSERT INTO arrow_play_void289(order_id) VALUES(%s) ON CONFLICT DO NOTHING',(order,))
    r=c.execute('SELECT * FROM arrow_play_purchase289 WHERE order_id=%s FOR UPDATE',(order,)).fetchone()
    if not r or r['state']=='voided':return
    if r['kind']=='gold':
        w=c.execute('SELECT gold FROM arrow_wallet157 WHERE player=%s FOR UPDATE',(r['player'],)).fetchone()
        debit=min(max(0,w['gold'] if w else 0),r['gold'])
        if debit:c.execute('UPDATE arrow_wallet157 SET gold=gold-%s WHERE player=%s',(debit,r['player']))
        c.execute("UPDATE arrow_play_purchase289 SET state='voided',recovered=%s,updated=now() WHERE token_hash=%s",(debit,r['token_hash']))
    else:
        c.execute("UPDATE arrow_play_purchase289 SET state='voided',paid_until=0,updated=now() WHERE token_hash=%s",(r['token_hash'],))

def reconcile():
    settings=config()
    if not settings:return
    # Subscription and unfinalized purchase recovery; never log tokens or credentials.
    with db() as c:
        rows=c.execute("""SELECT player,sku,token FROM arrow_play_purchase289
            WHERE (kind='vip' AND (paid_until>%s OR updated>now()-interval '90 days')) OR (kind='gold' AND NOT finalized AND state!='voided')
            ORDER BY updated LIMIT 200""",(int(time.time()),)).fetchall()
    # Voided purchases include only recent records; run continuously, including when sales are closed.
    page=None
    while True:
        params={'type':1,'maxResults':1000}
        if page:params['token']=page
        d=api(settings,'GET','voidedpurchases',params)
        with db() as c:
            lock(c)
            for item in d.get('voidedPurchases',[]):
                if item.get('orderId'):revoke(c,item['orderId'])
        page=(d.get('tokenPagination') or {}).get('nextPageToken')
        if not page:break
    for r in rows:
        try:apply_purchase(r['player'],r['sku'],r['token'],allow_new=False)
        except Exception:
            # Retry later without raw provider error (which may contain token).
            LOG.warning('Google Play reconciliation item not ready')
            with db() as c:
                c.execute('UPDATE arrow_play_purchase289 SET updated=now() WHERE token_hash=%s',(hashlib.sha256(r['token'].encode()).hexdigest(),))

class Auth(BaseModel):
    token:str=Field(max_length=64)
class Prepare(Auth):
    sku:str=Field(max_length=80)
class Claim(Prepare):
    purchase_token:str=Field(min_length=1,max_length=4096)

def install(app,lookup):
    def player(body):
        if not play273.PLAY_CONTEXT.get():raise HTTPException(403,'Google Play edition only')
        p=lookup(body.token,True,True)
        if not p:raise HTTPException(401,'Sign in with an invited Google-linked account')
        return p
    @app.post('/play289/status')
    def status(body:Auth):
        p=player(body)
        with db() as c:
            from vip268 import reviewer
            review=reviewer(c,p)
            return {'enabled':enabled() and not review,'products':list(PRODUCTS),'vip_blocked':review or vip_blocked(c,p) or stripe_open(c,p)}
    @app.post('/play289/prepare')
    def prepare(body:Prepare):
        p=player(body)
        from vip268 import reviewer
        with db() as c:
            if reviewer(c,p):raise HTTPException(403,'Reviewer purchases unavailable')
        if not enabled():raise HTTPException(503,'Google Play checkout not activated')
        if body.sku not in PRODUCTS:raise HTTPException(400,'Unknown product')
        settings=config()
        with db() as c:
            lock(c)
            if PRODUCTS[body.sku][0]=='vip':
                if stripe_open(c,p) or vip_blocked(c,p):
                    raise HTTPException(409,'Manage or recover your current membership first')
                c.execute("""INSERT INTO arrow_play_reserve289(player,sku,expires) VALUES(%s,%s,%s)
                    ON CONFLICT(player) DO UPDATE SET sku=excluded.sku,expires=excluded.expires""",(p,body.sku,int(time.time())+3600))
        return {'account_id':binding(p,settings)}
    @app.post('/play289/claim')
    def claim(body:Claim):
        p=player(body)
        from vip268 import reviewer
        with db() as c:
            if reviewer(c,p):raise HTTPException(403,'Reviewer purchases unavailable')
        if body.sku not in PRODUCTS:raise HTTPException(400,'Unknown product')
        return apply_purchase(p,body.sku,body.purchase_token,allow_new=enabled())
    @app.on_event('startup')
    async def start():
        async def loop():
            while True:
                try:await asyncio.to_thread(reconcile)
                except Exception:LOG.warning('Google Play reconciliation unavailable; will retry')
                await asyncio.sleep(300)
        app.state.play289_task=asyncio.create_task(loop())
    @app.on_event('shutdown')
    async def stop():
        task=getattr(app.state,'play289_task',None)
        if task:task.cancel()
