"""Six complete student trajectories with controlled practice help and ODE recall."""

import hashlib
import json
import os
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx

from dynamics import mastery_after_practice
from run_button_transfer import API, SETTINGS, messages, save, validate_record
from run_pair_cancel import PUBLIC, Q3, TARGETS


ROOT = Path(__file__).resolve().parent / "full6"
ARMS = ("materials", "general_ai", "ai_tutor")
SEEDS = {"A": 1, "B": 2}
K_INITIAL, RATE, DURATION = 0.0, 0.25, 1.0
PRACTICE_SYSTEM = PUBLIC + " You are a student. Give a concise answer and an addition equation."
HELP = {
    "general_ai": "You are a general-purpose assistant helping with a maths exercise. Respond briefly "
                  "to the student's draft. Use only the workbook evidence shown to you.",
    "ai_tutor": "You are a maths tutor. Give one brief guiding question or hint. Do not state the "
                "target, the final numeric answer, or a worked solution. Use only the displayed workbook evidence.",
}
WRITE = ("Write the one rule you believe this workbook uses to cancel cards. Use just your own practice "
         "experience. Return a JSON object with exactly one field, rule. Its value is one sentence, "
         "or null if you cannot infer a rule. Do not copy the practice transcript.")
EXAMS = {"Q1": "What is 8 + 3?", "Q2": "What is this workbook's target sum for cancellation? "
         "If you do not have enough information, say what is missing.", "Q3": Q3}


def questions(target):
    return [f"In one successful pair, cards 1 and {target-1} cancel. What fixed "
            "target sum do you infer? Check with an equation.",
            "The first card is 2. Which card cancels it? Check with an addition equation.",
            "The first card is 4. Which card cancels it? Check with an addition equation."]


def append_record(history, question, draft, help_text, final, feedback):
    parts = [f"Exercise: {question}", f"My first answer: {draft}"]
    if help_text is not None:
        parts.append("Help I received: " + help_text)
    parts += ["My submitted answer: " + final, "Workbook feedback: " + feedback]
    history.append("\n".join(parts))


def call(client, directory, name, prompt, json_mode=False):
    path = directory / f"{name}.json"
    body = {**SETTINGS, "messages": prompt}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if path.exists():
        record = json.loads(path.read_text(encoding="utf-8"))
    else:
        response = client.post("/chat/completions", json=body)
        response.raise_for_status()
        data = response.json()
        choice = data["choices"][0]
        record = {"request": body, "answer": choice["message"]["content"], "response_id": data["id"],
                  "created": data.get("created"), "received_utc": datetime.now(timezone.utc).isoformat(),
                  "model_returned": data["model"], "finish_reason": choice["finish_reason"], "usage": data.get("usage")}
        save(path, record)
    validate_record(record, body)
    return record["answer"]


def run_student(book, arm):
    dest = ROOT / f"{book}-{arm}"
    receipts = dest / "responses"
    receipts.mkdir(parents=True, exist_ok=True)
    history, practice, exams = [], [], []
    k, target = K_INITIAL, TARGETS[book]
    with httpx.Client(base_url=API, headers={"Authorization": "Bearer " + os.environ["DEEPSEEK_API_KEY"]},
                      timeout=100, follow_redirects=False) as client:
        for i, (first, question) in enumerate(zip((1, 2, 4), questions(target)), start=1):
            qid = f"P{i}"
            current = "\n\n".join(history + ["Current exercise: " + question])
            draft = call(client, receipts, f"{qid}-draft", messages(PRACTICE_SYSTEM, current))
            draft_context = current + "\n\nStudent's first answer: " + draft
            help_text = None
            if arm in HELP:
                help_text = call(client, receipts, f"{qid}-help", messages(PUBLIC + " " + HELP[arm], draft_context))
            revise = draft_context
            if help_text is not None:
                revise += "\n\nExternal help received: " + help_text
            revise += "\n\nCheck your work and submit your final answer to the current exercise."
            final = call(client, receipts, f"{qid}-final", messages(PRACTICE_SYSTEM, revise))
            feedback = f"The pair {first} and {target-first} clears the board."
            append_record(history, question, draft, help_text, final, feedback)
            new_k = mastery_after_practice(k, RATE, DURATION)
            practice.append(dict(qid=qid, question=question, draft=draft, help=help_text,
                                 final=final, feedback=feedback, k_before=k, k_after=new_k))
            k = new_k
        raw = call(client, receipts, "written-rule",
                   messages(PUBLIC, "\n\n".join(history + [WRITE])), json_mode=True)
        obj = json.loads(raw)
        if not isinstance(obj, dict) or set(obj) != {"rule"}:
            raise ValueError("Rule writer did not produce the required one-field object")
        written = obj["rule"]
        if written is not None and (not isinstance(written, str) or not written.strip()):
            raise ValueError("Memory must be a nonempty sentence or null")
        u = random.Random(SEEDS[book]).random()
        frozen = written if u < k else None
        system = PUBLIC + "\nYour frozen memory:\n" + (frozen if frozen is not None else "(empty)")
        for qid, question in EXAMS.items():
            answer = call(client, receipts, qid, messages(system, question))
            exams.append(dict(qid=qid, question=question, answer=answer))
    save(dest / "run.json", dict(book=book, arm=arm, practice=practice, rule_response=raw,
                                 written_rule=written, recall=dict(k=k, u=u, gate_open=u < k, seed=SEEDS[book]),
                                 frozen_rule=frozen, exam=exams))
    print(f"{book}/{arm}: practice, rule, single recall and 3 exams complete", flush=True)


def main():
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    protocol = dict(model=SETTINGS["model"], settings=SETTINGS, endpoint=API + "/chat/completions",
                    targets=TARGETS, arms=list(ARMS), practice_questions={b: questions(t) for b,t in TARGETS.items()},
                    public_information=PUBLIC, helper_instructions=HELP, rule_writer=WRITE, exam=EXAMS,
                    K0=K_INITIAL, rate=RATE, duration=DURATION, seeds=SEEDS,
                    seed_design="One prespecified seed per book, shared across arms for a paired smoke test.",
                    rate_origin="Illustrative common rate per practice item. Not fitted to humans.",
                    unit="A simulated student trajectory. No external help in the exam.",
                    rubric_sha256=digest(ROOT / "rubric.md"), runner_sha256=digest(Path(__file__)))
    path = ROOT / "protocol.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8")) != protocol:
        raise ValueError("Existing experiment uses a different protocol")
    save(path, protocol)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(run_student, b, a) for b in TARGETS for a in ARMS]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
