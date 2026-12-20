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


if __name__ == "__main__":
    unittest.main()
