"""Account-backed cosmetics and rewards derived from the match ledger."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
import psycopg
from psycopg.types.json import Jsonb

from ranked import CATALOG, ensure, schema, season

ITEMS = {
    'arrow': ('golden_arrow', 'frozen_arrow'),
    'trail': ('lightning_trail',),
    'frame': ('royal_frame',),
    'skin': ('inferno_phoenix', 'dark_anubis', 'eternal_skin'),
    'victory': ('victory_animation',),
    'environment': ('frost_hall', 'ember_hall'),
    'music': ('royal_dawn', 'royal_twilight'),
}
FOUNDATION = {'frost_hall': 250, 'ember_hall': 400, 'royal_dawn': 200, 'royal_twilight': 350}
CATALOG.update(FOUNDATION)
MIGRATION = Path(__file__).with_name('migrations') / '182_royal.sql'


class Settings(BaseModel):
    model_config = ConfigDict(extra='forbid')
    hero: int = Field(default=5, ge=0, le=9, strict=True)
    public: bool = False
    graphics: str = Field(default='high', pattern='^(high|low)$')
    equipped: dict[str, str] = Field(default_factory=dict, max_length=7)
    presets: list[dict[str, str]] = Field(default_factory=lambda: [{} for _ in range(5)], min_length=5, max_length=5)


class Request(BaseModel):
    token: str = Field(max_length=64)
    action: str = Field(default='status', pattern='^(status|save|claim|profile)$')
    revision: int = Field(default=0, ge=0)
    settings: Settings = Field(default_factory=Settings)
    target: int = Field(default=0, ge=0, le=9223372036854775807)
    reward: str = Field(default='', max_length=60)


def migrate(connection):
    connection.execute(MIGRATION.read_text())


def progress(connection, player, owned, now):
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week = day - timedelta(days=day.weekday())
    played, wins, daily, weekly = connection.execute("""
        SELECT count(*), count(*) FILTER (WHERE won),
               count(*) FILTER (WHERE won AND played >= %s),
               count(*) FILTER (WHERE won AND played >= %s)
        FROM (
            SELECT played, winner = 'host' AS won FROM arrow_matches WHERE host = %s
            UNION ALL
            SELECT played, winner = 'guest' AS won FROM arrow_matches WHERE guest = %s
        ) AS history
    """, (day, week, player, player)).fetchone()
    xp = 20 * played + 30 * wins
    objectives = [
        dict(id='first_win', name='First victory', type='Achievement', count=wins, target=1, gold=75),
        dict(id='veteran', name='Arena veteran', type='Achievement', count=played, target=25, gold=250),
        dict(id=f'daily-{day.date()}', name='Win an online duel', type='Daily · UTC', count=daily, target=1, gold=50),
        dict(id=f'weekly-{week.date()}', name='Win five online duels', type='Weekly · UTC', count=weekly, target=5, gold=200),
        dict(id='collection_5', name='Own five Royal cosmetics', type='Collection', count=len(owned), target=5, gold=300),
        dict(id='collection_complete', name='Complete the Royal collection', type='Collection', count=len(owned), target=len(CATALOG), gold=1000),
    ]
    return dict(xp=xp, level=1 + xp // 250, wins=wins, played=played, objectives=objectives)


def validate_equipment(loadout, owned):
    for slot, item in loadout.items():
        if item not in ITEMS.get(slot, ()) or item not in owned:
            raise HTTPException(400, 'Equip an owned cosmetic in its matching slot')


def install(app, lookup, create_social_tables, is_blocked):
    @app.post('/royal182')
    def endpoint(body: Request):
        player = lookup(body.token)
        if not player:
            raise HTTPException(401, 'Account required')
        with psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=10) as connection:
            create_social_tables(connection)
            schema(connection)
            migrate(connection)
            target = body.target if body.action == 'profile' else int(player)
            if body.action == 'profile':
                row = connection.execute('SELECT settings FROM arrow_royal182 WHERE player=%s', (target,)).fetchone()
                if not row or not row[0].get('public') or is_blocked(connection, player, target):
                    raise HTTPException(404, 'Public profile unavailable')
                settings = Settings.model_validate(row[0])
                name = connection.execute('SELECT nickname FROM arrow_nicknames WHERE player=%s', (target,)).fetchone()
                stats = progress(connection, target, (), datetime.now(timezone.utc))
                rank = connection.execute('SELECT rating FROM arrow_rank157 WHERE player=%s AND season=%s', (target, season())).fetchone()
                return dict(player=str(target), name=name[0] if name else f'Player #{target}', hero=settings.hero,
                            equipped=settings.equipped, level=stats['level'], wins=stats['wins'], rating=rank[0] if rank else 1000)

            ensure(connection, player)
            connection.execute('INSERT INTO arrow_royal182(player) VALUES (%s) ON CONFLICT DO NOTHING', (player,))
            revision, stored, claims = connection.execute(
                'SELECT revision, settings, claims FROM arrow_royal182 WHERE player=%s FOR UPDATE', (player,)
            ).fetchone()
            settings = Settings.model_validate(stored)
            owned = {item for item, in connection.execute('SELECT item FROM arrow_owned157 WHERE player=%s', (player,))}
            stats = progress(connection, player, owned.intersection(CATALOG), datetime.now(timezone.utc))
            if body.action == 'save':
                if revision != body.revision:
                    raise HTTPException(409, 'Settings changed on another device. Reapply your edit.')
                for loadout in [body.settings.equipped, *body.settings.presets]:
                    validate_equipment(loadout, owned)
                settings = body.settings
                revision += 1
                connection.execute('UPDATE arrow_royal182 SET revision=%s, settings=%s WHERE player=%s',
                                   (revision, Jsonb(settings.model_dump()), player))
            if body.action == 'claim' and body.reward not in claims:
                reward = next((item for item in stats['objectives'] if item['id'] == body.reward), None)
                if not reward or reward['count'] < reward['target']:
                    raise HTTPException(400, 'Reward is unavailable')
                claims.append(body.reward)
                connection.execute('UPDATE arrow_royal182 SET claims=%s WHERE player=%s', (claims, player))
                connection.execute('UPDATE arrow_wallet157 SET gold=gold+%s WHERE player=%s', (reward['gold'], player))
            gold, gems = connection.execute('SELECT gold,gems FROM arrow_wallet157 WHERE player=%s', (player,)).fetchone()
            for objective in stats['objectives']:
                objective['claimed'] = objective['id'] in claims
            return dict(player=str(player), revision=revision, settings=settings.model_dump(),
                        owned=sorted(owned), gold=gold, gems=gems, **stats)
