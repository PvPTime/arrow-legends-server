import unittest
from types import SimpleNamespace
from coop203 import winner,board,groups
from prestige203 import threshold

class Coop(unittest.TestCase):
    def test_decisions(self):
        def outcome(hp,finished):
            return winner([SimpleNamespace(lives=int(x)) for x in hp],{i:t for t,i in enumerate(finished)})
        for hp,order,result in [('1111',[0,2],None),('1111',[0,2,1],0),('1111',[0,2,3],1),
                                 ('0011',[],1),('1100',[],0),('0111',[1],0),('0111',[2,1],1),
                                 ('1110',[2],1),('1110',[0,2],0),('0101',[1],0)]:
            self.assertEqual(outcome(hp,order),result)
    def test_sizes(self):
        for k,size in [('story',80),('new',80),('legends',230)]:
            p,b=board(k,{})
            self.assertEqual(len(b),size)
        self.assertEqual(len(groups['story']),5000)
    def test_curve(self):
        self.assertEqual([threshold(i)//75 for i in [2,5,10,20,30,50,100]],[20,200,870,3670,8400,23660,95590])
