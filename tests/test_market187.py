"""Integration tests against a disposable PostgreSQL database."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from io import BytesIO
import json
import os
import secrets
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from google.oauth2 import id_token
from PIL import Image

from administrator import connection
from main import app, migrate187, save_match
from marketplace import Item, card


class MarketplaceTests(unittest.TestCase):
    def setUp(self):
        self.player = self.enterContext(TestClient(app, base_url='https://testserver'))
        self.admin = self.enterContext(TestClient(app, base_url='https://testserver'))
        self.token = secrets.token_hex(32)
        self.sub = secrets.token_hex(16)
        self.enterContext(patch.dict(os.environ, {'GOOGLE_CLIENT_ID': 'test-client', 'ARROW_ADMIN_GOOGLE_SUBS': self.sub,
                          'ARROW_STRIPE_MODE': 'test', 'ARROW_STRIPE_SECRET_KEY': 'sk_test_fake',
                          'ARROW_STRIPE_WEBHOOK_SECRET': 'whsec_integration', 'ARROW_ALLOW_TEST_CHECKOUT': '1',
                          'ARROW_TEST_DATABASE_URL': os.environ['DATABASE_URL']}))
        self.owner = self.post('/account/guest').json()['player_id']
        assert self.market().status_code == 200
        with connection() as c:
            c.execute('UPDATE arrow_wallet157 SET gold=3000,gems=5000 WHERE player=%s', (self.owner,))

    def post(self, path, **body):
        return self.player.post(path, json={'token': self.token, **body})

    def market(self, action='catalogue', **body):
        return self.post('/ranked157', action=action, **body)

    def link(self):
        with patch.object(id_token, 'verify_oauth2_token', return_value={'sub': self.sub}):
            return self.post('/account/google', credential='mock', mode='link')

    def sign_in(self, sub=None):
        nonce = self.admin.post('/admin/api/challenge').json()['nonce']
        with patch.object(id_token, 'verify_oauth2_token', return_value={'sub': sub or self.sub, 'nonce': nonce}):
            return self.admin.post('/admin/api/login', json={'credential': 'mock'})

    def add(self, **fields):
        details = dict(name='Ruby border', category='Profile frames', gold=100, gems=200, published=True)
        details.update(fields)
        return self.admin.post('/admin/api/items', json={'item': details})

    def edit(self, id, **changes):
        row = next(item for item in self.admin.get('/admin/api/items').json()['items'] if item['id'] == id)
        item = {key: row[key] for key in Item.model_fields}
        item.update(changes)
        return self.admin.post('/admin/api/items', json={'id': id, 'revision': row['revision'], 'item': item})

    def buy(self, id, currency='gold', price=100):
        return self.market('buy', item=id, currency=currency, expected_price=price)

    def test_guest_ranked_link_and_migration(self):
        with self.player.websocket_connect('/ws') as ws:
            ws.send_json({'type': 'find', 'token': self.token, 'hero': 0, 'rank_protocol': 187})
            self.assertIn('Google', ws.receive_json()['message'])
        self.buy('golden_arrow', price=300).raise_for_status()
        old = self.post('/royal182').json()
        self.post('/royal182', action='save', settings={'hero': 3, 'equipped': {'arrow': 'golden_arrow'}}).raise_for_status()
        self.assertEqual(self.link().json()['player_id'], self.owner)
        migrate187()
        new = self.post('/royal182').json()
        self.assertEqual((new['gold'], new['gems'], new['owned']), (old['gold'], old['gems'], old['owned']))
        self.assertEqual(new['settings']['equipped'], {'arrow': 'golden_arrow'})
        with self.player.websocket_connect('/ws') as ws:
            ws.send_json({'type': 'find', 'token': self.token, 'hero': 0, 'rank_protocol': 187})
            self.assertEqual(ws.receive_json()['type'], 'searching')
            ws.send_json({'type': 'cancel'})

    def test_admin_allowlist_and_expiration(self):
        for path in ('items', 'stats', 'activity', 'players'):
            self.assertEqual(self.admin.get('/admin/api/' + path).status_code, 401)
        self.assertEqual(self.add().status_code, 401)
        self.assertEqual(self.admin.post('/admin/api/challenge', headers={'Origin': 'https://another.invalid'}).status_code, 403)
        self.assertEqual(self.admin.post('/admin/api/upload', content=b'bad').status_code, 401)
        self.assertEqual(self.sign_in().status_code, 403)  # allowlisted but unlinked
        self.link().raise_for_status()
        self.assertEqual(self.sign_in('another-google-user').status_code, 403)
        self.sign_in().raise_for_status()
        self.assertEqual(self.admin.get('/admin/api/items').status_code, 200)
        with connection() as c:
            c.execute("UPDATE arrow_admin_sessions187 SET seen=now()-interval '16 minutes' WHERE player=%s", (self.owner,))
        self.assertEqual(self.admin.get('/admin/api/items').status_code, 401)

    def test_catalogue_sales_and_history(self):
        self.link().raise_for_status()
        self.sign_in().raise_for_status()
        mine = self.add(featured=True).json()['id']
        self.edit(mine, gems=None, gold=250).raise_for_status()
        self.assertEqual(self.buy(mine, 'gems', 200).status_code, 400)
        self.assertEqual(self.buy(mine, price=100).status_code, 409)
        self.edit(mine, gems=350).raise_for_status()
        self.buy(mine, 'gems', 350).raise_for_status()
        other = self.add(name='Gold border').json()['id']
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: self.buy(other).status_code, range(2)))
        self.assertEqual(sorted(responses), [200, 409])
        too_much = self.add(gold=4000).json()['id']
        self.assertEqual(self.buy(too_much, price=4000).status_code, 400)
        self.edit(mine, published=False).raise_for_status()
        self.assertTrue(next(x for x in self.market().json()['items'] if x['id'] == mine)['owned'])
        self.post('/royal182', action='save', settings={'equipped': {'frame': mine}}).raise_for_status()
        for period in ('day', 'week', 'month', 'all'):
            stats = self.admin.get('/admin/api/stats', params={'period': period}).json()
            rows = {row[0]: row for row in stats['items']}
            self.assertEqual(rows[mine][2:], [1, 0, 350])
            self.assertEqual(rows[other][2:], [1, 100, 0])
        history = self.admin.get('/admin/api/activity').json()
        row = next(row for row in history if row[3] == mine and row[4] and row[4]['gold'] == 100)
        self.assertEqual((str(row[1]), row[5]['gold'], row[5]['gems']), (self.owner, 250, None))
        self.assertIsNotNone(row[6])
        self.assertEqual((self.market().json()['gold'], self.market().json()['gems']), (2900, 4650))

    def test_schedules_and_discount_boundaries(self):
        self.link().raise_for_status()
        self.sign_in().raise_for_status()
        now = datetime.now(timezone.utc)
        later = now + timedelta(hours=1)
        past = now - timedelta(hours=1)
        result = self.add(release=later.isoformat())
        result.raise_for_status()
        id = result.json()['id']
        self.assertEqual(self.buy(id).status_code, 400)
        self.edit(id, release=past.isoformat(), expires=later.isoformat(), discount=50,
                  discount_start=past.isoformat(), discount_end=later.isoformat()).raise_for_status()
        self.assertEqual(next(x for x in self.market().json()['items'] if x['id'] == id)['gold_now'], 50)
        self.edit(id, release=(past - timedelta(hours=2)).isoformat(), expires=past.isoformat(),
                  discount_start=(past - timedelta(hours=2)).isoformat(), discount_end=past.isoformat()).raise_for_status()
        self.assertEqual(self.buy(id, price=50).status_code, 400)
        details = dict(name='Timed', category='Titles', gold=100, published=True, release=now, expires=later,
                       discount=25, discount_start=now, discount_end=later)
        self.assertFalse(card('timed', details, past)['available'])
        self.assertEqual(card('timed', details, now)['gold_now'], 75)
        self.assertEqual(card('timed', details, later)['gold_now'], 100)
        self.assertFalse(card('timed', details, later)['available'])

    def test_media(self):
        self.link().raise_for_status()
        self.sign_in().raise_for_status()
        self.assertEqual(self.admin.post('/admin/api/upload', content=b'<svg/>',
                         headers={'Content-Type': 'image/png'}).status_code, 415)
        image = BytesIO()
        Image.new('RGBA', (12, 12)).save(image, 'PNG')
        upload = self.admin.post('/admin/api/upload', content=image.getvalue(), headers={'Content-Type':'image/png'})
        upload.raise_for_status()
        asset = self.player.get('/market187/media/' + upload.json()['id'])
        self.assertEqual(asset.headers['content-type'], 'image/webp')
        self.assertEqual(asset.headers['x-content-type-options'], 'nosniff')
        self.assertEqual(Image.open(BytesIO(asset.content)).size, (12, 12))

    def test_rank_ledger_duplicate_and_unranked(self):
        self.link().raise_for_status()
        other = self.player.post('/account/guest', json={'token': secrets.token_hex(32)}).json()['player_id']
        with connection() as c:
            c.execute('UPDATE arrow_guest_accounts SET google_sub=%s WHERE player_id=%s', (self.sub + '2', other))
        room = dict(players=[self.owner, other], auto=True, rank_verified=True, level=102, started=time.time() - 50,
                    match_id=secrets.token_hex(16), score={'host':2,'guest':0}, rank_cleared={'host'},
                    rank_participated={'host','guest'})
        save_match(room, 'host')
        save_match(room, 'host')
        save_match(dict(room, auto=False, match_id=secrets.token_hex(16)), 'host')
        save_match(dict(room, unranked_replay=True, match_id=secrets.token_hex(16)), 'host')
        self.assertEqual(self.market().json()['gems'], 5025)

    def test_ranked_forfeit_and_repeat_limits(self):
        self.link().raise_for_status()
        other = self.player.post('/account/guest', json={'token': secrets.token_hex(32)}).json()['player_id']
        with connection() as c:
            c.execute('UPDATE arrow_guest_accounts SET google_sub=%s WHERE player_id=%s', (self.sub + 'repeat', other))
        completed = dict(players=[self.owner, other], auto=True, rank_verified=True, level=102,
                         started=time.time()-40, score={'host': 2, 'guest': 0}, rank_cleared={'host'},
                         rank_participated={'host', 'guest'})

        def settle(**overrides):
            save_match(dict(completed, match_id=secrets.token_hex(16), **overrides), 'host')

        settle(rank_forfeit=True)
        settle(abandoned='guest')
        self.assertEqual(self.market('status').json()['wins'], 0)
        for _ in range(6):
            settle()
        status = self.market('status').json()
        self.assertEqual(status['wins'], 4)  # One rated pairing already charged a quitter penalty.
        self.assertEqual(status['gems'], 5110)

    def test_stripe_signed_and_concurrent_replay(self):
        sale = 'cs_test_' + secrets.token_hex(12)
        with patch('payments.requests.post') as send:
            send.return_value.json.return_value = {'id': sale, 'livemode': False, 'url': 'https://checkout.stripe.com/test'}
            self.post('/market187/checkout', gold=500).raise_for_status()
            order = send.call_args.kwargs['data']['metadata[arrow_order]']
        event = {'type':'checkout.session.completed','livemode':False,'data':{'object':{
            'id': sale, 'livemode':False, 'payment_status':'paid', 'amount_total':99, 'currency':'gbp',
            'mode':'payment', 'metadata':{'arrow_order':order}}}}

        def webhook(payload, signature=True):
            body = json.dumps(payload).encode()
            now = str(int(time.time()))
            signed = hmac.new(b'whsec_integration', now.encode() + b'.' + body, hashlib.sha256).hexdigest()
            return self.player.post('/market187/stripe-webhook', content=body,
                                    headers={'Stripe-Signature':f't={now},v1={signed if signature else "bad"}'})

        self.assertEqual(webhook(event, False).status_code, 400)
        event['data']['object']['amount_total'] = 50
        self.assertEqual(webhook(event).status_code, 400)
        event['data']['object']['amount_total'] = 99
        event['data']['object']['payment_status'] = 'unpaid'
        self.assertEqual(webhook(event).status_code, 200)
        self.assertEqual(self.market().json()['gold'], 3000)
        event['data']['object']['payment_status'] = 'paid'
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(lambda _: webhook(event).status_code, range(2))), [200, 200])
        self.assertEqual(self.market().json()['gold'], 3500)
        with patch.dict(os.environ, {'RENDER_EXTERNAL_HOSTNAME': 'arrow-legends-server.onrender.com'}):
            self.assertEqual(self.post('/market187/checkout', gold=500).status_code, 503)
        with patch.dict(os.environ, {'ARROW_STRIPE_MODE': ''}):
            self.assertEqual(self.post('/market187/checkout', gold=500).status_code, 503)


class LegacyMigrationTest(unittest.TestCase):
    def test_upgrade_preserves_preexisting_records(self):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        from main import social_schema
        from ranked import schema, season
        from royal import migrate

        dsn = os.environ['DATABASE_URL']
        namespace = 'v187_' + secrets.token_hex(8)
        with connection() as c:
            c.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(namespace)))
        try:
            test_dsn = make_conninfo(dsn, options=f'-csearch_path={namespace}')
            with patch.dict(os.environ, {'DATABASE_URL': test_dsn}):
                with connection() as c:
                    social_schema(c)
                    schema(c)
                    migrate(c)
                    player, = c.execute("INSERT INTO arrow_guest_accounts(credential_hash,google_sub) VALUES ('legacy-hash','legacy-sub') RETURNING player_id").fetchone()
                    c.execute("INSERT INTO arrow_wallet157 VALUES (%s,630,28)", (player,))
                    c.execute("INSERT INTO arrow_owned157 VALUES (%s,'royal_dawn')", (player,))
                    c.execute("INSERT INTO arrow_rank157(player,season,rating) VALUES (%s,%s,1470)", (player, season()))
                    c.execute("INSERT INTO arrow_royal182(player,revision,claims) VALUES (%s,9,ARRAY['first_win'])", (player,))
                migrate187()
                migrate187()
                with connection() as c:
                    self.assertEqual(c.execute('SELECT gold,gems FROM arrow_wallet157').fetchone(), (630,28))
                    self.assertEqual(c.execute('SELECT item FROM arrow_owned157').fetchone()[0], 'royal_dawn')
                    self.assertEqual(c.execute('SELECT rating FROM arrow_rank157').fetchone()[0], 1470)
                    self.assertEqual(c.execute('SELECT revision,claims,reward_xp FROM arrow_royal182').fetchone(), (9,['first_win'],0))
                    self.assertEqual(c.execute('SELECT count(*) FROM arrow_market_items187').fetchone()[0], 12)
        finally:
            with connection() as c:
                c.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(namespace)))
