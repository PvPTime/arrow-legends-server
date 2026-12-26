import time,os
import eternal259
from marketplace import buy, catalogue, categories259
import psycopg
from fastapi import HTTPException
from pydantic import BaseModel, Field
def season(): return eternal259.PERIOD
def schema(c):
 c.execute('CREATE TABLE IF NOT EXISTS arrow_wallet157 (player BIGINT PRIMARY KEY, gold BIGINT NOT NULL DEFAULT 0, gems BIGINT NOT NULL DEFAULT 0)')
 c.execute('CREATE TABLE IF NOT EXISTS arrow_rank157 (player BIGINT, season INT, rating INT NOT NULL DEFAULT 1000, wins INT NOT NULL DEFAULT 0, losses INT NOT NULL DEFAULT 0, streak INT NOT NULL DEFAULT 0, PRIMARY KEY(player,season))')
 c.execute('CREATE TABLE IF NOT EXISTS arrow_owned157 (player BIGINT, item TEXT, PRIMARY KEY(player,item))')
 c.execute('CREATE TABLE IF NOT EXISTS arrow_rank_events157 (id TEXT PRIMARY KEY)')
def ensure(c,p):
 c.execute('INSERT INTO arrow_wallet157(player) VALUES (%s) ON CONFLICT DO NOTHING',(p,))
 c.execute('INSERT INTO arrow_rank157(player,season) VALUES (%s,%s) ON CONFLICT DO NOTHING',(p,season()))
def award(c,room,winner):
 if not room.get('auto') or room.get('unranked_replay') or not room.get('rank_verified'):return
 a,b=map(int,room['players'])
 if a == b or c.execute('SELECT count(*) FROM arrow_guest_accounts WHERE player_id IN (%s,%s) AND (google_sub IS NOT NULL OR EXISTS(SELECT 1 FROM arrow_hotem_auth291 h WHERE h.player_id=arrow_guest_accounts.player_id AND NOT h.disabled))',(a,b)).fetchone()[0] != 2:return
 # Keep repeat pairings playable and limit their ability to generate Gems.
 pair=sorted((a,b))
 c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,187))', (f'{pair[0]}:{pair[1]}',))
 recent=c.execute('''
  SELECT count(*) FROM arrow_matches m JOIN arrow_rank_events157 e ON e.id=m.id
  WHERE m.id<>%s AND m.played>now()-interval '24 hours'
    AND ((m.host=%s AND m.guest=%s) OR (m.host=%s AND m.guest=%s))
 ''',(room['match_id'],a,b,b,a)).fetchone()[0]
 if recent>=5:return
 eligible=(not room.get('abandoned') and not room.get('rank_forfeit')
           and room.get('score',{}).get(winner)==1 and winner in room.get('rank_cleared',())
           and room.get('rank_participated')=={'host','guest'})
 # Only server-simulated, completed human rounds count, including a last-life loss.
 if (room.get('analytics') and winner in ('host','guest') and not room.get('abandoned')
     and not room.get('rank_forfeit') and room.get('rank_participated')=={'host','guest'}
     and room.get('score',{}).get(winner)==1):
  import mastery202
  for role,p in zip(('host','guest'),(a,b)):
   mastery202.award(c,'Solo',room['match_id'],p,room['heroes'][role],role==winner)
 quitter=room.get('abandoned')
 penalize=quitter in ('host','guest') and room.get('rank_participated')=={'host','guest'}
 if not eligible and not penalize:return
 if not c.execute('INSERT INTO arrow_rank_events157 VALUES (%s) ON CONFLICT DO NOTHING RETURNING id',(room['match_id'],)).fetchone():return
 if penalize:
  # Penalize a quitter only. A disconnect or ready timeout cannot farm wins or Gems.
  player=a if quitter=='host' else b
  ensure(c,player)
  c.execute('UPDATE arrow_rank157 SET rating=greatest(0,rating-16),losses=losses+1,streak=0 WHERE player=%s AND season=%s',(player,season()))
  return
 s=season()
 for p in sorted([a,b]):ensure(c,p)
 rows={p:c.execute('SELECT rating,wins,losses,streak FROM arrow_rank157 WHERE player=%s AND season=%s FOR UPDATE',(p,s)).fetchone() for p in sorted([a,b])}
 changes={}
 for p,q,role in [(a,b,'host'),(b,a,'guest')]:
  r,w,l,st=rows[p]; won=winner==role; st=st+1 if won else 0
  gems=25 if won else 2
  gems+={3:10,5:25,10:75}.get(st,0)
  expected=1/(1+10**(max(-4000,min(4000,rows[q][0]-r))/400)); delta=round((48 if w+l<10 else 32)*(int(won)-expected))
  c.execute('UPDATE arrow_rank157 SET rating=%s,wins=wins+%s,losses=losses+%s,streak=%s WHERE player=%s AND season=%s',(max(0,r+delta),int(won),int(not won),st,p,s))
  changes[role]=max(0,r+delta)-r
  eternal259.completed(c,p,'Solo',room['heroes'][role],won)
  if eligible and gems:
   c.execute('UPDATE arrow_wallet157 SET gems=gems+%s WHERE player=%s',(gems,p))
 return changes
class Request(BaseModel):
 token:str=Field(max_length=64)
 action:str=Field(default='status',pattern='^(status|buy|catalogue)$')
 item:str=Field(default='',max_length=64)
 currency:str=Field(default='',max_length=4)
 expected_price:int|None=Field(default=None,strict=True,ge=0,le=10000000)
def install(app,lookup):
 @app.post('/ranked157')
 def endpoint(body:Request):
  p=lookup(body.token)
  if not p:raise HTTPException(401,'Account required')
  with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as c:
   ensure(c,p)
   if body.action=='buy':
    if body.expected_price is None:raise HTTPException(400,'Refresh the game to confirm the current price')
    buy(c,p,body.item,body.currency,body.expected_price)
   if body.action!='status':
    gold,gems=c.execute('SELECT gold,gems FROM arrow_wallet157 WHERE player=%s',(p,)).fetchone()
    return dict(gold=gold,gems=gems,items=catalogue(c,p),categories=categories259(c))
   gold,gems=c.execute('SELECT gold,gems FROM arrow_wallet157 WHERE player=%s',(p,)).fetchone(); r,w,l,st=c.execute('SELECT rating,wins,losses,streak FROM arrow_rank157 WHERE player=%s AND season=%s',(p,season())).fetchone()
   return dict(gold=gold,gems=gems,rating=r,wins=w,losses=l,streak=st,season=season(),owned=[x[0] for x in c.execute('SELECT item FROM arrow_owned157 WHERE player=%s',(p,))],leaderboard=[dict(player=str(x[0]),rating=x[1]) for x in eternal259.standings(c,p,'Solo')['rows']])
