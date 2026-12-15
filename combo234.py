"""Match statistics and independent personal bests for Battle AI and Ranked."""
from pathlib import Path
import logging
import os

import psycopg
from fastapi import HTTPException
from pydantic import BaseModel, Field


class Combo:
    def __init__(self):
        self.current = self.highest = self.correct = self.mistakes = self.released = self.combos25 = 0

    def attempt(self, correct):
        if correct:
            self.correct += 1
            self.current += 1
            self.highest = max(self.highest, self.current)
            self.combos25 += self.current == 25
        else:
            self.mistakes += 1
            self.current = 0

    def summary(self):
        attempts = self.correct + self.mistakes
        return dict(highest=self.highest, accuracy=round(100*self.correct/attempts, 1) if attempts else None,
                    released=self.released, mistakes=self.mistakes, combos25=self.combos25)


def migrate(connection):
    connection.execute(Path(__file__).with_name('migrations').joinpath('234_combo.sql').read_text())


def save(connection, player, mode, stats):
    connection.execute("""INSERT INTO hotem_combo234(player,mode,highest,accuracy,released,combos25)
        VALUES (%s,%s,%s,%s,%s,%s)
        ON CONFLICT(player,mode) DO UPDATE SET
        highest=greatest(hotem_combo234.highest,excluded.highest),
        accuracy=greatest(hotem_combo234.accuracy,excluded.accuracy),
        released=greatest(hotem_combo234.released,excluded.released),
        combos25=greatest(hotem_combo234.combos25,excluded.combos25)""",
        (player,mode,stats['highest'],stats['accuracy'],stats['released'],stats['combos25']))


def save_match(mode, players, summaries):
    if not os.getenv('DATABASE_URL'):
        return
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=5) as connection:
            for player,stats in zip(players,summaries):
                save(connection,player,mode,stats)
    except (psycopg.Error, ValueError):
        logging.exception('Combo records unavailable')


class Query(BaseModel):
    token: str = Field(max_length=64)


def install(app, lookup):
    @app.post('/combo234')
    def records(query: Query):
        player=lookup(query.token)
        if not player:
            raise HTTPException(401,'Account required')
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=5) as connection:
            return {mode:dict(highest=highest,accuracy=accuracy,released=released,combos25=combos)
                    for mode,highest,accuracy,released,combos in connection.execute(
                        'SELECT mode,highest,accuracy,released,combos25 FROM hotem_combo234 WHERE player=%s',(player,))}
