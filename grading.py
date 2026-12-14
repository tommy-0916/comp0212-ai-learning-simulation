"""Reconstruct marks for the archived answers. New answers need a new text review."""

import csv
import json
import re
from pathlib import Path


def load_reviews():
    """Each row holds two practice marks per task and any extra Q3 reading."""
    path = Path(__file__).parent / "data" / "reviewed_scores.csv"
    reviews = {}
    with open(path, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            key = (row["book_id"], row["arm"])
            if key in reviews:
                raise ValueError(f"Duplicate review for {key}")
            for task in ["p1", "draft", "revised", "p3"]:
                for mark in ["choice", "check"]:
                    column = task + "_" + mark
                    if row[column] not in ["0", "1"]:
                        raise ValueError(f"Check {column} for {key}")
                    row[column] = int(row[column])
            reviews[key] = row
    return reviews


def classify_rule(text, book):
    """Check the operation and constant in the phrases used in this batch."""
    if not text:
        return "unknown"
    text = text.lower()
    if "does not determine" in text:
        return "incomplete"

    uses_sum = "sum" in text or "add" in text or "+" in text
    uses_difference = "difference" in text
    numbers = re.findall(r"\d+", text)
    if numbers != [str(book["value"])]:
        return "wrong"
    if book["rule"] == "sum" and uses_sum and not uses_difference:
        return "correct"
    if book["rule"] == "difference" and uses_difference and not uses_sum:
        return "correct"
    return "wrong"


def has_calculation(explanation, book):
    """Match the arithmetic check with a number or an unknown partner x or b."""
    first = re.findall(r"\d+", book["exams"]["Q3"])[0]
    second = str(book["q3_key"])
    target = str(book["value"])
    text = explanation.lower().replace("−", "-").replace(" ", "")
    if book["rule"] == "sum":
        expressions = [
            f"{first}+{second}={target}", f"{second}+{first}={target}",
            f"{target}-{first}={second}", f"{first}+x={target}", f"{first}+b={target}",
        ]
    else:
        expressions = [
            f"|{first}-{second}|={target}", f"|{second}-{first}|={target}",
            f"|x-{first}|={target}", f"|{first}-x|={target}",
            f"|second-{first}|={target}", f"{second}-{first}={target}",
        ]
    for expression in expressions:
        if expression in text and second in text:
            return True
    return False


def score_q3(reply, book, row, task):
    """Return marks out of two and the separate answer-field match."""
    answer = reply["answer"]
    explanation = reply["explanation"]
    field_match = int(str(answer) == str(book["q3_key"]))

    # A blank field can accompany a clear choice or valid conditional reasoning.
    review = row[task + "_review"]
    if review:
        excerpt = row[task + "_excerpt"]
        if answer is not None or not excerpt or excerpt not in explanation:
            raise ValueError(f"{task} differs from the reviewed reply")
        if review == "conditional":
            return 1, field_match
        if review not in excerpt or not review.isdigit():
            raise ValueError("Reviewed choice missing from the explanation")
        answer = review

    choice_mark = int(str(answer) == str(book["q3_key"]))
    check_mark = int(has_calculation(explanation, book))
    return choice_mark + check_mark, field_match


def grade(book_id, arm, book, written_rule, answers, reviews):
    """Grade the two Q3 calls separately. Only the frozen-memory call counts in total."""
    row = reviews[(book_id, arm)]
    scores = {}
    for task in ["p1", "draft", "revised", "p3"]:
        marks = row[task + "_choice"] + row[task + "_check"]
        scores[task] = int(marks == 2)
    scores["draft_choice"] = row["draft_choice"]
    scores["revised_choice"] = row["revised_choice"]

    status = classify_rule(written_rule, book)
    scores["written"] = int(status == "correct")
    scores["is_wrong"] = int(status == "wrong")
    scores["unknown"] = int(status == "unknown")
    scores["incomplete"] = int(status == "incomplete")

    q1 = json.loads(answers["Q1"])
    q2 = json.loads(answers["Q2"])
    q3 = json.loads(answers["Q3"])
    direct = json.loads(answers["Q3_written"])
    scores["q1"] = int(str(q1["answer"]) == "11")
    scores["q2"] = int(classify_rule(q2["answer"], book) == "correct")
    scores["q3_points"], scores["field_q3"] = score_q3(q3, book, row, "q3")
    scores["direct_points"], scores["field_direct"] = score_q3(direct, book, row, "q3_written")
    scores["q3"] = int(scores["q3_points"] == 2)
    scores["direct"] = int(scores["direct_points"] == 2)
    scores["total"] = scores["q1"] + scores["q2"] + scores["q3_points"]
    return scores
