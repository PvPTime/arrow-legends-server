import os
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor

import psycopg
from fastapi.testclient import TestClient

from competitive224 import SIZE, board, draw
from main import app
from ranked_play import RankBoard


class Competitive224(unittest.TestCase):
    def test_catalog_boundaries_and_rotation(self):
        for index in (0,4999,5000,24999,49999):
            puzzle, blockers = board(index)
            assert puzzle['boardId'] == index and puzzle['catalog'] == 224
            assert len(blockers) == len(puzzle['paths']) == 200
            assert sum(path['ultra'] for path in puzzle['paths']) == 1
        for bad in (-1, SIZE, None, True):
            with self.assertRaises(ValueError):
                board(bad)
        pool = {}
        got = [draw(pool)[0]['boardId'] for _ in range(50)]
        assert len(set(got)) == 50
        pool['competitive224']['next'] = SIZE
        assert draw(pool)[0]['boardId'] != got[-1]

    def test_complete_without_abilities(self):
        puzzle, blockers = board(0)
        model = RankBoard(puzzle,blockers,0)
        now = model.last_input
        while model.alive:
            safe = model.safe(now)
            assert safe
            now += .1
            assert model.move(dict(seq=model.sequence+1,action='arrow',value=safe[0]),now)
        assert model.lives == 3
        assert not any(model.used)

    @unittest.skipUnless(os.environ.get('DATABASE_URL'), 'Disposable PostgreSQL required')
    def test_account_race_and_verified_ai_replay(self):
        with TestClient(app) as client:
            token = secrets.token_hex(32)
            with ThreadPoolExecutor(max_workers=10) as workers:
                replies=list(workers.map(lambda _:client.post('/account/guest',json={'token':token}),range(20)))
            assert {r.status_code for r in replies} == {200}
            ids={r.json()['player_id'] for r in replies}
            assert len(ids) == 1
            player=ids.pop()
            puzzle, blockers = board(12345)
            body=dict(token=token, mode='Battle AI', hero=4, board=puzzle)
            wrong=dict(puzzle, boardId=12344)
            response=client.post('/practice189',json=dict(body,board=wrong))
            assert response.status_code == 422
            response=client.post('/practice189',json=body)
            assert response.status_code == 200, response.text
            ticket=response.json()['ticket']
            model=RankBoard(puzzle,blockers,4)
            now=model.last_input
            moves=[]
            while model.alive:
                now+=.1
                value=model.safe(now)[0]
                moves.append([len(moves)*100+100,'arrow',value])
                model.move(dict(seq=model.sequence+1,action='arrow',value=value),now)
            with psycopg.connect(os.environ['DATABASE_URL']) as conn:
                conn.execute("""UPDATE arrow_practice189 SET started=now()-interval '30 seconds'
                    WHERE player=%s""",(player,))
            finish=client.post('/practice189',json=dict(body,ticket=ticket,moves=moves,won=True))
            assert finish.json().get('saved'), finish.text
            with psycopg.connect(os.environ['DATABASE_URL']) as conn:
                assert conn.execute("""SELECT stats->>'released' FROM arrow_performance189
                    WHERE player=%s AND mode='Battle AI'""",(player,)).fetchone()==('200',)
                assert conn.execute('SELECT count(*) FROM arrow_xp202 WHERE player=%s',(player,)).fetchone()==(0,)


if __name__=='__main__':
    unittest.main()
