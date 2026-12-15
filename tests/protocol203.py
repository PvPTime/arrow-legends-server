"""Run against local uvicorn :8765 with a migrated disposable database."""
import asyncio,json,os,secrets,psycopg,requests,websockets
from team import parse_puzzle

async def read(ws,kind,predicate=lambda m:True):
    async with asyncio.timeout(12):
        while True:
            m=json.loads(await ws.recv())
            if m['type']==kind and predicate(m):return m
            assert m['type']!='error',m

async def send(ws,**kw):await ws.send(json.dumps(kw))

async def play(kind,difficulty,fixed):
    tokens=[secrets.token_hex(32) for _ in range(2)]
    ids=[int(requests.post('http://127.0.0.1:8765/account/guest',json={'token':t}).json()['player_id']) for t in tokens]
    def records():
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            return [c.execute('SELECT * FROM '+t+' WHERE player=ANY(%s) ORDER BY player',(ids,)).fetchall() for t in ['prestige203','arrow_xp202','arrow_rank157','arrow_awards202','arrow_performance189']]
    old=records()
    url='ws://127.0.0.1:8765/coop203'
    async with websockets.connect(url) as a,websockets.connect(url) as b:
        await send(a,token=tokens[0],hero=2,kind=kind,difficulty=difficulty,bots=[3,4])
        code=(await read(a,'invite'))['code']
        await send(b,token=tokens[1],hero=1,code=code)
        async def setup():
            x,y=await read(a,'board'),await read(b,'board')
            assert x['puzzle']==y['puzzle'] and len(x['puzzle']['paths'])==200
            assert x['puzzle']['catalog']==224
            rid=x['rank_id']
            await send(a,type='ready',rank_id=rid)
            assert not (await read(b,'status',lambda m:m['states'][0]['ready']))['playing']
            await send(b,type='ready',rank_id=rid)
            m=await read(a,'status',lambda m:m['playing'])
            assert [s['hero'] for s in m['states']]==[2,1,3,4]
            assert [s['xp'] for s in m['states']]==[0,0,fixed,fixed]
            assert len({tuple(s['alive']) for s in m['states']})==1
            return rid,x['puzzle']
        rid,puzzle=await setup()
        async with websockets.connect(url) as duplicate:
            await send(duplicate,token=tokens[1],hero=1,code=code)
            await read(duplicate,'error')
        size=len(puzzle['paths'])
        _,blocks=parse_puzzle(puzzle,size)
        await read(b,'status',lambda m:any(s['left']<size or s['lives']<3 or s['shield'] for s in m['states'][2:]))
        async def move(ws,seq,value,action='arrow'):
            await send(ws,type='rank_move',rank_id=rid,seq=seq,action=action,value=value)
            return await read(ws,'rank_state')
        state=await move(a,1,1,'skill')
        assert state['used'][1]
        state=await move(a,2,3,'skill')
        assert state['used'][3] and state['left']<size
        await read(b,'status',lambda m:m['states'][0]['left']==state['left'])
        async def lose(ws,seq,alive):
            red=set()
            for i in range(5):
                bad=next(i for i in alive-red if alive.intersection(blocks[i]))
                red.add(bad)
                seq+=1
                s=await move(ws,seq,bad)
                if not s['lives'] and i<4:
                    s=await read(ws,'rank_state',lambda m:m['lives']==1)
                    seq=s['seq']
            assert not s['lives'] and not s['recovery']
        await lose(b,0,set(range(size)))
        if kind=='new' and difficulty=='normal':
            alive=set(state['alive'])
            seq=2
            while alive:
                seq+=1
                s=await move(a,seq,next(i for i in alive if not alive.intersection(blocks[i])))
                alive=set(s['alive'])
                await asyncio.sleep(.091)
            await read(b,'status',lambda m:m['states'][0]['left']==0)
        else:await lose(a,2,set(state['alive']))
        x,y=await read(a,'end'),await read(b,'end')
        assert x==y and x['winner']==int(kind!='new' or difficulty!='normal') and not x['rated']
        for ws in (a,b):await send(ws,type='rematch',rank_id=rid)
        new,puzzle2=await setup()
        assert rid!=new and puzzle2!=puzzle
        await send(a,type='leave',rank_id=new)
        await read(b,'error')
    assert old==records()
    print('PASS',kind,difficulty,'identical boards, live AI, skill/ultimate, spectating, result',x['winner'],'rematch, no rewards')

async def main():
    for kind in ('new','story','legends'):
        await asyncio.gather(play(kind,'normal',6500),play(kind,'hard',27500),play(kind,'expert',63000))
asyncio.run(main())
