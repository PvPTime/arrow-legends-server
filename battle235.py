"""The 120-arrow Battle AI pool, separate from the ranked catalog."""
from functools import lru_cache
from math import gcd
from pathlib import Path
from zipfile import ZipFile

from competitive224 import RNG, decode

ARROWS = 120
SIZE = 5_000
CATALOG = 235
DATA = Path(__file__).with_name('catalog235') / 'boards.dat'


@lru_cache(maxsize=1)
def collection():
    with ZipFile(DATA) as source:
        if set(source.namelist()) != {str(index) for index in range(SIZE)} or len(source.namelist()) != SIZE:
            raise RuntimeError('Incomplete 120-arrow Battle AI catalog')
    return ZipFile(DATA)


def board(index):
    if type(index) is not int or not 0 <= index < SIZE:
        raise ValueError('Unknown 120-arrow Battle AI board')
    return decode(collection().read(str(index)), ARROWS, CATALOG, index)


def draw(pool):
    rotation = pool.get(CATALOG)
    if rotation is None or rotation['next'] == SIZE:
        start = RNG.randrange(SIZE)
        if rotation is not None and start == rotation['last']:
            start = (start + 1) % SIZE
        stride = RNG.randrange(1, SIZE)
        while gcd(stride, SIZE) != 1:
            stride = RNG.randrange(1, SIZE)
        rotation = pool[CATALOG] = dict(start=start, stride=stride, next=0)
    index = (rotation['start'] + rotation['next'] * rotation['stride']) % SIZE
    result = board(index)
    rotation.update(next=rotation['next'] + 1, last=index)
    return result
