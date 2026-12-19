"""Portable SQL/logic checks. SQLite adapter only translates PostgreSQL date functions
and parameter syntax; a live PostgreSQL deployment test is still required."""
import sqlite3
import unittest
from datetime import datetime,timedelta,timezone
import eternal259

class DB:
    def __init__(self):
        self.now=datetime(2026,12,19,tzinfo=timezone.utc)
        self.db=sqlite3.connect(':memory:')
        self.db.create_function('now',0,lambda:self.now.isoformat())
        self.db.create_function('least',2,min)
        self.db.create_function('greatest',2,max)
        self.db.executescript("""
        CREATE TABLE arrow_rank157(player int,season int,rating int DEFAULT 1000,wins int DEFAULT 0,losses int DEFAULT 0,streak int DEFAULT 0,PRIMARY KEY(player,season));
        CREATE TABLE arrow_team189(player int,season int,rating int DEFAULT 1000,wins int DEFAULT 0,losses int DEFAULT 0,PRIMARY KEY(player,season));
        CREATE TABLE arrow_performance189(player int,mode text,id text,hero int,won bool,played text);
        CREATE TABLE arrow_rank_events157(id text PRIMARY KEY);
        CREATE TABLE arrow_nicknames(player int PRIMARY KEY,nickname text);
        """)
    def execute(self,sql,params=()):
        if 'pg_advisory_xact_lock' in sql:return self.db.execute('SELECT 1')
        sql=sql.replace('%s','?').replace('DEFAULT now()','DEFAULT (now())')
        for days in (30,60):
            sql=sql.replace("now()-interval '%d days'"%days,"'%s'"%(self.now-timedelta(days=days)).isoformat())
        if ';' in sql and not params:
            self.db.executescript(sql);return self.db.execute('SELECT 1')
        return self.db.execute(sql,params)

class Eternal259(unittest.TestCase):
    def setUp(self):
        self.c=DB()
        self.c.execute('INSERT INTO arrow_rank157 VALUES(1,10,1210,7,3,2),(1,11,1320,5,5,1)')
        self.c.execute('INSERT INTO arrow_team189 VALUES(1,10,1160,4,6)')
        for i in range(10):
            self.c.execute('INSERT INTO arrow_performance189 VALUES(1,\'Solo\',%s,4,%s,%s)',(str(i),i<6,self.c.now.isoformat()))
            self.c.execute('INSERT INTO arrow_rank_events157 VALUES(%s)',(str(i),))
        eternal259.migrate(self.c)
    def test_migration(self):
        eternal259.migrate(self.c)
        self.assertEqual(self.c.execute('SELECT rating,wins,losses,streak FROM arrow_rank157 WHERE player=1 AND season=-1').fetchone(),(1320,12,8,1))
        self.assertEqual(self.c.execute('SELECT count(*) FROM arrow_rank157').fetchone()[0],3)
        solo=eternal259.standings(self.c,1,'Solo')
        self.assertEqual(solo['me'][4],1)
        self.assertEqual(solo['lifetime'],[12,8])
        hero=eternal259.standings(self.c,1,'Solo',4)
        self.assertEqual(hero['me'][1:4],[1032,6,4])
        self.assertIsNone(hero['me'][4])
        self.assertEqual(hero['rows'][0][4],1)
        self.assertEqual(eternal259.standings(self.c,1,'Team')['lifetime'],[4,6])
    def test_inactivity_and_return(self):
        self.c.now+=timedelta(days=30)
        self.assertEqual(eternal259.standings(self.c,1,'Solo')['status'],'warning')
        self.c.now+=timedelta(days=30)
        self.assertEqual(eternal259.standings(self.c,1,'Solo')['status'],'inactive')
        self.assertEqual(eternal259.standings(self.c,1,'Solo')['rows'],[])
        for i in range(1,11):
            eternal259.completed(self.c,1,'Solo',4,True)
            self.c.execute('UPDATE arrow_rank157 SET wins=wins+1 WHERE player=1 AND season=-1')
            d=eternal259.standings(self.c,1,'Solo')
            self.assertEqual(d['status'],'returning' if i<10 else 'active')
            self.assertEqual(d['progress'],i)
            self.assertEqual(d['lifetime'],[12+i,8])
        self.assertEqual(eternal259.standings(self.c,1,'Team')['status'],'inactive')
    def test_top100_and_personal_outside(self):
        for p in range(2,107):
            self.c.execute('INSERT INTO arrow_rank157 VALUES(%s,-1,2000,10,0,1)',(p,))
            self.c.execute('INSERT INTO arrow_activity259(player,mode,hero,wins,losses) VALUES(%s,\'Solo\',-1,10,0)',(p,))
        d=eternal259.standings(self.c,1,'Solo')
        self.assertEqual(len(d['rows']),100)
        self.assertEqual(d['total'],106)
        self.assertEqual(d['me'][4],106)
        self.assertEqual([r[4] for r in d['nearby']],[104,105,106])
    def test_placement(self):
        self.c.execute('INSERT INTO arrow_rank157 VALUES(1000,-1,1000,0,11,0)')
        for i in range(9):eternal259.completed(self.c,1000,'Solo',1,False)
        d=eternal259.standings(self.c,1000,'Solo')
        self.assertEqual((d['status'],d['progress']),('placement',9))
        eternal259.completed(self.c,1000,'Solo',1,False)
        self.assertEqual(eternal259.standings(self.c,1000,'Solo')['status'],'active')

if __name__=='__main__':unittest.main()
