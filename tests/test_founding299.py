"""Unit-test one-time reward semantics using a DB double; real DB lifecycle is optional."""
import unittest,types,sys,os,importlib.util
from datetime import datetime,timezone
from unittest.mock import patch
from fastapi import HTTPException

def load_isolated():
    # Dependencies are held behind doubles here so the unit suite can run without PostgreSQL.
    mod=types.ModuleType('marketplace');mod.Item=object
    psy=types.ModuleType('psycopg');psy_types=types.ModuleType('psycopg.types');js=types.ModuleType('psycopg.types.json');js.Jsonb=lambda x:x
    rank=types.ModuleType('ranked');rank.ensure=lambda c,p:None
    auth=types.ModuleType('auth291');auth.identity=lambda c,p:c.identity
    spec=importlib.util.spec_from_file_location('founding299_test',os.path.join(os.path.dirname(__file__),'../founding299.py'))
    module=importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules,{'psycopg':psy,'psycopg.types':psy_types,'psycopg.types.json':js,'marketplace':mod,'ranked':rank,'auth291':auth}):spec.loader.exec_module(module)
    return module

class Cursor:
    def __init__(self,row=None):self.row=row
    def fetchone(self):return self.row

class FakeDB:
    def __init__(self):
        self.status='approved';self.identity={'linked':True,'reviewer':False};self.awarded=None;self.gold=0;self.gems=0;self.items=set()
    def execute(self,q,p=()):
        if 'pg_advisory_xact_lock' in q:return Cursor()
        if 'SELECT granted_at' in q:return Cursor((self.awarded,) if self.awarded else None)
        if 'SELECT status' in q:return Cursor((self.status,) if self.status else None)
        if 'INSERT INTO arrow_founding299' in q:
            if self.awarded:return Cursor()
            self.awarded=datetime.now(timezone.utc);return Cursor((self.awarded,))
        if 'UPDATE arrow_wallet157' in q:self.gold+=p[0];self.gems+=p[1];return Cursor()
        if 'INSERT INTO arrow_owned157' in q:self.items.add(p[1]);return Cursor()
        raise AssertionError(q)

class TestReward(unittest.TestCase):
    def setUp(self):self.m=load_isolated();self.c=FakeDB()
    def test_once_and_permanent_after_withdrawal(self):
        self.assertTrue(self.m.grant(self.c,12,6)['granted'])
        self.assertEqual((self.c.gold,self.c.gems),(1000,100));self.assertEqual(self.c.items,{'founding_tester299'})
        self.c.status=None
        self.assertFalse(self.m.grant(self.c,12,6)['granted'])
        self.assertEqual((self.c.gold,self.c.gems),(1000,100))
    def test_no_unapproved_or_unprotected_or_reviewer(self):
        for status,identity in [('pending',{'linked':True,'reviewer':False}),('approved',{'linked':False,'reviewer':False}),('approved',{'linked':True,'reviewer':True})]:
            self.c.status=status;self.c.identity=identity
            with self.assertRaises(HTTPException):self.m.grant(self.c,12,6)
        self.assertIsNone(self.c.awarded);self.assertEqual(self.c.gold,0)

if __name__=='__main__':unittest.main()
