"""Rebuild the student and tutor conversations, one question at a time."""

import json

from recordings import INSTRUCTIONS, ask

STUDENT = INSTRUCTIONS["student"]


def feedback(pair):
    return f"Workbook feedback: These cards do cancel: {pair[0]} and {pair[1]}."


def first_attempt(folder, book):
    """P1 and the first P2 answer are shared by all three conditions."""
    shared = folder / "shared"
    p1 = book["practice"][0]
    p2 = book["practice"][1]
    answer = ask(shared, "P1", STUDENT, "Current exercise: " + p1)
    history = f"Exercise: {p1}\nMy submitted answer: {answer}\n"
    history += feedback(book["first"])
    question = history + "\n\nCurrent exercise: " + p2
    draft = ask(shared, "P2-draft", STUDENT, question)
    return history, draft


def get_help(folder, group, prompt):
    if group == "materials":
        return None
    if group == "general_ai":
        system = INSTRUCTIONS["public"] + " " + INSTRUCTIONS["general"]
        return ask(folder, "P2-help", system, prompt, json_mode=False)
    if group == "ai_tutor":
        reply = ask(folder, "P2-help", INSTRUCTIONS["hint_selector"], prompt)
        hint_id = json.loads(reply)["hint_id"]
        return INSTRUCTIONS["hints"][hint_id]
    raise ValueError("Unknown group: " + group)


def finish_practice(folder, group, book, history, draft):
    # Revise P2 with the group's own feedback. Strings keep the shared draft intact.
    p2 = book["practice"][1]
    prompt = history + "\n\nCurrent exercise: " + p2
    prompt += "\n\nStudent's first answer: " + draft
    advice = get_help(folder, group, prompt)

    history += f"\n\nExercise: {p2}\nMy first answer: {draft}"
    if advice is not None:
        prompt += "\n\nHelp received: " + advice
        history += "\nHelp I received: " + advice
    prompt += "\n\nReview your work and submit your answer to the current exercise."
    revised = ask(folder, "P2-final", STUDENT, prompt)
    history += "\nMy submitted answer: " + revised + "\n" + feedback(book["second"])

    # The student writes a rule without seeing the correct P3 answer.
    p3 = book["practice"][2]
    answer = ask(folder, "P3", STUDENT, history + "\n\nCurrent exercise: " + p3)
    history += f"\n\nExercise: {p3}\nMy submitted answer: {answer}"
    request = history + "\n\n" + INSTRUCTIONS["write"]
    reply = ask(folder, "written-rule", INSTRUCTIONS["public"], request)
    return json.loads(reply)["rule"], advice


def take_exam(folder, questions, memory, written_rule):
    answers = {}
    for step in ["Q1", "Q2", "Q3", "Q3_written"]:
        # Only the extra Q3 comparison bypasses the recall draw.
        if step == "Q3_written":
            rule = written_rule
            question = questions["Q3"]
        else:
            rule = memory
            question = questions[step]

        if rule is None:
            rule = "(empty)"
        system = STUDENT + "\nYour exam memory:\n" + rule
        answers[step] = ask(folder, step, system, question)
    return answers
