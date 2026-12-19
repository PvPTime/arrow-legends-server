import unittest
from ranked_play import RankBoard
class Ability212(unittest.TestCase):
    def board(self,hero):
        return RankBoard({'paths':[{'cells':[[j,i] for j in range(i+1)]} for i in range(6)]},[[1],[],[1],[],[],[]],hero)
    def test_longest(self):
        b=self.board(4); self.assertEqual(b.ability(2,1)[1],[5,4]); self.assertEqual(b.snapshot(100)['permanent_hints'],[4,5]); b.remove(5,100); self.assertEqual(b.snapshot(100)['permanent_hints'],[4])
    def test_future(self):
        b=self.board(7); self.assertEqual(len(b.ability(2,1)[1]),3); self.assertEqual(len(b.snapshot(500)['permanent_hints']),3)
    def test_passive(self):
        b=self.board(7); b.tap(0,1); self.assertEqual(b.lives,3); b.tap(2,2); self.assertEqual(b.lives,2); self.assertEqual(b.second_chance,1)
    def test_passive_no_timer(self):
        b=self.board(7); b.tap(0,1); b.tap(2,9999); self.assertEqual(b.lives,2); self.assertEqual(b.snapshot(9999)["second_chance_remaining"],0)
    def test_passive_upgrade(self):
        b=self.board(7); b.xp=1450; b.tap(0,1); b.tap(2,2); self.assertEqual(b.lives,3); self.assertEqual(b.snapshot(2)["second_chance_remaining"],0)
    def test_frozen(self):
        b=self.board(7); b.ability(3,1); b.tap(1,2); self.assertIsNone(b.blocker(0,999)); self.assertIn(1,b.alive); self.assertEqual(b.snapshot(999)['frozen'],[1]); b.tap(3,999); self.assertEqual(b.snapshot(999)['frozen'],[1,3]); b.tap(0,1000); self.assertNotIn(0,b.alive)
if __name__=='__main__':unittest.main()
