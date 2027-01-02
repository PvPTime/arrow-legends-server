"""Google-authenticated Royal Marketplace administration."""
import hashlib
from io import BytesIO
import os
from pathlib import Path
import secrets
import re
import warnings

from fastapi import Cookie, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from urllib.parse import urlencode
import requests
from PIL import Image, ImageSequence
import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from marketplace import slot_of, Item, SLOTS, card, categories259, heroes281, is_default_skin281, is_mastery_reward282, is_founding_reward299
from datetime import datetime, timezone

ROOT = Path(__file__).with_name('admin187')
COOKIE = 'arrow_admin187'
MAX_MEDIA = 8 * 1024 * 1024
OWNER_PLAYER260 = 6


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def connection():
    return psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=10)


def allowed_subjects():
    return [s.strip() for s in os.getenv('ARROW_ADMIN_GOOGLE_SUBS', '').split(',') if s.strip()]


def owner_menu_allowed260(player, google_subject):
    """The owner shortcut requires BOTH the server-resolved ID and the existing
    Google subject allowlist. A guest, a claimed ID, or client state is not proof."""
    return (str(player) == str(OWNER_PLAYER260)
            and isinstance(google_subject, str)
            and bool(google_subject)
            and google_subject in allowed_subjects())


def owner_menu_status260(c, credential):
    row = c.execute("""
        SELECT a.player_id,a.google_sub FROM arrow_guest_accounts a
        WHERE a.player_id=%s AND
          (a.credential_hash=%s OR EXISTS (
           SELECT 1 FROM arrow_device_sessions d
           WHERE d.player_id=a.player_id AND d.credential_hash=%s))
    """, (OWNER_PLAYER260, digest(credential), digest(credential))).fetchone()
    return bool(row and owner_menu_allowed260(*row))


def require_admin(c, token):
    row = c.execute("""
        UPDATE arrow_admin_sessions187 s SET seen=now() FROM arrow_guest_accounts a
        WHERE s.digest=%s AND s.player=a.player_id AND a.google_sub=ANY(%s)
          AND s.seen>now()-interval '15 minutes' AND s.expires>now() RETURNING s.player
    """, (digest(token or ''), allowed_subjects())).fetchone()
    if not row:
        raise HTTPException(401, 'Administrator sign-in required')
    return row[0]


def audit(c, actor, action, id=None, old=None, new=None):
    c.execute('INSERT INTO arrow_market_activity187(actor,action,item,previous,current) VALUES (%s,%s,%s,%s,%s)',
              (actor, action, id, Jsonb(old) if old is not None else None, Jsonb(new) if new is not None else None))


def clean_media(raw, mime):
    try:
        if mime in ('image/png', 'image/jpeg', 'image/webp', 'image/gif'):
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(BytesIO(raw), formats=['PNG', 'JPEG', 'WEBP', 'GIF']) as image:
                    frames = getattr(image, 'n_frames', 1)
                    if image.width > 2048 or image.height > 2048 or frames > 120 or image.width * image.height * frames > 42000000:
                        raise ValueError()
                    pictures, durations = [], []
                    for frame in ImageSequence.Iterator(image):
                        pictures.append(frame.convert('RGBA'))
                        durations.append(max(20, min(int(frame.info.get('duration') or 100), 10000)))
                    output = BytesIO()
                    pictures[0].save(output, 'WEBP', save_all=frames > 1, append_images=pictures[1:],
                                     duration=durations, loop=0)
                    content = output.getvalue()
                    if len(content) > MAX_MEDIA:
                        raise ValueError()
                    return 'image/webp', content
        if mime == 'audio/mpeg':
            from mutagen.mp3 import MP3
            from mutagen import MutagenError
            try:
                audio = MP3(BytesIO(raw))
                if 0 < audio.info.length <= 900 and 8000 <= audio.info.sample_rate <= 48000:
                    output = BytesIO(raw)
                    audio.delete(output)
                    return mime, output.getvalue()
            except MutagenError:
                pass
    except (ValueError, OSError, SyntaxError, EOFError, Image.DecompressionBombWarning, Image.DecompressionBombError):
        pass
    raise HTTPException(415, 'Upload a valid PNG, JPEG, GIF, WebP or MP3 within the displayed limits')


class OwnerMenu260(BaseModel):
    token: str = Field(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)
    include_online: bool = False  # V302 opt-in; legacy clients retain their response.


class Login(BaseModel):
    credential: str = Field(max_length=8192)


class Edit(BaseModel):
    id: str | None = Field(default=None, pattern=r'^[a-z0-9_]{1,64}$')
    revision: int = Field(default=0, ge=0)
    item: Item


class Category259(BaseModel):
    previous: str | None = Field(default=None,max_length=64)
    name: str = Field(min_length=1,max_length=64)
    slot: str
    enabled: bool = True
    order: int = Field(default=100,ge=0,le=10000)
    icon: str = Field(default='◆',max_length=12)
    description: str = Field(default='',max_length=300)


class Lifecycle(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_]{1,64}$")
    revision: int = Field(ge=0)
    retired: bool

def install(app):
    from vipadmin269 import install as install_vip_admin
    install_vip_admin(app,connection,require_admin,audit)
    from goldadmin270 import install as install_gold_admin
    install_gold_admin(app,require_admin,audit)
    @app.middleware('http')
    async def admin_headers(request, call_next):
        if not request.url.path.startswith('/admin/api/'):
            return await call_next(request)
        if request.method == 'POST':
            origin = request.headers.get('origin')
            origins = {f'https://{request.url.netloc}'}
            if request.url.hostname in ('127.0.0.1', 'localhost', '::1'):
                origins.add(str(request.base_url).rstrip('/'))
            if request.headers.get('sec-fetch-site') in ('cross-site', 'same-site') or (origin and origin not in origins):
                return Response(status_code=403, headers={'Cache-Control': 'no-store'})
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    @app.post('/account/admin260')
    def owner_menu(body: OwnerMenu260, response: Response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        # No role, player ID, or Google subject from client input is trusted.
        # This endpoint never issues an administrative session or exposes a subject.
        try:
            with connection() as c:
                allowed=owner_menu_status260(c, body.token)
                result = {'admin': allowed}
                if allowed and body.include_online:
                    # Same activity window as the existing Social Hub. The PK on
                    # arrow_presence is player, so devices/tabs cannot double-count.
                    # A savepoint keeps a presence failure from revoking valid access.
                    try:
                        with c.transaction():
                            exists = c.execute("SELECT to_regclass('arrow_presence')").fetchone()[0]
                            result['online_players'] = int(c.execute(
                                "SELECT count(*) FROM arrow_presence WHERE seen > now() - interval '90 seconds'"
                            ).fetchone()[0]) if exists else 0
                    except psycopg.Error:
                        result['online_players'] = None
        except psycopg.Error:
            raise HTTPException(503, 'Account service unavailable') from None
        return result

    @app.get('/admin')
    def shell():
        return FileResponse(ROOT / 'index.html', headers={
            'Cache-Control': 'no-store', 'X-Frame-Options': 'DENY',
            'Cross-Origin-Opener-Policy': 'same-origin-allow-popups',
            'Referrer-Policy': 'strict-origin-when-cross-origin',
            'Content-Security-Policy': "default-src 'self'; script-src 'self' https://accounts.google.com; "
            "style-src 'self' 'unsafe-inline' https://accounts.google.com; frame-src https://accounts.google.com; "
            "connect-src 'self' https://accounts.google.com; img-src 'self' blob: https://spring-queen-3987.kgilaitis.workers.dev; media-src 'self' blob:; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        })

    @app.get('/admin/static/{name}')
    def static(name: str):
        if name not in ('admin.js', 'admin.css', 'dialog293.js'):
            raise HTTPException(404)
        return FileResponse(ROOT / name, headers={'X-Content-Type-Options': 'nosniff'})

    @app.post('/admin/api/challenge')
    def challenge(response: Response):
        client = os.getenv('GOOGLE_CLIENT_ID')
        if not client or not allowed_subjects():
            raise HTTPException(503, 'Administrator sign-in is unavailable')
        nonce = secrets.token_hex(32)
        with connection() as c:
            c.execute('DELETE FROM arrow_admin_challenges187 WHERE expires<=now()')
            c.execute('INSERT INTO arrow_admin_challenges187(digest) VALUES (%s)', (digest(nonce),))
        response.headers['Cache-Control'] = 'no-store'
        response.set_cookie('arrow_admin_nonce187', nonce, secure=True, httponly=True, samesite='strict',
                            max_age=300, path='/admin/api')
        return {'nonce': nonce, 'client': client}

    @app.post('/admin/api/login')
    def login(body: Login, response: Response, arrow_admin_nonce187: str = Cookie(default=''),
              arrow_admin187: str = Cookie(default='')):
        from google.oauth2 import id_token
        from google.auth.transport.requests import Request as GoogleRequest
        client = os.getenv('GOOGLE_CLIENT_ID')
        if not client or not arrow_admin_nonce187:
            raise HTTPException(401, 'Start administrator sign-in again')
        try:
            claims = id_token.verify_oauth2_token(body.credential, GoogleRequest(), client)
        except Exception:
            raise HTTPException(401, 'Invalid Google credential') from None
        if claims.get('nonce') != arrow_admin_nonce187 or claims.get('sub') not in allowed_subjects():
            raise HTTPException(403, 'Administrator access denied')
        token = secrets.token_hex(32)
        with connection() as c:
            if not c.execute('DELETE FROM arrow_admin_challenges187 WHERE digest=%s AND expires>now() RETURNING digest',
                             (digest(arrow_admin_nonce187),)).fetchone():
                raise HTTPException(401, 'Sign-in expired')
            row = c.execute('SELECT player_id FROM arrow_guest_accounts WHERE google_sub=%s', (claims['sub'],)).fetchone()
            if not row:
                raise HTTPException(403, 'Link your Google account in Arrow Legends first')
            c.execute('DELETE FROM arrow_admin_sessions187 WHERE expires<=now() OR seen<=now()-interval \'15 minutes\' OR digest=%s',
                      (digest(arrow_admin187),))
            c.execute('INSERT INTO arrow_admin_sessions187(digest,player) VALUES (%s,%s)', (digest(token), row[0]))
            audit(c, row[0], 'sign-in')
        response.headers['Cache-Control'] = 'no-store'
        response.set_cookie(COOKIE, token, secure=True, httponly=True, samesite='strict', max_age=28800, path='/admin/api')
        response.delete_cookie('arrow_admin_nonce187', path='/admin/api', secure=True, httponly=True, samesite='strict')
        return {'player': str(row[0])}

    redirect_uri = 'https://arrow-legends-server.onrender.com/admin/oauth/callback'

    @app.get('/admin/oauth/start')
    def oauth_start():
        client = os.getenv('GOOGLE_CLIENT_ID')
        if not client or not os.getenv('GOOGLE_CLIENT_SECRET') or not allowed_subjects():
            raise HTTPException(503, 'Administrator OAuth configuration is incomplete')
        state = secrets.token_hex(32)
        with connection() as c:
            c.execute('DELETE FROM arrow_admin_challenges187 WHERE expires<=now()')
            c.execute('INSERT INTO arrow_admin_challenges187(digest) VALUES (%s)', (digest(state),))
        url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urlencode({
            'client_id': client, 'redirect_uri': redirect_uri, 'response_type': 'code',
            'scope': 'openid email profile', 'state': state, 'nonce': state,
            'prompt': 'select_account'})
        response = RedirectResponse(url, status_code=303, headers={'Cache-Control': 'no-store'})
        response.set_cookie('arrow_admin_oauth_state', state, secure=True, httponly=True,
                            samesite='lax', max_age=300, path='/admin/oauth/callback')
        return response

    @app.get('/admin/oauth/callback')
    def oauth_callback(code: str = '', state: str = '', error: str = '',
                       arrow_admin_oauth_state: str = Cookie(default='')):
        if error or not code or not state or not secrets.compare_digest(state, arrow_admin_oauth_state):
            raise HTTPException(400, 'Sign-in cancelled or expired. Return to /admin and try again.')
        with connection() as c:
            if not c.execute('DELETE FROM arrow_admin_challenges187 WHERE digest=%s AND expires>now() RETURNING digest',
                             (digest(state),)).fetchone():
                raise HTTPException(401, 'Sign-in expired. Return to /admin.')
        try:
            from google.oauth2 import id_token
            from google.auth.transport.requests import Request as GoogleRequest
            client = os.environ['GOOGLE_CLIENT_ID']
            result = requests.post('https://oauth2.googleapis.com/token', data={
                'code': code, 'client_id': client, 'client_secret': os.environ['GOOGLE_CLIENT_SECRET'],
                'redirect_uri': redirect_uri, 'grant_type': 'authorization_code'}, timeout=15)
            result.raise_for_status()
            claims = id_token.verify_oauth2_token(result.json()['id_token'], GoogleRequest(), client)
        except Exception:
            raise HTTPException(401, 'Google token exchange failed. Check server OAuth configuration and retry.') from None
        if claims.get('nonce') != state or claims.get('sub') not in allowed_subjects():
            raise HTTPException(403, 'Administrator access denied')
        token = secrets.token_hex(32)
        with connection() as c:
            row = c.execute('SELECT player_id FROM arrow_guest_accounts WHERE google_sub=%s', (claims['sub'],)).fetchone()
            if not row:
                raise HTTPException(403, 'Link your Google account in Arrow Legends first')
            c.execute('INSERT INTO arrow_admin_sessions187(digest,player) VALUES (%s,%s)', (digest(token), row[0]))
            audit(c, row[0], 'sign-in')
        response = RedirectResponse('/admin', status_code=303, headers={'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer'})
        response.set_cookie(COOKIE, token, secure=True, httponly=True, samesite='strict', max_age=28800, path='/admin/api')
        response.delete_cookie('arrow_admin_oauth_state', path='/admin/oauth/callback', secure=True, httponly=True, samesite='lax')
        return response

    @app.post('/admin/api/logout')
    def logout(response: Response, arrow_admin187: str = Cookie(default='')):
        with connection() as c:
            actor = require_admin(c, arrow_admin187)
            c.execute('DELETE FROM arrow_admin_sessions187 WHERE digest=%s', (digest(arrow_admin187),))
            audit(c, actor, 'sign-out')
        response.delete_cookie(COOKIE, path='/admin/api', secure=True, httponly=True, samesite='strict')
        return {'ok': True}

    @app.get('/admin/api/items')
    def items(arrow_admin187: str = Cookie(default='')):
        with connection() as c:
            actor = require_admin(c, arrow_admin187)
            now = datetime.now(timezone.utc)
            return {'player': str(actor), 'categories': [x['name'] for x in categories259(c)], 'category_details':categories259(c), 'heroes': heroes281(), 'items': [
                dict(card(id, details, now), revision=revision)
                for id, details, revision in c.execute('SELECT id,details,revision FROM arrow_market_items187 ORDER BY id') if details.get('category')!='Titles' and not is_default_skin281(id, details) and not is_mastery_reward282(id) and not is_founding_reward299(id)
            ]}

    @app.post('/admin/api/categories259')
    def category_edit(body: Category259, arrow_admin187: str = Cookie(default='')):
        with connection() as c:
            actor=require_admin(c,arrow_admin187)
            c.execute('SELECT pg_advisory_xact_lock(259002)')
            name=body.name.strip()
            if not name or name in ('Titles','Featured','All items','My Collection','Gold','New category') or body.slot not in set(SLOTS.values())-{'title'} or (name in SLOTS and SLOTS[name]!=body.slot):
                raise HTTPException(400,'Invalid category name or slot')
            if body.previous:
                row=c.execute('SELECT slot FROM arrow_market_categories259 WHERE name=%s FOR UPDATE',(body.previous,)).fetchone()
                if not row or row[0]!=body.slot:
                    raise HTTPException(409,'Existing categories must retain their equipment slot')
            if name!=body.previous and c.execute('SELECT 1 FROM arrow_market_categories259 WHERE name=%s',(name,)).fetchone():
                raise HTTPException(409,'Category already exists')
            vals=(name,body.slot,body.enabled,body.order,body.icon,body.description)
            if body.previous:
                c.execute('UPDATE arrow_market_categories259 SET name=%s,slot=%s,enabled=%s,sort_order=%s,icon=%s,description=%s WHERE name=%s',(*vals,body.previous))
                if name!=body.previous:
                    # Keep protected default records unchanged, including on category rename.
                    for item_id, details in c.execute("SELECT id,details FROM arrow_market_items187 WHERE details->>'category'=%s FOR UPDATE",(body.previous,)).fetchall():
                        if not is_default_skin281(item_id, details) and not is_mastery_reward282(item_id) and not is_founding_reward299(item_id):
                            c.execute("""UPDATE arrow_market_items187 SET details=details||jsonb_build_object('category',%s::text,'category_slot',%s::text),revision=revision+1 WHERE id=%s""",(name,body.slot,item_id))
            else:
                c.execute('INSERT INTO arrow_market_categories259(name,slot,enabled,sort_order,icon,description) VALUES(%s,%s,%s,%s,%s,%s)',vals)
            audit(c,actor,'edit category' if body.previous else 'add category',None,None,body.model_dump())
            return {'ok':True}

    @app.post('/admin/api/items')
    def edit(body: Edit, arrow_admin187: str = Cookie(default='')):
        with connection() as c:
            actor = require_admin(c, arrow_admin187)
            id = body.id or secrets.token_hex(16)
            if is_mastery_reward282(id) or is_founding_reward299(id):
                raise HTTPException(403, 'Hero mastery rewards are permanent and cannot be edited')
            if body.item.category == "Titles":
                raise HTTPException(400, "Titles are retired")
            c.execute('SELECT pg_advisory_xact_lock(259002)')
            category=c.execute('SELECT slot FROM arrow_market_categories259 WHERE name=%s',(body.item.category,)).fetchone()
            if not category or category[0]!=slot_of(body.item):
                raise HTTPException(400,'Select a registered category and matching equipment slot')
            item = body.item.model_dump(mode='json')
            previous = None
            if body.id:
                previous = c.execute('SELECT details,revision FROM arrow_market_items187 WHERE id=%s FOR UPDATE', (id,)).fetchone()
                if not previous:
                    raise HTTPException(404, 'Item not found')
                if is_default_skin281(id, previous[0]) or is_default_skin281(id, item):
                    raise HTTPException(403, 'Default hero skins are protected')
                if previous[1] != body.revision:
                    raise HTTPException(409, 'Item changed. Reload the item before editing.')
            if body.item.artwork:
                art=c.execute('SELECT mime FROM arrow_market_media187 WHERE id=%s',(body.item.artwork,)).fetchone()
                if not art or art[0] not in ('image/png','image/jpeg','image/webp'):
                    raise HTTPException(400,'Artwork must be an uploaded image')
            if body.item.media:
                media = c.execute('SELECT mime FROM arrow_market_media187 WHERE id=%s', (body.item.media,)).fetchone()
                if not media or (media[0] == 'audio/mpeg') != (slot_of(body.item) == 'music'):
                    raise HTTPException(400, 'Media does not match category')
            if body.item.animation:
                animation = c.execute('SELECT mime FROM arrow_market_media187 WHERE id=%s', (body.item.animation,)).fetchone()
                if not animation or animation[0] not in ('image/gif','image/webp','image/png'):
                    raise HTTPException(400, 'Animation must be an uploaded GIF, WebP or PNG')
            if slot_of(body.item)=='skin' and body.item.hero is None and not body.id:
                raise HTTPException(400, 'Select the hero for this skin')
            if id=='crimson_inferno232' and body.item.hero != 0:
                raise HTTPException(400, 'Crimson Inferno belongs to Phoenix')
            if body.item.retired:
                raise HTTPException(400, 'Use the lifecycle action')
            if body.id:
                if previous[0].get('hero') is not None and previous[0]['hero'] != body.item.hero:
                    raise HTTPException(400, 'Existing skins must retain their hero')
                if previous[0].get('retired'):
                    raise HTTPException(409, 'Restore this item before editing')
                if slot_of(Item.model_validate(previous[0])) != slot_of(body.item):
                    raise HTTPException(400, 'Existing items must retain their equipment slot')
                c.execute('UPDATE arrow_market_items187 SET details=%s,revision=revision+1 WHERE id=%s', (Jsonb(item), id))
            else:
                c.execute('INSERT INTO arrow_market_items187(id,details) VALUES (%s,%s)', (id, Jsonb(item)))
            audit(c, actor, 'edit item' if previous else 'add item', id, previous[0] if previous else None, item)
            return {'id': id}

    @app.post('/admin/api/item-lifecycle')
    def lifecycle(body: Lifecycle, arrow_admin187: str = Cookie(default='')):
        with connection() as c:
            actor = require_admin(c, arrow_admin187)
            row = c.execute('SELECT details,revision FROM arrow_market_items187 WHERE id=%s FOR UPDATE', (body.id,)).fetchone()
            if not row:
                raise HTTPException(404, 'Item not found')
            old, revision = row
            if is_mastery_reward282(body.id) or is_founding_reward299(body.id):
                raise HTTPException(403, 'Hero mastery rewards cannot be removed or restored through the shop')
            if is_default_skin281(body.id, old):
                raise HTTPException(403, 'Default hero skins are protected')
            if revision != body.revision:
                raise HTTPException(409, 'Item changed. Reload before continuing.')
            if bool(old.get('retired')) == body.retired:
                return {'ok': True}
            new = dict(old, retired=body.retired, published=False)
            c.execute('UPDATE arrow_market_items187 SET details=%s,revision=revision+1 WHERE id=%s', (Jsonb(new), body.id))
            audit(c, actor, 'delete item' if body.retired else 'restore item', body.id, old, new)
            return {'ok': True}

    @app.post('/admin/api/upload')
    async def upload(request: Request, purpose: str = '', arrow_admin187: str = Cookie(default='')):
        def authorize():
            with connection() as c:
                require_admin(c, arrow_admin187)

        await run_in_threadpool(authorize)
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > (5*1024*1024 if purpose=='artwork' else MAX_MEDIA):
                raise HTTPException(413, 'Artwork exceeds 5 MiB' if purpose=='artwork' else 'Media exceeds 8 MiB')

        def store():
            with connection() as c:
                actor = require_admin(c, arrow_admin187)
                if purpose=='artwork' and request.headers.get('content-type') not in ('image/png','image/jpeg','image/webp'):
                    raise HTTPException(415,'Artwork must be PNG, JPEG or WebP')
                mime, content = clean_media(bytes(raw), request.headers.get('content-type'))
                if purpose=='artwork' and len(content)>5*1024*1024:
                    raise HTTPException(413,'Optimized artwork exceeds 5 MiB')
                id = hashlib.sha256(content).hexdigest()
                c.execute('INSERT INTO arrow_market_media187 VALUES (%s,%s,%s) ON CONFLICT DO NOTHING', (id, mime, content))
                audit(c, actor, 'upload media', id)
                return {'id': id, 'mime': mime}

        return await run_in_threadpool(store)

    @app.get('/market187/media/{id}')
    def media(id: str, request: Request):
        if len(id) != 64:
            raise HTTPException(404)
        with connection() as c:
            row = c.execute('SELECT mime,content FROM arrow_market_media187 WHERE id=%s', (id,)).fetchone()
            if not row:
                raise HTTPException(404)
        mime, content = row[0], bytes(row[1])
        headers = {
            'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "default-src 'none'; sandbox",
            'Cache-Control': 'public, max-age=31536000, immutable', 'Accept-Ranges': 'bytes',
            'ETag': f'"{id}"',
        }
        if request.headers.get('if-none-match') == headers['ETag']:
            return Response(status_code=304, headers=headers)
        byte_range = request.headers.get('range')
        if mime == 'audio/mpeg' and byte_range:
            match = re.fullmatch(r'bytes=([0-9]{0,12})-([0-9]{0,12})', byte_range)
            if match and any(match.groups()):
                first, last = match.groups()
                start = int(first) if first else max(0, len(content) - int(last))
                end = min(int(last), len(content) - 1) if first and last else len(content) - 1
                if start <= end:
                    headers['Content-Range'] = f'bytes {start}-{end}/{len(content)}'
                    return Response(content[start:end+1], status_code=206, media_type=mime, headers=headers)
            headers['Content-Range'] = f'bytes */{len(content)}'
            return Response(status_code=416, headers=headers)
        return Response(content, media_type=mime, headers=headers)

    @app.get('/admin/api/stats')
    def stats(period: str = 'day', arrow_admin187: str = Cookie(default='')):
        with connection() as c:
            require_admin(c, arrow_admin187)
            if period not in ('day', 'week', 'month', 'all'):
                raise HTTPException(400, 'Invalid period')
            start_period = period if period != 'all' else None
            rows = c.execute("""
                SELECT s.item,m.details->>'name',count(*),
                    coalesce(sum(s.price) FILTER (WHERE s.currency='gold'),0),
                    coalesce(sum(s.price) FILTER (WHERE s.currency='gems'),0)
                FROM arrow_market_sales187 s JOIN arrow_market_items187 m ON s.item=m.id
                WHERE s.purchased>=coalesce(date_trunc(%s,now(),'UTC'),'-infinity') GROUP BY 1,2 ORDER BY 3 DESC,1
            """, (start_period,)).fetchall()
            amount = c.execute("SELECT coalesce(sum(amount),0) FROM arrow_market_orders187 WHERE live AND paid>=coalesce(date_trunc(%s,now(),'UTC'),'-infinity')",
                               (start_period,)).fetchone()[0]
            from vip268 import admin_summary
            return {'vip_live':admin_summary(c), 'items': rows, 'purchases': sum(row[2] for row in rows),
                    'gold': sum(row[3] for row in rows), 'gems': sum(row[4] for row in rows), 'revenue_pence': amount}

    @app.get('/admin/api/diagnostics260')
    def diagnostics260(arrow_admin187: str = Cookie(default='')):
        with connection() as c:
            require_admin(c, arrow_admin187)
            accounts, linked = c.execute(
                "SELECT count(*),count(*) FILTER (WHERE google_sub IS NOT NULL) FROM arrow_guest_accounts"
            ).fetchone()
            modes = c.execute("""
                SELECT mode,count(DISTINCT id) FROM arrow_performance189
                WHERE played>now()-interval '24 hours' AND mode IN ('Solo','Team')
                GROUP BY mode
            """).fetchall()
            items = c.execute('SELECT count(*) FROM arrow_market_items187').fetchone()[0]
            activity = c.execute("SELECT count(*) FROM arrow_market_activity187 WHERE changed>now()-interval '24 hours'").fetchone()[0]
            return {'database': 'connected', 'accounts': accounts, 'linked_accounts': linked,
                    'recorded_matches_24h': dict(modes), 'marketplace_items': items,
                    'admin_events_24h': activity, 'checked_at': datetime.now(timezone.utc).isoformat()}

    @app.get('/admin/api/activity')
    def activity(before: int = 9223372036854775807, arrow_admin187: str = Cookie(default='')):
        with connection() as c:
            require_admin(c, arrow_admin187)
            return c.execute('SELECT id,actor,action,item,previous,current,changed FROM arrow_market_activity187 WHERE id<%s ORDER BY id DESC LIMIT 100',
                             (before,)).fetchall()

    @app.get('/admin/api/players')
    def players(after: int = Query(default=0,ge=0,le=9223372036854775807), player: int | None = Query(default=None,ge=1,le=9223372036854775807), q: str = Query(default='',max_length=254), arrow_admin187: str = Cookie(default='')):
        with connection() as c:
            require_admin(c, arrow_admin187)
            search=q.strip().lower()
            return c.execute("""
                SELECT a.player_id::text,n.nickname,a.google_sub IS NOT NULL,
                    coalesce(w.gold,0),coalesce(w.gems,0),
                    h.username,h.email,h.reviewer,h.disabled
                FROM arrow_guest_accounts a LEFT JOIN arrow_nicknames n ON n.player=a.player_id
                LEFT JOIN arrow_wallet157 w ON w.player=a.player_id
                LEFT JOIN arrow_hotem_auth291 h ON h.player_id=a.player_id
                WHERE a.player_id>%s AND (%s::bigint IS NULL OR a.player_id=%s::bigint)
                AND (%s='' OR strpos(lower(coalesce(h.username,'')),%s)>0
                    OR strpos(lower(coalesce(h.email,'')),%s)>0 OR a.player_id::text=%s)
                ORDER BY a.player_id LIMIT 100
            """, (after,player,player,search,search,search,search)).fetchall()
