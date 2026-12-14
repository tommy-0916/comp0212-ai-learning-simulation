"""Formal matched run on 60 new workbooks. No P3 answer key before memory writing."""
import argparse, os, getpass, sys
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from followup_common import ARMS, OUT, SETTINGS, ask, client, digest, exam_prompt, lock, messages, rule_from
from run_rules36 import DT, HELP, K0, RATE, ROOT, WRITE, append_record, mastery_after_practice
from run_rules36_hint_repair import HINTS as OLD_HINTS
from run_full6 import save
import json

DEST = Path(__file__).resolve().parent/"formal180"
HINTS = {**OLD_HINTS, "compare": "When you test every proposed rule on both pairs from this workbook, which predictions agree with both observations?"}
SELECT = ("You are a tutor. Select one approved guiding question for this student's draft. "
          'Return JSON with one field "hint_id", whose value is "compare" or "constant". '
          "The options are:\n" + json.dumps(HINTS,ensure_ascii=False))
# Stratified, deterministic sampling of new numeric families. No outcome or gate filtering.
def numeric_families():
    from run_rules36 import FAMILIES
    from run_paired_pilot import SETS as PILOT
    excluded = set(FAMILIES) | {x[:2] for x in PILOT}
    rng = random.Random(212180)
    pool = [(a,b) for a in range(2,11) for b in range(17,33) if b-a>=13 and (a,b) not in excluded]
    rng.shuffle(pool)
    result,seen = [],set()
    while len(result)<30:
        a,b = pool.pop()
        step = rng.randint(1,3)
        practice = rng.randint(max(step+1,3),5)
        exam = rng.randint(6,8)
        if (a+exam,b-exam,b+exam) in seen: continue
        if any(abs(a+d-(b-2*d))==b-a for d in [practice,exam]): continue
        seen.add((a+exam,b-exam,b+exam))
        result.append((a,b,step,practice,exam))
    return result
SETS = numeric_families()
PUBLIC = ("Each successful card pair in this workbook follows one fixed rule on its labels. "
          "Use only evidence from this workbook. You may do ordinary arithmetic. "
          "If the information does not determine a unique answer, say what is missing.")
STUDENT = (PUBLIC + ' Return JSON with two fields: "answer" (your final choice or result, '
           'or null only if undetermined) and "explanation" (a short, checkable justification). '
           'Keep your final choice consistent with your explanation.')
RULE_NAMES = ["sum", "difference", "weighted"]


def inputs(i, numbers, kind):
    a,b,step,practice,exam = numbers
    level = ("easy", "medium", "hard")[(i-1)//10]
    labels = {"sum":f"sum {a+b}", "difference":f"absolute difference {b-a}",
              "weighted":f"twice the first label plus the second equals {2*a+b}"}
    active = RULE_NAMES[:2] if level=="easy" else RULE_NAMES
    shift = step if kind == "difference" else -step
    second = [a+step,b+shift]
    def options(offset):
        values = [b-offset,b+offset,b-2*offset][:len(active)]
        return dict(zip(active,values))
    def evaluate(x,y):
        return {"sum":x+y==a+b, "difference":abs(x-y)==b-a, "weighted":2*x+y==2*a+b}
    assert all(evaluate(a,b)[k] for k in active)
    assert [k for k in active if evaluate(*second)[k]] == [kind]
    assert len({0,step,practice,exam})==4
    for offset in [practice,exam]:
        for hypothesis,y in options(offset).items():
            assert y > 0 and [k for k in active if evaluate(a+offset,y)[k]] == [hypothesis]
    # Shuffle only by family, never by the hidden rule.
    rng = random.Random(471828+i)
    def permute(items):
        items = list(items)
        rng.shuffle(items)
        return items
    hypotheses = ", ".join(labels[k] for k in permute(active))
    p3_cards, q3_cards = [permute(options(d).values()) for d in (practice,exam)]
    q1 = (f"Cards {a} and {b}, in that order, cancel. The proposed rules are {hypotheses}. "
          "Which rules still fit this example? Check each one.")
    q2 = f"In our workbook the ordered pair ({second[0]}, {second[1]}) also cancels. "
    if level=="hard":
        other = (a+step,b-shift)
        distractor = f"A different workbook records the pair ({other[0]}, {other[1]}) as successful. "
        q2 = (q2+distractor if i%2 else distractor+q2)
    q2 += "Which single proposed rule fits our workbook? Explain how you can exclude each alternative."
    q3 = (f"The first card is {a+practice}. Choose its partner from {p3_cards} in this workbook. "
          "Check the choice using the rule.")
    transfer = (f"A new first card is {a+exam}. The candidate second cards are {q3_cards}. "
                "Which single card cancels it in this workbook, if you can tell? "
                "Justify your answer, or give the conditional possibilities.")
    questions = {"Q1":"What is 8 + 3?", "Q2":"State the cancelling rule for this workbook, including its number.",
                 "Q3":transfer}
    return dict(family=f"F{i:02d}",level=level,rule=kind,value=a+b if kind=="sum" else b-a,
                first=[a,b],second=second,practice=[q1,q2,q3],exams=questions,
                p3_key=options(practice)[kind],q3_key=options(exam)[kind],
                p3_choices=p3_cards,q3_choices=q3_cards,seed=2026121300+i)


def spec():
    bank = {}
    for i,numbers in enumerate(SETS,start=1):
        pair = [inputs(i,numbers,k) for k in ("sum","difference")]
        assert pair[0]["exams"]==pair[1]["exams"] and pair[0]["q3_key"] != pair[1]["q3_key"]
        for row in pair:
            bank[row["family"]+"-"+row["rule"]] = row
    assert len({b["exams"]["Q3"] for b in bank.values()}) == 30
    lock(DEST/"protocol.json",dict(books=bank,settings=SETTINGS,arms=ARMS,student=STUDENT,write=WRITE,
         public=PUBLIC,general=HELP["general_ai"],hints=HINTS,hint_selector=SELECT,rate=RATE,k0=K0,dt=DT,
         count="60 x (2 shared + 3 x 7 downstream + 2 help) = 1500 independent completions.",
         protocol="One P1 and P2 draft per workbook, then three matched arms, P3 without new help. "
         "No P3 answer key in history. Each student writes its rule. One family draw for all arms and versions. "
         "Fresh independent Q1/Q2/Q3; Q3_written gives the self-written rule even when the draw fails.",
         rubric_sha256=digest(ROOT/"rubric.md"),pilot_rubric=digest(OUT/"pilot"/"criteria.md"),formal_criteria=digest(DEST/"criteria.md"),
         helper_digests={p:digest(Path(__file__).with_name(p)) for p in ("followup_common.py","run_full6.py","run_button_transfer.py","dynamics.py")},
         runner_sha256=digest(Path(__file__))))
    return bank


def run_book(conn,book,b):
    folder=DEST/"data"/book
    p1,p2,p3=b["practice"]
    p1_answer=ask(conn,folder/"shared","P1",messages(STUDENT,"Current exercise: "+p1))
    history1=f"Exercise: {p1}\nMy submitted answer: {p1_answer}\nWorkbook feedback: These cards do cancel: {b['first'][0]} and {b['first'][1]}."
    context=history1+"\n\nCurrent exercise: "+p2
    draft=ask(conn,folder/"shared","P2-draft",messages(STUDENT,context))
    help_prompt=context+"\n\nStudent's first answer: "+draft
    k=K0
    ks=[]
    for _ in b["practice"]:
        k=mastery_after_practice(k,RATE,DT)
        ks.append(k)
    u=random.Random(b["seed"]).random()
    feedback=f"These cards do cancel: {b['second'][0]} and {b['second'][1]}."
    order=list(ARMS)
    random.Random(b["seed"]+int(b["rule"]=="sum")*100).shuffle(order)
    for arm in order:
        d=folder/arm
        help_text=None
        if arm=="general_ai":
            help_text=ask(conn,d,"P2-help",messages(PUBLIC+" "+HELP[arm], help_prompt),False)
        if arm=="ai_tutor":
            raw=ask(conn,d,"P2-help",messages(SELECT,help_prompt))
            obj=json.loads(raw)
            if set(obj)!={"hint_id"} or obj["hint_id"] not in HINTS:
                raise ValueError("Unapproved hint")
            help_text=HINTS[obj["hint_id"]]
        prompt=help_prompt
        if help_text is not None:
            prompt+="\n\nHelp received: "+help_text
        prompt+="\n\nReview your work and submit your answer to the current exercise."
        final=ask(conn,d,"P2-final",messages(STUDENT,prompt))
        history=[history1]
        append_record(history,p2,draft,help_text,final,feedback)
        context3="\n\n".join(history+["Current exercise: "+p3])
        p3_answer=ask(conn,d,"P3",messages(STUDENT,context3))
        history.append(f"Exercise: {p3}\nMy submitted answer: {p3_answer}")
        raw=ask(conn,d,"written-rule",messages(PUBLIC,"\n\n".join(history+[WRITE])))
        written=rule_from(raw)
        frozen=written if u < k else None
        for qid in ["Q1","Q2","Q3","Q3_written"]:
            direct=qid=="Q3_written"
            prompt=exam_prompt(STUDENT,written if direct else frozen,b["exams"]["Q3" if direct else qid])
            ask(conn,d,qid,prompt)
        save(d/"run.json",dict(book_id=book,arm=arm,level=b["level"],family=b["family"],
            p2_help=help_text,shared_draft=digest(folder/"shared"/"P2-draft.json"),
            written_rule=written,frozen_rule=frozen,k_steps=ks,k=k,u=u,gate_open=u<k))
        print(book,arm,"complete",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=16)
    parser.add_argument("--run",action="store_true")
    args=parser.parse_args()
    bank=spec()
    print("Validated and locked",len(bank),"formal workbooks.",flush=True)
    if args.run:
        if "DEEPSEEK_API_KEY" not in os.environ:
            os.environ["DEEPSEEK_API_KEY"]=getpass.getpass("API key: ").strip()
        jobs=list(bank.items())
        random.Random(217).shuffle(jobs)
        with client() as conn, ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures=[pool.submit(run_book,conn,book,b) for book,b in jobs]
            bad=[]
            for (name,_),job in zip(jobs,futures):
                try: job.result()
                except Exception as exc:
                    bad.append((name,type(exc).__name__,str(exc)[:140]))
            if bad:
                print("Review required:",bad)
                sys.exit(1)
