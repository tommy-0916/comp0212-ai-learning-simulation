"""Make two workbooks from each row of data/families.csv."""

import csv
import random
from pathlib import Path


def partner_cards(first, total, gap, weighted_total, level):
    # Solve each proposed rule for the second card.
    cards = {"sum": total - first, "difference": first + gap}
    if level != "easy":
        cards["weighted"] = weighted_total - 2 * first
    return cards


def make_book(row, rule):
    family = row["family"]
    level = row["level"]
    first = int(row["first"])
    partner = int(row["partner"])
    total = first + partner
    gap = partner - first
    weighted_total = 2 * first + partner

    # P1 fits all the proposals. P2 selects just one of them.
    proposals = [f"sum {total}", f"absolute difference {gap}"]
    if level != "easy":
        proposals.append(f"twice the first label plus the second equals {weighted_total}")

    second = int(row["p2_first"])
    if rule not in ("sum", "difference"):
        raise ValueError("The key must specify sum or difference.")
    if rule == "sum":
        target = total
        correct = total - second
        distractor = second + gap
    else:
        target = gap
        correct = second + gap
        distractor = total - second

    # The same shuffle and exam prompt apply to both versions of this family.
    generator = random.Random(int(row["shuffle_seed"]))
    generator.shuffle(proposals)
    practice = int(row["p3_first"])
    exam = int(row["q3_first"])
    practice_keys = partner_cards(practice, total, gap, weighted_total, level)
    exam_keys = partner_cards(exam, total, gap, weighted_total, level)
    p3_cards = list(practice_keys.values())
    q3_cards = list(exam_keys.values())
    generator.shuffle(p3_cards)
    generator.shuffle(q3_cards)

    p1 = f"Cards {first} and {partner}, in that order, cancel. The proposed rules are "
    p1 += ", ".join(proposals) + ". Which rules still fit this example? Check each one."

    p2 = f"In our workbook the ordered pair ({second}, {correct}) also cancels. "
    if level == "hard":
        extra = f"A different workbook records the pair ({second}, {distractor}) as successful. "
        if int(family[1:]) % 2 == 0:
            p2 = extra + p2
        else:
            p2 += extra
    p2 += "Which single proposed rule fits our workbook? "
    p2 += "Explain how you can exclude each alternative."

    p3 = f"The first card is {practice}. Choose its partner from {p3_cards} in this workbook. "
    p3 += "Check the choice using the rule."
    q3 = f"A new first card is {exam}. The candidate second cards are {q3_cards}. "
    q3 += "Which single card cancels it in this workbook, if you can tell? "
    q3 += "Justify your answer, or give the conditional possibilities."

    return {
        "family": family, "level": level, "rule": rule, "value": target,
        "first": [first, partner], "second": [second, correct],
        "practice": [p1, p2, p3],
        "exams": {
            "Q1": "What is 8 + 3?",
            "Q2": "State the cancelling rule for this workbook, including its number.",
            "Q3": q3
        },
        "p3_choices": p3_cards, "p3_key": practice_keys[rule],
        "q3_choices": q3_cards, "q3_key": exam_keys[rule],
        "seed": int(row["recall_seed"])
    }


def make_workbooks():
    books = {}
    path = Path(__file__).parent / "data" / "families.csv"
    with open(path, encoding="utf-8") as source:
        for row in csv.DictReader(source):
            for rule in ["difference", "sum"]:
                book_id = row["family"] + "-" + rule
                if book_id in books:
                    raise ValueError("Repeated workbook: " + book_id)
                books[book_id] = make_book(row, rule)
    return books
