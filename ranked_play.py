from combo234 import Combo
"""Server-owned Solo Ranked boards and hero mastery rules."""
import gzip
import json
from pathlib import Path
from random import SystemRandom
from time import monotonic

from team import parse_puzzle

RANDOM = SystemRandom()
with gzip.open(Path(__file__).with_name('ranked_boards.json.gz'), 'rt') as source:
    BOARDS = json.load(source)

# Level-one abilities, in game hero order. A target may take multiple taps.
SKILLS = (
    (('burn', 1), ('release', 2), ('shield', 1), ('passive', 0)),
    (('frostlink215', 2), ('shield', 1), ('hint', 3), ('pass', 1)),
    (('force', 1), ('hint', 3), ('shield', 1), ('release', 5)),
    (('soul', 1), ('judgement', 2), ('shield', 1), ('immune', 5)),
    (('heal', 1), ('force', 1), ('long_hint', 2), ('restore', 1)),
    (('hint', 1), ('force', 1), ('nova_battery247', 0), ('release', 5)),
    (('force', 2), ('shadow_hunt', 2), ('spectral_recovery', 4), ('void_portal', 3)),
    (('second_chance', 0), ('heal', 1), ('hint', 3), ('frozen212', 1)),
    (('shield', 2), ('area', 2), ('long_hint', 3), ('area', 3)),
    (('hint', 3), ('shield', 2), ('force', 1), ('life_release', 1)),
)


def new_board(room):
    used = room.setdefault('rank_boards', set())
    if len(used) == len(BOARDS):
        used.clear()
        used.add(room['rank_last_board'])
    last = room.get('rank_last_board')
    remaining = [i for i in range(len(BOARDS)) if i not in used]
    different_shape = [i for i in remaining if last is None or BOARDS[i]['shape'] != BOARDS[last]['shape']]
    index = RANDOM.choice(different_shape or remaining)
    used.add(index)
    room['rank_last_board'] = index
    paths = [dict(path) for path in BOARDS[index]['paths']]
    # IDs and the Ultra selection vary independently of the layout.
    RANDOM.shuffle(paths)
    inner = next(path for path in paths if path.get('ultra'))
    x, y = inner['cells'][0]
    alternatives = [path for path in paths if path is not inner and
                    sum(abs(a - b) for a, b in zip(path['cells'][0], (x, y))) <= 3 and
                    all(2 <= a < BOARDS[index]['w']-2 and 2 <= b < BOARDS[index]['h']-2 for a,b in path['cells'])]
    RANDOM.choice([inner, *alternatives])['ultra'] = True
    if sum(bool(path.get('ultra')) for path in paths) > 1:
        inner['ultra'] = False
    return parse_puzzle(dict(BOARDS[index], paths=paths))


from prestige203 import hero_threshold as threshold216

def power_bonus216(xp, slot, choices=None, ultimate=None):
    schedule = ((4,16,30),(7,19,30),(10,22,30),(13,30))
    tier = sum(xp >= threshold216(n) for n in schedule[slot])
    if slot != 3 and choices is not None and xp < threshold216(30):
        budget=sum(xp>=threshold216(n) for n in (4,7,10,16,19,22))
        tier=min(3,choices[:budget].count(slot))
    if slot == 3 and ultimate is not None:
        tier=min(tier,max(0,ultimate-1))
    return ((0,1,3) if slot == 3 else (0,1,2,4))[tier]


class RankBoard:
    def __init__(self, puzzle, blockers, hero):
        self.paths = puzzle['paths']
        self.blockers = blockers
        self.hero = hero
        self.xp=0
        self.name=""
        self.ranked190 = True
        self.alive = set(range(len(self.paths)))
        self.lives = 3
        self.recoveries = 0
        self.recover_until = 0
        self.next_recovery288 = 5
        self.shields = [0, 0, 0, 0]
        self.used = [False] * 4
        self.collisions = set()
        self.red = set()
        self.vision = set()
        self.frozen = set()
        self.frost_links = {}
        self.frost_first = None
        self.permanent_hints = set()
        self.second_chance = 0
        self.ice_until = self.pass_until = self.immune_until = 0
        self.soul = 0
        self.escapes = 0
        self.match_started240 = monotonic()
        self.pending = None
        self.sequence = 0
        self.combo234 = Combo()
        self.shadow_charge234 = False
        self.void_charges237 = 0
        self.battle_level237 = None
        self.nova_charge247 = 0
        self.budget = 8.0
        self.last_input = monotonic()

    def blocker(self, arrow, now):
        return next((other for other in self.blockers[arrow]
                     if other in self.alive and not ((self.hero == 7 or now < self.ice_until) and other in self.frozen)), None)

    def safe(self, now):
        return [arrow for arrow in sorted(self.alive) if self.blocker(arrow, now) is None]

    def remove(self, arrow, now, escape=True, battery=True):
        self.alive.remove(arrow)
        partner = self.frost_links.pop(arrow, None)
        if partner is not None:
            self.frost_links.pop(partner, None)
            if escape and partner in self.alive:
                self.remove(partner, now)
        if not escape:
            return
        self.combo234.released += 1
        self.escapes += 1
        if self.hero == 5 and battery:
            self.nova_charge247 = min(self.nova_threshold247(), self.nova_charge247 + 1)
        if self.soul and self.escapes % 10 == 0:
            self.soul -= 1
            self.shields[0] += 1
        if self.paths[arrow].get('ultra'):
            self.release(4, now)

    def release(self, count, now):
        for _ in range(count):
            safe = self.safe(now)
            if not safe:
                break
            self.remove(safe[0], now)

    def tap(self, arrow, now):
        if self.pending:
            mode, count, slot = self.pending
            if mode == 'frostlink215':
                if arrow in self.frost_links or arrow == self.frost_first:
                    return 'Choose a different unlinked arrow', []
                if self.frost_first is None:
                    self.frost_first = arrow
                else:
                    first = self.frost_first
                    self.frost_first = None
                    if first not in self.alive:
                        return 'Choose a new pair', []
                    self.frost_links[first] = arrow
                    self.frost_links[arrow] = first
                self.pending = (mode, count-1, slot) if count > 1 else None
                return 'Frost Link target confirmed', []
            if mode == "frozen212" and arrow in self.frozen:
                return "Already frozen", []
            self.pending = (mode, count - 1, slot) if count > 1 and mode != 'area' else None
            if mode == 'frozen212':
                self.frozen.add(arrow)
                return 'Arrow frozen until released', []
            if mode == 'ice':
                self.frozen.add(arrow)
                self.ice_until = now + 10
                return 'Arrow frozen', [arrow]
            if mode == 'area':
                x, y = self.paths[arrow]['cells'][0]
                nearby = sorted(self.alive, key=lambda i: sum((a-b)**2 for a,b in zip(self.paths[i]['cells'][0], (x,y))))
                for other in nearby[:count]:
                    if other in self.alive:
                        self.remove(other, now)
            else:
                self.remove(arrow, now, escape=mode not in ('burn', 'judgement'),
                            battery=not (self.hero == 5 and slot == 1))
            return 'Ability target confirmed', []

        blocker = self.blocker(arrow, now)
        if blocker is None or now < self.pass_until:
            self.combo234.attempt(True)
            self.remove(arrow, now)
            return 'Arrow released', []
        self.combo234.attempt(False)
        was_red = arrow in self.red
        # Immortality protects from damage, not unlimited queued red releases.
        # Count only active arrows; previously released/destroyed reds cannot occupy the slot.
        if self.hero == 3 and now < self.immune_until and not was_red and self.red.intersection(self.alive):
            return 'Immortality · release the active red arrow first', []
        self.red.add(arrow)
        pair = (arrow, blocker)
        if was_red or pair in self.collisions:
            return 'Already blocked · no life lost', []
        self.collisions.add(pair)
        if now < self.immune_until:
            return 'Protected from collision', []
        for slot, remaining in enumerate(self.shields):
            if remaining:
                self.shields[slot] -= 1
                return 'Shield absorbed the collision', []
        if self.hero == 7 and self.second_chance < 1+self.bonus(0):
            self.second_chance += 1
            return "Second Chance restored one life", []
        self.lives -= 1
        if not self.lives and self.hero == 0 and not self.used[3]:
            self.lives = 1+self.bonus(3)
            self.used[3] = True
            return 'Phoenix reborn', []
        return 'Collision · one life lost', []

    def bonus(self,slot):
        return power_bonus216(self.xp, slot, getattr(self,"choices217",None), None if self.battle_level237 is not None else getattr(self,"ultimate285",None))

    def powers285(self):
        return [1+self.bonus(i) for i in range(4)]

    def nova_threshold247(self):
        return {0:22, 1:19, 2:16, 4:13}[self.bonus(2)]

    def nova_refresh247(self, slot):
        if self.hero != 5 or slot not in (0, 1) or self.pending or not self.used[slot]:
            return 'Choose a spent Radar Pulse or Laser Beam', []
        if self.nova_charge247 < self.nova_threshold247():
            return 'Battery is still charging', []
        self.nova_charge247 = 0
        self.used[slot] = False
        return 'Battery refreshed ' + ('Radar Pulse' if slot == 0 else 'Laser Beam'), []

    def ability(self, slot, now):
        # All four slots are available at base rank; XP only upgrades their effects.
        if type(slot) is not int or not 0 <= slot <= 3:
            return 'Move unavailable', []
        if self.hero == 5 and slot == 2:
            return f'Battery Recharge · {self.nova_charge247}/{self.nova_threshold247()} · select a spent ability when charged', []
        if self.pending and (self.pending[2] == slot or self.pending[0] != 'judgement'):
            self.pending = None
            return 'Targeting cancelled', []
        if self.pending or self.used[slot]:
            return 'Ability unavailable', []
        mode, count = SKILLS[self.hero][slot]
        e=self.bonus(slot)
        count+=e*((1,2,1,1),(1,1,2,2),(1,5,2,5),(1,1,1,3),(1,1,1,1),
                  (4,1,1,3),(1,3,1,3),(1,1,3,5),(1,1,1,1),(5,1,1,1))[self.hero][slot]
        # V276: map the three ultimate tiers to the same durations as Battle AI.
        if self.hero == 3 and slot == 3:
            count = 13 if e >= 3 else 9 if e >= 1 else 5
        if self.hero == 1 and slot == 2:
            count = {0: 3, 1: 4, 2: 5, 4: 6}[e]
        if self.hero == 1 and slot == 3:
            count = {0: 1, 1: 2, 3: 3}[e]
        if self.hero == 1 and slot == 0:
            count = 2*(1+e)
            self.frost_first = None
        if self.hero == 7 and slot == 0:
            return "Second Chance activates automatically", []
        if self.hero == 7 and slot == 3:
            mode, count = "frozen212", 2+e
        if self.hero == 4 and slot == 2:
            count = 2+e
        normal={0:1,1:2,2:3,4:4}
        if self.hero==2:
            if slot==0:count=min(3,1+e)
            if slot==1:count=normal[e]+2
            if slot==2:count=normal[e]
            if slot==3:
                if e==3 and now-self.match_started240<12:return 'Chain Lightning recharging · available after 12 seconds', []
                count={0:5,1:8,3:4}[e]
        if self.hero==5:
            if slot==0:count=normal[e]
            if slot==3:count={0:5,1:8,3:9}[e]
        if self.hero==6 and slot==2:count=5-normal[e]
        if self.hero==9 and slot==0:count=normal[e]+2
        hints = []
        if mode == 'passive':
            return 'Rebirth activates automatically', []
        if mode == 'void_portal':
            self.void_charges237 = 3 + {0: 0, 1: 1, 3: 2}[e]
        elif mode in ('burn', 'force', 'ice', 'judgement', 'area', 'guard_force', 'frozen212', 'frostlink215'):
            if mode == 'guard_force':
                self.shields[slot] += 2
                mode = 'force'
            self.pending = (mode, count, slot)
        elif mode in ('release', 'guard_release', 'life_release'):
            if mode == 'guard_release':
                self.shields[slot] += 1
            if mode == 'life_release':
                self.lives += 2
            if mode == 'release' and slot != 3 and not self.safe(now):
                return 'No clear arrows', []
            self.release(count, now)
        elif mode == 'spectral_recovery':
            self.next_recovery288 = count
        elif mode == 'shield':
            self.shields[slot] += count
        elif mode == 'soul':
            self.soul = count
            self.escapes = 0
        elif mode == 'pass':
            self.pass_until = now + count
        elif mode == 'immune':
            self.immune_until = now + count
        elif mode == 'heal':
            self.lives += count
        elif mode == 'restore':
            self.lives = max(3, self.lives)
            self.shields[slot] += count
        else:
            hints = self.safe(now)
            if mode == 'shadow_hunt':
                counts = {}
                for arrow in self.alive:
                    blocker = self.blocker(arrow, now)
                    if blocker is not None:
                        counts[blocker] = counts.get(blocker, 0) + 1
                count = {0: 2, 1: 3, 2: 4, 4: 5}.get(e, 5)
                hints = sorted(counts, key=lambda i: (-counts[i], i))
            if mode == 'long_hint':
                hints.sort(key=lambda i: -len(self.paths[i]['cells']))
            hints = hints[:count]
            if not hints and mode != 'shadow_hunt' and not (self.hero == 5 and slot == 0 and e > 0):
                return 'No eligible arrows', []
            if mode == 'shadow_hunt':
                self.shadow_charge234 = True
        if self.hero==2 and slot==1:self.vision.update(hints)
        if self.hero==5 and slot==0:self.shields[slot]+=min(2,e)
        if (self.hero, slot) in ((1,2),(4,2),(5,0),(7,2),(6,1),(8,2),(9,0)):
            self.permanent_hints.update(hints)
        self.used[slot] = True
        return ('Choose an arrow' if self.pending else 'Ability activated'), hints

    def recovery_tick(self, now):
        if self.recover_until and now >= self.recover_until:
            self.recover_until = 0
            self.lives = 1
            return True
        return False

    def move(self, message, now):
        self.recovery_tick(now)
        result = self._apply_move(message, now)
        if result:
            while True:
                ready = sorted(self.red.intersection(self.safe(now)))
                if not ready: break
                for arrow in ready:
                    if arrow in self.alive: self.remove(arrow, now)
        if result and not self.lives and self.alive and self.recoveries < 2:
            self.recoveries += 1
            duration=self.next_recovery288
            self.next_recovery288=5
            self.recover_until = now + duration
            result = (f'Hero recovery · {duration} seconds', [])
        if result and self.hero == 2 and self.used[1]:
            # Count each marked arrow once, even after it leaves the board.
            remaining = {0:3,1:4,2:5,4:6}[self.bonus(1)] - len(self.vision)
            if remaining>0:
                candidates = [i for i in self.safe(now) if i not in self.vision]
                self.vision.update(candidates[:remaining])
        return result

    def _apply_move(self, message, now):
        seq = message.get('seq')
        if type(seq) is not int or seq != self.sequence + 1:
            from security272 import record
            record("invalid_rank_move")
            return None
        if not self.alive or not self.lives:return None
        self.sequence = seq
        self.budget = min(8, self.budget + (now - self.last_input) * 12)
        self.last_input = now
        if self.budget < 1:
            return 'Wait a moment before tapping again', []
        self.budget -= 1
        action, value = message.get('action'), message.get('value')
        if not isinstance(action,str) or action not in ('cancel','arrow','skill','nova_refresh','void_drag','shadow_drag') or (action!='cancel' and type(value) is not int):
            from security272 import record
            record('invalid_rank_move')
            return 'Move unavailable', []
        if action == 'cancel':
            self.pending = None
            return 'Targeting cancelled', []
        if type(value) is int:
            if action == 'nova_refresh':
                return self.nova_refresh247(value)
            if action == 'void_drag':
                if self.hero != 6 or self.pending or value not in self.alive:
                    return 'Void Portal target unavailable', []
                if not self.void_charges237 or not self.used[3]:
                    return 'No Void Portal charges available', []
                self.void_charges237 -= 1
                self.remove(value, now, escape=False)
                return 'Void Portal destroyed an arrow', []
            if action == 'shadow_drag':
                if self.hero != 6 or self.pending or value not in self.alive:
                    return 'Shadow Hunt target unavailable', []
                hints = []
                if not self.used[1]:
                    _, hints = self.ability(1, now)
                if not self.shadow_charge234:
                    return 'Shadow Hunt charge spent', []
                self.shadow_charge234 = False
                self.remove(value, now, escape=False)
                return 'Shadow Hunt destroyed an arrow', hints
            if action == 'arrow' and value in self.alive:
                return self.tap(value, now)
            if action == 'skill' and 0 <= value <= 3:
                return self.ability(value, now)
        return 'Move unavailable', []

    def public(self, now):
        return dict(hero=self.hero,xp=self.xp,name=self.name,streak288=getattr(self,'streak288',0),player278=getattr(self,'player278',None),skin232=getattr(self,'skin232',None), vip_live_until=getattr(self,'vip_live_until',0), alive=sorted(self.alive), left=len(self.alive),
                    lives=self.lives, recovery=max(0,self.recover_until-now), recoveries=self.recoveries, shield=sum(self.shields), immune=self.immune_until > now, immuneMs266=max(0,self.immune_until-now)*1000)

    def snapshot(self, now, notice='', hints=()):
        self.red.intersection_update(self.alive)
        red = sorted(self.red)
        return dict(self.public(now), type='rank_state', soul266=dict(left=self.soul,escapes=self.escapes) if self.hero==3 else None, nova_battery247={'charge': self.nova_charge247, 'required': self.nova_threshold247()} if self.hero == 5 else None, shadow_charge234=self.shadow_charge234, void_charges237=self.void_charges237, combo234=self.combo234.summary(), vision=sorted(self.vision & self.alive), used=self.used[:], red=red, pending=self.pending,
                    shield_sources=self.shields[:], frost_links=[[a,b] for a,b in self.frost_links.items() if a<b], frozen=sorted(self.frozen & self.alive) if self.hero == 7 or self.ice_until > now else [],
                    permanent_hints=sorted(self.permanent_hints & self.alive), second_chance_remaining=max(0,1+self.bonus(0)-self.second_chance) if self.hero == 7 else 0,
                    ice=max(0, self.ice_until-now), bypass=max(0, self.pass_until-now),
                    immunity=max(0, self.immune_until-now), notice=notice, hints=hints)


# One indexed read per round. Only the server chooses the layout and Ultra.
from zipfile import ZipFile
LEGENDS = ZipFile(Path(__file__).with_name('legends197.dat'))
if len(LEGENDS.namelist()) != 5000:
    raise RuntimeError('Incomplete Arrow Legends collection')


def legends_board(index):
    seed, rows = json.loads(LEGENDS.read(str(index)))
    paths = [dict(dir=d, cells=c, ultra=u) for d, c, u in rows]
    puzzle, blocks = parse_puzzle(dict(w=38, h=44, paths=paths), 230)
    puzzle.update(shape='Arrow Legends', seed=seed)
    return puzzle, blocks


def ranked_board(room):
    from battle256 import draw
    puzzle, blockers = draw(room)
    puzzle['rankedShapes228'] = True
    return puzzle, blockers
