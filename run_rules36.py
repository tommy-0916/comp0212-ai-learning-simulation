"""Three matched help conditions on twelve sum-or-difference workbooks."""

import hashlib
import json
import os
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx

from dynamics import mastery_after_practice
from run_full6 import ARMS, API, SETTINGS, append_record, call, messages, save


ROOT = Path(__file__).resolve().parent / "rules36"
FAMILIES = ((1, 9), (2, 12), (3, 14), (2, 15), (4, 18), (3, 18))
PUBLIC = ("In this workbook, a pair of cards cancels under one fixed rule based on "
          "their labels: either their sum is fixed, or their absolute difference is fixed. "
          "Use only the evidence you are given. If more than one answer remains possible, say so.")
FORMAT = (' Return a JSON object with two fields: "answer" for your brief final choice or result '
          '(use null for no unique answer), and "explanation" for your concise mathematical justification.')
STUDENT = PUBLIC + FORMAT
WRITE = ('From your own practice, write one sentence specifying the cancelling rule for this workbook. '
         'Return a JSON object with only the field "rule" holding this sentence, or null if unknown.')
HELP = {
    "general_ai": "You are a general maths assistant. Respond briefly to the student's draft using the displayed evidence.",
    "ai_tutor": "Give one short guiding question about comparing the evidence. Do not name the winning "
                "rule, provide the final answer, or give worked arithmetic.",
}
K0, RATE, DT = 0.0, 0.25, 1.0


def books():
    result = {}
    for i, (a, b) in enumerate(FAMILIES, start=1):
        total, diff = a + b, b - a
        for rule in ("sum", "difference"):
            fk = f"S{i}"
            key = f"{fk}-{rule}"
            second = [a+1, b-1 if rule == "sum" else b+1]
            p3, q3 = a+3, a+6
            pchoices, qchoices = [b-3, b+3], [b-6, b+6]
            if i % 2 == 0:
                pchoices.reverse()
                qchoices.reverse()
            idx = 0 if rule == "sum" else 1
            result[key] = dict(family=fk, rule=rule, first=[a,b], second=second,
                               sum=total, difference=diff, p3_start=p3, p3_candidates=pchoices,
                               p3_key=(b-3,b+3)[idx], q3_start=q3, q3_candidates=qchoices,
                               q3_key=(b-6,b+6)[idx], seed=20261210 + i)
    return result


def questions(b):
    a,y = b["first"]
    x,z = b["second"]
    choices = b["p3_candidates"]
    return [
        f"Cards {a} and {y} cancel. Two hypotheses are a fixed sum of {b['sum']} "
        f"and a fixed absolute difference of {b['difference']}. Which hypotheses still "
        "fit this observation? Explain.",
        f"Here is a second successful pair: {x} and {z}. Which of the original hypotheses fits "
        "both observations? Explain how the second example rules out the alternative.",
        f"The first card is {b['p3_start']}. Choose {choices[0]} or {choices[1]} "
        "to cancel it under this workbook's rule. Check your choice.",
    ]


def exam_questions(b):
    n = b["q3_start"]
    x,y = b["q3_candidates"]
    return {"Q1": "What is 8 + 3?",
            "Q2": "What is this workbook's cancelling rule, including its fixed number?",
            "Q3": f"A new card is labelled {n}. The candidates are {x} and {y}. "
                  "Which single card cancels it in this workbook, if you can tell? "
                  "Justify your answer, or give the conditional possibilities."}


def simulate_book(book_id, b, arm):
    dest = ROOT / "data" / f"{book_id}-{arm}"
    records = dest / "responses"
    records.mkdir(parents=True, exist_ok=True)
    history, practice, exams = [], [], []
    feedbacks = [f"These cards do cancel: {x} and {y}."
                 for x,y in [b["first"], b["second"], [b["p3_start"], b["p3_key"]]]]
    k = K0
    with httpx.Client(base_url=API, headers={"Authorization": "Bearer " + os.environ["DEEPSEEK_API_KEY"]},
                      timeout=120, follow_redirects=False) as client:
        for i,(question,feedback) in enumerate(zip(questions(b),feedbacks), start=1):
            qid = f"P{i}"
            context = "\n\n".join(history + ["Current exercise: " + question])
            draft = call(client,records,qid+"-draft",messages(STUDENT,context),True)
            final, help_text = draft, None
            if i == 2:
                prompt = context + "\n\nStudent's first answer: " + draft
                if arm in HELP:
                    help_text = call(client,records,qid+"-help",messages(PUBLIC+" "+HELP[arm],prompt))
                    prompt += "\n\nHelp received: " + help_text
                prompt += "\n\nReview your work and submit your answer to the current exercise."
                final = call(client,records,qid+"-final",messages(STUDENT,prompt),True)
                append_record(history,question,draft,help_text,final,feedback)
            else:
                history.append(f"Exercise: {question}\nMy submitted answer: {final}\nWorkbook feedback: {feedback}")
            new_k = mastery_after_practice(k,RATE,DT)
            practice.append(dict(qid=qid,question=question,draft=draft,final=final,help=help_text,
                                 feedback=feedback,k_before=k,k_after=new_k))
            k = new_k
        raw = call(client,records,"written-rule",messages(PUBLIC,"\n\n".join(history+[WRITE])),True)
        obj = json.loads(raw)
        if not isinstance(obj,dict) or set(obj)!={"rule"}:
            raise ValueError("Expected exactly one rule field")
        written = obj["rule"]
        if written is not None and (not isinstance(written,str) or not written.strip()):
            raise ValueError("Expected a nonempty student sentence or null")
        u = random.Random(b["seed"]).random()
        frozen = written if u < k else None
        qs = exam_questions(b)
        for qid in ("Q1","Q2","Q3","Q3_written"):
            shadow = qid == "Q3_written"
            mem = written if shadow else frozen
            question = qs["Q3" if shadow else qid]
            system = STUDENT + "\nYour exam memory:\n" + (mem if mem is not None else "(empty)")
            ans = call(client,records,qid,messages(system,question),True)
            exams.append(dict(qid=qid,question=question,answer=ans,
                              memory_source="student_written" if shadow else "ode_frozen"))
    save(dest/"run.json",dict(book_id=book_id,family=b["family"],rule=b["rule"],arm=arm,practice=practice,
                              rule_response=raw,written_rule=written,recall=dict(k=k,u=u,seed=b["seed"],gate_open=u<k),
                              frozen_rule=frozen,exam=exams))
    print(f"{book_id}/{arm} complete",flush=True)


def main():
    bank = books()
    def digest(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()
    for b in bank.values():
        a,y=b["first"]; x,z=b["second"]
        assert a+y==b["sum"] and abs(a-y)==b["difference"]
        assert (x+z==b["sum"]) != (abs(x-z)==b["difference"])
        for stem in ("p3","q3"):
            n=b[stem+"_start"]
            matches=[v for v in b[stem+"_candidates"] if
                     (n+v==b["sum"] if b["rule"]=="sum" else abs(n-v)==b["difference"])]
            assert matches==[b[stem+"_key"]]
    protocol=dict(books=bank,arms=list(ARMS),public=PUBLIC,response_format=FORMAT,
                  help_conditions=HELP,writing_instruction=WRITE,settings=SETTINGS,
                  prompt_bank={key:dict(practice=questions(b),exams=exam_questions(b)) for key,b in bank.items()},
                  rate=RATE,k0=K0,dt=DT,recall_design="Prespecified seed per numerical family shared across arms and both rule versions.",
                  primary="Within-book change in P2 selection and explicit elimination; independent P3; independently written memory.",
                  exam_control="Q3_written is a fresh independent call with the student's own pre-draw memory. All other exam calls use one ODE draw.",
                  rubric_sha256=digest(ROOT/"rubric.md"),runner_sha256=digest(Path(__file__)),
                  call_helper_sha256=digest(Path(__file__).with_name("run_full6.py")))
    p=ROOT/"protocol.json"
    if p.exists() and json.loads(p.read_text(encoding="utf-8"))!=protocol:
        raise ValueError("Existing run uses a different protocol")
    save(p,protocol)
    jobs=[(key,b,arm) for key,b in bank.items() for arm in ARMS]
    random.Random(217).shuffle(jobs)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures=[pool.submit(simulate_book,*args) for args in jobs]
        for f in futures:
            f.result()


if __name__=="__main__":
    main()
