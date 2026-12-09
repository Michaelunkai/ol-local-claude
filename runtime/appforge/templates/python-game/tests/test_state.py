"""Unit tests for pure logic. No window, no pygame."""
import os
import tempfile
import unittest

from game import config as C
from game import state as S
from game import storage


def _started_game():
    g = S.Game(seed=1)
    g.start()
    g.items = []
    return g


def _drop_on_player(g, kind):
    x = g.player_x + C.PLAYER_W / 2 - C.ITEM_SIZE / 2
    g.items = [{"kind": kind, "x": x, "y": C.PLAYER_Y - 1, "w": C.ITEM_SIZE, "h": C.ITEM_SIZE}]


class CollisionTests(unittest.TestCase):
    def test_overlapping_rects_collide(self):
        self.assertTrue(S.rects_overlap((0, 0, 10, 10), (5, 5, 10, 10)))

    def test_separate_rects_do_not_collide(self):
        self.assertFalse(S.rects_overlap((0, 0, 10, 10), (20, 0, 10, 10)))

    def test_touching_edges_do_not_collide(self):
        self.assertFalse(S.rects_overlap((0, 0, 10, 10), (10, 0, 10, 10)))


class ScoringTests(unittest.TestCase):
    def test_catching_coin_scores_and_removes_it(self):
        g = _started_game()
        _drop_on_player(g, "coin")
        g.step(C.FIXED_DT)
        self.assertEqual(g.score, C.COIN_POINTS)
        self.assertEqual(g.items, [])

    def test_catching_rock_costs_a_life_not_points(self):
        g = _started_game()
        _drop_on_player(g, "rock")
        g.step(C.FIXED_DT)
        self.assertEqual(g.lives, C.START_LIVES - 1)
        self.assertEqual(g.score, 0)

    def test_items_missed_below_screen_are_dropped(self):
        g = _started_game()
        g.items = [{"kind": "coin", "x": 0.0, "y": float(C.HEIGHT - 1),
                    "w": C.ITEM_SIZE, "h": C.ITEM_SIZE}]
        g.step(C.FIXED_DT)
        self.assertEqual(g.items, [])
        self.assertEqual(g.score, 0)


class LevelTests(unittest.TestCase):
    def test_level_goes_up_every_ten_points(self):
        self.assertEqual(S.level_for_score(0), 1)
        self.assertEqual(S.level_for_score(9), 1)
        self.assertEqual(S.level_for_score(10), 2)
        self.assertEqual(S.level_for_score(25), 3)

    def test_fall_speed_rises_with_level(self):
        self.assertGreater(S.fall_speed(3), S.fall_speed(1))


class LifecycleTests(unittest.TestCase):
    def test_title_screen_ignores_steps(self):
        g = S.Game(seed=1)
        g.step(0.5, right=True)
        self.assertEqual(g.state, S.TITLE)
        self.assertEqual(g.score, 0)

    def test_game_over_when_lives_run_out_and_best_is_kept(self):
        g = _started_game()
        g.lives = 1
        g.score = 40
        _drop_on_player(g, "rock")
        g.step(C.FIXED_DT)
        self.assertEqual(g.state, S.OVER)
        self.assertEqual(g.high_score, 40)

    def test_player_stays_on_screen(self):
        g = _started_game()
        for _ in range(600):
            g.step(C.FIXED_DT, left=True)
        self.assertEqual(g.player_x, 0)
        for _ in range(600):
            g.step(C.FIXED_DT, right=True)
        self.assertEqual(g.player_x, g.width - C.PLAYER_W)


class StorageTests(unittest.TestCase):
    def test_best_score_round_trip_keeps_the_maximum(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "hs.json")
            storage.save_high(50, p)
            storage.save_high(20, p)
            self.assertEqual(storage.load_high(p), 50)

    def test_corrupt_file_reads_as_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "hs.json")
            with open(p, "w", encoding="utf-8") as f:
                f.write("{not json")
            self.assertEqual(storage.load_high(p), 0)


class AutopilotTests(unittest.TestCase):
    def test_autopilot_moves_toward_a_coin(self):
        g = _started_game()
        g.player_x = 0.0
        g.items = [{"kind": "coin", "x": 400.0, "y": 100.0, "w": C.ITEM_SIZE, "h": C.ITEM_SIZE}]
        left, right = g.autopilot()
        self.assertTrue(right)
        self.assertFalse(left)


if __name__ == "__main__":
    unittest.main()
