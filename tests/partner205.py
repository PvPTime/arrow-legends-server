"""Run from server root with PYTHONPATH=. python tests/partner205.py"""
import asyncio,random
from unittest.mock import patch
from time import monotonic
from coop203 import Party

class Capture:
 async def send_json(self,msg):self.msg=msg

async def run():
 random.seed(205)
 for j,kind in enumerate(('new','story','legends')):
  for d,(diff,xp) in enumerate(zip(('normal','hard','expert'),(6500,27500,63000))):
   k=j*3+d
   config=dict(kind=kind,difficulty=diff,bots=[(k+1)%10,(k+2)%10],solo=True)
   for invalid in [None,-1,10,True,'0']:
    try:Party('x',dict(config,ally=invalid))
    except ValueError:continue
    raise AssertionError('invalid hero accepted')
   r=Party('x',dict(config,ally=k))
   r.people=['1']
   r.heroes={'1':2}
   cap=Capture()
   r.sockets={'1':cap}
   await r.setup()
   rid=r.rid
   await r.handle('1',dict(type='ready',rank_id=rid))
   states=cap.msg['states']
   assert cap.msg['playing'] and [x['ai'] for x in states]==[False,True,True,True]
   assert [x['hero'] for x in states]==[2,k,*config['bots']]
   assert [x['xp'] for x in states]==[50,xp,xp,xp]
   assert len({tuple(x['alive']) for x in states})==1
   for i in (1,2,3):await r.step(i)
   assert [b.sequence for b in r.boards]==[0,1,1,1]
   for seq,skill in enumerate([1,3],1):
    await r.handle('1',dict(type='rank_move',rank_id=rid,seq=seq,action='skill',value=skill))
    assert r.boards[0].used[skill]
   # Continue to a real result with virtual elapsed time.
   for step in range(500):
    if r.phase=='end':break
    for i in range(4):
     if r.phase!='play':break
     b=r.boards[i]
     if b.recover_until:
      b.recover_until=monotonic()-1
      b.recovery_tick(monotonic())
     if not b.alive or not b.lives:continue
     b.last_input-=3
     if i:await r.step(i)
     else:await r.move(0,dict(action='arrow',seq=b.sequence+1,value=next(iter(b.safe(1e12) or b.alive))))
   assert r.phase=='end' and r.result['rated']==False
   await r.handle('1',dict(type='rematch',rank_id=rid))
   assert r.rid!=rid and r.phase=='ready' and r.boards[1].hero==k
   await r.handle('1',dict(type='ready',rank_id=rid))
   assert r.phase=='ready'
   print('PASS',kind,diff,'three bots, skill, ultimate, finish, rematch, stale ready rejected')

with patch('mastery202.read',return_value=[dict(name='Test',xp={2:50})]):
 asyncio.run(run())
