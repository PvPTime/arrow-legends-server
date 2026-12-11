"""Run with python -m unittest discover -s tests against a disposable DATABASE_URL."""
import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import unittest

from fastapi.testclient import TestClient
import psycopg

from main import app
from team import Seat, TeamRoom


class RoyalTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))
        self.first = secrets.token_hex(32)
        self.second = secrets.token_hex(32)
        self.viewer = secrets.token_hex(32)
        self.owner = self.post('/account/guest', self.first).json()['player_id']
        self.reader = self.post('/account/guest', self.viewer).json()['player_id']
        with psycopg.connect(os.environ['DATABASE_URL']) as db:
            db.execute('INSERT INTO arrow_device_sessions(credential_hash,player_id) VALUES (%s,%s)',
                       (sha256(self.second.encode()).hexdigest(), self.owner))

    def post(self, path, token, **body):
        return self.client.post(path, json={'token': token, **body})

    def royal(self, token=None, **body):
        return self.post('/royal182', token or self.first, **body)

    def test_account_sync_and_equipment(self):
        initial = self.royal().json()
        self.assertEqual(len(initial['settings']['presets']), 5)
        settings = initial['settings']
        settings.update(hero=2, graphics='low', equipped={'music': 'royal_dawn'})
        self.assertEqual(self.royal(action='save', settings=settings).status_code, 400)
        with psycopg.connect(os.environ['DATABASE_URL']) as db:
            db.execute('UPDATE arrow_wallet157 SET gold=500,gems=17 WHERE player=%s', (self.owner,))
        self.assertEqual(self.post('/ranked157', self.first, action='buy', item='royal_dawn', currency='gold', expected_price=200).status_code, 200)
        settings['presets'][4] = {'music': 'royal_dawn'}
        self.assertEqual(self.royal(action='save', settings=settings).status_code, 200)
        other = self.royal(self.second).json()
        self.assertEqual(other['settings'], settings)
        self.assertEqual((other['gold'], other['gems'], other['owned']), (300, 17, ['royal_dawn']))
        self.assertEqual(self.royal(self.second, action='save', settings=settings).status_code, 409)
        self.assertEqual(self.royal(self.viewer).json()['owned'], [])

    def test_public_profile_and_blocks(self):
        self.assertEqual(self.royal(self.viewer, action='profile', target=int(self.owner)).status_code, 404)
        self.royal(action='save', settings={'hero': 4, 'public': True}).raise_for_status()
        profile = self.royal(self.viewer, action='profile', target=int(self.owner)).json()
        self.assertEqual(profile['hero'], 4)
        self.assertNotIn('gold', profile)
        self.assertNotIn('settings', profile)
        self.post('/social', self.viewer, action='block', target=self.owner).raise_for_status()
        self.assertEqual(self.royal(self.viewer, action='profile', target=int(self.owner)).status_code, 404)

    def test_existing_wallet_rank_and_cosmetics_survive(self):
        from ranked import season
        self.post('/ranked157', self.first).raise_for_status()
        with psycopg.connect(os.environ['DATABASE_URL']) as db:
            db.execute('UPDATE arrow_wallet157 SET gold=777,gems=321 WHERE player=%s', (self.owner,))
            db.execute('UPDATE arrow_rank157 SET rating=1234,wins=12,losses=4 WHERE player=%s AND season=%s',
                       (self.owner, season()))
            db.execute("INSERT INTO arrow_owned157 VALUES (%s,'golden_arrow')", (self.owner,))
        royal = self.royal().json()
        self.assertEqual((royal['gold'], royal['gems'], royal['owned']), (777, 321, ['golden_arrow']))
        self.royal(action='save', settings={'equipped': {'arrow': 'golden_arrow'}}).raise_for_status()
        ranked = self.post('/ranked157', self.first).json()
        self.assertEqual((ranked['rating'], ranked['wins'], ranked['losses']), (1234, 12, 4))

    def test_rewards_and_historical_progress(self):
        self.royal().raise_for_status()
        self.assertEqual(self.royal(action='claim', reward='first_win').status_code, 400)
        with psycopg.connect(os.environ['DATABASE_URL']) as db:
            db.execute("INSERT INTO arrow_matches(id,host,guest,winner) VALUES (%s,%s,%s,'host')",
                       (secrets.token_hex(16), self.owner, self.reader))
            db.execute("INSERT INTO arrow_matches(id,host,guest,winner,played) VALUES (%s,%s,%s,'host',now() - interval '8 days')",
                       (secrets.token_hex(16), self.owner, self.reader))
        result = self.royal().json()
        self.assertEqual(result['xp'], 100)
        objectives = {goal['type']: goal for goal in result['objectives']}
        self.assertEqual(objectives['Daily · UTC']['count'], 1)
        self.assertEqual(objectives['Weekly · UTC']['count'], 1)
        with ThreadPoolExecutor(max_workers=2) as threads:
            claims = list(threads.map(lambda token: self.royal(token, action='claim', reward='first_win'),
                                      [self.first, self.second]))
        self.assertEqual([response.status_code for response in claims], [200, 200])
        self.assertEqual(self.royal().json()['gold'], 0)
        self.assertEqual(self.royal().json()['xp'], 175)

class NormalAITest(unittest.IsolatedAsyncioTestCase):
    async def test_normal_ai_has_a_life_floor(self):
        from unittest.mock import patch
        host = Seat(0, 'Host', 0)
        room = TeamRoom('123456', 'ai', 'normal', host, lambda *_: None)
        seat = room.seats[2]
        seat.alive = {0, 1, 2, 3}
        room.blockers = [{1}, {2}, {3}, {0}]
        try:
            with patch('team.random.random', return_value=0):
                for _ in range(8):
                    room.ai_step(seat)
            self.assertEqual(seat.lives, 1)
            self.assertEqual(seat.status, 'playing')
        finally:
            room.task.cancel()
