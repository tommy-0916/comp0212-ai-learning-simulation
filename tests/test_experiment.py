"""Small, offline checks for the classroom demonstration."""

import math
import unittest

from analysis import compute_summary
from grading import load_reviews, score_q3
from learning_model import exam_memory, update_knowledge
from questions import make_workbooks
from recordings import RECORDS
from simulation import run_experiment
from student_agent import take_exam


class LearningTests(unittest.TestCase):
    def test_repeated_updates(self):
        knowledge = 0.0
        for unit in range(1, 4):
            knowledge = update_knowledge(knowledge, 0.25, 1)
            self.assertAlmostEqual(knowledge, 1 - math.exp(-0.25 * unit))

    def test_no_learning(self):
        self.assertAlmostEqual(update_knowledge(0.2, 0, 1), 0.2)
        self.assertAlmostEqual(update_knowledge(0.2, 0.25, 0), 0.2)
        self.assertEqual(update_knowledge(1.0, 0.25, 1), 1.0)
        with self.assertRaises(ValueError):
            update_knowledge(0.2, -0.1, 1)

    def test_recall_boundary_and_missing_rule(self):
        self.assertIsNone(exam_memory("sum 40", 0.5, 0.5))
        self.assertEqual(exam_memory("sum 40", 0.49, 0.5), "sum 40")
        self.assertIsNone(exam_memory(None, 0.2, 0.5))

    def test_same_exam_different_keys(self):
        books = make_workbooks()
        self.assertEqual(len(books), 60)
        for book in books.values():
            family = book["family"]
            first = books[family + "-sum"]
            second = books[family + "-difference"]
            self.assertEqual(first["exams"], second["exams"])
            self.assertNotEqual(first["q3_key"], second["q3_key"])
            self.assertEqual(first["seed"], second["seed"])

    def test_reject_changed_exam_and_memory(self):
        folder = RECORDS / "F06-difference" / "ai_tutor"
        questions = make_workbooks()["F06-difference"]["exams"]
        with self.assertRaises(ValueError):
            take_exam(folder, questions, "sum 40", None)
        questions["Q1"] = "Different question"
        with self.assertRaises(ValueError):
            take_exam(folder, questions, None, None)

    def test_protect_full_text_review(self):
        book = make_workbooks()["F06-difference"]
        row = load_reviews()["F06-difference", "ai_tutor"]
        new_reply = {"answer": None, "explanation": "I cannot tell."}
        with self.assertRaises(ValueError):
            score_q3(new_reply, book, row, "q3_written")

    def test_recall_and_grades(self):
        scores, memories = run_experiment()
        self.assertEqual(len(scores), 180)
        draws = {}
        for score, trace in zip(scores, memories):
            family = score["family"]
            if family in draws:
                self.assertEqual(trace["draw"], draws[family])
            draws[family] = trace["draw"]
            self.assertEqual(score["total"], score["q1"] + score["q2"] + score["q3_points"])
        self.assertEqual(len(draws), 30)
        summary = compute_summary(scores)
        self.assertEqual([row["written"] for row in summary], [52, 53, 56])
        self.assertEqual([row["q3"] for row in summary], [32, 34, 34])
        self.assertEqual([row["total"] for row in summary], [156, 163, 162])
