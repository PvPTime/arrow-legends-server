"""One-time, transactional Founding Tester rewards. No review or opt-in incentive."""
from fastapi import HTTPException
from psycopg.types.json import Jsonb
from marketplace import Item
from ranked import ensure
import auth291

ITEM = 'founding_tester299'
GOLD = 1000
GEMS = 100

def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS arrow_founding299 (
      player_id BIGINT PRIMARY KEY REFERENCES arrow_guest_accounts(player_id) ON DELETE CASCADE,
      granted_at TIMESTAMPTZ NOT NULL DEFAULT now(), actor BIGINT NOT NULL
    )""")
    item=Item(name='Founding Tester',category='Profile frames',description='Permanent exclusive border awarded for genuine HOTEM beta participation.',rarity='Legendary',gold=1,free=False,published=False)
    c.execute('INSERT INTO arrow_market_items187(id,details) VALUES (%s,%s) ON CONFLICT DO NOTHING',(ITEM,Jsonb(item.model_dump(mode='json'))))

def grant(c,player,actor):
    # Lock the same player key as beta registration/withdrawal. The reward
    # ledger remains independent from the deleted or withdrawn application.
    c.execute('SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)',('beta298:'+str(player),))
    existing=c.execute('SELECT granted_at FROM arrow_founding299 WHERE player_id=%s',(player,)).fetchone()
    if existing:return {'granted':False,'granted_at':existing[0].isoformat()}
    row=c.execute('SELECT status FROM arrow_beta298 WHERE player_id=%s FOR UPDATE',(player,)).fetchone()
    if not row or row[0] not in ('approved','invited','installed'):
        raise HTTPException(409,'Approve the application and verify genuine test participation before awarding.')
    identity=auth291.identity(c,player)
    if not identity['linked'] or identity['reviewer']:
        raise HTTPException(409,'Tester must protect their own permanent HOTEM account before receiving rewards.')
    r=c.execute('INSERT INTO arrow_founding299(player_id,actor) VALUES(%s,%s) ON CONFLICT DO NOTHING RETURNING granted_at',(player,actor)).fetchone()
    if not r:
        existing=c.execute('SELECT granted_at FROM arrow_founding299 WHERE player_id=%s',(player,)).fetchone()
        return {'granted':False,'granted_at':existing[0].isoformat()}
    ensure(c,player)
    c.execute('UPDATE arrow_wallet157 SET gold=gold+%s,gems=gems+%s WHERE player=%s',(GOLD,GEMS,player))
    c.execute('INSERT INTO arrow_owned157(player,item) VALUES(%s,%s) ON CONFLICT DO NOTHING',(player,ITEM))
    return {'granted':True,'granted_at':r[0].isoformat()}
