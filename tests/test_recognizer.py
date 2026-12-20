"""Reconocedor de secuencias (ESQUEMA M2.T1, M8.T1.S1). Lógica pura, sin ratón.
Correr: python3 -m unittest tests.test_recognizer -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine"))
from recognizer import Recognizer  # noqa: E402


def draw(rec, *strokes, step=5):
    """strokes = (dx, dy) en unidades; se trocean en pasos como llegan del ratón."""
    for dx, dy in strokes:
        n = max(1, max(abs(dx), abs(dy)) // step)
        for i in range(n):
            rec.feed(dx // n + (dx % n if i == n - 1 else 0), dy // n + (dy % n if i == n - 1 else 0))
    return rec.sequence


class RecognizerTest(unittest.TestCase):
    def rec(self):
        return Recognizer(segment_min=40, max_segments=6)

    def test_short_and_long_give_the_same_sequence(self):
        self.assertEqual(draw(self.rec(), (0, 60)), "D")
        self.assertEqual(draw(self.rec(), (0, 900)), "D")
        self.assertEqual(draw(self.rec(), (0, 50), (60, 0)), "DR")
        self.assertEqual(draw(self.rec(), (0, 800), (700, 0)), "DR")

    def test_shapes_from_the_reference_image(self):
        self.assertEqual(draw(self.rec(), (120, 0), (0, 120)), "RD")          # Reload
        self.assertEqual(draw(self.rec(), (0, 120), (120, 0), (0, -120)), "DRU")  # New tab
        self.assertEqual(draw(self.rec(), (0, -120), (-120, 0)), "UL")         # previous tab
        self.assertEqual(draw(self.rec(), (-120, 0), (120, 0)), "LR")          # Restore tab
        self.assertEqual(draw(self.rec(), (0, -150), (0, 150)), "UD")          # Scroll to bottom

    def test_hand_jitter_adds_no_letter(self):
        rec = self.rec()
        for i in range(40):                       # bajar 400 temblando ±15 en X
            rec.feed(15 if i % 2 else -15, 10)
        self.assertEqual(rec.sequence, "D")

    def test_diagonal_takes_the_dominant_axis(self):
        self.assertEqual(draw(self.rec(), (100, 60)), "R")
        self.assertEqual(draw(self.rec(), (-30, -100)), "U")

    def test_below_segment_min_is_empty_and_invalid(self):
        rec = self.rec()
        draw(rec, (0, 30))
        self.assertEqual(rec.sequence, "")
        self.assertFalse(rec.valid)

    def test_too_many_segments_is_invalid(self):
        rec = Recognizer(segment_min=40, max_segments=3)
        draw(rec, (100, 0), (0, 100), (-100, 0), (0, -100))
        self.assertEqual(rec.sequence, "RDL")
        self.assertTrue(rec.overflow)
        self.assertFalse(rec.valid)

    def test_feed_reports_only_new_letters(self):
        rec = self.rec()
        changes = [rec.feed(0, 10) for _ in range(10)]
        self.assertEqual(changes.count(True), 1)


class DiagonalTest(unittest.TestCase):
    """C3b: 9=↗ 7=↖ 3=↘ 1=↙ con diagonals=True."""

    def rec(self, **kw):
        return Recognizer(segment_min=40, max_segments=6, diagonals=True, **kw)

    def test_long_diagonals(self):
        self.assertEqual(draw(self.rec(), (300, -300)), "9")
        self.assertEqual(draw(self.rec(), (-300, -300)), "7")
        self.assertEqual(draw(self.rec(), (300, 300)), "3")
        self.assertEqual(draw(self.rec(), (-300, 300)), "1")

    def test_short_lone_diagonal_counts_on_release(self):
        rec = self.rec()
        draw(rec, (50, -50))
        self.assertEqual(rec.sequence, "9")
        self.assertTrue(rec.valid)

    def test_rounded_corner_of_an_l_is_not_a_diagonal(self):
        # ↓, una esquina redondeada de un tramo, →
        self.assertEqual(draw(self.rec(), (0, 200), (45, 45), (200, 0)), "DR")
        self.assertEqual(draw(self.rec(), (0, -200), (45, -45), (200, 0)), "UR")

    def test_diagonal_inside_a_gesture(self):
        self.assertEqual(draw(self.rec(), (0, -200), (200, -200)), "U9")
        self.assertEqual(draw(self.rec(), (200, 200), (0, -200)), "3U")

    def test_near_axis_is_still_straight(self):
        self.assertEqual(draw(self.rec(), (200, 80)), "R")      # 22°: recta
        self.assertEqual(draw(self.rec(), (60, -200)), "U")     # 17° del eje: recta

    def test_off_is_the_old_behaviour(self):
        self.assertEqual(draw(Recognizer(40, 6), (300, -300)), "R")
        self.assertEqual(draw(Recognizer(40, 6), (0, 200), (45, 45), (200, 0)), "DR")

    def test_end_hook_is_not_a_diagonal(self):
        # un solo tramo inclinado al final, detrás de otras letras: el gancho al soltar
        self.assertEqual(draw(self.rec(), (0, 200), (50, -50)), "D")

    def test_diagonal_past_the_limit_is_invalid(self):
        rec = Recognizer(segment_min=40, max_segments=2, diagonals=True)
        draw(rec, (0, 200), (200, 0), (200, -200))
        self.assertEqual(rec.sequence, "DR")
        self.assertTrue(rec.overflow)
        self.assertFalse(rec.valid)


if __name__ == "__main__":
    unittest.main()
