import base64,io,secrets,unittest
from hashlib import sha256
from collections import Counter
from fastapi.testclient import TestClient
from PIL import Image
from intelligence import MeasuredBoard,score,migrate,connect,settle
from main import app
from ranked_play import new_board,SKILLS

class Metrics(unittest.TestCase):
    def test_components(self):
        s=Counter(size=100,difficulty=50,released=50,correct=45,wrong=5,
                  tight=10,opened=20,blockers=10,lost=2,protected=1,casts=2,
                  recoveries=1,seconds=100,rounds=1)
        for x,y in zip(score(s),[66,80,55,90,57.5,50]):self.assertAlmostEqual(x,y)
        s['lost']=0
        self.assertEqual(score(s)[5],100)

    def test_every_hero(self):
        puzzle,blocks=new_board({})
        for hero,abilities in enumerate(SKILLS):
            for slot,(kind,_) in enumerate(abilities):
                with self.subTest(hero=hero,skill=kind):
                    b=MeasuredBoard(puzzle,blocks,hero)
                    b.last_input=0
                    b.lives=2
                    if kind=='reset':b.used[0]=True
                    b.move(dict(seq=1,action='skill',value=slot),1)
                    if b.pending:b.move(dict(seq=2,action='arrow',value=0),2)
                    self.assertEqual(b.stats['casts'],int(kind not in ('passive','second_chance')))
                    self.assertTrue(all(0<=x<=100 for x in score(Counter(b.summary(3),rounds=1))))

    def test_fireball(self):
        values=[]
        for arrow in [0,2]:
            b=MeasuredBoard({'paths':[{}]*3},[[],[0],[]],0)
            b.last_input=0
            b.move(dict(seq=1,action='skill',value=0),1)
            b.move(dict(seq=2,action='arrow',value=arrow),2)
            values.append(score(Counter(b.summary(2),rounds=1))[1])
        self.assertGreater(*values)

class Accounts(unittest.TestCase):
    def setUp(self):
        self.client=self.enterContext(TestClient(app))
        self.tokens=[secrets.token_hex(32) for _ in range(4)]
        self.ids=[str(self.post('/account/guest',token=t)['player_id']) for t in self.tokens]

    def post(self,path,**data):
        data.setdefault('token',self.tokens[0])
        response=self.client.post(path,json=data)
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def test_guest(self):
        with self.client.websocket_connect('/team189') as ws:
            ws.send_json(dict(token=self.tokens[0],hero=0))
            self.assertEqual(ws.receive_json()['type'],'error')

    def test_avatar_and_device(self):
        t=secrets.token_hex(32)
        with connect() as c:
            c.execute('INSERT INTO arrow_device_sessions VALUES(%s,%s)',(sha256(t.encode()).hexdigest(),self.ids[0]))
        pic=io.BytesIO()
        Image.new('RGB',(192,192),'blue').save(pic,format='JPEG')
        self.post('/social',action='avatar',target='data:image/jpeg;base64,'+base64.b64encode(pic.getvalue()).decode())
        self.assertTrue(self.post('/social',action='list',token=t)['avatars'][self.ids[0]])
        self.assertEqual(self.post('/profile189'),self.post('/profile189',token=t))

    def test_idempotency_and_placement(self):
        with connect() as c:
            for p in self.ids:c.execute('UPDATE arrow_guest_accounts SET google_sub=%s WHERE player_id=%s',(secrets.token_hex(20),p))
            migrate(c);migrate(c)
        before=self.post('/ranked157')
        heroes=dict.fromkeys(self.ids,1)
        stats={p:[dict(correct=85,remaining=2,clear=1,seconds=120,size=100,released=100)]*2 for p in self.ids}
        key=secrets.token_hex(16)
        self.assertTrue(settle(key,self.ids,heroes,stats,0))
        self.assertFalse(settle(key,self.ids,heroes,stats,0))
        for _ in range(4):self.assertTrue(settle(secrets.token_hex(16),self.ids,heroes,stats,0))
        self.assertFalse(settle(secrets.token_hex(16),self.ids,heroes,stats,0))
        self.assertEqual(self.post('/mastery202')['xp'],{'1':500})
        self.assertEqual(self.post('/ranked157'),before)
        profile=self.post('/profile189')
        self.assertEqual(profile['Team']['me'][2:5],[5,0,None])
        self.assertEqual(len(profile['history']),5)
        with connect() as c:c.execute('UPDATE arrow_team189 SET wins=10 WHERE player=%s',(self.ids[0],))
        self.assertTrue(self.post('/profile189')['Team']['me'][4])

    def test_invalid_practice(self):
        invalid=dict(token=self.tokens[0],mode='Battle AI',hero=0,board={'w':4,'h':80,'paths':[dict(dir='L',cells=[[1,i],[2,i]]) for i in range(80)]})
        self.assertEqual(self.client.post('/practice189',json=invalid).status_code,422)
        invalid.update(mode='Unranked',board=new_board({})[0],ticket='fake')
        self.assertEqual(self.client.post('/practice189',json=invalid).status_code,409)

    def test_abandon(self):
        with connect() as c:
            for p in self.ids:c.execute('UPDATE arrow_guest_accounts SET google_sub=%s WHERE player_id=%s',(secrets.token_hex(20),p))
        self.assertTrue(settle(secrets.token_hex(16),self.ids,{}, {},None,[self.ids[0]]))
        self.assertEqual(self.post('/mastery202')['xp'],{})
        self.assertEqual(self.post('/profile189')['Team']['me'][1:4],[984,0,1])
        for token in self.tokens[1:]:
            self.assertEqual(self.post('/profile189',token=token)['Team']['me'][1:4],[1000,0,0])
