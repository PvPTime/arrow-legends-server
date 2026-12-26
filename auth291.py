"""Additive HOTEM credentials; never change player IDs or Google subjects."""
import hashlib, hmac, os, re, secrets, smtplib, ssl
from hotem_email292 import resend_payload, smtp_message
import psycopg
from fastapi import HTTPException, Request, Cookie, BackgroundTasks
from pydantic import BaseModel, Field

def digest(s): return hashlib.sha256(s.encode()).hexdigest()
def connection(): return psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10)
def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS arrow_hotem_auth291 (
      player_id BIGINT PRIMARY KEY REFERENCES arrow_guest_accounts(player_id) ON DELETE CASCADE,
      username TEXT UNIQUE NOT NULL, email TEXT UNIQUE, password_hash TEXT NOT NULL,
      reviewer BOOLEAN NOT NULL DEFAULT false, disabled BOOLEAN NOT NULL DEFAULT false,
      CHECK (reviewer=(email IS NULL)))""")
    c.execute("""CREATE TABLE IF NOT EXISTS arrow_hotem_sessions291 (
      digest TEXT PRIMARY KEY, player_id BIGINT NOT NULL REFERENCES arrow_hotem_auth291(player_id) ON DELETE CASCADE,
      expires TIMESTAMPTZ NOT NULL DEFAULT now()+interval '7 days', revoked BOOLEAN NOT NULL DEFAULT false)""")
    c.execute("""CREATE TABLE IF NOT EXISTS arrow_hotem_challenges291 (
      digest TEXT PRIMARY KEY, purpose TEXT NOT NULL, player_id BIGINT REFERENCES arrow_guest_accounts(player_id) ON DELETE CASCADE,
      username TEXT, email TEXT NOT NULL, expires TIMESTAMPTZ NOT NULL DEFAULT now()+interval '20 minutes',
      used BOOLEAN NOT NULL DEFAULT false)""")
    c.execute("""CREATE TABLE IF NOT EXISTS arrow_hotem_rates291 (
      bucket TEXT PRIMARY KEY, started TIMESTAMPTZ NOT NULL DEFAULT now(), hits INT NOT NULL)""")

    c.execute("""CREATE TABLE IF NOT EXISTS arrow_hotem_login294 (
      bucket TEXT PRIMARY KEY, failures INT NOT NULL DEFAULT 0 CHECK(failures BETWEEN 0 AND 3),
      locked_until TIMESTAMPTZ, updated TIMESTAMPTZ NOT NULL DEFAULT now())""")
    c.execute("CREATE INDEX IF NOT EXISTS arrow_hotem_login294_updated ON arrow_hotem_login294(updated)")

# Dedicated non-admin reviewer credentials. Existing passwords are never changed
# until an administrator explicitly rotates them.
REVIEWER_ALPHABET='ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'
def reviewer_password():
    while True:
        pw=''.join(secrets.choice(REVIEWER_ALPHABET) for _ in range(7))
        if any(x.isupper() for x in pw) and any(x.islower() for x in pw) and any(x.isdigit() for x in pw):
            return pw

def login_bucket(player_id,ident=''):
    return 'player:'+str(player_id) if player_id is not None else 'unknown:'+digest(ident)

def login_locked(seconds=300):
    seconds=max(1,min(300,int(seconds)))
    minutes=(seconds+59)//60
    return HTTPException(429,f'Too many unsuccessful sign-in attempts. Please try again in {minutes} minute'+('s' if minutes!=1 else '')+'.',headers={'Retry-After':str(seconds)})

def login_guard(c,bucket):
    # The row lock spans verification, failure recording, and issuing a session.
    # Account aliases share the same bucket; unknown identifiers get the same response.
    c.execute("INSERT INTO arrow_hotem_login294(bucket) VALUES(%s) ON CONFLICT DO NOTHING",(bucket,))
    failures,locked,seconds=c.execute("""SELECT failures,locked_until,
      COALESCE(GREATEST(0,ceil(extract(epoch FROM locked_until-clock_timestamp())))::int,0)
      FROM arrow_hotem_login294 WHERE bucket=%s FOR UPDATE""",(bucket,)).fetchone()
    if seconds>0: raise login_locked(seconds)
    if locked is not None:
        c.execute("UPDATE arrow_hotem_login294 SET failures=0,locked_until=NULL,updated=clock_timestamp() WHERE bucket=%s",(bucket,))
        failures=0
    return failures

def login_failure(c,bucket,failures):
    failures+=1
    c.execute("""UPDATE arrow_hotem_login294 SET failures=%s,updated=clock_timestamp(),
      locked_until=CASE WHEN %s>=3 THEN clock_timestamp()+interval '5 minutes' ELSE NULL END WHERE bucket=%s""",(failures,failures,bucket))
    # Commit failed attempts before raising (otherwise connection context rolls back).
    c.commit()
    if failures>=3: raise login_locked()
    raise HTTPException(401,'Invalid sign-in details')

def clear_login(c,player_id):
    c.execute("DELETE FROM arrow_hotem_login294 WHERE bucket=%s",(login_bucket(player_id),))

def permanent(alias='a'):
    return f"({alias}.google_sub IS NOT NULL OR EXISTS (SELECT 1 FROM arrow_hotem_auth291 h WHERE h.player_id={alias}.player_id AND NOT h.disabled))"

def identity(c,p):
    r=c.execute("""SELECT a.google_sub IS NOT NULL,h.username,h.reviewer,h.disabled
       FROM arrow_guest_accounts a LEFT JOIN arrow_hotem_auth291 h USING(player_id) WHERE a.player_id=%s""",(p,)).fetchone()
    return dict(player_id=str(p),linked=bool(r[0] or (r[1] and not r[3])),google_linked=r[0],
                hotem_linked=bool(r[1] and not r[3]),username=r[1] if not r[3] else None,reviewer=bool(r[2]))

def password_hash(p):
    if not 6<=len(p)<=128: raise HTTPException(422,'Password must contain 6–128 characters')
    salt=secrets.token_hex(16)
    return salt+':'+hashlib.scrypt(p.encode(),salt=bytes.fromhex(salt),n=32768,r=8,p=1,maxmem=64*1024*1024).hex()
DUMMY='00'*16+':'+'00'*64
def verify(p,stored):
    s,h=stored.split(':')
    result=hashlib.scrypt(p.encode(),salt=bytes.fromhex(s),n=32768,r=8,p=1,maxmem=64*1024*1024).hex()
    return hmac.compare_digest(result,h)

def rate(request,scope,identifier,limit=6,minutes=15):
    ip=request.client.host if request.client else 'unknown'
    # No client-controlled forwarded IP. Limits persist across workers.
    with connection() as c:
        for value,cap in [(scope+':ip:'+ip,40),(scope+':id:'+identifier,limit)]:
            r=c.execute("""INSERT INTO arrow_hotem_rates291(bucket,hits) VALUES(%s,1)
              ON CONFLICT(bucket) DO UPDATE SET hits=CASE WHEN arrow_hotem_rates291.started<now()-(%s * interval '1 minute') THEN 1 ELSE arrow_hotem_rates291.hits+1 END,
              started=CASE WHEN arrow_hotem_rates291.started<now()-(%s * interval '1 minute') THEN now() ELSE arrow_hotem_rates291.started END RETURNING hits""",(digest(value),minutes,minutes)).fetchone()
            if r[0]>cap:
                c.commit()
                raise HTTPException(429,f'Too many requests. Try again in {minutes} minutes.')
        c.execute("DELETE FROM arrow_hotem_rates291 WHERE started<now()-interval '1 day'")

def clean_email(value):
    return re.sub(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]", "", value or "").strip().lower()

def email_name(username,email):
    u=username.strip().lower(); e=clean_email(email)
    if not re.fullmatch(r'[a-z0-9_]{3,24}',u): raise HTTPException(422,'Use 3–24 letters, digits or underscores for username')
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',e) or len(e)>254: raise HTTPException(422,'Enter a valid email address')
    return u,e

def send_email(email,code,purpose):
    # HTTPS option also works on Render Free, which blocks SMTP ports.
    api_key=os.getenv('HOTEM_RESEND_API_KEY')
    if api_key:
        import requests
        sender=os.getenv('HOTEM_EMAIL_FROM')
        if not sender: raise HTTPException(503,'Email delivery is not configured')
        try:
            response=requests.post('https://api.resend.com/emails',
                headers={'Authorization':'Bearer '+api_key},json=resend_payload(sender,email,code,purpose),timeout=10)
            response.raise_for_status()
        except Exception: raise HTTPException(503,'Email delivery temporarily unavailable') from None
        return
    host=os.getenv('HOTEM_SMTP_HOST'); sender=os.getenv('HOTEM_SMTP_FROM')
    if not host or not sender: raise HTTPException(503,'Email delivery is not configured')
    msg=smtp_message(sender,email,code,purpose)
    try:
        port=int(os.getenv('HOTEM_SMTP_PORT','465'))
        if port==465:
            with smtplib.SMTP_SSL(host,port,context=ssl.create_default_context(),timeout=10) as smtp:
                if os.getenv('HOTEM_SMTP_USER'): smtp.login(os.environ['HOTEM_SMTP_USER'],os.environ['HOTEM_SMTP_PASSWORD'])
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host,port,timeout=10) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                if os.getenv('HOTEM_SMTP_USER'): smtp.login(os.environ['HOTEM_SMTP_USER'],os.environ['HOTEM_SMTP_PASSWORD'])
                smtp.send_message(msg)
    except Exception: raise HTTPException(503,'Email delivery temporarily unavailable') from None

def code_digest(code,purpose,email):
    # Domain-separated keyed digest prevents offline guessing from a database dump.
    # Existing DATABASE_URL contains the database credential; an independent secret
    # can optionally be configured. Changing it invalidates pending short codes only.
    key=os.getenv('HOTEM_CODE_SECRET') or os.environ['DATABASE_URL']
    return hmac.new(key.encode(), ('hotem292\0'+purpose+'\0'+email+'\0'+code).encode(),hashlib.sha256).hexdigest()

def challenge(c,purpose,p,u,e,short_code=False):
    c.execute('SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)',('hotem291:'+purpose+':'+e,))
    c.execute("DELETE FROM arrow_hotem_challenges291 WHERE expires<now()-interval '1 day'")
    c.execute("UPDATE arrow_hotem_challenges291 SET used=true WHERE purpose=%s AND email=%s AND NOT used",(purpose,e))
    # Keep compatibility with V291 clients and existing long-code invitations.
    for _ in range(20):
        code=f'{secrets.randbelow(1_000_000):06d}' if short_code else secrets.token_hex(16)
        d=code_digest(code,purpose,e) if short_code else digest(code)
        inserted=c.execute("INSERT INTO arrow_hotem_challenges291(digest,purpose,player_id,username,email) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(digest) DO NOTHING RETURNING digest",(d,purpose,p,u,e)).fetchone()
        if inserted: break
    else: raise HTTPException(503,'Unable to issue a code. Try again.')
    send_email(e,code,purpose)

def code_scope(q,request,purpose):
    code=q.code.strip().lower(); email=clean_email(q.email)
    if re.fullmatch(r'[0-9]{6}',code):
        if not email or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):
            raise HTTPException(422,'Enter the email address that received the code')
        # All guesses for this recipient/purpose share the same durable bucket.
        # A 30-minute window is longer than the 20-minute challenge lifetime.
        rate(request,'code292:'+purpose,email,6,30)
    elif re.fullmatch(r'[0-9a-f]{32}',code):
        rate(request,'legacy-code291:'+purpose,email or digest(code),6,30)
    else: raise HTTPException(400,'Invalid or expired code')
    return code,email

def take(c,code,purpose,email=''):
    short=bool(re.fullmatch(r'[0-9]{6}',code))
    d=code_digest(code,purpose,email) if short else digest(code)
    r=c.execute("""UPDATE arrow_hotem_challenges291 SET used=true WHERE digest=%s AND purpose=%s
      AND (%s='' OR email=%s) AND NOT used AND expires>now() RETURNING player_id,username,email""",(d,purpose,email,email)).fetchone()
    if not r: raise HTTPException(400,'Invalid or expired code')
    return r

def issue(c,p):
    token=secrets.token_hex(32)
    c.execute('INSERT INTO arrow_hotem_sessions291(digest,player_id) VALUES(%s,%s)',(digest(token),p))
    return dict(**identity(c,p),token=token)

def new_player(c):
    return c.execute('INSERT INTO arrow_guest_accounts(credential_hash) VALUES(%s) RETURNING player_id',(digest(secrets.token_hex(32)),)).fetchone()[0]

class Token(BaseModel): token:str=Field(pattern=r'^[0-9a-f]{64}$')
class Register(Token): username:str=Field(max_length=24); email:str=Field(max_length=254); short_code:bool=False
class Code(BaseModel): code:str=Field(max_length=64); password:str=Field(max_length=128); email:str=Field(default="",max_length=254)
class Complete(Code,Token): pass
class Login(BaseModel): identifier:str=Field(max_length=254); password:str=Field(max_length=128)
class Email(BaseModel): email:str=Field(max_length=254); short_code:bool=False
class Invite(BaseModel): username:str=Field(max_length=24); email:str=Field(max_length=254); short_code:bool=False
class Reviewer(BaseModel): username:str=Field(max_length=24)
class Manage(BaseModel): player_id:str=Field(pattern=r'^[1-9][0-9]{0,18}$'); action:str=Field(pattern='^(disable|enable|rotate_reviewer|revoke)$')

def install(app,find_account):
    def player(c,token):
        r=find_account(c,digest(token))
        if not r: raise HTTPException(401,'Sign in again')
        return r[0]
    def available(c,u,e,p=None):
        if c.execute('SELECT 1 FROM arrow_hotem_auth291 WHERE username=%s OR email=%s OR player_id=%s',(u,e,p)).fetchone():
            raise HTTPException(409,'Username, email or player already registered')
    @app.post('/account/hotem/register')
    def register(q:Register,request:Request):
        u,e=email_name(q.username,q.email);rate(request,'register',e,4)
        with connection() as c:
            p=player(c,q.token);available(c,u,e,p);challenge(c,'register',p,u,e,q.short_code)
        return {'ok':True}
    @app.post('/account/hotem/complete')
    def complete(q:Complete,request:Request):
        code,email=code_scope(q,request,'register')
        ph=password_hash(q.password)
        try:
            with connection() as c:
                p=player(c,q.token); target,u,e=take(c,code,'register',email)
                if target!=p: raise HTTPException(403,'Code belongs to another player')
                c.execute('SELECT player_id FROM arrow_guest_accounts WHERE player_id=%s FOR UPDATE',(p,))
                available(c,u,e,p)
                c.execute('INSERT INTO arrow_hotem_auth291(player_id,username,email,password_hash) VALUES(%s,%s,%s,%s)',(p,u,e,ph))
                # Invalidate unlinked legacy bearer credentials; preserve Google-backed credentials.
                c.execute('UPDATE arrow_guest_accounts SET credential_hash=%s WHERE player_id=%s AND google_sub IS NULL',(digest(secrets.token_hex(32)),p))
                c.execute('DELETE FROM arrow_device_sessions WHERE player_id=%s AND EXISTS(SELECT 1 FROM arrow_guest_accounts WHERE player_id=%s AND google_sub IS NULL)',(p,p))
                return issue(c,p)
        except psycopg.errors.UniqueViolation: raise HTTPException(409,'Username or email already registered')
    @app.post('/account/hotem/login')
    def login(q:Login,request:Request):
        ident=clean_email(q.identifier)
        # Independent durable request ceiling protects against many account guesses.
        # Use the actual peer address, not client-supplied forwarding headers.
        ip=request.client.host if request.client else 'unknown'
        rate(request,'login294-ip',ip,40,5)
        with connection() as c:
            c.execute("""DELETE FROM arrow_hotem_login294 WHERE bucket IN
               (SELECT bucket FROM arrow_hotem_login294 WHERE updated<now()-interval '1 day'
                AND (bucket LIKE 'unknown:%' OR locked_until IS NOT NULL)
                LIMIT 100 FOR UPDATE SKIP LOCKED)""")
            r=c.execute('SELECT player_id,password_hash,disabled FROM arrow_hotem_auth291 WHERE username=%s OR email=%s FOR UPDATE',(ident,ident)).fetchone()
            bucket=login_bucket(r[0] if r else None,ident)
            failures=login_guard(c,bucket)
            ok=verify(q.password,r[1] if r else DUMMY)
            if not r or not ok or r[2]: login_failure(c,bucket,failures)
            clear_login(c,r[0])
            return issue(c,r[0])
    def recovery_email(e,short_code=False):
        # Respond identically regardless of account existence or SMTP outcome.
        # No account identifier or secret is written to application logs.
        try:
            with connection() as c:
                r=c.execute('SELECT player_id,username FROM arrow_hotem_auth291 WHERE email=%s AND NOT disabled AND NOT reviewer',(e,)).fetchone()
                if r: challenge(c,'reset',r[0],r[1],e,short_code)
        except Exception:
            import logging
            logging.getLogger(__name__).warning('HOTEM recovery delivery unavailable')
    @app.post('/account/hotem/recover')
    def recover(q:Email,request:Request,background:BackgroundTasks):
        e=clean_email(q.email);rate(request,'recover',e,4)
        background.add_task(recovery_email,e,q.short_code)
        return {'ok':True}
    @app.post('/account/hotem/reset')
    def reset(q:Code,request:Request):
        code,email=code_scope(q,request,'reset');ph=password_hash(q.password)
        with connection() as c:
            p,u,e=take(c,code,'reset',email)
            r=c.execute('UPDATE arrow_hotem_auth291 SET password_hash=%s WHERE player_id=%s AND email=%s AND NOT disabled AND NOT reviewer RETURNING player_id',(ph,p,e)).fetchone()
            if not r: raise HTTPException(400,'Invalid or expired code')
            clear_login(c,p)
            c.execute('UPDATE arrow_hotem_sessions291 SET revoked=true WHERE player_id=%s',(p,))
        return {'ok':True}
    @app.post('/account/hotem/accept-invite')
    def accept(q:Code,request:Request):
        code,email=code_scope(q,request,'invite');ph=password_hash(q.password)
        try:
            with connection() as c:
                _,u,e=take(c,code,'invite',email);available(c,u,e);p=new_player(c)
                c.execute('INSERT INTO arrow_hotem_auth291(player_id,username,email,password_hash) VALUES(%s,%s,%s,%s)',(p,u,e,ph))
                return issue(c,p)
        except psycopg.errors.UniqueViolation: raise HTTPException(409,'Username or email already registered')
    @app.post('/account/hotem/logout')
    def logout(q:Token):
        with connection() as c:
            d=digest(q.token)
            c.execute('UPDATE arrow_hotem_sessions291 SET revoked=true WHERE digest=%s',(d,))
            c.execute('DELETE FROM arrow_device_sessions WHERE credential_hash=%s',(d,))
            c.execute('UPDATE arrow_guest_accounts SET credential_hash=%s WHERE credential_hash=%s AND google_sub IS NOT NULL',(digest(secrets.token_hex(32)),d))
        return {'ok':True}
    from administrator import require_admin,audit
    @app.get('/admin/api/hotem291')
    def admin_list(arrow_admin187:str=Cookie(default='')):
        with connection() as c:
            require_admin(c,arrow_admin187)
            return [dict(player_id=str(p),username=u,email=e,reviewer=r,disabled=d) for p,u,e,r,d in c.execute('SELECT player_id,username,email,reviewer,disabled FROM arrow_hotem_auth291 ORDER BY player_id DESC LIMIT 1000').fetchall()]
    @app.post('/admin/api/hotem291/invite')
    def admin_invite(q:Invite,request:Request,arrow_admin187:str=Cookie(default='')):
        u,e=email_name(q.username,q.email)
        with connection() as c:
            actor=require_admin(c,arrow_admin187);available(c,u,e);challenge(c,'invite',None,u,e,q.short_code);audit(c,actor,'hotem291_invite')
        return {'ok':True}
    @app.post('/admin/api/hotem291/reviewer')
    def admin_reviewer(q:Reviewer,arrow_admin187:str=Cookie(default='')):
        u=q.username.strip().lower()
        if not re.fullmatch(r'[a-z0-9_]{3,24}',u): raise HTTPException(422,'Invalid username')
        pw=reviewer_password();ph=password_hash(pw)
        try:
            with connection() as c:
                actor=require_admin(c,arrow_admin187);p=new_player(c)
                c.execute('INSERT INTO arrow_hotem_auth291(player_id,username,password_hash,reviewer) VALUES(%s,%s,%s,true)',(p,u,ph))
                c.execute('INSERT INTO arrow_beta272(player) VALUES(%s)',(p,))
                c.execute('UPDATE arrow_security272 SET revision=revision+1 WHERE singleton=1')
                audit(c,actor,'hotem291_reviewer',str(p));return dict(player_id=str(p),username=u,password=pw)
        except psycopg.errors.UniqueViolation: raise HTTPException(409,'Username already registered')
    @app.post('/admin/api/hotem291/manage')
    def admin_manage(q:Manage,arrow_admin187:str=Cookie(default='')):
        with connection() as c:
            actor=require_admin(c,arrow_admin187)
            if int(q.player_id)>9223372036854775807: raise HTTPException(422,'Invalid player ID')
            r=c.execute('SELECT reviewer FROM arrow_hotem_auth291 WHERE player_id=%s FOR UPDATE',(q.player_id,)).fetchone()
            if not r: raise HTTPException(404,'HOTEM account not found')
            result={'ok':True}
            if q.action in ('disable','enable'):
                c.execute('UPDATE arrow_hotem_auth291 SET disabled=%s WHERE player_id=%s',(q.action=='disable',q.player_id))
            if q.action=='rotate_reviewer':
                if not r[0]: raise HTTPException(400,'Only reviewer passwords may be generated by admin')
                pw=reviewer_password()
                c.execute('UPDATE arrow_hotem_auth291 SET password_hash=%s WHERE player_id=%s',(password_hash(pw),q.player_id));result['password']=pw
                clear_login(c,q.player_id)
            if q.action!='enable':
                c.execute('UPDATE arrow_hotem_sessions291 SET revoked=true WHERE player_id=%s',(q.player_id,))
            audit(c,actor,'hotem291_'+q.action,str(q.player_id))
            return result
