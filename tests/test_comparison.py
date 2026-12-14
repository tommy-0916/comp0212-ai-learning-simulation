"""Regression checks on matched groups and numerical families."""

import random
import unittest

from simulation import run_experiment
from supplementary.checks import check_memories, compare_table
from supplementary.intervals import paired_intervals
from supplementary.sensitivity import replay


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scores, cls.memories = run_experiment()

    def test_unordered_records(self):
        shuffled = self.scores.copy()
        random.Random(99).shuffle(shuffled)
        self.assertEqual(paired_intervals(shuffled, 200), paired_intervals(self.scores, 200))
        self.assertEqual(replay(shuffled, 200), replay(self.scores, 200))

    def test_broken_pairs(self):
        for rows in [self.scores[1:], self.scores[1:] + [self.scores[-1]]]:
            with self.assertRaises(ValueError):
                paired_intervals(rows, 10)
            with self.assertRaises(ValueError):
                replay(rows, 10)

    def test_modified_mark(self):
        altered = self.scores.copy()
        altered[0] = altered[0].copy()
        altered[0]["total"] += 1
        with self.assertRaises(ValueError):
            compare_table(altered, "analysis/by_trajectory.csv", ["book", "arm"], 25)

    def test_modified_memory(self):
        altered = self.memories.copy()
        altered[0] = altered[0].copy()
        altered[0]["exam_memory"] = "different rule"
        with self.assertRaises(ValueError):
            check_memories(altered)
