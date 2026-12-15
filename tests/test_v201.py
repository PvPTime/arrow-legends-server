import unittest
from ranked_play import ranked_board,RankBoard,legends_board

class Ranked201(unittest.TestCase):
    def test_pool(self):
        room={}
        seeds=set()
        for _ in range(30):
            puzzle,_=ranked_board(room)
            self.assertEqual(puzzle['shape'],'Arrow Legends')
            self.assertEqual(len(puzzle['paths']),200)
            self.assertEqual(puzzle['catalog'],224)
            seeds.add(puzzle['seed'])
        self.assertEqual(len(seeds),30)

    def test_vision(self):
        b=RankBoard(*legends_board(20),2)
        now=b.last_input
        b.move(dict(seq=1,action='skill',value=1),now)
        self.assertTrue(1<=len(b.vision)<=3)
        for seq in range(2,15):
            marked=set(b.snapshot(now)['vision'])
            self.assertEqual(marked,b.vision&b.alive)
            self.assertTrue(marked<=set(b.safe(now)))
            old=b.vision.copy()
            now+=.2
            b.move(dict(seq=seq,action='arrow',value=b.safe(now)[0]),now)
            self.assertTrue(old<=b.vision)
        self.assertEqual(len(b.vision),5)
    def test_intervention(self):
        for hp in (1,2,3):
            b=RankBoard(*legends_board(0),9)
            b.lives=hp
            for seq in (1,2):
                b.move(dict(seq=seq,action='skill',value=3),b.last_input+.2)
                self.assertEqual(b.lives,hp+2)
            self.assertLess(len(b.alive),230)
