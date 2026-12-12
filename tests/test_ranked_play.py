import unittest

from ranked_play import BOARDS, RankBoard, new_board
from team import parse_puzzle


class RankedPlayTests(unittest.TestCase):
    def test_pool_has_solvable_dependency_first_boards(self):
        self.assertEqual(len(BOARDS), 48)
        for shape in ('Tree','Castle','Galaxy'):
            self.assertEqual(sum(board['shape'] == shape for board in BOARDS), 16)
        for shape in ('Tree', 'Castle', 'Galaxy'):
            self.assertGreaterEqual(sum(board['shape'] == shape and sum(len(p['cells']) >= 25 for p in board['paths']) >= 2
                                        for board in BOARDS), 8)
        room = {}
        for _ in BOARDS:
            puzzle, blockers = new_board(room)
            self.assertIn(puzzle['shape'], ('Tree','Castle','Galaxy'))
            self.assertIn(sum(not hits for hits in blockers), [2, 3, 4])
            self.assertLessEqual(sum(map(len, blockers)), 499)
            self.assertGreaterEqual(sum(len(path['cells']) >= 20 for path in puzzle['paths']), 10)
            self.assertEqual(sum(path['ultra'] for path in puzzle['paths']), 1)
            pending = set(range(100))
            depth = 0
            while pending:
                ready = {i for i in pending if not pending.intersection(blockers[i])}
                self.assertTrue(ready)
                pending -= ready
                depth += 1
            self.assertLessEqual(depth, 78)
        self.assertEqual(len(room['rank_boards']), 48)

    def test_ranked_parser_rejects_unrecognized_shape_names(self):
        raw = dict(BOARDS[0], shape='unknown')
        clean, _ = parse_puzzle(raw)
        self.assertNotIn('shape', clean)

    def setUp(self):
        self.board = RankBoard({'paths': [{'cells': [[i, 0]]} for i in range(8)]},
                               [[1], [], [1], [1], [1], [], [], []], 0)
        self.start = self.board.last_input

    def move(self, action, value, delay=.2):
        self.start += delay
        return self.board.move({'seq': self.board.sequence + 1, 'action': action, 'value': value}, self.start)

    def test_duplicate_blocker_shield_and_rebirth_are_server_derived(self):
        self.move('skill', 2)
        self.move('arrow', 0)
        self.assertEqual(self.board.lives, 3)
        self.assertEqual(sum(self.board.shields), 0)
        self.move('arrow', 0)
        self.assertEqual(self.board.lives, 3)
        for i in (2, 3, 4):
            self.move('arrow', i)
        self.assertEqual(self.board.lives, 1)
        self.assertTrue(self.board.used[3])
        self.assertIsNone(self.board.move({'seq': 1, 'action':'arrow', 'value':1}, self.start))
        self.assertIn(1, self.board.alive)

    def test_targeted_use_cannot_be_replayed_and_unblocks_arrows(self):
        self.move('skill', 0)
        self.move('arrow', 1)
        self.assertNotIn(1, self.board.alive)
        self.assertEqual(self.move('skill', 0)[0], 'Ability unavailable')
        self.move('arrow', 0)
        self.assertNotIn(0, self.board.alive)
        self.assertEqual(self.board.lives, 3)
        self.assertEqual(self.move('finish', True)[0], 'Move unavailable')
        self.assertEqual(len(self.board.alive), 6)

    def test_collision_color_persists_after_blocker_releases(self):
        self.move('arrow', 0)
        self.assertEqual(self.board.snapshot(self.start)['red'], [0])
        self.move('arrow', 1)
        self.assertIsNone(self.board.blocker(0, self.start))
        self.assertEqual(self.board.snapshot(self.start)['red'], [0])
        self.move('arrow', 0)
        self.assertEqual(self.board.snapshot(self.start)['red'], [])

    def test_rate_limit_rejects_move_without_corrupting_sequence(self):
        for _ in range(8):
            self.move('invalid', 0, 0)
        self.assertIn('Wait', self.move('arrow', 1, 0)[0])
        self.assertIn(1, self.board.alive)
        self.move('arrow', 1)
        self.assertNotIn(1, self.board.alive)
