import unittest
from ranked_play import RankBoard
class Recovery(unittest.TestCase):
 def test_two_recoveries(self):
  b=RankBoard({'paths':[{'cells':[[i,0]]} for i in range(8)]},[[7]]*7+[[]],1)
  now=b.last_input
  for i in range(5):
   now+=1
   b.move({'seq':b.sequence+1,'action':'arrow','value':i},now)
   if i in (2,3):
    self.assertEqual(b.lives,0)
    self.assertFalse(b.recovery_tick(now+4.99))
    self.assertTrue(b.recovery_tick(now+5))
    self.assertEqual(b.lives,1)
    now+=5
  self.assertEqual(b.recoveries,2)
  self.assertEqual(b.lives,0)
  self.assertFalse(b.recover_until)
