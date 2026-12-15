import os
import secrets
import unittest

from fastapi.testclient import TestClient
import psycopg

from combo234 import Combo, migrate, save
from main import app
from ranked_play import RankBoard


def rules(hero=6):
    return RankBoard({'paths':[dict(dir='R',cells=[[i,0]],ultra=False) for i in range(5)]},
                     [[1],[2],[3],[],[]],hero)


def move(board,action,value):
    return board.move(dict(seq=board.sequence+1,action=action,value=value),board.last_input+.2)


class ComboRules(unittest.TestCase):
    def test_distinct_thresholds_and_accuracy(self):
        c=Combo()
        self.assertIsNone(c.summary()['accuracy'])
        for _ in range(50):
            c.attempt(True)
        self.assertEqual(c.summary()['combos25'],1)
        c.attempt(False)
        for _ in range(25):
            c.attempt(True)
        self.assertEqual(c.summary(),dict(highest=50,accuracy=98.7,released=0,mistakes=1,combos25=2))

    def test_shadow_hunt_drag_has_one_charge_at_every_level(self):
        for xp in (0,6500,27500,63000):
            b=rules()
            b.xp=xp
            _,hints=move(b,'skill',1)
            self.assertTrue(hints)
            self.assertEqual(set(hints),b.permanent_hints)
            self.assertTrue(b.shadow_charge234)
            self.assertEqual(move(b,'shadow_drag',99)[0],'Shadow Hunt target unavailable')
            self.assertTrue(b.shadow_charge234)
            self.assertEqual(move(b,'shadow_drag',0)[0],'Shadow Hunt destroyed an arrow')
            self.assertEqual(b.lives,3)
            self.assertNotIn(0,b.alive)
            self.assertEqual(b.combo234.summary()['released'],0)
            self.assertEqual(move(b,'shadow_drag',1)[0],'Shadow Hunt charge spent')
            self.assertIn(1,b.alive)

    def test_first_drag_activates_and_normal_tap_still_collides(self):
        b=rules()
        self.assertEqual(move(b,'shadow_drag',0)[0],'Shadow Hunt destroyed an arrow')
        self.assertTrue(b.used[1])
        self.assertFalse(b.shadow_charge234)
        self.assertIn(2,b.permanent_hints)
        self.assertEqual(move(b,'arrow',1)[0],'Collision · one life lost')
        self.assertEqual(move(b,'arrow',1)[0],'Already blocked · no life lost')
        self.assertEqual(b.combo234.summary()['mistakes'],2)
        self.assertEqual(move(b,'arrow',4)[0],'Arrow released')
        self.assertEqual(b.combo234.summary()['released'],1)
        other=rules(0)
        self.assertEqual(move(other,'shadow_drag',0)[0],'Shadow Hunt target unavailable')
        self.assertEqual(len(other.alive),5)

    @unittest.skipUnless(os.getenv('DATABASE_URL'),'Disposable database required')
    def test_records_are_account_backed_and_split_by_mode(self):
        token=secrets.token_hex(32)
        with TestClient(app) as client:
            result=client.post('/account/guest',json={'token':token})
            player=result.json()['player_id']
            with psycopg.connect(os.environ['DATABASE_URL']) as c:
                migrate(c);migrate(c)
                for mode,n in [('Battle AI',30),('Ranked',26),('Ranked',3)]:
                    save(c,player,mode,dict(highest=n,accuracy=91.5,released=n+1,combos25=int(n>=25)))
            data=client.post('/combo234',json={'token':token}).json()
            self.assertEqual(data['Ranked']['highest'],26)
            self.assertEqual(data['Battle AI']['highest'],30)
            self.assertEqual(client.post('/combo234',json={'token':'x'}).status_code,401)
