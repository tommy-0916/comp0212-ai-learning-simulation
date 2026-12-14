"""One shared draft, three forms of review and an independent exam."""

from grading import grade, load_reviews
from learning_model import draw_for_family, exam_memory, update_knowledge
from questions import make_workbooks
from recordings import INSTRUCTIONS, RECORDS
from student_agent import first_attempt, finish_practice, take_exam


def run_experiment():
    books = make_workbooks()
    reviews = load_reviews()
    if len(books) != 60 or len(reviews) != 180:
        raise ValueError("Expected 60 workbooks and three reviews per workbook.")

    draws = {}
    results = []
    memories = []

    for book_id, book in books.items():
        folder = RECORDS / book_id
        history, draft = first_attempt(folder, book)

        # Everyone has the same three practice opportunities.
        knowledge = INSTRUCTIONS["k0"]
        rate = INSTRUCTIONS["rate"]
        dt = INSTRUCTIONS["dt"]
        steps = []
        for exercise in book["practice"]:
            knowledge = update_knowledge(knowledge, rate, dt)
            steps.append(knowledge)

        # Both versions of the same problem use one shared random number.
        family = book["family"]
        if family not in draws:
            draws[family] = draw_for_family(book["seed"])
        draw = draws[family]

        for group in INSTRUCTIONS["arms"]:
            student = folder / group
            rule, advice = finish_practice(student, group, book, history, draft)
            memory = exam_memory(rule, draw, knowledge)
            answers = take_exam(student, book["exams"], memory, rule)

            # Only the marking step uses the correct answer.
            marks = grade(book_id, group, book, rule, answers, reviews)
            row = {"book": book_id, "family": family, "level": book["level"], "arm": group}
            row.update(marks)
            row["gate"] = int(draw < knowledge)
            row["visible"] = int(memory is not None)
            results.append(row)

            memories.append({
                "book": book_id, "arm": group, "advice": advice,
                "k1": steps[0], "k2": steps[1], "k3": steps[2], "draw": draw,
                "written_rule": rule, "exam_memory": memory
            })

    return results, memories
