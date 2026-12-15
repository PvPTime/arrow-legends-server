"""Account-backed hero skins. Equipment is independent of profile presets."""
from datetime import datetime, timezone
import os

import psycopg
from fastapi import HTTPException
from pydantic import BaseModel, Field

from marketplace import card
from ranked import ensure

KEY = 'crimson_inferno232'


def load(c, player):
    return {str(hero): item for hero, item in c.execute(
        'SELECT hero,item FROM hotem_hero_skin232 WHERE player=%s', (player,))}


def public(c, player):
    return {str(hero): dict(id=id, media=item.get('animation') or item.get('media'), asset=item.get('asset'))
            for hero,id,details in c.execute("""SELECT e.hero,e.item,m.details FROM hotem_hero_skin232 e
                JOIN arrow_market_items187 m ON m.id=e.item
                JOIN arrow_owned157 o ON o.player=e.player AND o.item=e.item
                WHERE e.player=%s AND e.item<>''""",(player,))
            if (item:=card(id,details,datetime.now(timezone.utc)))['hero']==hero}


class Request(BaseModel):
    token: str = Field(max_length=64)
    hero: int | None = Field(default=None, strict=True, ge=0, le=9)
    item: str = Field(default='', pattern=r'^[a-z0-9_]{0,64}$')
    migrate_local: bool = False


def install(app, lookup):
    @app.post('/skins232')
    def skins(q: Request):
        player = lookup(q.token)
        if not player:
            raise HTTPException(401,'Account required')
        with psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=10) as c:
            if q.hero is None and not q.migrate_local:
                return dict(equipped=load(c,player), appearances=public(c,player))
            ensure(c,player)
            c.execute('SELECT player FROM arrow_wallet157 WHERE player=%s FOR UPDATE',(player,))
            if q.migrate_local and '0' in load(c,player):
                return dict(equipped=load(c,player), appearances=public(c,player))
            hero,id = (0,KEY) if q.migrate_local else (q.hero,q.item)
            if id:
                row=c.execute('SELECT details FROM arrow_market_items187 WHERE id=%s FOR SHARE',(id,)).fetchone()
                item=card(id,row[0],datetime.now(timezone.utc)) if row else None
                if not item or item['slot']!='skin' or item['hero'] != hero:
                    raise HTTPException(400,'Choose a skin for this hero')
                owned=c.execute('SELECT 1 FROM arrow_owned157 WHERE player=%s AND item=%s',(player,id)).fetchone()
                if not owned:
                    if not item['free'] or not item['available']:
                        raise HTTPException(400,'Own this hero skin before equipping it')
                    c.execute('INSERT INTO arrow_owned157 VALUES (%s,%s) ON CONFLICT DO NOTHING',(player,id))
            c.execute("""INSERT INTO hotem_hero_skin232(player,hero,item) VALUES (%s,%s,%s)
                ON CONFLICT (player,hero) DO UPDATE SET item=excluded.item""",(player,hero,id))
            return dict(equipped=load(c,player), appearances=public(c,player))
