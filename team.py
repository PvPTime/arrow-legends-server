"""WebSocket rooms for the four-seat Ultimate Duel Lobby."""
import asyncio
from collections import Counter
from dataclasses import dataclass, field
import json
import random
import re
import secrets
import time

from fastapi import WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

DIRECTIONS = {'R': (1, 0), 'L': (-1, 0), 'U': (0, -1), 'D': (0, 1)}
AI_PROFILES = {
    'easy': (1.6, 2.6, .12),
    'normal': (1.65, 2.45, .07),
    'hard': (.89, 1.57, .035),
    'expert': (.35, .71, .012),
}
READY_SECONDS = 30
ROUND_SECONDS = 180
LOBBY_SECONDS = 600


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def parse_puzzle(raw, expected=100):
    if not isinstance(raw, dict):
        raise ValueError('Puzzle unavailable')
    w, h, paths = (raw.get(k) for k in ('w', 'h', 'paths'))
    if not integer(w, 1, 512) or not integer(h, 1, 512) or not isinstance(paths, list) or len(paths) != expected:
        raise ValueError('Invalid puzzle dimensions')
    clean, occupied = [], {}
    for i, path in enumerate(paths):
        if not isinstance(path, dict) or not isinstance(path.get('dir'), str) or path['dir'] not in DIRECTIONS:
            raise ValueError('Invalid arrow direction')
        cells = path.get('cells')
        if not isinstance(cells, list) or not 1 <= len(cells) <= w*h:
            raise ValueError('Invalid arrow path')
        for cell in cells:
            if not isinstance(cell, list) or len(cell) != 2 or not integer(cell[0], 0, w-1) or not integer(cell[1], 0, h-1):
                raise ValueError('Arrow outside the puzzle')
            key = tuple(cell)
            if key in occupied:
                raise ValueError('Overlapping arrows')
            occupied[key] = i
        arrow = {'dir': path['dir'], 'cells': cells, 'ultra': path.get('ultra') is True}
        color = path.get('shapeColor')
        if isinstance(color, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', color):
            arrow['shapeColor'] = color
        clean.append(arrow)

    blockers = []
    for i, path in enumerate(clean):
        dx, dy = DIRECTIONS[path['dir']]
        x, y = path['cells'][0]
        hits = []
        while 0 <= x + dx < w and 0 <= y + dy < h:
            x, y = x + dx, y + dy
            other = occupied.get((x, y))
            if other is not None and other != i and other not in hits:
                hits.append(other)
        blockers.append(hits)
    puzzle = {'w': w, 'h': h, 'paths': clean}
    if raw.get('shape') in ('Castle', 'Crescent moon', 'Diamond', 'Galaxy', 'Heart', 'Lighthouse', 'Lightning bolt', 'Maple leaf', 'Mountain range', 'Mushroom', 'Owl', 'Pagoda', 'Pyramid', 'Rocket', 'Sailboat', 'Saturn', 'Shield', 'Submarine', 'Train', 'Tree', 'Turtle', 'Whale'):
        puzzle['shape'] = raw['shape']
    return puzzle, blockers


@dataclass
class Seat:
    slot: int
    name: str
    hero: int
    ws: WebSocket | None = None
    player: str | None = None
    alive: set = field(default_factory=set)
    lives: int = 3
    shield: int = 0
    immune: bool = False
    status: str = 'playing'
    collisions: set = field(default_factory=set)
    next_move: float = 0
    xp: int = 0
    skin232: dict | None = None
    profile275: dict | None = None

    def public(self):
        return {
            'slot': self.slot, 'name': self.name, 'hero': self.hero, 'player278': str(self.player) if self.player is not None else None,
            'xp': self.xp, 'skin232': self.skin232, 'ai': self.ws is None, 'alive': sorted(self.alive),
            'lives': self.lives, 'shield': self.shield, 'immune': self.immune,
            'status': self.status,
        }


class TeamRoom:
    def __init__(self, code, mode, difficulty, host, retire):
        self.code, self.mode, self.difficulty = code, mode, difficulty
        self.seats = {0: host}
        self.retire = retire
        if mode == 'ai':
            self.seats[2] = Seat(2, 'AI 1', 3)
            self.seats[3] = Seat(3, 'AI 2', 6)
            for i in (2,3):
                self.seats[i].xp=dict(easy=0,normal=24000,hard=126000,expert=360000)[difficulty]
                self.seats[i].name='AI '+difficulty.title()
        self.lock = asyncio.Lock()
        self.phase, self.round, self.score = 'lobby', 1, [0, 0]
        self.ready, self.replay = set(), set()
        self.puzzle, self.blockers, self.round_id = None, [], None
        self.level = self.winner = self.last_winner = None
        self.reason = ''
        self.deadline = time.monotonic() + LOBBY_SECONDS
        self.task = asyncio.create_task(self.tick())

    @property
    def humans(self):
        return [seat for seat in self.seats.values() if seat.ws is not None]

    async def send(self, seat, event):
        try:
            await asyncio.wait_for(seat.ws.send_json(event), timeout=2)
        except (RuntimeError, TimeoutError, WebSocketDisconnect, OSError):
            pass

    async def broadcast(self, event):
        await asyncio.gather(*(self.send(seat, event) for seat in self.humans))

    async def publish(self):
        await self.broadcast({
            'type': 'state', 'code': self.code, 'mode': self.mode,
            'difficulty': self.difficulty, 'phase': self.phase, 'round': self.round,
            'roundId': self.round_id, 'score': self.score[:], 'level': self.level, 'seed': getattr(self, 'seed', None),
            'remaining': max(0, self.deadline - time.monotonic()),
            'ready': sorted(self.ready), 'rematch': sorted(self.replay),
            'winner': self.winner, 'lastWinner': self.last_winner, 'reason': self.reason,
            'seats': [dict(seat.public(),profile275=seat.profile275) if self.phase=='lobby' else seat.public() for seat in self.seats.values()],
        })

    async def prepare(self):
        self.phase = 'loading'
        self.level = 102
        used = getattr(self, "used_seeds163", set())
        self.seed = secrets.randbelow(100000) + 1
        while self.seed in used:
            self.seed = secrets.randbelow(100000) + 1
        used.add(self.seed)
        self.used_seeds163 = used
        self.round_id = secrets.token_hex(8)
        self.ready.clear()
        self.deadline = time.monotonic() + READY_SECONDS
        await self.publish()

    async def handle(self, seat, message):
        kind = message.get('type')
        if kind == 'start' and seat.slot == 0 and self.phase == 'lobby' and len(self.seats) == 4:
            self.reason = ''
            await self.prepare()
        elif kind == 'rematch' and self.phase == 'finished':
            self.replay.add(seat.slot)
            if len(self.replay) == len(self.humans):
                self.score, self.round = [0, 0], 1
                self.winner = self.last_winner = None
                self.reason = ''
                self.replay.clear()
                await self.prepare()
            else:
                await self.publish()
        elif message.get('roundId') == self.round_id and self.round_id is not None:
            await self.play(seat, kind, message)

    async def play(self, seat, kind, message):
        now = time.monotonic()
        if now >= self.deadline:
            return
        if kind == 'puzzle' and self.phase == 'loading' and seat.slot == 0:
            self.puzzle, self.blockers = parse_puzzle(message.get('puzzle'))
            for member in self.seats.values():
                member.alive = set(range(len(self.blockers)))
                member.lives, member.shield, member.immune = 3, 0, False
                member.status = 'playing'
                member.collisions.clear()
                if member.ws is None:
                    from ranked_play import RankBoard
                    member.bot=RankBoard(self.puzzle,self.blockers,member.hero)
                    member.bot.xp=member.xp
                    member.alive=member.bot.alive
                    member.turns=0
            self.phase = 'ready'
            self.deadline = now + READY_SECONDS
            await self.broadcast({'type': 'puzzle', 'roundId': self.round_id, 'level': self.level, 'puzzle': self.puzzle})
            await self.publish()
        elif kind == 'ready' and self.phase == 'ready':
            self.ready.add(seat.slot)
            if len(self.ready) == len(self.humans):
                self.phase = 'playing'
                self.deadline = now + ROUND_SECONDS
                for member in self.seats.values():
                    member.next_move = now + random.uniform(*AI_PROFILES[self.difficulty][:2])
            await self.publish()
        elif kind in ('progress', 'finish') and self.phase == 'playing' and seat.status == 'playing':
            alive, lives, shield, immune = (message.get(k) for k in ('alive', 'lives', 'shield', 'immune'))
            if (not isinstance(alive, list) or len(alive) > len(seat.alive)
                    or not all(integer(i, 0, len(self.blockers)-1) for i in alive)
                    or not integer(lives, 0, 8 if seat.hero in (4,7) else 5 if seat.hero == 9 else 4 if seat.hero == 0 else 3) or not integer(shield, 0, 100)
                    or type(immune) is not bool):
                return
            remaining = set(alive)
            if not remaining <= seat.alive or len(remaining) != len(alive):
                return
            if kind == 'finish' and not (message.get('success') is True and not alive
                                         or message.get('success') is False and lives == 0):
                return
            if kind == 'progress' and (remaining, lives, shield, immune) == (seat.alive, seat.lives, seat.shield, seat.immune):
                return
            seat.alive, seat.lives, seat.shield, seat.immune = remaining, lives, shield, immune
            if kind == 'finish':
                seat.status = 'cleared' if message['success'] else 'eliminated'
            await self.resolve()

    def ai_step(self, seat):
        lo, hi, risk = AI_PROFILES[self.difficulty]
        seat.next_move = time.monotonic() + random.uniform(lo, hi)
        if not hasattr(seat,"bot"):
            from ranked_play import RankBoard
            seat.bot=RankBoard(self.puzzle or {"paths":[{"ultra":False} for _ in self.blockers]},self.blockers,seat.hero)
            seat.bot.alive=seat.alive
            seat.bot.xp=seat.xp
            seat.turns=0
        bot=seat.bot
        now=time.monotonic()
        seat.turns+=1
        if seat.turns in (3,10,18,26):
            slot=(0,2,1,3)[(3,10,18,26).index(seat.turns)]
            bot.ability(slot,now)
            while bot.pending and bot.alive:
                hits=Counter(bot.blocker(i,now) for i in bot.alive)
                bot.tap(max(bot.alive,key=lambda i:hits[i]),now)
        safe=bot.safe(now)
        risks=[i for i in bot.alive if bot.blocker(i,now)!=None and (i,bot.blocker(i,now)) not in bot.collisions]
        if bot.void_charges237 and bot.alive and (not safe or random.random()<.3):
            target=random.choice(risks or list(bot.alive))
            bot.move(dict(seq=bot.sequence+1,action="void_drag",value=target),now)
        elif risks and (self.difficulty=='expert' or bot.lives>1) and (not safe or random.random()<risk):
            bot.tap(random.choice(risks),now)
        elif safe:
            hits=Counter(bot.blocker(i,now) for i in bot.alive)
            choice=max(safe,key=lambda i:(bot.paths[i]['ultra'],hits[i])) if self.difficulty in ('hard','expert') else random.choice(safe)
            bot.tap(choice,now)
        if self.difficulty in ('easy','normal','hard'):bot.lives=max(1,bot.lives)
        seat.lives,seat.shield,seat.immune=bot.lives,sum(bot.shields),now<bot.immune_until
        if not seat.alive:seat.status='cleared'
        elif not seat.lives:seat.status='eliminated'

    async def resolve(self, expired=False):
        teams = [[self.seats[2*t+i] for i in range(2)] for t in range(2)]
        for t, members in enumerate(teams):
            if all(seat.status == 'cleared' for seat in members):
                await self.award(t, 'Both teammates cleared')
                return
            if all(seat.status == 'eliminated' for seat in members):
                await self.award(1-t, 'Both opponents were eliminated')
                return
        if expired or all(seat.status != 'playing' for seat in self.seats.values()):
            ranks = [(
                sum(seat.status == 'cleared' for seat in members),
                -sum(len(seat.alive) for seat in members),
                sum(seat.lives for seat in members),
            ) for members in teams]
            if ranks[0] == ranks[1]:
                self.reason = 'Round tied. A fresh puzzle will decide it.'
                self.last_winner = None
                await self.prepare()
            else:
                await self.award(int(ranks[1] > ranks[0]), 'Team puzzle progress decided the round')
        else:
            await self.broadcast({'type': 'progress', 'roundId': self.round_id,
                                  'seats': [seat.public() for seat in self.seats.values()]})

    async def award(self, winner, reason):
        self.score[winner] += 1
        self.last_winner, self.reason = winner, reason
        if self.score[winner] == 2:
            self.phase, self.winner = 'finished', winner
            self.deadline = time.monotonic() + LOBBY_SECONDS
            await self.publish()
        else:
            self.round += 1
            await self.prepare()

    async def close(self, reason, winner=None):
        self.phase = 'closed'
        self.retire(self)
        if self.task is not asyncio.current_task():
            self.task.cancel()
        await self.broadcast({'type': 'closed', 'message': reason, 'winner': winner})
        for seat in self.humans:
            try:
                await asyncio.wait_for(seat.ws.close(), timeout=2)
            except (RuntimeError, TimeoutError, WebSocketDisconnect, OSError):
                pass

    async def tick(self):
        while self.phase != 'closed':
            await asyncio.sleep(.1 if self.phase == 'playing' else .5)
            async with self.lock:
                now = time.monotonic()
                if self.phase == 'closed':
                    return
                if now >= self.deadline:
                    if self.phase == 'playing':
                        await self.resolve(expired=True)
                    elif self.phase == 'ready' and self.ready:
                        missing = {seat.slot // 2 for seat in self.humans if seat.slot not in self.ready}
                        if len(missing) == 1:
                            await self.award(1 - missing.pop(), 'Opponent readiness expired')
                        else:
                            await self.close('Both teams missed the readiness deadline.')
                    else:
                        await self.close('Lobby expired. Create or join a new room.')
                    continue
                if self.phase != 'playing':
                    continue
                for seat in self.seats.values():
                    if seat.ws is None and seat.status == 'playing' and seat.next_move <= now:
                        self.ai_step(seat)
                        await self.resolve()
                        if self.phase != 'playing':
                            break


def install(app, lookup_player, can_pair, profile_names, party_players, profile_cards=None):
    rooms, active = {}, {}

    def retire(room):
        rooms.pop(room.code, None)
        for seat in room.humans:
            active.pop(seat.player, None)

    @app.websocket('/ws/team')
    async def team_socket(ws: WebSocket):
        await ws.accept()
        room = seat = None
        try:
            raw = await asyncio.wait_for(ws.receive_text(), timeout=15)
            request = json.loads(raw) if len(raw) <= 4096 else None
            if not isinstance(request, dict):
                raise ValueError('Invalid lobby request')
            player = await run_in_threadpool(lookup_player, request.get('token'))
            hero = request.get('hero')
            if not player or not integer(hero, 0, 9):
                raise ValueError('Connect your account and select a hero.')
            names = await run_in_threadpool(profile_names, player, player)
            name = names.get(player, 'Player #' + player)
            import mastery202
            account=(await run_in_threadpool(mastery202.read,[player]))[0]
            xp=account['xp'].get(hero,0)
            skin232=account.get('skins',{}).get(str(hero))
            profile275=(await run_in_threadpool(profile_cards,[player],True)).get(player) if profile_cards else None
            action = request.get('type')
            if action == 'create':
                mode, difficulty = request.get('mode'), request.get('difficulty')
                if mode not in ('pvp', 'ai') or not isinstance(difficulty, str) or difficulty not in AI_PROFILES:
                    raise ValueError('Choose a valid mode and difficulty.')
                if len(rooms) >= 500 or player in active:
                    raise ValueError('Account already in a team lobby or server full.')
                code = str(secrets.randbelow(900000) + 100000)
                while code in rooms:
                    code = str(secrets.randbelow(900000) + 100000)
                seat = Seat(0, name, hero, ws, player,xp=xp,skin232=skin232,profile275=profile275)
                room = rooms[code] = active[player] = TeamRoom(code, mode, difficulty, seat, retire)
                async with room.lock:
                    await room.send(seat, {'type': 'joined', 'slot': 0})
                    await room.publish()
            elif action in ('join', 'party'):
                code = request.get('code')
                if action == 'party':
                    members = await run_in_threadpool(party_players, player)
                    candidate = next((active[p] for p in members if p != player and p in active
                                      and active[p].seats[0].player == p), None)
                else:
                    candidate = rooms.get(code) if isinstance(code, str) else None
                if candidate is None:
                    raise ValueError('Room unavailable. Ask your party host to create a lobby first.')
                async with candidate.lock:
                    if candidate.phase != 'lobby':
                        raise ValueError('The match has already started.')
                    same_party = candidate.seats[0].player in await run_in_threadpool(party_players, player)
                    slots = (1,) if same_party or candidate.mode == 'ai' else (2, 3) if request.get('side') == 'rivals' else (1,)
                    slot = next((i for i in slots if i not in candidate.seats), None)
                    if slot is None:
                        raise ValueError('That team is full. Choose another team.')
                    for peer in candidate.humans:
                        if not await run_in_threadpool(can_pair, player, peer.player):
                            raise ValueError('Room unavailable for this account.')
                    if candidate.phase != 'lobby' or player in active:
                        raise ValueError('Account already in a team lobby.')
                    seat = Seat(slot, name, hero, ws, player,xp=xp,skin232=skin232,profile275=profile275)
                    candidate.seats[slot] = seat
                    active[player] = room = candidate
                    await room.send(seat, {'type': 'joined', 'slot': slot})
                    await room.publish()
            else:
                raise ValueError('Unknown lobby action')

            while room.phase != 'closed':
                raw = await ws.receive_text()
                if len(raw) > 800_000:
                    break
                try:
                    message = json.loads(raw)
                    if not isinstance(message, dict):
                        continue
                    async with room.lock:
                        if room.phase != 'closed':
                            await room.handle(seat, message)
                except (ValueError, RecursionError) as exc:
                    await room.send(seat, {'type': 'error', 'message': str(exc)[:160]})
        except (ValueError, TimeoutError, RecursionError) as exc:
            try:
                await ws.send_json({'type': 'error', 'message': str(exc)[:160] or 'Lobby connection timed out.'})
                await ws.close()
            except (RuntimeError, TimeoutError, WebSocketDisconnect, OSError):
                pass
        except (WebSocketDisconnect, RuntimeError, OSError):
            pass
        finally:
            if room is not None:
                async with room.lock:
                    if room.phase == 'lobby' and seat.slot != 0:
                        room.seats.pop(seat.slot, None)
                        active.pop(seat.player, None)
                        await room.publish()
                    elif room.phase != 'closed':
                        winner = 1 - seat.slot // 2 if room.phase in ('loading', 'ready', 'playing') else None
                        await room.close(seat.name + ' left the lobby.', winner)
