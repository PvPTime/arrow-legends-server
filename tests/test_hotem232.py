"""V232 marketplace integration tests against disposable PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import os
import secrets
import unittest

from fastapi.testclient import TestClient
import psycopg
from psycopg.types.json import Jsonb

from main import app
from marketplace import Item, migrate

@unittest.skipUnless(os.getenv('DATABASE_URL'),'Disposable database required')
class Hotem232(unittest.TestCase):
    def test_free_defaults_and_account_sync(self):
        with TestClient(app) as c:
            token=secrets.token_hex(32)
            player=c.post('/account/guest',json={'token':token}).json()['player_id']
            def skin(**kwargs): return c.post('/skins232',json=dict(token=token,**kwargs))
            assert skin().json()['equipped']=={}
            assert skin(hero=1,item='crimson_inferno232').status_code==400
            assert skin(hero=0,item='crimson_inferno232').json()['appearances']['0']['id']=='crimson_inferno232'
            assert skin().json()['equipped']['0']=='crimson_inferno232'
            with psycopg.connect(os.environ['DATABASE_URL']) as db:
                assert db.execute('SELECT count(*) FROM arrow_owned157 WHERE player=%s AND item=%s',(player,'crimson_inferno232')).fetchone()==(1,)
            assert skin(hero=0,item='').json()['appearances']=={}
            assert skin(migrate_local=True).json()['equipped']['0']==''
            assert c.get('/admin/api/items').status_code in (401,403)

    def test_extend_category_and_concurrent_purchase(self):
        with TestClient(app) as c:
            token=secrets.token_hex(32)
            player=c.post('/account/guest',json={'token':token}).json()['player_id']
            item='test_'+secrets.token_hex(8)
            category='Arena accents'
            detail=Item(name='Test scenery',category=category,category_slot='environment',gold=25,gems=5,published=True).model_dump(mode='json')
            with psycopg.connect(os.environ['DATABASE_URL']) as db:
                migrate(db);migrate(db)
                db.execute('INSERT INTO arrow_market_items187(id,details) VALUES (%s,%s)',(item,Jsonb(detail)))
            def market(**kw):return c.post('/ranked157',json=dict(token=token,**kw))
            cat=market(action='catalogue').json()
            assert any(i['category']==category for i in cat['items'])
            assert market(action='buy',item=item,currency='gold',expected_price=25).status_code==400
            with psycopg.connect(os.environ['DATABASE_URL']) as db:
                db.execute('UPDATE arrow_wallet157 SET gold=50 WHERE player=%s',(player,))
            with ThreadPoolExecutor(4) as pool:
                res=list(pool.map(lambda _:market(action='buy',item=item,currency='gold',expected_price=25),range(4)))
            assert sorted(r.status_code for r in res)==[200,409,409,409]
            with psycopg.connect(os.environ['DATABASE_URL']) as db:
                db.execute("UPDATE arrow_market_items187 SET details=jsonb_set(details,'{retired}','true') WHERE id=%s",(item,))
            cat=market(action='catalogue').json()
            assert cat['gold']==25
            assert any(x['id']==item and x['owned'] and not x['available'] for x in cat['items'])

    def test_paid_skin_and_retirement(self):
        with TestClient(app) as c:
            token=secrets.token_hex(32)
            player=c.post('/account/guest',json={'token':token}).json()['player_id']
            id='test_'+secrets.token_hex(8)
            item=Item(name='Test Anubis',category='Hero skins',hero=3,gold=20,gems=5,published=True)
            c.post('/ranked157',json={'token':token,'action':'catalogue'}).raise_for_status()
            with psycopg.connect(os.environ['DATABASE_URL']) as db:
                db.execute('INSERT INTO arrow_market_items187(id,details) VALUES (%s,%s)',(id,Jsonb(item.model_dump(mode='json'))))
                db.execute('UPDATE arrow_wallet157 SET gems=8 WHERE player=%s',(player,))
            def equip(**kw):
                return c.post('/skins232',json=dict(token=token,**kw))
            assert equip(hero=3,item=id).status_code==400
            assert c.post('/ranked157',json=dict(token=token,action='buy',item=id,currency='gems',expected_price=5)).json()['gems']==3
            assert equip(hero=0,item=id).status_code==400
            assert equip(hero=3,item=id).json()['equipped']=={'3':id}
            assert equip(hero=0,item='crimson_inferno232').json()['equipped']=={'0':'crimson_inferno232','3':id}
            with psycopg.connect(os.environ['DATABASE_URL']) as db:
                db.execute("UPDATE arrow_market_items187 SET details=jsonb_set(details,'{retired}','true') WHERE id=%s",(id,))
            assert equip(hero=3).json()['equipped']['3']==''
            assert equip(hero=3,item=id).json()['appearances']['3']['id']==id
