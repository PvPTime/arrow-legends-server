"""Owner-only live VIP administration. Provider diagnostics are read-only."""
import os
import time
from typing import Literal
from fastapi import Cookie, HTTPException, Query
from pydantic import BaseModel, Field
from psycopg.rows import dict_row
import vip268 as vip

WEBHOOK = 'https://arrow-legends-server.onrender.com/api/stripe/webhook'

class ModeChange(BaseModel):
    mode: Literal['closed','owner','public']
    confirmation: str = Field(default='',max_length=40)
    expected_revision: int | None = Field(default=None,ge=0)
    account_ready: bool = False
    policies_ready: bool = False
    webhook_ready: bool = False

class Reconcile(BaseModel):
    attempt: str = Field(pattern=r'^[a-f0-9]{48}$')
    invoice: str | None = Field(default=None,pattern=r'^in_[A-Za-z0-9_]{1,150}$')

def diagnostic():
    key=os.getenv('STRIPE_SECRET_KEY','').strip()
    secret=os.getenv('STRIPE_WEBHOOK_SECRET','').strip()
    key_live=key.startswith(('rk_live_','sk_live_'))
    secret_present=secret.startswith('whsec_')
    result=dict(key_live=key_live, secret_present=secret_present, prices=[],
                webhook=dict(status='unavailable',detail='Live configuration required'),
                checked_at=int(time.time()))
    for plan,(price,amount,interval,count) in vip.PLANS.items():
        row=dict(plan=plan,price=price,amount=amount,interval=interval,interval_count=count,ok=False,detail='Live configuration required')
        if vip.config():
            try:
                vip.verify_price(plan)
                row.update(ok=True,detail='Verified live, active, GBP, recurring and tax-inclusive')
            except HTTPException as exc:
                row['detail']=str(exc.detail)
        result['prices'].append(row)
    result['prices_ok']=all(p['ok'] for p in result['prices'])
    if vip.config():
        try:
            params={'limit':100}
            matching=[]
            for _ in range(5):
                page=vip.stripe('GET','webhook_endpoints',params)
                entries=page.get('data')
                if not isinstance(entries,list):
                    raise HTTPException(502,'Unexpected endpoint listing')
                matching.extend(e for e in entries if isinstance(e,dict) and e.get('url')==WEBHOOK and e.get('livemode') is True)
                if page.get('has_more') is False:
                    break
                if not entries or not vip.identifier(entries[-1],'we_'):
                    raise HTTPException(502,'Incomplete endpoint listing')
                params['starting_after']=entries[-1]['id']
            else:
                raise HTTPException(502,'Incomplete endpoint listing')
            enabled=[e for e in matching if e.get('status')=='enabled']
            coverage=[]
            # One enabled destination must subscribe to all events; avoid counting
            # disabled or sandbox endpoints as evidence of live delivery.
            for e in enabled:
                subscribed=set(e.get('enabled_events') or [])
                coverage.append(set() if '*' in subscribed else vip.EVENTS-subscribed)
            if coverage and any(not missing for missing in coverage):
                result['webhook']=dict(status='verified',detail='Live endpoint enabled; all required event types listed. Signing-secret match and delivery are not proven.')
            elif matching:
                missing=sorted(min(coverage,key=len)) if coverage else sorted(vip.EVENTS)
                result['webhook']=dict(status='incomplete',detail='Live endpoint disabled or missing required events',missing=missing)
            else:
                result['webhook']=dict(status='missing',detail='No matching live snapshot webhook endpoint found')
        except HTTPException as exc:
            result['webhook']=dict(status='unavailable',detail='Could not inspect endpoints with the current API key. Confirm configuration in Stripe Workbench. '+str(exc.detail))
    return result

def check_activation(body,diagnostics):
    if body.mode=='closed':
        return
    if vip.emergency_closed():
        raise HTTPException(409,'Emergency close is active in Render. Remove HOTEM_VIP_EMERGENCY_CLOSE to open purchases.')
    if body.confirmation.strip() != ('ENABLE OWNER CHECKOUT' if body.mode=='owner' else 'ENABLE PUBLIC CHECKOUT'):
        raise HTTPException(400,'Enter the exact confirmation phrase')
    if not (body.account_ready and body.policies_ready and body.webhook_ready):
        raise HTTPException(400,'Confirm Stripe account, policies, and live webhook readiness')
    if not diagnostics['prices_ok'] or not diagnostics['key_live'] or not diagnostics['secret_present']:
        raise HTTPException(409,'Live Stripe configuration and all four prices must pass verification')
    if diagnostics['webhook']['status'] in ('missing','incomplete'):
        raise HTTPException(409,'Fix the live webhook endpoint and its subscribed events in Workbench first')

def install(app,connection,require_admin,audit):
    def require_owner(c,token):
        player=require_admin(c,token)
        if not vip.owner(c,player):
            raise HTTPException(403,'VIP Management is restricted to the HOTEM owner')
        return player

    @app.get('/admin/api/vip269')
    def overview(arrow_admin187: str=Cookie(default='')):
        with connection() as c:
            require_owner(c,arrow_admin187)
            summary=vip.admin_summary(c)
            events,last=c.execute('SELECT count(*),max(received) FROM arrow_vip_event268').fetchone()
            types=c.execute('SELECT event_type,count(*) FROM arrow_vip_event268 WHERE event_type IS NOT NULL GROUP BY event_type ORDER BY event_type').fetchall()
            changed=c.execute('SELECT changed,revision FROM arrow_vip_control269 WHERE singleton=1').fetchone()
            return dict(summary=summary,stored_mode=vip.stored_mode(c),
                       emergency_closed=vip.emergency_closed(),changed=changed[0] if changed else None,revision=changed[1] if changed else 0,
                       webhook_url=WEBHOOK,event_count=events,last_event=last,event_types=types,
                       expected_events=sorted(vip.EVENTS))

    @app.get('/admin/api/vip269/diagnostics')
    def diagnose(arrow_admin187: str=Cookie(default='')):
        with connection() as c:
            require_owner(c,arrow_admin187)
        return diagnostic()

    @app.post('/admin/api/vip269/mode')
    def change(body: ModeChange,arrow_admin187: str=Cookie(default='')):
        # Authenticate before making remote requests, then recheck under the
        # same transaction lock as checkout to serialize availability changes.
        with connection() as c:
            require_owner(c,arrow_admin187)
        if body.mode!='closed':
            check_activation(body,diagnostic())
        with connection() as c:
            actor=require_owner(c,arrow_admin187)
            vip.lock(c)
            if body.mode!='closed' and (vip.emergency_closed() or not vip.config()):
                raise HTTPException(409,'Live checkout is unavailable')
            old=vip.stored_mode(c)
            revision=c.execute('SELECT revision FROM arrow_vip_control269 WHERE singleton=1').fetchone()
            actual=revision['revision'] if isinstance(revision,dict) else revision[0]
            if body.mode!='closed' and actual!=body.expected_revision:
                raise HTTPException(409,'Checkout settings changed. Refresh VIP Management and confirm again.')
            c.execute('UPDATE arrow_vip_control269 SET mode=%s,revision=revision+1,changed=now() WHERE singleton=1',(body.mode,))
            audit(c,actor,'VIP checkout availability',None,dict(mode=old),dict(mode=body.mode,
                  provider_readiness_confirmed=body.account_ready,policies_confirmed=body.policies_ready,
                  webhook_confirmed=body.webhook_ready))
            return dict(mode=vip.launch_mode(c))

    @app.get('/admin/api/vip269/records')
    def records(page: int=Query(default=0,ge=0,le=100000),player: int | None=Query(default=None,ge=1,le=9223372036854775807),
                record: Literal['subscriptions','invoices']='subscriptions',arrow_admin187: str=Cookie(default='')):
        with connection() as c:
            require_owner(c,arrow_admin187)
            with c.cursor(row_factory=dict_row) as cur:
                where=' WHERE (%s::bigint IS NULL OR a.player=%s::bigint)'
                if record=='subscriptions':
                    cur.execute('''SELECT a.id,a.player::text AS player,a.plan,a.status,a.paid_until,a.ever_paid,
                        a.cancel_at_end,a.subscription_id,a.updated,a.created
                        FROM arrow_vip_attempt268 a'''+where+' ORDER BY a.created DESC,a.id DESC LIMIT 51 OFFSET %s',
                        (player,player,page*50))
                else:
                    cur.execute('''SELECT i.id,i.attempt,a.player::text AS player,a.plan,i.amount,i.paid_until,i.credited,i.received
                        FROM arrow_vip_invoice268 i JOIN arrow_vip_attempt268 a ON i.attempt=a.id'''+where+
                        ' ORDER BY i.received DESC,i.id DESC LIMIT 51 OFFSET %s',(player,player,page*50))
                rows=cur.fetchall()
                return dict(rows=rows[:50],more=len(rows)>50)

    @app.post('/admin/api/vip269/reconcile')
    def refresh(body: Reconcile,arrow_admin187: str=Cookie(default='')):
        with connection() as c:
            require_owner(c,arrow_admin187)
            if not vip.config():raise HTTPException(503,'Live Stripe configuration required')
            vip.lock(c)
            with c.cursor(row_factory=dict_row) as cur:
                # vip268 helpers call .execute(...).fetchone() on a connection or cursor.
                row=cur.execute('SELECT * FROM arrow_vip_attempt268 WHERE id=%s',(body.attempt,)).fetchone()
                if not row:raise HTTPException(404,'VIP record not found')
                if body.invoice and not cur.execute('SELECT 1 FROM arrow_vip_invoice268 WHERE id=%s AND attempt=%s',(body.invoice,body.attempt)).fetchone():
                    raise HTTPException(404,'Invoice does not belong to this VIP record')
                if row['subscription_id']:
                    vip.refresh_subscription(cur,row,row['subscription_id'],body.invoice)
                else:
                    vip.reconcile(cur,row)
            return {'ok':True}
