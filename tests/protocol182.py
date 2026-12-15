import asyncio
import json
import os
import psycopg
import secrets
import urllib.request
import websockets
from ranked_play import BOARDS

BASE = 'http://127.0.0.1:8765'
WS = 'ws://127.0.0.1:8765/ws'
PUZZLE = {'w': 8, 'h': 100, 'paths': [{'dir':'L','cells':[[1,y],[2,y]]} for y in range(100)]}

def post(path, token, **kw):
    request = urllib.request.Request(BASE + path, json.dumps(dict(token=token, **kw)).encode(),
                                     {'Content-Type':'application/json'})
    with urllib.request.urlopen(request) as response:
        return json.load(response)

async def send(ws, kind, **kw):
    await ws.send(json.dumps(dict(type=kind, **kw)))

async def event(ws, kind, **where):
    async with asyncio.timeout(10):
        while True:
            result = json.loads(await ws.recv())
            assert result['type'] != 'error' or kind == 'error', result
            if result['type'] == kind and all(result.get(k) == v for k, v in where.items()):
                return result

async def open_team(token, kind, **kw):
    ws = await websockets.connect(WS + '/team', proxy=None)
    await send(ws, kind, token=token, hero=2, **kw)
    return ws

async def prepare(clients, loading, puzzle=PUZZLE):
    round_id = loading['roundId']
    host = clients[0]
    await send(host, 'puzzle', roundId=round_id, puzzle=puzzle)
    for ws in clients:
        m = await event(ws, 'puzzle')
        assert m['roundId'] == round_id and m['puzzle']['paths'][0]['cells'] == puzzle['paths'][0]['cells']
        assert m['puzzle'].get('shape') == puzzle.get('shape')
        await event(ws, 'state', phase='ready')
    await send(host, 'ready', roundId=round_id)
    await send(host, 'ready', roundId=round_id)
    for ws in clients:
        assert (await event(ws,'state',phase='ready'))['ready'] == [0]
    for ws in clients[1:]:
        await send(ws,'ready',roundId=round_id)
    for ws in clients:
        await event(ws, 'state', phase='playing')
    return round_id

async def finish(ws, round_id, won):
    await send(ws, 'finish', roundId=round_id, success=won, lives=3 if won else 0,
               alive=[] if won else list(range(100)), shield=0, immune=False)

async def team_2v2(tokens):
    clients = []
    try:
        host = await open_team(tokens[0], 'create', mode='pvp', difficulty='normal')
        clients.append(host)
        await event(host,'joined',slot=0)
        code = (await event(host,'state',phase='lobby'))['code']
        duplicate = await open_team(tokens[0], 'join', code=code, side='rivals')
        await event(duplicate,'error')
        await duplicate.close()
        for n in (1,2,3):
            ws = await open_team(tokens[n], 'join', code=code, side='allies' if n == 1 else 'rivals')
            clients.append(ws)
            await event(ws,'joined',slot=n)
        await send(clients[1], 'start')
        await send(host,'start')
        loading = await event(host,'state',phase='loading',round=1)
        await send(host,'puzzle',roundId=loading['roundId'],puzzle={'w':2,'h':2,'paths':[{'dir':[]}]})
        await event(host,'error')
        for team in ((0,1),(2,3),(0,1)):
            round_id = await prepare(clients, loading)
            await send(host,'progress',roundId='stale',alive=[],lives=1,shield=2,immune=True)
            await send(host,'progress',roundId=round_id,alive=[1,2,3,4,5],lives=2,shield=1,immune=True)
            states = await asyncio.gather(*(event(ws,'progress') for ws in clients))
            assert all(m['seats'][0]['alive'] == [1,2,3,4,5] and m['seats'][0]['shield'] == 1 for m in states)
            await finish(clients[team[0]],round_id,True)
            p = await event(host,'progress')
            assert p['seats'][team[0]]['status'] == 'cleared'
            await finish(clients[team[1]],round_id,True)
            if loading['round'] < 3:
                loading = await event(host,'state',phase='loading',round=loading['round'] + 1)
        result = await event(host, 'state', phase='finished')
        assert result['winner'] == 0 and result['score'] == [2,1]
        for ws in clients:
            await send(ws, 'rematch')
        reset = await event(host,'state',phase='loading',round=1)
        assert reset['score'] == [0,0] and reset['roundId'] != round_id
        await clients[3].close()
        assert (await event(host,'closed'))['winner'] == 0
    finally:
        await asyncio.gather(*(ws.close() for ws in clients))
    print('PASS four-player 2v2, stale/invalid input, decisive third round, rematch and disconnect')

async def duo(tokens, difficulty):
    host = await open_team(tokens[0], 'create', mode='ai', difficulty=difficulty)
    try:
        await event(host, 'joined')
        await event(host, 'state', phase='lobby')
        ally = await open_team(tokens[1], 'party')
        try:
            await event(ally, 'joined', slot=1)
            await send(host, 'start')
            loading = await event(host, 'state', phase='loading')
            for n in (1,2):
                round_id = await prepare([host,ally],loading, BOARDS[16*(n-1)])
                async with asyncio.timeout(8):
                    while True:
                        tick = await event(host,'progress')
                        bots = [s for s in tick['seats'] if s['ai']]
                        if all(len(s['alive']) < 100 for s in bots):
                            break
                await finish(host,round_id,False)
                await finish(ally,round_id,False)
                if n == 1:
                    loading = await event(host,'state',phase='loading',round=2)
            result = await event(host,'state',phase='finished')
            assert result['winner'] == 1 and result['score'] == [0,2]
        finally:
            await ally.close()
    finally:
        await host.close()
    print('PASS real party membership and synchronized two-bot play at', difficulty)

async def one_on_one(tokens, players):
    from team import parse_puzzle
    async with websockets.connect(WS, proxy=None) as host, websockets.connect(WS, proxy=None) as guest:
        await send(host,'create',token=tokens[0])
        code=(await event(host,'room'))['code']
        await send(guest,'join',token=tokens[1],code=code)
        await event(host,'paired')
        await event(guest,'paired')
        await send(host,'start',puzzle=PUZZLE,level=25)
        await event(guest,'start')
        await send(guest,'prepared')
        await asyncio.gather(event(host,'ready_check'),event(guest,'ready_check'))
        await send(host,'ready')
        await send(guest,'ready')
        await asyncio.gather(event(host,'go'),event(guest,'go'))
        await send(host,'finish',success=True)
        for ws in (host,guest):
            assert (await event(ws,'result'))['winner']=='host'
    with psycopg.connect(os.environ['DATABASE_URL']) as c:
        for player in players[:2]:
            c.execute('UPDATE arrow_guest_accounts SET google_sub=%s WHERE player_id=%s', (secrets.token_hex(20), player))
    async with websockets.connect(WS, proxy=None) as host, websockets.connect(WS, proxy=None) as guest:
        await send(host,'find',token=tokens[0],hero=0)
        assert 'Refresh' in (await event(host,'error'))['message']
        await send(host,'find',token=tokens[0],hero=0,rank_protocol=187)
        await event(host,'searching')
        await send(guest,'find',token=tokens[1],hero=1,rank_protocol=187)
        assert (await event(host,'found'))['host']
        assert not (await event(guest,'found'))['host']
        await send(host,'accept')
        await send(guest,'accept')
        old_id = None
        for round_number in (1,):
            first,second=await asyncio.gather(event(host,'rank_board'),event(guest,'rank_board'))
            rank_id=first['rank_id']
            assert first['round']==round_number and first['puzzle']==second['puzzle']
            assert first['puzzle']['shape']=='Arrow Legends'
            assert (first['hero'], second['hero'])==(0,1)
            assert rank_id!=old_id
            count=len(first['puzzle']['paths'])
            assert count == 200
            _, blockers=parse_puzzle(first['puzzle'], count)
            initial=next(i for i, hits in enumerate(blockers) if not hits)
            await send(host,'start',level=102,puzzle={'w':1,'h':1,'paths':[]})
            await send(host,'ready',rank_id=rank_id)
            await send(guest,'ready',rank_id=rank_id)
            await asyncio.gather(event(host,'go'),event(guest,'go'))
            # Legacy outcome messages, a stale round, and an out-of-order input are ignored.
            await send(host,'progress',hero=0,alive=[],left=0,lives=99)
            await send(host,'finish',round=round_number,success=True)
            await send(host,'rank_move',rank_id=old_id or 'stale',seq=1,action='arrow',value=initial)
            await send(host,'rank_move',rank_id=rank_id,seq=2,action='arrow',value=initial)
            await send(host,'rank_move',rank_id=rank_id,seq=1,action='skill',value=2)
            state=await event(host,'rank_state',seq=1)
            assert state['left']==count and state['lives']==3 and state['shield']==1
            await send(host,'rank_move',rank_id=rank_id,seq=1,action='arrow',value=initial)
            await send(guest,'rank_move',rank_id=rank_id,seq=1,action='arrow',value=initial)
            ally=await event(guest,'rank_state',seq=1)
            assert ally['left'] < count
            seq=1
            while state['alive']:
                alive=set(state['alive'])
                arrow=next(i for i in sorted(alive) if not alive.intersection(blockers[i]))
                seq+=1
                await asyncio.sleep(.09)
                await send(host,'rank_move',rank_id=rank_id,seq=seq,action='arrow',value=arrow)
                state=await event(host,'rank_state',seq=seq)
            old_id=rank_id
        for ws in (host, guest):
            result=await event(ws,'result')
            assert result['winner']=='host' and result['score']=={'host':1,'guest':0}
    assert post('/mastery202',tokens[0])['xp']=={'0':100}
    assert post('/mastery202',tokens[1])['xp']=={'1':50}
    rank=post('/ranked157', tokens[0])
    assert rank['wins']==1 and rank['rating']>1000 and rank['gems']==25,rank
    assert post('/social',tokens[0])['history'][0]['result']=='Win'
    print('PASS private 1v1 and verified Solo Ranked, invalid messages, actual clear and reward settlement')

async def main():
    tokens = [secrets.token_hex(32) for _ in range(4)]
    players = [post('/account/guest',t)['player_id'] for t in tokens]
    assert post('/account/guest',tokens[0])['player_id']==players[0]
    post('/social', tokens[0],action='nickname',target='Protocol Captain')
    post('/social', tokens[0],action='request',target=players[1])
    post('/social', tokens[1],action='accept',target=players[0])
    post('/party', tokens[0],action='invite',target=players[1])
    incoming = post('/party',tokens[1],action='poll',playing=True)['incoming']
    assert not incoming['presented'] and incoming['name']=='Protocol Captain'
    incoming = post('/party',tokens[1],action='present',target=incoming['id'])['incoming']
    assert incoming['presented'] and incoming['remaining']<=30
    joined = post('/party',tokens[1],action='accept',target=incoming['id'])
    assert {p['id'] for p in joined['members']}==set(players[:2])
    await team_2v2(tokens)
    for difficulty in ('easy','normal','hard','expert'):
        await duo(tokens,difficulty)
    await one_on_one(tokens, players)

asyncio.run(main())
