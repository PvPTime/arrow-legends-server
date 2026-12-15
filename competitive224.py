"""Indexed, deterministic V224 competitive boards shared by ranked and AI."""
from functools import lru_cache
from pathlib import Path
from random import SystemRandom
from zipfile import ZipFile
import json
import struct

from team import parse_puzzle

ROOT = Path(__file__).with_name('catalog224')
SIZE = 50_000
SHARD_SIZE = 5_000
ARROWS = 200
DIRECTIONS = 'RLDU'
MOVES = ((1, 0), (-1, 0), (0, 1), (0, -1))
RNG = SystemRandom()
HEADER = struct.Struct('<IBBBB')


@lru_cache(maxsize=1)
def family_names():
    return json.loads((ROOT / 'families.json').read_text(encoding='utf-8'))


@lru_cache(maxsize=SIZE // SHARD_SIZE)
def shard(index):
    collection = ZipFile(ROOT / f'boards-{index:02d}.dat')
    if len(collection.namelist()) != SHARD_SIZE:
        collection.close()
        raise RuntimeError(f'Incomplete competitive shard {index}')
    return collection


def check_catalog():
    ranked_ids()
    names = family_names()
    if not isinstance(names, list) or len(set(names)) <= 100:
        raise RuntimeError('Incomplete competitive silhouette list')
    for index in range(SIZE // SHARD_SIZE):
        collection = shard(index)
        first = index * SHARD_SIZE
        if set(collection.namelist()) != {str(i) for i in range(first, first + SHARD_SIZE)}:
            raise RuntimeError(f'Invalid competitive shard index {index}')


def board(index):
    if type(index) is not int or not 0 <= index < SIZE:
        raise ValueError('Unknown competitive puzzle')
    data = shard(index // SHARD_SIZE).read(str(index))
    return decode(data, ARROWS, 224, index)


def decode(data, count, catalog, index):
    seed, w, h, ultra, family = HEADER.unpack_from(data)
    cursor, paths = HEADER.size, []
    for i in range(count):
        x, y, meta = data[cursor:cursor + 3]
        cursor += 3
        length, direction = meta >> 2, meta & 3
        cells = [[x, y]]
        for j in range(length - 1):
            code = (data[cursor + j // 4] >> (j % 4 * 2)) & 3
            dx, dy = MOVES[code]
            x, y = x + dx, y + dy
            cells.append([x, y])
        cursor += (length + 2) // 4
        paths.append({'dir': DIRECTIONS[direction], 'cells': cells, 'ultra': i == ultra})
    if cursor != len(data):
        raise ValueError('Invalid competitive board record')
    puzzle, blockers = parse_puzzle(dict(w=w, h=h, paths=paths), count)
    puzzle.update(shape='Arrow Legends', silhouette=family_names()[family],
                  catalog=catalog, boardId=index, seed=seed)
    return puzzle, blockers


@lru_cache(maxsize=1)
def ranked_ids():
    ids = tuple(json.loads(ROOT.with_name('ranked228.json').read_text()))
    if len(ids) != 5000 or len(set(ids)) != 5000 or any(type(i) is not int or not 0 <= i < SIZE for i in ids):
        raise RuntimeError('Invalid Ranked Shapes rotation')
    return ids


def draw(room, ranked=False):
    # A full cycle without repeats, using constant memory for each live room.
    ids = ranked_ids() if ranked else range(SIZE)
    size = len(ids)
    key = 'ranked228' if ranked else 'competitive224'
    rotation = room.get(key)
    if rotation is None or rotation['next'] == size:
        start = RNG.randrange(size)
        if rotation is not None and start == rotation['last']:
            start = (start + 1) % size
        stride = RNG.randrange(1, size)
        while stride % 2 == 0 or stride % 5 == 0:
            stride = stride % (size - 1) + 1
        rotation = room[key] = dict(start=start, stride=stride, next=0)
    index = (rotation['start'] + rotation['next'] * rotation['stride']) % size
    result = board(ids[index])
    if ranked:
        result[0]['rankedShapes228'] = True
    rotation.update(next=rotation['next'] + 1, last=index)
    return result
