import math,time,os
import psycopg
from fastapi import HTTPException
from pydantic import BaseModel
CATALOG={'golden_arrow':300,'frozen_arrow':500,'royal_frame':700,'lightning_trail':1000,'inferno_phoenix':2000,'dark_anubis':3000,'victory_animation':4000,'eternal_skin':10000}
def season(): return int(time.time()//(60*86400))
def schema(c):
 c.execute('CREATE TABLE IF NOT EXISTS arrow_wallet157 (player BIGINT PRIMARY KEY, gold BIGINT NOT NULL DEFAULT 0, gems BIGINT NOT NULL DEFAULT 0)')
 c.execute('CREATE TABLE IF NOT EXISTS arrow_rank157 (player BIGINT, season INT, rating INT NOT NULL DEFAULT 1000, wins INT NOT NULL DEFAULT 0, losses INT NOT NULL DEFAULT 0, streak INT NOT NULL DEFAULT 0, PRIMARY KEY(player,season))')
 c.execute('CREATE TABLE IF NOT EXISTS arrow_owned157 (player BIGINT, item TEXT, PRIMARY KEY(player,item))')
 c.execute('CREATE TABLE IF NOT EXISTS arrow_rank_events157 (id TEXT PRIMARY KEY)')
def ensure(c,p):
 c.execute('INSERT INTO arrow_wallet157(player) VALUES (%s) ON CONFLICT DO NOTHING',(p,))
 c.execute('INSERT INTO arrow_rank157(player,season,rating) VALUES (%s,%s,COALESCE((SELECT (rating+1000)/2 FROM arrow_rank157 WHERE player=%s AND season<%s ORDER BY season DESC LIMIT 1),1000)) ON CONFLICT DO NOTHING',(p,season(),p,season()))
def award(c,room,winner):
 if not room.get('auto') or room.get('unranked_replay'):return
 schema(c)
 if not c.execute('INSERT INTO arrow_rank_events157 VALUES (%s) ON CONFLICT DO NOTHING RETURNING id',(room['match_id'],)).fetchone():return
 a,b=map(int,room['players']); s=season()
 for p in sorted([a,b]):ensure(c,p)
 rows={p:c.execute('SELECT rating,wins,losses,streak FROM arrow_rank157 WHERE player=%s AND season=%s FOR UPDATE',(p,s)).fetchone() for p in sorted([a,b])}
 for p,q,role in [(a,b,'host'),(b,a,'guest')]:
  r,w,l,st=rows[p]; won=winner==role; abandoned=room.get('abandoned')==role; score=room.get('score',{}); other='guest' if role=='host' else 'host'; st=st+1 if won else 0
  gems=(25 if score.get(other,0)==0 else 20) if won else (5 if score.get(role,0)==1 else 2)
  if abandoned or winner=='both_loss':gems=0
  gems+={3:10,5:25,10:75}.get(st,0)
  expected=1/(1+10**(max(-4000,min(4000,rows[q][0]-r))/400)); delta=round((48 if w+l<10 else 32)*(int(won)-expected))
  c.execute('UPDATE arrow_rank157 SET rating=%s,wins=wins+%s,losses=losses+%s,streak=%s WHERE player=%s AND season=%s',(max(0,r+delta),int(won),int(not won),st,p,s))
  c.execute('UPDATE arrow_wallet157 SET gems=gems+%s WHERE player=%s',(gems,p))
class Request(BaseModel):
 token:str
 action:str='status'
 item:str=''
 currency:str=''
def install(app,lookup):
 @app.post('/ranked157')
 def endpoint(body:Request):
  p=lookup(body.token)
  if not p:raise HTTPException(401,'Account required')
  with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10) as c:
   schema(c);ensure(c,p)
   if body.action=='buy':
    if body.item not in CATALOG or body.currency not in ('gold','gems'):raise HTTPException(400,'Invalid item')
    c.execute('SELECT player FROM arrow_wallet157 WHERE player=%s FOR UPDATE',(p,))
    if c.execute('SELECT 1 FROM arrow_owned157 WHERE player=%s AND item=%s',(p,body.item)).fetchone():raise HTTPException(409,'Already owned')
    price=CATALOG[body.item]*(5 if body.currency=='gems' else 1); col=body.currency
    if not c.execute(f'UPDATE arrow_wallet157 SET {col}={col}-%s WHERE player=%s AND {col}>=%s RETURNING player',(price,p,price)).fetchone():raise HTTPException(400,'Insufficient balance')
    c.execute('INSERT INTO arrow_owned157 VALUES (%s,%s)',(p,body.item))
   gold,gems=c.execute('SELECT gold,gems FROM arrow_wallet157 WHERE player=%s',(p,)).fetchone(); r,w,l,st=c.execute('SELECT rating,wins,losses,streak FROM arrow_rank157 WHERE player=%s AND season=%s',(p,season())).fetchone()
   return dict(gold=gold,gems=gems,rating=r,wins=w,losses=l,streak=st,season=season(),owned=[x[0] for x in c.execute('SELECT item FROM arrow_owned157 WHERE player=%s',(p,))],leaderboard=[dict(player=str(x[0]),rating=x[1]) for x in c.execute('SELECT player,rating FROM arrow_rank157 WHERE season=%s AND wins+losses>=10 ORDER BY rating DESC,player LIMIT 100',(season(),))])
