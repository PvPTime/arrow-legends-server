"""Separate browser origin for the non-commercial Play closed-beta edition."""
import os
import re
from contextvars import ContextVar
from starlette.responses import JSONResponse

WEB_ORIGIN='https://spring-queen-3987.kgilaitis.workers.dev'
PLAY_CONTEXT=ContextVar('hotem_play273',default=False)
# No wildcard, scheme-relative URL, path, port, credentials, or production site.
def play_origin():
    origin=os.getenv('HOTEM_PLAY_ORIGIN','').strip()
    if origin!=WEB_ORIGIN and re.fullmatch(r'https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}',origin):
        return origin
    return None

def origins():
    return [WEB_ORIGIN]+([play_origin()] if play_origin() else [])

class PlayChannelMiddleware:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type'] not in ('http','websocket'):
            return await self.app(scope,receive,send)
        headers=dict(scope.get('headers',()))
        origin=play_origin()
        is_play=bool(origin and headers.get(b'origin')==origin.encode())
        token=PLAY_CONTEXT.set(is_play)
        try:
            if is_play and scope['type']=='http':
                path=scope.get('path','').rstrip('/')
                # Never initiate or redirect to Stripe from the native app origin.
                if path in {'/market187/checkout','/vip268/checkout','/vip268/portal','/vip268/cancel-checkout','/vip268/verify-prices'} or path.startswith('/admin/') or path=='/admin':
                    return await JSONResponse({'detail':'Unavailable in the Play beta edition'},status_code=403,headers={'Cache-Control':'no-store'})(scope,receive,send)
            return await self.app(scope,receive,send)
        finally:PLAY_CONTEXT.reset(token)
