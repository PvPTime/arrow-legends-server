"""Owner-only Gold management. Refunds are initiated in Stripe, never here."""
from typing import Literal
from fastapi import Cookie, HTTPException, Query
from pydantic import BaseModel,Field
import payments as gold
import vip268 as vip

class Mode(BaseModel):
    mode: Literal['closed','owner','public']
    expected_revision:int=Field(ge=0)
    confirmation:str=Field(default='',max_length=60)
    account_ready:bool=False
    policies_ready:bool=False
    webhook_ready:bool=False

class Package(BaseModel):
    gold:int=Field(strict=True,ge=1,le=1000000)
    amount:int=Field(strict=True,ge=50,le=100000)
    price:str|None=Field(default=None,pattern=r'^price_[A-Za-z0-9_]{1,180}$')
    enabled:bool=True
    expected_revision:int=Field(ge=0)

class Reconcile(BaseModel):
    order:str=Field(pattern=r'^[a-f0-9]{48}$')

def install(app,require_admin,audit):
    def owner(c,t):
        p=require_admin(c,t)
        if not vip.owner(c,p):raise HTTPException(403,'Gold Purchase Management is restricted to the HOTEM owner')
        return p

    @app.get('/admin/api/gold270')
    def overview(arrow_admin187:str=Cookie(default='')):
        with gold.connection() as c:
            owner_tuple(c,arrow_admin187,owner)
            st=gold.state(c)
            summary=c.execute("""SELECT count(*) FILTER(WHERE paid IS NOT NULL) AS paid,
              coalesce(sum(amount) FILTER(WHERE paid IS NOT NULL),0) AS gross,
              coalesce(sum(refunded_pence),0) AS refunded,
              count(*) FILTER(WHERE paid IS NULL AND state IN ('reserved','pending','open','legacy')) AS pending,
              count(*) FILTER(WHERE paid IS NULL AND state IN ('failed','expired')) AS failed,
              coalesce(sum(gold) FILTER(WHERE paid IS NOT NULL),0) AS gold_issued,
              coalesce(sum(revoked_gold),0) AS gold_revoked,
              coalesce(sum(greatest(0,(gold::bigint*refunded_pence/amount)-revoked_gold)),0) AS outstanding
              FROM arrow_market_orders187 WHERE live""").fetchone()
            webhook=c.execute('SELECT count(*) AS count,max(received) AS last FROM arrow_gold_event270').fetchone()
            return dict(**st,configured=bool(gold.config()),emergency_closed=gold.emergency_closed(),
                effective_mode='closed' if gold.emergency_closed() or not gold.config() else st['mode'],
                packs=gold.packs(c),summary=summary,webhook=webhook,webhook_url=gold.WEBHOOK,events=sorted(gold.EVENTS))

    @app.get('/admin/api/gold270/diagnostics')
    def diagnose(arrow_admin187:str=Cookie(default='')):
        with gold.connection() as c:
            owner_tuple(c,arrow_admin187,owner)
            rows=gold.packs(c)
        return gold.diagnostics(rows)

    @app.post('/admin/api/gold270/mode')
    def mode(body:Mode,arrow_admin187:str=Cookie(default='')):
        with gold.connection() as c:
            owner_tuple(c,arrow_admin187,owner)
            initial_revision=gold.state(c)['revision']
            rows=gold.packs(c)
        if body.mode!='closed':
            if body.expected_revision!=initial_revision:raise HTTPException(409,'Gold settings changed. Refresh first.')
            phrase='ENABLE OWNER GOLD' if body.mode=='owner' else 'ENABLE PUBLIC GOLD'
            if body.confirmation.strip()!=phrase or not (body.account_ready and body.policies_ready and body.webhook_ready):
                raise HTTPException(400,'Complete all readiness confirmations and type '+phrase)
            d=gold.diagnostics(rows)
            if gold.emergency_closed() or not d['configured'] or not d['prices_ok']:
                raise HTTPException(409,'Configure Gold keys and verify every enabled price first')
            if d['webhook']['status'] in ('missing','incomplete'):
                raise HTTPException(409,'Fix the live Gold webhook in Stripe Workbench first')
        with gold.connection() as c:
            actor=owner_tuple(c,arrow_admin187,owner)
            gold.lock(c);st=gold.state(c)
            if body.mode!='closed' and (st['revision']!=body.expected_revision or gold.emergency_closed() or not gold.config()):
                raise HTTPException(409,'Gold settings changed. Refresh and confirm again.')
            c.execute('UPDATE arrow_gold_control270 SET mode=%s,revision=revision+1,changed=now() WHERE singleton=1',(body.mode,))
            audit_tuple(c,audit,actor,'Gold checkout availability',None,dict(mode=st['mode']),dict(mode=body.mode))
            return {'mode':body.mode}

    @app.post('/admin/api/gold270/package')
    def save_package(body:Package,arrow_admin187:str=Cookie(default='')):
        with gold.connection() as c:
            actor=owner_tuple(c,arrow_admin187,owner);gold.lock(c);st=gold.state(c)
            if st['revision']!=body.expected_revision:raise HTTPException(409,'Gold settings changed. Refresh first.')
            # Close before editing catalogue, re-verify all prices upon opening.
            if st['mode']!='closed':raise HTTPException(409,'Close new Gold checkout before editing packages')
            old=c.execute('SELECT * FROM arrow_gold_packs270 WHERE gold=%s',(body.gold,)).fetchone()
            if body.price and c.execute('SELECT gold FROM arrow_gold_packs270 WHERE price=%s AND gold<>%s',(body.price,body.gold)).fetchone():
                raise HTTPException(409,'This Stripe price is assigned to another package')
            if not old and len(gold.packs(c))>=40:raise HTTPException(409,'Maximum 40 packages')
            c.execute("""INSERT INTO arrow_gold_packs270(gold,amount,price,enabled) VALUES(%s,%s,%s,%s)
              ON CONFLICT(gold) DO UPDATE SET amount=excluded.amount,price=excluded.price,enabled=excluded.enabled""",
              (body.gold,body.amount,body.price,body.enabled))
            c.execute('UPDATE arrow_gold_control270 SET revision=revision+1,changed=now() WHERE singleton=1')
            audit_tuple(c,audit,actor,'Gold package saved',None,old,body.model_dump(exclude={'expected_revision'}))
            return {'ok':True}

    @app.get('/admin/api/gold270/records')
    def records(page:int=Query(default=0,ge=0,le=100000),player:int|None=Query(default=None,ge=1,le=9223372036854775807),
                status:Literal['all','paid','pending','failed','refunded']='all',arrow_admin187:str=Cookie(default='')):
        condition={'all':'true','paid':'paid IS NOT NULL AND refunded_pence=0','pending':"paid IS NULL AND state IN ('reserved','open','pending','legacy')",
                   'failed':"paid IS NULL AND state IN ('failed','expired')",'refunded':'refunded_pence>0'}[status]
        with gold.connection() as c:
            owner_tuple(c,arrow_admin187,owner)
            rows=c.execute('SELECT * FROM arrow_market_orders187 WHERE live AND (%s::bigint IS NULL OR player=%s::bigint) AND '+condition+
                ' ORDER BY created DESC,id DESC LIMIT 51 OFFSET %s',(player,player,page*50)).fetchall()
            return dict(rows=[dict(**gold.snapshot_order(r),player=str(r['player']),stripe_session=r['stripe_session'],stripe_intent=r['stripe_intent'],
                                   legacy=r['accepted_terms'] is None) for r in rows[:50]],more=len(rows)>50)

    @app.post('/admin/api/gold270/reconcile')
    def reconcile(body:Reconcile,arrow_admin187:str=Cookie(default='')):
        with gold.connection() as c:
            actor=owner_tuple(c,arrow_admin187,owner)
            row=gold.order_row(c,body.order)
            if not row or not row['live']:raise HTTPException(404,'Gold order not found')
            if not row['stripe_session']:
                # Search by the stored player/reference; only bind an exact
                # server-generated order metadata match. Never create a charge.
                params={'limit':100};match=None
                for _ in range(5):
                    page=gold.stripe('GET','checkout/sessions',params)
                    entries=page.get('data')
                    if not isinstance(entries,list):raise HTTPException(502,'Invalid session listing')
                    match=next((s for s in entries if (s.get('metadata') or {}).get('arrow_order')==row['id']),None)
                    if match or page.get('has_more') is False:break
                    if not entries or not gold.ident(entries[-1],'cs_live_'):break
                    params['starting_after']=entries[-1]['id']
                if not match:raise HTTPException(409,'No matching Stripe checkout found in recent sessions. Check Workbench before any further action.')
                sid=match['id']
            else:sid=row['stripe_session']
            old=gold.snapshot_order(row)
            updated=gold.settle(c,row,gold.fetch_session(sid),reconcile_refund=True)
            result=gold.snapshot_order(updated)
            # Audit values must be JSON serializable.
            audit_tuple(c,audit,actor,'Gold payment reconciled',None,
                {k:old[k] for k in ('id','state','refunded_pence','revoked_gold','outstanding_gold')},
                {k:result[k] for k in ('id','state','refunded_pence','revoked_gold','outstanding_gold')})
            return result

# Existing administrator.require_admin expects tuple rows. A temporary cursor
# with tuple_row retains its exact authorization logic without changing Gold's
# dict-row connection or committing outside the transaction.
class TupleConnection:
    def __init__(self,c):self.c=c
    def execute(self,sql,args=()):
        from psycopg.rows import tuple_row
        return self.c.cursor(row_factory=tuple_row).execute(sql,args)

def owner_tuple(c,t,owner):
    return owner(TupleConnection(c),t)

def audit_tuple(c,audit,*args):return audit(c,*args)
