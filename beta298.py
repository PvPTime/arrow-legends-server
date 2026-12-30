"""V298 private closed-test recruitment. Google opt-in is not verified by HOTEM."""
import csv
import hashlib
import io
import re
from fastapi import Cookie, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StrictBool
from typing import Literal

CONSENT_VERSION = '298-2026-12-29'
JOIN_URL = 'https://play.google.com/apps/testing/com.hotem.arrows'
STATES = ('pending','approved','invited','installed','rejected')
EMAIL = re.compile(r"[a-z0-9][a-z0-9._+%-]{0,63}@[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,63}", re.ASCII)

def normalize_email(value):
    value = value.strip().lower()
    if len(value)>254 or not EMAIL.fullmatch(value) or '..' in value:
        raise HTTPException(422,'Enter a valid Google Play account email.')
    return value

class Token(BaseModel):
    token: str = Field(pattern=r'^[0-9a-f]{64}$')

class Application(Token):
    email: str = Field(max_length=254)
    device: str = Field(default='',max_length=100)
    consent: StrictBool
    commitment: StrictBool
    adult: StrictBool

class Feedback(Token):
    feedback: str = Field(min_length=1,max_length=2000)

class Reward299(BaseModel):
    player: str = Field(pattern=r'^[0-9]{1,19}$')
    genuine_participation: StrictBool

class Manage(BaseModel):
    player: str = Field(pattern=r'^[0-9]{1,19}$')
    action: Literal['pending','approved','invited','installed','rejected','delete']

def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS arrow_beta298 (
       player_id BIGINT PRIMARY KEY REFERENCES arrow_guest_accounts(player_id) ON DELETE CASCADE,
       email TEXT NOT NULL UNIQUE, device TEXT NOT NULL DEFAULT '',
       status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','invited','installed','rejected')),
       consent_version TEXT NOT NULL, consented_at TIMESTAMPTZ NOT NULL DEFAULT now(),
       updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
       invited_at TIMESTAMPTZ, installed_at TIMESTAMPTZ,
       feedback TEXT NOT NULL DEFAULT '', feedback_at TIMESTAMPTZ
    )""")

FIELDS = "b.player_id,b.email,b.device,b.status,b.consented_at,b.updated_at,b.invited_at,b.installed_at,b.feedback,b.feedback_at"
def serialize(row):
    if not row:return None
    return dict(zip(('player','email','device','status','registered_at','updated_at','invited_at','installed_at','feedback','feedback_at'),
        [str(row[0]),*row[1:4],*[v.isoformat() if v else None for v in row[4:8]],row[8],row[9].isoformat() if row[9] else None]))

def csv_bytes(rows):
    stream=io.StringIO(newline='')
    writer=csv.writer(stream,lineterminator='\r\n')
    # Play Console email list: one email per row, no header, UTF-8 without BOM.
    for email in sorted(set(rows)):
        writer.writerow([normalize_email(email)])
    return stream.getvalue().encode('utf-8')

def install(app, find_account):
    from administrator import connection,require_admin
    from auth291 import identity
    import psycopg
    from contextlib import contextmanager

    @contextmanager
    def db():
        try:
            with connection() as c:yield c
        except psycopg.Error:
            raise HTTPException(503,'Beta registration database unavailable. Please retry.') from None

    def player(c,body):
        row=find_account(c,hashlib.sha256(body.token.encode()).hexdigest())
        if not row:raise HTTPException(401,'Connect your HOTEM account and retry.')
        info=identity(c,row[0])
        if info['reviewer']:raise HTTPException(403,'Reviewer accounts cannot register as testers.')
        return row[0]

    def own(c,p):
        return serialize(c.execute(f"SELECT {FIELDS} FROM arrow_beta298 b WHERE b.player_id=%s",(p,)).fetchone())

    @app.post('/account/hotem/beta298/status')
    def status(body:Token):
        with db() as c:p=player(c,body);return {'registration':own(c,p),'reward299':bool(c.execute('SELECT 1 FROM arrow_founding299 WHERE player_id=%s',(p,)).fetchone())}

    @app.post('/account/hotem/beta298/register')
    def register(body:Application):
        email=normalize_email(body.email)
        if not(body.consent and body.commitment and body.adult):
            raise HTTPException(422,'Confirm your consent, testing commitment and age before registering.')
        with db() as c:
            p=player(c,body)
            # Serialize calls for this player; a single case-normalized email is unique.
            c.execute('SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)',('beta298:'+str(p),))
            existing=own(c,p)
            if existing:
                # A retry is safe; change email by withdrawing and re-registering.
                if existing['email']==email:return {'registration':existing}
                raise HTTPException(409,'You already registered. Withdraw your current application to change your email.')
            row=c.execute("""INSERT INTO arrow_beta298(player_id,email,device,consent_version)
                VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING player_id""",
                (p,email,body.device.strip(),CONSENT_VERSION)).fetchone()
            if not row:raise HTTPException(409,'Unable to register this email. Check your application or contact beta support.')
            return {'registration':own(c,p)}

    @app.post('/account/hotem/beta298/withdraw')
    def withdraw(body:Token):
        with db() as c:
            p=player(c,body)
            c.execute('SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)',('beta298:'+str(p),))
            c.execute('DELETE FROM arrow_beta298 WHERE player_id=%s',(p,))
            return {'registration':None}

    @app.post('/account/hotem/beta298/feedback')
    def feedback(body:Feedback):
        value=body.feedback.strip()
        if not value:raise HTTPException(422,'Enter your feedback.')
        with db() as c:
            p=player(c,body)
            updated=c.execute("""UPDATE arrow_beta298 SET feedback=%s,feedback_at=now(),updated_at=now()
                WHERE player_id=%s AND status IN ('approved','invited','installed') RETURNING player_id""",(value,p)).fetchone()
            if not updated:raise HTTPException(403,'Feedback is available after your application is approved.')
            return {'registration':own(c,p)}

    @app.get('/admin/api/beta298')
    def admin_list(response:Response,arrow_admin187:str=Cookie(default='')):
        response.headers['Cache-Control']='no-store'
        with db() as c:
            require_admin(c,arrow_admin187)
            rows=c.execute(f"""SELECT {FIELDS},h.username,f.granted_at FROM arrow_beta298 b
                LEFT JOIN arrow_hotem_auth291 h ON h.player_id=b.player_id
                LEFT JOIN arrow_founding299 f ON f.player_id=b.player_id
                ORDER BY b.consented_at DESC""").fetchall()
            return {'rows':[dict(serialize(r[:10]),username=r[10],reward_granted_at=r[11].isoformat() if r[11] else None) for r in rows]}

    @app.post('/admin/api/beta298/manage')
    def admin_manage(body:Manage,response:Response,arrow_admin187:str=Cookie(default='')):
        response.headers['Cache-Control']='no-store'
        with db() as c:
            require_admin(c,arrow_admin187)
            p=int(body.player)
            if p>9223372036854775807:raise HTTPException(422,'Invalid player ID')
            if body.action=='delete':
                c.execute('DELETE FROM arrow_beta298 WHERE player_id=%s',(p,))
                return {'ok':True}
            row=c.execute("""UPDATE arrow_beta298 SET status=%s,updated_at=now(),
                invited_at=CASE WHEN %s IN ('invited','installed') THEN coalesce(invited_at,now()) WHEN %s IN ('pending','rejected','approved') THEN NULL ELSE invited_at END,
                installed_at=CASE WHEN %s='installed' THEN coalesce(installed_at,now()) ELSE NULL END
                WHERE player_id=%s RETURNING player_id""",(body.action,body.action,body.action,body.action,p)).fetchone()
            if not row:raise HTTPException(404,'Registration no longer exists.')
            return {'ok':True}

    @app.post('/admin/api/beta298/reward299')
    def grant_reward(body:Reward299,response:Response,arrow_admin187:str=Cookie(default='')):
        import founding299
        response.headers['Cache-Control']='no-store'
        with db() as c:
            actor=require_admin(c,arrow_admin187)
            if not body.genuine_participation:raise HTTPException(422,'Confirm genuine participation, not ratings or reviews.')
            p=int(body.player)
            if p>9223372036854775807:raise HTTPException(422,'Invalid player ID')
            return founding299.grant(c,p,actor)

    @app.get('/admin/api/beta298/csv')
    def export(arrow_admin187:str=Cookie(default='')):
        with db() as c:
            require_admin(c,arrow_admin187)
            emails=[r[0] for r in c.execute("SELECT email FROM arrow_beta298 WHERE status IN ('approved','invited','installed') ORDER BY email").fetchall()]
            return Response(csv_bytes(emails),media_type='text/csv; charset=utf-8',headers={'Cache-Control':'no-store','Content-Disposition':'attachment; filename=HOTEM_Beta_Testers.csv'})
