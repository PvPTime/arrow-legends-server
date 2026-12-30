"""Persistent catalogue and transactional purchases for both Marketplace clients."""
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from psycopg.types.json import Jsonb

SLOTS = {
    'Hero skins': 'skin', 'Profile backgrounds': 'profile_background', 'Profile pictures': 'picture', 'Profile frames': 'frame',
    'Menu backgrounds': 'menu', 'Battle backgrounds': 'environment', 'Animated backgrounds': 'menu',
    'Music and soundtracks': 'music', 'Arrow skins': 'arrow', 'Arrow release effects': 'trail',
    'Recovery Designs': 'recovery', 'Victory animations': 'victory', 'Titles': 'title', 'Seasonal cosmetics': 'seasonal',
}
LEGACY = (
    ('golden_arrow', 'Golden Arrow', 'Arrow skins', 300, 'shop/golden_arrow.svg'),
    ('frozen_arrow', 'Frozen Arrow', 'Arrow skins', 500, 'shop/frozen_arrow.svg'),
    ('royal_frame', 'Royal Frame', 'Profile frames', 700, 'shop/royal_frame.svg'),
    ('lightning_trail', 'Lightning Trail', 'Arrow release effects', 1000, 'abilities/volt-4.png'),
    ('inferno_phoenix', 'Inferno Phoenix', 'Hero skins', 2000, 'heroes/phoenix.png'),
    ('dark_anubis', 'Dark Anubis', 'Hero skins', 3000, 'heroes/anubis.png'),
    ('victory_animation', 'Victory Animation', 'Victory animations', 4000, 'abilities/phoenix-4.png'),
    ('eternal_skin', 'Eternal Legend Skin', 'Hero skins', 10000, 'heroes/seraphina.png'),
    ('frost_hall', 'Frost Hall', 'Battle backgrounds', 250, None),
    ('ember_hall', 'Ember Hall', 'Battle backgrounds', 400, None),
    ('royal_dawn', 'Royal Dawn', 'Music and soundtracks', 200, None),
    ('royal_twilight', 'Royal Twilight', 'Music and soundtracks', 350, None),
)


# Default portraits are built into the game, never marketplace purchases.
# Three old seed listings reuse those exact portraits. Keep their rows and
# ownership history, but hide/protect them unless a real custom skin was uploaded.
HERO_NAMES281 = ('Phoenix', 'Glacius', 'Volt', 'Anubis', 'Sylvara', 'Nova',
                 'Phantom', 'Chronos', 'Titan', 'Seraphina')
DEFAULT_SKIN_IDS281 = frozenset(
    id for id, _, category, _, asset in LEGACY
    if category == 'Hero skins' and asset and asset.startswith('heroes/')
)

def is_default_skin281(id, details):
    # An empty ID is the built-in free skin selector; it is never a market row.
    # Display artwork alone does not change the equipped portrait.
    return id == '' or (id in DEFAULT_SKIN_IDS281
                        and not details.get('media') and not details.get('animation'))

def heroes281():
    return [{'id': i, 'name': name} for i, name in enumerate(HERO_NAMES281)]

# These IDs are reserved permanent cosmetic rewards, never sale listings.
MASTERY_NAMES282 = (
    'Infernal Rebirth', 'Absolute Zero', 'Living Storm', 'Judgement of Eternity',
    'Eternal Bloom', 'Quantum Overdrive', 'Beyond the Veil', 'Time Sovereign',
    'Worldbreaker', 'Divine Ascension',
)
MASTERY_EFFECTS282 = (
    'Flame wings and rising embers', 'Growing and shattering ice crystals',
    'Chained lightning', 'Orbiting sacred symbols and swinging scales',
    'Growing vines and blooming roses', 'Rotating holographic scanners',
    'Orbiting spectral spirits', 'Moving clockwork and time waves',
    'Floating rocks and impact shockwaves', 'Unfolding celestial wings and halo',
)
MASTERY_ITEMS282 = {f'mastery282_{i}': i for i in range(len(HERO_NAMES281))}

def is_founding_reward299(id):
    return id == "founding_tester299"

def is_mastery_reward282(id):
    return id in MASTERY_ITEMS282

def mastery_asset282(hero):
    return f'mastery282/{HERO_NAMES281[hero].lower()}.webp'

def migrate_mastery_rewards282(c):
    """Seed rewards, grant existing qualifying accounts, and grant future
    rewards atomically with verified hero XP changes. Never remove ownership."""
    from prestige203 import hero_threshold
    threshold = int(hero_threshold(30))
    if threshold <= 0:
        raise RuntimeError('Invalid hero mastery threshold')
    c.execute('SELECT pg_advisory_xact_lock(282001)')
    # Store as an unpublished normal frame row for existing equipment joins.
    # Only the server-managed reward code can issue these IDs.
    for id, hero in MASTERY_ITEMS282.items():
        item = Item(name=MASTERY_NAMES282[hero], category='Profile frames',
                    hero=hero, description=f'{HERO_NAMES281[hero]} · Level 30 mastery reward · {MASTERY_EFFECTS282[hero]}',
                    gold=1, free=False, rarity='Legendary', published=False)
        c.execute('INSERT INTO arrow_market_items187(id,details) VALUES (%s,%s) ON CONFLICT DO NOTHING',
                  (id, Jsonb(item.model_dump(mode='json'))))
    # XP is server-owned; neither browser practice levels nor account XP qualify.
    # The threshold comes from the same curve as abilities and hero levels.
    # Inline only a validated integer from our own code into the SQL function.
    c.execute(f"""
        CREATE OR REPLACE FUNCTION arrow_grant_mastery282() RETURNS trigger AS $mastery$
        BEGIN
            IF NEW.hero BETWEEN 0 AND 9 AND NEW.xp >= {threshold} THEN
                INSERT INTO arrow_owned157(player,item)
                VALUES (NEW.player,'mastery282_' || NEW.hero::text)
                ON CONFLICT DO NOTHING;
            END IF;
            RETURN NEW;
        END;
        $mastery$ LANGUAGE plpgsql;
    """)
    c.execute('DROP TRIGGER IF EXISTS arrow_mastery_reward282 ON arrow_xp202')
    c.execute("""CREATE TRIGGER arrow_mastery_reward282
        AFTER INSERT OR UPDATE OF xp ON arrow_xp202
        FOR EACH ROW EXECUTE FUNCTION arrow_grant_mastery282()""")
    c.execute("""INSERT INTO arrow_owned157(player,item)
        SELECT player,'mastery282_' || hero::text FROM arrow_xp202
        WHERE hero BETWEEN 0 AND 9 AND xp >= %s ON CONFLICT DO NOTHING""", (threshold,))

def mastery_reward_status282(c, player, owned):
    from prestige203 import hero_threshold
    threshold = int(hero_threshold(30))
    xp = dict(c.execute('SELECT hero,xp FROM arrow_xp202 WHERE player=%s', (player,)))
    return [dict(id=id, hero=hero, hero_name=HERO_NAMES281[hero], name=MASTERY_NAMES282[hero],
                 effect=MASTERY_EFFECTS282[hero], asset=mastery_asset282(hero), slot='frame',
                 rarity='Ascended', level=30, xp=xp.get(hero,0), target_xp=threshold,
                 owned=id in owned) for id,hero in MASTERY_ITEMS282.items()]


class Item(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default='', max_length=2000)
    category: str = Field(min_length=1, max_length=64)
    category_slot: str | None = None
    hero: int | None = Field(default=None, ge=0, le=len(HERO_NAMES281)-1, strict=True)
    animation: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    free: bool = False
    rarity: Literal['Common', 'Rare', 'Epic', 'Legendary'] = 'Common'
    artwork: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    media: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    gold: int = Field(strict=True, ge=1, le=10000000)
    gems: int | None = Field(default=None, strict=True, ge=1, le=10000000)
    featured: bool = False
    published: bool = False
    retired: bool = False
    release: AwareDatetime | None = None
    expires: AwareDatetime | None = None
    discount: int = Field(default=0, strict=True, ge=0, le=99)
    discount_start: AwareDatetime | None = None
    discount_end: AwareDatetime | None = None

    @model_validator(mode='after')
    def validate_schedule(self):
        if self.category not in SLOTS and self.category_slot not in set(SLOTS.values())-{'title'}:
            raise ValueError('Unknown category')
        if self.release and self.expires and self.release >= self.expires:
            raise ValueError('Expiration must follow release')
        if self.discount and (not self.discount_start or not self.discount_end or self.discount_start >= self.discount_end):
            raise ValueError('A discount requires a valid start and end')
        return self


MIGRATION = Path(__file__).with_name('migrations') / '187_marketplace.sql'


SKINS262 = {'glacius262': (1, 'Glacius', 'Aurora Sovereign', 'Pearl armour and gilded horns catch the northern lights.'), 'volt262': (2, 'Volt', 'Solar Tempest', 'Golden lightning arcs across a crown of storm-forged metal.'), 'anubis262': (3, 'Anubis', 'Emerald Pharaoh', 'Malachite and gold guard the passage to the underworld.'), 'sylvara262': (4, 'Sylvara', 'Queen of Thorns', 'A living crown of crimson blooms and golden briars.'), 'nova262': (5, 'Nova', 'Prism Protocol', 'Holographic pink wings illuminate a black chrome headset.'), 'phantom262': (6, 'Phantom', 'Moonveil', 'A silver crescent mask beneath a moonlit hood.'), 'chronos262': (7, 'Chronos', 'Sapphire Meridian', 'A sapphire astrolabe marks the turning of the ages.'), 'titan262': (8, 'Titan', 'Amethyst Colossus', 'Violet crystal veins split a mountain of stone and gold.'), 'seraphina262': (9, 'Seraphina', 'Eclipse Ascendant', 'Dark wings and a ruby diadem beneath a burning eclipse.')}

def migrate(c):
    c.execute('SELECT pg_advisory_xact_lock(187001)')
    c.execute(MIGRATION.read_text())
    c.execute(MIGRATION.with_name('232_hero_skins.sql').read_text())
    phoenix = Item(name='Crimson Inferno', description='Animated Phoenix head movement and matching crimson ability effects.',
                   category='Hero skins', hero=0, free=True, rarity='Legendary', gold=1, published=True, featured=True)
    c.execute('INSERT INTO arrow_market_items187(id,details) VALUES (%s,%s) ON CONFLICT DO NOTHING',
              ('crimson_inferno232', Jsonb(phoenix.model_dump(mode='json'))))
    for key, (hero, character, name, description) in SKINS262.items():
        skin = Item(name=name, description=character+' · '+description, category='Hero skins',
                    hero=hero, free=True, rarity='Legendary', gold=1, published=True, featured=True)
        c.execute('INSERT INTO arrow_market_items187(id,details) VALUES (%s,%s) ON CONFLICT DO NOTHING',
                  (key, Jsonb(skin.model_dump(mode='json'))))
    for i,name in enumerate(('Royal Crown','Phoenix Flame','Frost Sovereign','Galaxy Core','Emerald Serpent','World Tree','Celestial Wings','Dragon Fury','Ocean Lord','Chronos Frame','Arcane Sigil','Eternal Ankh')):
        border = Item(name=name, category='Profile frames', rarity='Common', free=True, gold=1, published=True)
        c.execute('INSERT INTO arrow_market_items187(id,details) VALUES (%s,%s) ON CONFLICT DO NOTHING',
                  (f'border266_{i}', Jsonb(border.model_dump(mode='json'))))
    for id, name, category, gold, _ in LEGACY:
        details = Item(name=name, category=category, gold=gold, gems=gold * 5, published=True, featured=True)
        c.execute('INSERT INTO arrow_market_items187(id,details) VALUES (%s,%s) ON CONFLICT DO NOTHING',
                  (id, Jsonb(details.model_dump(mode='json'))))

    c.execute("""CREATE TABLE IF NOT EXISTS arrow_market_categories259 (
      name text PRIMARY KEY, slot text NOT NULL, enabled boolean NOT NULL DEFAULT true,
      sort_order int NOT NULL DEFAULT 0, icon text NOT NULL DEFAULT '◆', description text NOT NULL DEFAULT '');
      CREATE TABLE IF NOT EXISTS arrow_market_setup259 (id int PRIMARY KEY)""")
    if c.execute('INSERT INTO arrow_market_setup259 VALUES(1) ON CONFLICT DO NOTHING RETURNING id').fetchone():
        for i,(name,slot) in enumerate(SLOTS.items()):
            if slot!='title':
                c.execute('INSERT INTO arrow_market_categories259(name,slot,sort_order) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING',(name,slot,i))
        for (details,) in c.execute('SELECT details FROM arrow_market_items187'):
            item=Item.model_validate(details)
            if slot_of(item)!='title':
                c.execute('INSERT INTO arrow_market_categories259(name,slot,sort_order) VALUES(%s,%s,100) ON CONFLICT DO NOTHING',(item.category,slot_of(item)))

def categories259(c):
    return [dict(zip(('name','slot','enabled','order','icon','description'),r)) for r in c.execute(
        'SELECT name,slot,enabled,sort_order,icon,description FROM arrow_market_categories259 ORDER BY sort_order,name')]

def visible259(c,name):
    return bool(c.execute('SELECT enabled FROM arrow_market_categories259 WHERE name=%s',(name,)).fetchone() == (True,))


def slot_of(item):
    return SLOTS.get(item.category, item.category_slot)


def card(id, details, now):
    item = Item.model_validate(details)
    available = not item.retired and item.published and (not item.release or item.release <= now) and (not item.expires or now < item.expires)
    discount = item.discount if item.discount and item.discount_start <= now < item.discount_end else 0
    result = item.model_dump(mode='json')
    default_skin = is_default_skin281(id, details)
    result.update(id=id, slot=slot_of(item), default_skin=default_skin, available=available and not default_skin,
                  asset=next((row[4] for row in LEGACY if row[0] == id), None),
                  gold_now=None if item.free else max(1, (item.gold * (100 - discount) + 99) // 100),
                  gems_now=max(1, (item.gems * (100 - discount) + 99) // 100) if item.gems and not item.free else None)
    if id in {f'border266_{i}' for i in range(12)}:
        result['asset']='v266/b'+id.split('_')[1]+'.webp'
    if id in SKINS262 and item.hero == SKINS262[id][0]:
        result['asset'] = 'skins/'+id+'.webp'
    if result['hero'] is None:
        result['hero'] = {'inferno_phoenix':0,'dark_anubis':3,'eternal_skin':9}.get(id)
    if is_founding_reward299(id):
        result.update(name='Founding Tester',slot='frame',asset='founding299/border.png',rarity='Legendary',founding_reward299=True,available=False,featured=False,free=False,gold=None,gems=None,gold_now=None,gems_now=None)
    if is_mastery_reward282(id):
        hero = MASTERY_ITEMS282[id]
        result.update(name=MASTERY_NAMES282[hero], hero=hero, slot='frame',
                      asset=mastery_asset282(hero), rarity='Ascended',
                      reward=True, reward_level=30, available=False, featured=False,
                      free=False, gold=None, gems=None, gold_now=None, gems_now=None)
    return result


def catalogue(c, player, *, include_owned_defaults=False):
    now = datetime.now(timezone.utc)
    items = []
    cats={x['name']:x for x in categories259(c)}
    for id, details, owned, purchased in c.execute("""
        SELECT m.id,m.details,o.item IS NOT NULL,s.purchased FROM arrow_market_items187 m
        LEFT JOIN arrow_owned157 o ON o.item=m.id AND o.player=%s
        LEFT JOIN arrow_market_sales187 s ON s.player=o.player AND s.item=o.item
        ORDER BY m.id
    """, (player,)):
        # Existing owners can still render and save old loadouts through the
        # Royal profile API, but public shop catalogues must not expose defaults.
        if (is_mastery_reward282(id) or is_founding_reward299(id)) and not (include_owned_defaults and owned):
            continue
        if is_default_skin281(id, details) and not (include_owned_defaults and owned):
            continue
        item = card(id, details, now)
        item['available'] = item['available'] and cats.get(item['category'],{}).get('enabled',False)
        if item['slot'] != 'title' and (item['available'] or owned):
            items.append(dict(item, owned=owned, acquired_at=purchased.isoformat() if purchased else None))
    return items


def profile_cards275(c, players, viewer=None, public_only=False):
    """Minimal account-backed display metadata for an already authorised audience.
    Private and blocked profiles never appear on public standings. Only saved,
    owned frame items are returned; no wallet, token, or complete settings leak.
    """
    ids = sorted({int(p) for p in players if p is not None})
    if not ids:
        return {}
    rows = c.execute("""
        SELECT r.player, m.id, m.details, a.picture
        FROM arrow_royal182 r
        JOIN arrow_owned157 o ON o.player=r.player AND o.item=r.settings->'equipped'->>'frame'
        JOIN arrow_market_items187 m ON m.id=o.item
        LEFT JOIN arrow_avatars a ON a.player=r.player
        WHERE r.player=ANY(%s)
          AND (NOT %s OR r.settings->>'public'='true' OR r.player=%s)
          AND NOT EXISTS (SELECT 1 FROM arrow_blocks b
            WHERE (b.owner=%s AND b.target=r.player) OR (b.target=%s AND b.owner=r.player))
        """, (ids, public_only, int(viewer) if viewer is not None else None,
              int(viewer) if viewer is not None else None, int(viewer) if viewer is not None else None))
    result = {}
    for player, id, details, picture in rows:
        item = card(id, details, datetime.now(timezone.utc))
        if item['slot'] != 'frame':
            continue
        frame = {k:item.get(k) for k in ('id','slot','name','asset','media','animation')}
        if frame['asset'] or frame['media'] or frame['animation']:
            result[str(player)] = dict(frame=frame, picture=picture)
    return result


def buy(c, player, id, currency, expected=None):
    if is_founding_reward299(id):
        raise HTTPException(400, "Founding Tester rewards cannot be purchased")
    if is_mastery_reward282(id):
        raise HTTPException(400, 'Mastery borders are earned at hero level 30 and cannot be purchased')
    if currency not in ('gold', 'gems'):
        raise HTTPException(400, 'Invalid currency')
    c.execute('SELECT player FROM arrow_wallet157 WHERE player=%s FOR UPDATE', (player,))
    row = c.execute('SELECT details FROM arrow_market_items187 WHERE id=%s FOR SHARE', (id,)).fetchone()
    if row and is_default_skin281(id, row[0]):
        raise HTTPException(400, 'Default hero skins are free and cannot be purchased')
    item = card(id, row[0], datetime.now(timezone.utc)) if row else None
    if c.execute('SELECT 1 FROM arrow_owned157 WHERE player=%s AND item=%s', (player, id)).fetchone():
        raise HTTPException(409, 'Already owned')
    if not item or not visible259(c,item['category']) or item['slot'] in ('title','picture') or not item['available'] or (not item['free'] and item[currency + '_now'] is None):
        raise HTTPException(400, 'Item or currency unavailable')
    if item['free']:
        if expected not in (None,0):
            raise HTTPException(409,'Price changed. Refresh the Marketplace.')
        c.execute('INSERT INTO arrow_owned157 VALUES (%s,%s)', (player,id))
        return
    price = item[currency + '_now']
    if expected is not None and price != expected:
        raise HTTPException(409, 'Price changed. Refresh the Marketplace before purchasing.')
    if not c.execute(f'UPDATE arrow_wallet157 SET {currency}={currency}-%s WHERE player=%s AND {currency}>=%s RETURNING player',
                     (price, player, price)).fetchone():
        raise HTTPException(400, 'Insufficient balance')
    c.execute('INSERT INTO arrow_owned157 VALUES (%s,%s)', (player, id))
    c.execute('INSERT INTO arrow_market_sales187(player,item,currency,price) VALUES (%s,%s,%s,%s)',
              (player, id, currency, price))
