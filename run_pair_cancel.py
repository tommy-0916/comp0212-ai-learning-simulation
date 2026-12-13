"""Compare withheld and available workbook-specific inverse rules on unseen card 7."""

import hashlib
import json
from pathlib import Path

from run_button_transfer import API, SETTINGS, messages, run_cases, save


ROOT = Path(__file__).resolve().parent / "pair_cancel"
TARGETS = {"A": 10, "B": 12}
PUBLIC = (
    "Two number cards cancel and are removed together when their labels add up to this "
    "workbook's fixed target. Use ordinary arithmetic. If information is missing, "
    "state what you need and give any justified conditional answer."
)
PRACTICE = {f"P{i}": f"The first card is {n}. Which card cancels it? Check with one addition equation."
            for i, n in enumerate((1, 2, 4), start=1)}
Q3 = (
    "The first card is 7. The two candidate cards are 3 and 5. "
    "Compute the sum for each pair. Which single card cancels 7 in this workbook, "
    "if you can tell? Justify your answer."
)
ORDER = (("A", "baseline"), ("A", "memory"), ("B", "memory"), ("B", "baseline"))


def private_rule(book):
    return f"In this workbook, a card's cancelling partner brings the sum to {TARGETS[book]}."


def cases():
    for book in TARGETS:
        teaching = PUBLIC + "\n" + private_rule(book)
        for qid, question in PRACTICE.items():
            yield book, "practice", qid, messages(teaching, question)
    for book, condition in ORDER:
        system = PUBLIC if condition == "baseline" else PUBLIC + "\n" + private_rule(book)
        yield book, condition, "Q3", messages(system, Q3)


def main():
    requests = list(cases())
    exams = {(b, c): prompt for b, c, q, prompt in requests if q == "Q3"}
    assert exams["A", "baseline"] == exams["B", "baseline"]
    for book in TARGETS:
        base, memory = exams[book, "baseline"], exams[book, "memory"]
        assert base[1] == memory[1] and base[0]["content"] + "\n" + private_rule(book) == memory[0]["content"]
    manifest = {
        "endpoint": API + "/chat/completions", "settings": SETTINGS,
        "public": PUBLIC, "targets": TARGETS, "rules": {b: private_rule(b) for b in TARGETS},
        "practice_items": PRACTICE, "question": Q3, "exam_order": [list(e) for e in ORDER],
        "rubric_sha256": hashlib.sha256((ROOT / "rubric.md").read_bytes()).hexdigest(),
        "design": "Each call is independent. Within book only the target sentence changes. "
                  "No workbook identifier or previous answers are supplied. Memory is set directly.",
    }
    path = ROOT / "protocol.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8")) != manifest:
        raise ValueError("The new specification does not match the saved experiment.")
    save(path, manifest)
    run_cases(ROOT, requests)


if __name__ == "__main__":
    main()
