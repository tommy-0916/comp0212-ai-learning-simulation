import json
import unittest
from dataclasses import FrozenInstanceError

from memory_rules import FrozenMemory, canonical_memory, exam_requests, memory_request, validate_memory


class MemoryRulesTests(unittest.TestCase):
    def test_request_contains_only_sampled_rules_for_the_assigned_book(self):
        for book, distance, other in (("A", "two positions", "three positions"),
                                     ("B", "three positions", "two positions")):
            with self.subTest(book=book):
                req = memory_request(book, ("star",))
                spec = req["response_format"]["json_schema"]
                schema = spec["schema"]
                self.assertTrue(spec["strict"])
                self.assertFalse(schema["additionalProperties"])
                self.assertEqual(schema["required"], ["star"])
                self.assertEqual(set(schema["properties"]), {"star"})
                phrases = schema["properties"]["star"]["enum"]
                self.assertEqual(len(set(phrases)), 2)
                self.assertTrue(all(distance in phrase for phrase in phrases))
                wire = json.dumps(req, ensure_ascii=False)
                self.assertNotIn(other, wire)
                self.assertNotIn("opposite", wire)
                self.assertEqual(validate_memory(book, ("star",), json.dumps({"star": phrases[1]})).rules,
                                 (phrases[1],))

    def test_validation_rejects_dropped_rules_fabrication_extras_and_duplicates(self):
        inverse, star = canonical_memory("A", ("inverse", "star")).rules
        other_star = canonical_memory("B", ("star",)).rules[0]
        for raw in (
            json.dumps({"star": star}),
            json.dumps({"inverse": inverse, "star": other_star}),
            json.dumps({"inverse": inverse, "star": star + " The exam answer is 2."}),
            json.dumps({"inverse": inverse, "star": star, "answer": "text"}),
            json.dumps({"inverse": inverse, "star": [star]}),
            json.dumps({"inverse": inverse, "star": 4}),
            '{"inverse": "wrong", "inverse": ' + json.dumps(inverse) + ', "star": ' + json.dumps(star) + '}',
            'null',
            '[]',
            'invalid JSON',
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                validate_memory("A", ("inverse", "star"), raw)
        with self.assertRaises(ValueError):
            validate_memory("A", ("inverse",), json.dumps({"inverse": inverse, "star": star}))

    def test_snapshot_is_immutable_and_canonically_ordered(self):
        inverse, star = canonical_memory("A", ("star", "inverse")).rules
        raw = json.dumps({"star": star, "inverse": inverse})
        memory = validate_memory("A", ("star", "inverse"), raw)
        self.assertEqual(memory.rules, (inverse, star))
        with self.assertRaises(FrozenInstanceError):
            memory.rules = ()
        for bad in ((inverse, inverse), (star, inverse), (star, "new rule"), [inverse]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                FrozenMemory(bad)

    def test_empty_and_omitted_skills_do_not_reveal_workbook_or_hidden_rules(self):
        self.assertEqual(validate_memory("A", (), "{}"), FrozenMemory(()))
        self.assertEqual(memory_request("A", ())["response_format"]["json_schema"]["schema"]["required"], [])
        for selected in ((), ("inverse",)):
            with self.subTest(skills=selected):
                self.assertEqual(memory_request("A", selected), memory_request("B", selected))
                a = exam_requests(canonical_memory("A", selected))
                self.assertEqual(a, exam_requests(canonical_memory("B", selected)))
                wire = json.dumps(a, ensure_ascii=False).lower()
                for private in ("two positions", "three positions", "workbook", "learning rate", "treatment"):
                    self.assertNotIn(private, wire)

    def test_each_exam_item_has_its_own_context_and_the_same_memory(self):
        memory = canonical_memory("B", ("inverse", "star"))
        exam = exam_requests(memory)
        self.assertEqual(list(exam), ["Q1", "Q2", "Q3"])
        self.assertEqual(len({req["messages"][0]["content"] for req in exam.values()}), 1)
        for req in exam.values():
            self.assertEqual([msg["role"] for msg in req["messages"]], ["system", "user"])
            self.assertTrue(req["messages"][0]["content"].endswith("\n".join(memory.rules)))
        self.assertIn("−7", exam["Q1"]["messages"][1]["content"])
        self.assertNotIn("★", exam["Q1"]["messages"][1]["content"])
        self.assertIn("From 0", exam["Q2"]["messages"][1]["content"])
        self.assertNotIn("fewest", exam["Q2"]["messages"][1]["content"])
        self.assertIn("fewest", exam["Q3"]["messages"][1]["content"])
        self.assertNotIn("−7", exam["Q3"]["messages"][1]["content"])
        exam["Q1"]["messages"].append({"role": "assistant", "content": "earlier answer"})
        self.assertEqual(len(exam["Q2"]["messages"]), 2)

    def test_invalid_rule_selections_fail_early(self):
        for book, skills in (("C", ()), ("A", ("hidden",)), ("B", ("star", "star")), ("A", "star")):
            with self.subTest(book=book, skills=skills), self.assertRaises(ValueError):
                memory_request(book, skills)


if __name__ == "__main__":
    unittest.main()
