"""Stripe Checkout. Only a signed, verified paid session credits a wallet."""
import hashlib
import hmac
import json
import os
import secrets
import time

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field
import psycopg
import requests
from starlette.concurrency import run_in_threadpool

PACKS = {500: 99, 2600: 499, 5500: 999, 11500: 1999, 30000: 4999, 65000: 9999}
GAME = 'https://spring-queen-3987.kgilaitis.workers.dev/'


def config():
    mode = os.getenv('ARROW_STRIPE_MODE', '')
    key = os.getenv('ARROW_STRIPE_SECRET_KEY', '')
    secret = os.getenv('ARROW_STRIPE_WEBHOOK_SECRET', '')
    if mode not in ('live', 'test') or not key.startswith(f'sk_{mode}_') or not secret.startswith('whsec_'):
        return None
    if mode == 'live' and os.getenv('ARROW_ENABLE_LIVE_CHECKOUT') != '1':
        return None
    return mode == 'live', key, secret


def test_checkout_allowed():
    return (os.getenv('ARROW_ALLOW_TEST_CHECKOUT') == '1'
            and os.getenv('RENDER_EXTERNAL_HOSTNAME') != 'arrow-legends-server.onrender.com'
            and os.getenv('ARROW_TEST_DATABASE_URL') == os.getenv('DATABASE_URL')
            and bool(os.getenv('ARROW_TEST_DATABASE_URL')))


class Checkout(BaseModel):
    token: str = Field(max_length=64)
    gold: int = Field(strict=True)


def verify(raw, header, secret, now):
    try:
        fields = [part.split('=', 1) for part in header.split(',')]
        timestamp = next(value for key, value in fields if key == 't')
        if abs(now - int(timestamp)) > 300:
            raise ValueError()
        expected = hmac.new(secret.encode(), timestamp.encode() + b'.' + raw, hashlib.sha256).hexdigest()
        if not any(hmac.compare_digest(expected, value) for key, value in fields if key == 'v1'):
            raise ValueError()
        event = json.loads(raw)
        if not isinstance(event, dict):
            raise ValueError()
        return event
    except (StopIteration, ValueError, TypeError):
        raise HTTPException(400, 'Invalid Stripe event') from None


def credit(c, event, live):
    if event.get('type') not in ('checkout.session.completed', 'checkout.session.async_payment_succeeded'):
        return False
    session = event['data']['object']
    if event.get('livemode') is not live or session.get('livemode') is not live:
        raise HTTPException(400, 'Unexpected Stripe mode')
    if session.get('payment_status') != 'paid':
        return False
    order = (session.get('metadata') or {}).get('arrow_order')
    if not isinstance(order, str):
        return False
    row = c.execute('SELECT player,gold,amount,currency,live,stripe_session,paid FROM arrow_market_orders187 WHERE id=%s FOR UPDATE',
                    (order,)).fetchone()
    if not row:
        return False
    player, gold, amount, currency, ordered_live, session_id, paid = row
    if (ordered_live is not live or session_id != session.get('id') or session.get('mode') != 'payment'
            or session.get('amount_total') != amount or session.get('currency') != currency):
        raise HTTPException(400, 'Payment does not match order')
    if paid:
        return False
    c.execute('INSERT INTO arrow_wallet157(player) VALUES (%s) ON CONFLICT DO NOTHING', (player,))
    c.execute('UPDATE arrow_wallet157 SET gold=gold+%s WHERE player=%s', (gold, player))
    c.execute('UPDATE arrow_market_orders187 SET paid=now() WHERE id=%s', (order,))
    return True


def install(app, lookup):
    @app.get('/market187/payment-config')
    def payment_config():
        settings = config()
        return {'enabled': bool(settings and settings[0]), 'packs': PACKS}

    @app.post('/market187/checkout')
    def checkout(body: Checkout):
        settings = config()
        if not settings:
            raise HTTPException(503, 'Gold checkout unavailable')
        live, key, _ = settings
        # Test mode exercises webhooks without crediting production wallets.
        if not live and not test_checkout_allowed():
            raise HTTPException(503, 'Gold checkout unavailable')
        player = lookup(body.token)
        if not player:
            raise HTTPException(401, 'Account required')
        amount = PACKS.get(body.gold)
        if not amount:
            raise HTTPException(400, 'Unknown Gold package')
        order = secrets.token_hex(24)
        with psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=10) as c:
            c.execute('INSERT INTO arrow_market_orders187(id,player,gold,amount,live) VALUES (%s,%s,%s,%s,%s)',
                      (order, player, body.gold, amount, live))
        try:
            response = requests.post('https://api.stripe.com/v1/checkout/sessions', auth=(key, ''),
                                     headers={'Idempotency-Key': order}, timeout=12, data={
                'mode': 'payment', 'success_url': GAME, 'cancel_url': GAME,
                'metadata[arrow_order]': order,
                'line_items[0][quantity]': 1, 'line_items[0][price_data][currency]': 'gbp',
                'line_items[0][price_data][unit_amount]': amount,
                'line_items[0][price_data][product_data][name]': f'{body.gold} Arrow Legends Gold',
            })
            response.raise_for_status()
            session = response.json()
            url = session['url']
            if not url.startswith('https://checkout.stripe.com/') or session['livemode'] is not live:
                raise ValueError('Invalid Stripe response')
        except (requests.RequestException, ValueError, KeyError):
            raise HTTPException(502, 'Gold checkout could not start') from None
        with psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=10) as c:
            c.execute('UPDATE arrow_market_orders187 SET stripe_session=%s WHERE id=%s', (session['id'], order))
        return {'url': url}

    @app.post('/market187/stripe-webhook')
    async def webhook(request: Request):
        settings = config()
        if not settings or (not settings[0] and not test_checkout_allowed()):
            raise HTTPException(503, 'Stripe disabled')
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > 256 * 1024:
                raise HTTPException(413, 'Event too large')
        event = verify(bytes(raw), request.headers.get('stripe-signature', ''), settings[2], time.time())

        def store():
            with psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=10) as c:
                credit(c, event, settings[0])

        await run_in_threadpool(store)
        return {'received': True}
