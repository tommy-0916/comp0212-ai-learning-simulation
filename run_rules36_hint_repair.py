"""Replace the answer-giving tutor with an approved, rule-neutral question after P2 draft."""

import hashlib
import json
import os
import random
from concurrent.futures import ThreadPoolExecutor

import httpx

from run_rules36 import (API, DT, K0, PUBLIC, RATE, ROOT, SETTINGS, STUDENT, WRITE,
                         append_record, books, call, exam_questions, mastery_after_practice,
                         messages, questions, save)


DEST = ROOT / "hint_repair"
HINTS = {"compare": "What happens to the sum and the absolute difference when you compare the two pairs?",
         "constant": "For each possibility, what would have to stay the same across both examples?"}
SELECT = ("You are a tutor. Select one approved guiding question for this student's draft. "
          'Return JSON with one field "hint_id", whose value is "compare" or "constant". '
          "The options are:\n" + json.dumps(HINTS,ensure_ascii=False))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def replay(book_id,b):
    original = ROOT/"data"/f"{book_id}-ai_tutor"
    old = read(original/"run.json")
    dest=DEST/"data"/f"{book_id}-ai_tutor"
    receipts=dest/"responses"
    receipts.mkdir(parents=True,exist_ok=True)
    p1,p2,p3=old["practice"]
    history=[f"Exercise: {p1['question']}\nMy submitted answer: {p1['final']}\nWorkbook feedback: {p1['feedback']}"]
    current="\n\n".join(history+["Current exercise: "+p2["question"]])
    assert read(original/"responses"/"P2-draft.json")["request"]["messages"]==messages(STUDENT,current)
    prompt=current+"\n\nStudent's first answer: "+p2["draft"]
    with httpx.Client(base_url=API,headers={"Authorization":"Bearer "+os.environ["DEEPSEEK_API_KEY"]},
                      timeout=120,follow_redirects=False) as client:
        selector=call(client,receipts,"P2-help",messages(SELECT,prompt),True)
        obj=json.loads(selector)
        if not isinstance(obj,dict) or set(obj)!={"hint_id"} or obj["hint_id"] not in HINTS:
            raise ValueError("Tutor did not select one permitted hint")
        hint=HINTS[obj["hint_id"]]
        revise=prompt+"\n\nHelp received: "+hint+"\n\nReview your work and submit your answer to the current exercise."
        final=call(client,receipts,"P2-final",messages(STUDENT,revise),True)
        p2=dict(p2,help=hint,final=final)
        append_record(history,p2["question"],p2["draft"],hint,final,p2["feedback"])
        context="\n\n".join(history+["Current exercise: "+p3["question"]])
        answer=call(client,receipts,"P3-draft",messages(STUDENT,context),True)
        p3=dict(p3,draft=answer,final=answer)
        history.append(f"Exercise: {p3['question']}\nMy submitted answer: {answer}\nWorkbook feedback: {p3['feedback']}")
        raw=call(client,receipts,"written-rule",messages(PUBLIC,"\n\n".join(history+[WRITE])),True)
        obj=json.loads(raw)
        if not isinstance(obj,dict) or set(obj)!={"rule"}: raise ValueError("Invalid memory object")
        written=obj["rule"]
        if written is not None and (not isinstance(written,str) or not written.strip()):
            raise ValueError("Invalid rule sentence")
        recall=old["recall"]
        frozen=written if recall["gate_open"] else None
        exams=[]
        qs=exam_questions(b)
        for qid in ("Q1","Q2","Q3","Q3_written"):
            shadow=qid=="Q3_written"
            mem=written if shadow else frozen
            q=qs["Q3" if shadow else qid]
            system=STUDENT+"\nYour exam memory:\n"+(mem if mem is not None else "(empty)")
            ans=call(client,receipts,qid,messages(system,q),True)
            exams.append(dict(qid=qid,question=q,answer=ans,memory_source="student_written" if shadow else "ode_frozen"))
    save(dest/"run.json",dict(book_id=book_id,family=b["family"],rule=b["rule"],arm="ai_tutor",
         version="validated_hint",practice=[p1,p2,p3],rule_response=raw,written_rule=written,recall=recall,
         frozen_rule=frozen,exam=exams,selector_response=selector,reused_prefix_ids={
             s:read(original/"responses"/f"{s}.json")["response_id"] for s in ("P1-draft","P2-draft")}))
    print(f"{book_id}/validated tutor complete",flush=True)


def main():
    DEST.mkdir(exist_ok=True)
    spec=dict(parent_sha256=hashlib.sha256((ROOT/"protocol.json").read_bytes()).hexdigest(),
              reason="All original tutor messages disclosed the conclusion. Preserve them; repair the delivered aid.",
              selection_prompt=SELECT,approved_hints=HINTS,settings=SETTINGS,
              design="Reuse the first two original student responses per workbook; generate every downstream call anew. "
                     "Only the selected sentence is visible to the student.")
    p=DEST/"protocol.json"
    if p.exists() and read(p)!=spec: raise ValueError("Repair specification mismatch")
    save(p,spec)
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs=[pool.submit(replay,key,b) for key,b in books().items()]
        for job in jobs: job.result()


if __name__=="__main__":
    main()
