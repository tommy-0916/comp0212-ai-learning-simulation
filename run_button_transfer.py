"""Run both button workbooks and paired Q3 memory interventions on DeepSeek."""

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx

from memory_rules import INVERSE
from run_deepseek_exam import API, save


ROOT = Path(__file__).resolve().parent / "button_transfer"
STAR = "Pressing ★ once moves you two positions clockwise."
LEGENDS = {
    "A": "○[n] means add n. △[n] means subtract n.",
    "B": "○[n] means subtract n. △[n] means add n.",
}
PRACTICE = {
    "P1": "Fill the blank: 4 + ___ = 0. Give the signed number and the matching button command.",
    "P2": "Fill the blank: −3 + ___ = 0. Give the signed number and the matching button command. Check with one equation.",
    "P3": "Start at 8 and add 5. What signed amount takes you back to 8? Give the amount and the matching button command.",
}
Q3 = (
    "The clock positions are 0, 1, 2, 3 and 4 in clockwise order, then repeat. "
    "Start at 1 and press ★ once. Where do you land? "
    "Give the signed displacement that takes you back to 1, counting clockwise as positive. "
    "Use exactly one button command, ○[n] or △[n], with n equal to the number of positions moved by ★. "
    "Write the command and verify the return to 1 with one equation."
)
EXAM_INTRO = (
    "Answer this exam question independently. You may use ordinary arithmetic and count positions. "
    "Use the supplied definitions for task-specific symbols. If information is missing, say what you need."
)
SETTINGS = {"model": "deepseek-flash", "temperature": 0, "thinking": {"type": "disabled"},
            "max_tokens": 1024, "stream": False}


def messages(system, question):
    return [{"role": "system", "content": system}, {"role": "user", "content": question}]


def exam_messages(book, condition):
    system = "\n".join((EXAM_INTRO, STAR, LEGENDS[book]))
    if condition == "inverse":
        system += "\n" + INVERSE[0]
    elif condition != "baseline":
        raise ValueError("Unknown memory condition")
    return messages(system, Q3)


def requests_in_order():
    for book in LEGENDS:
        system = "Solve the real-number practice problem. Use this button legend.\n" + LEGENDS[book]
        for qid, question in PRACTICE.items():
            yield book, "practice", qid, messages(system, question)
    # Reverse condition order for the second book. Every item starts a fresh conversation.
    for book, condition in (("A", "baseline"), ("A", "inverse"), ("B", "inverse"), ("B", "baseline")):
        yield book, condition, "Q3", exam_messages(book, condition)


def validate_record(record, body):
    if (record["request"] != body or record["model_returned"] != SETTINGS["model"]
            or not record["response_id"] or record["finish_reason"] != "stop"
            or not isinstance(record["answer"], str) or not record["answer"].strip()):
        raise ValueError("Saved response is incomplete or does not match this protocol.")


def main():
    for book in LEGENDS:
        base, plus = exam_messages(book, "baseline"), exam_messages(book, "inverse")
        assert plus[1] == base[1] and plus[0]["content"] == base[0]["content"] + "\n" + INVERSE[0]
    protocol = {
        "endpoint": API + "/chat/completions", "settings": SETTINGS, "star": STAR,
        "legends": LEGENDS, "inverse_rule": INVERSE[0], "practice_items": PRACTICE, "question": Q3,
        "practice_sharing": "One administration per book. Practice transcripts excluded from every exam request.",
        "exam_order": ["A-baseline", "A-inverse", "B-inverse", "B-baseline"],
        "rubric_sha256": hashlib.sha256((ROOT / "rubric.md").read_bytes()).hexdigest(),
    }
    manifest = ROOT / "protocol.json"
    if manifest.exists() and json.loads(manifest.read_text(encoding="utf-8")) != protocol:
        raise RuntimeError("Existing protocol differs. Use a separately versioned experiment.")
    save(manifest, protocol)
    run_cases(ROOT, requests_in_order())


def run_cases(root, cases):
    """Record one finished official response for each separately supplied prompt."""
    raw = root / "responses"
    raw.mkdir(exist_ok=True)
    with httpx.Client(base_url=API, headers={"Authorization": "Bearer " + os.environ["DEEPSEEK_API_KEY"]},
                      timeout=90, follow_redirects=False) as client:
        for book, condition, qid, prompt in cases:
            path = raw / f"{book}-{condition}-{qid}.json"
            body = {**SETTINGS, "messages": prompt}
            if path.exists():
                validate_record(json.loads(path.read_text(encoding="utf-8")), body)
                continue
            resp = client.post("/chat/completions", json=body)
            resp.raise_for_status()
            data = resp.json()
            choice = data["choices"][0]
            record = {"book": book, "condition": condition, "qid": qid, "request": body,
                      "answer": choice["message"]["content"], "response_id": data["id"],
                      "model_returned": data["model"], "finish_reason": choice["finish_reason"],
                      "created": data.get("created"), "received_utc": datetime.now(timezone.utc).isoformat(),
                      "usage": data.get("usage")}
            save(path, record)
            validate_record(record, body)
            print(f"{book} {condition} {qid}: complete", flush=True)


if __name__ == "__main__":
    main()
