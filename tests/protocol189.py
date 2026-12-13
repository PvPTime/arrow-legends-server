"""Run with PYTHONPATH=. against a local disposable database and uvicorn on 8765."""
import asyncio,json,secrets,os,psycopg,requests,websockets
from team import parse_puzzle

async def read(ws,event):
    async with asyncio.timeout(10):
        while True:
            m=json.loads(await ws.recv())
            assert m['type']!='error',m
            if m['type']==event:return m

async def play():
    tokens=[secrets.token_hex(32) for _ in range(4)]
    def post(i,path,**kw):
        r=requests.post('http://127.0.0.1:8765/'+path,json=dict(token=tokens[i],**kw))
        r.raise_for_status()
        return r.json()
    ids=[str(post(i,'account/guest')['player_id']) for i in range(4)]
    with psycopg.connect(os.environ['DATABASE_URL']) as c:
        for t,p in zip(tokens,ids):c.execute('UPDATE arrow_guest_accounts SET google_sub=%s WHERE player_id=%s',(t,p))
        c.execute("INSERT INTO arrow_xp202 VALUES (%s,0,63000)",(ids[0],))
    post(0,'social',action='request',target=ids[1])
    post(1,'social',action='accept',target=ids[0])
    post(0,'party',action='invite',target=ids[1])
    invite=post(1,'party',action='poll',playing=False)['incoming']
    post(1,'party',action='present',target=invite['id'])
    post(1,'party',action='accept',target=invite['id'])
    clients=[]
    for i,t in enumerate(tokens):
        ws=await websockets.connect('ws://127.0.0.1:8765/team189')
        clients.append(ws)
        await ws.send(json.dumps(dict(token=t,hero=i,party=i<2)))
        await read(ws,'queued')
    for number in (1,):
        boards=[await read(ws,'board') for ws in clients]
        assert [x["xp"] for x in boards]==[63000,0,0,0]
        assert [x['seat']//2 for x in boards]==[0,0,1,1]
        assert all(x['round']==number and x['puzzle']==boards[0]['puzzle'] for x in boards)
        rid=boards[0]['rank_id']
        count=len(boards[0]['puzzle']['paths'])
        assert count == 230 and boards[0]['puzzle']['shape']=='Arrow Legends'
        _,blocks=parse_puzzle(boards[0]['puzzle'], count)
        for ws in clients:
            await ws.send(json.dumps(dict(type='ready',rank_id=rid)))
        async def run(i,ws):
            while not (await read(ws,'status'))['playing']:pass
            await ws.send(json.dumps(dict(type='finish',success=True,rank_id=rid)))
            alive=set(range(count))
            seq=0
            if i==0:
                seq=1
                await ws.send(json.dumps(dict(type="rank_move",seq=seq,rank_id=rid,action="skill",value=2)))
                state=await read(ws,"rank_state")
                assert state["shield"]==5 and state["xp"]==63000
            while alive:
                seq+=1
                arrow=next(x for x in alive if not alive.intersection(blocks[x]))
                await ws.send(json.dumps(dict(type='rank_move',seq=seq,rank_id=rid,action='arrow',value=arrow)))
                state=await read(ws,'rank_state')
                assert state['seq']==seq
                alive=set(state['alive'])
                if i>=2:return
                await asyncio.sleep(.09)
        await asyncio.gather(*(run(i,w) for i,w in enumerate(clients)))
    for i,ws in enumerate(clients):
        result=await read(ws,'end')
        assert result['rated'] and result['score']==[1,0],result
        assert post(i,'mastery202')['xp']=={str(i):63100 if i==0 else 100 if i<2 else 50}
        profile=post(i,'profile189')
        assert profile['Team']['me'][2:4]==([1,0] if i<2 else [0,1])
        assert profile['Solo']['me'][2:4]==[0,0]
        assert len(profile['history'])==1
        await ws.close()
    print('PASS invited duo, two random players, best of one, independent ratings and history')
asyncio.run(play())
