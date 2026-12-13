import secrets, unittest
from fastapi.testclient import TestClient
from main import app
from intelligence import connect
from mastery202 import award,read
from ranked_play import RankBoard,legends_board,SKILLS

class Mastery(unittest.TestCase):
    def test_ledger(self):
        with TestClient(app) as client:
            token=secrets.token_hex(32)
            player=client.post('/account/guest',json=dict(token=token)).json()['player_id']
            key=secrets.token_hex(16)
            with connect() as c:
                for mode in ('Battle AI','Unranked','Classic','Story'):
                    award(c,mode,key,player,5,True)
                for _ in range(3):award(c,'Solo',key,player,0,True)
                award(c,'Team',key,player,8,False)
            self.assertEqual(read([player])[0]['xp'],{0:100,8:50})
            res=client.post('/mastery202',json=dict(token=token,xp=999999))
            self.assertEqual(res.json()['xp'],{'0':100,'8':50})
            self.assertEqual(client.post('/mastery202',json=dict(token='0'*64)).status_code,401)
    def test_caps(self):
        puzzle,blocks=legends_board(21)
        for hero in range(10):
            b=RankBoard(puzzle,blocks,hero)
            for x,e,u in [(0,0,0),(1449,0,0),(1450,1,0),(6500,2,1),(27500,3,2),(62999,3,2),(63000,4,3),(999999999,4,3)]:
                b.xp=x
                self.assertEqual([b.bonus(i) for i in range(4)],[e,e,e,u])
            for slot,(mode,_) in enumerate(SKILLS[hero]):
                b=RankBoard(puzzle,blocks,hero)
                b.xp=63000
                b.lives=1
                if mode=='reset':b.used[:2]=[True,True]
                b.move(dict(seq=1,action='skill',value=slot),b.last_input+.1)
                self.assertEqual(b.used[slot],mode!='passive',(hero,slot))
                if (hero,slot)==(0,2):self.assertEqual(sum(b.shields),5)
                if (hero,slot)==(7,3):self.assertEqual(b.pending[1],9)
                if (hero,slot)==(9,3):self.assertEqual(b.lives,3)
