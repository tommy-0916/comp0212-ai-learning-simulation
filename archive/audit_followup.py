"""Verify paired inputs and frozen rules, combine reviewed scores, tally calls offline."""
import json
from collections import Counter
from pathlib import Path
import random

from followup_common import OUT, ARMS, SETTINGS, digest, read, exam_prompt, lock, rule_from
from run_button_transfer import validate_record
from run_rules36 import ROOT, PUBLIC, STUDENT, WRITE, HELP, append_record, messages
from run_rules36_hint_repair import HINTS, SELECT
from dynamics import mastery_after_practice
from run_paired_pilot import PUBLIC as PILOT_PUBLIC, STUDENT as PILOT_STUDENT

ids = set()
counts = Counter()
format_issues = []
prior_ids = {read(p)["response_id"] for p in ROOT.rglob("*.json")
             if p.parent.name == "responses" or (p.parent.name=="empty_check" and p.stem.startswith("S"))}


def receipt(folder, name, prompt, as_json=True):
    file = folder/(name+".json")
    rec = read(file)
    body = {**SETTINGS,"messages":prompt}
    if as_json:
        body["response_format"] = {"type":"json_object"}
    validate_record(rec, body)
    uid = rec["response_id"]
    assert uid not in ids and uid not in prior_ids
    ids.add(uid)
    counts[folder.relative_to(OUT).parts[0]] += 1
    counts["tokens"] += rec["usage"]["total_tokens"]
    if as_json:
        try:
            json.loads(rec["answer"])
        except ValueError:
            format_issues.append(str(file.relative_to(OUT)))
    return rec["answer"]


def field(raw, correct):
    return int(str(json.loads(raw).get("answer")).strip()==str(correct))


def ablation():
    folder=OUT/"ablation"
    data=read(folder/"protocol.json")
    rubric=read(folder/"grading_review.json")
    reviews={r["case"]:r for r in rubric}
    baseline=[s for s in read(ROOT/"grades.json") if s["arm"]!="ai_tutor"]
    baseline+=read(ROOT/"hint_repair"/"grades.json")
    original={s["book_id"]+"-"+s["arm"]:s for s in baseline}
    assert len(rubric)==36 and set(original)==set(reviews)==set(data["cases"])
    result=[]
    for key,info in data["cases"].items():
        old_dir=ROOT/info["base"]
        before=original[key]
        prev=read(old_dir/"run.json")
        a,b=[old_dir/"responses"/(name+".json") for name in ("written-rule","Q3_written")]
        assert [digest(a),digest(b)]==info["parent_hashes"]
        wp=read(a)["request"]["messages"]
        remove="\nWorkbook feedback: "+prev["practice"][2]["feedback"]
        assert wp[1]["content"].count(remove)==1
        wp[1]["content"]=wp[1]["content"].replace(remove,"")
        assert wp==info["writer_prompt"] and wp[0]["content"]==PUBLIC
        sub=folder/"data"/key
        rule=rule_from(receipt(sub,"written-rule",wp))
        qp=read(b)["request"]["messages"]
        assert qp[1]["content"]==info["exam_question"]
        raw=receipt(sub,"Q3_written",exam_prompt(STUDENT,rule,qp[1]["content"]))
        correct=read(ROOT/"protocol.json")["books"][info["book"]]["q3_key"]
        old_field=field(read(b)["answer"],correct)
        assert old_field==before["field_choice"]["q3_written"]
        result.append(dict(**reviews[key],book_id=info["book"],arm=info["arm"],
                           before_written=before["written"],before_q3=before["q3_written"],
                           field_before=old_field,field_after=field(raw,correct)))
    lock(folder/"grades.json",result)
    print("Paired feedback ablation",Counter((s["before_written"],s["written"]) for s in result))
    print("Before and after full credit",Counter((sum(s["before_q3"]),sum(s["q3"])) for s in result))


def pilot():
    folder=OUT/"pilot"
    data=read(folder/"protocol.json")
    assert data["pilot_rubric"]==digest(folder/"criteria.md")
    assert data["runner_sha256"]==digest(Path(__file__).with_name("run_paired_pilot.py"))
    assert data["rubric_sha256"]==digest(ROOT/"rubric.md")
    fields={}
    for book,b in data["books"].items():
        root=folder/"data"/book
        p1,p2,p3=b["practice"]
        answer1=receipt(root/"shared","P1",messages(PILOT_STUDENT,"Current exercise: "+p1))
        first=f"Exercise: {p1}\nMy submitted answer: {answer1}\nWorkbook feedback: These cards do cancel: {b['first'][0]} and {b['first'][1]}."
        ctx=first+"\n\nCurrent exercise: "+p2
        draft=receipt(root/"shared","P2-draft",messages(PILOT_STUDENT,ctx))
        base_prompt=ctx+"\n\nStudent's first answer: "+draft
        for arm in ARMS:
            sub=root/arm
            info=read(sub/"run.json")
            assert info["shared_draft"]==digest(root/"shared"/"P2-draft.json")
            help_text=None
            if arm=="general_ai":
                help_text=receipt(sub,"P2-help",messages(PILOT_PUBLIC+" "+HELP[arm],base_prompt),False)
            elif arm=="ai_tutor":
                obj=json.loads(receipt(sub,"P2-help",messages(SELECT,base_prompt)))
                assert set(obj)=={"hint_id"}
                help_text=HINTS[obj["hint_id"]]
            assert help_text==info["p2_help"]
            prompt=base_prompt+("\n\nHelp received: "+help_text if help_text else "")
            prompt+="\n\nReview your work and submit your answer to the current exercise."
            final=receipt(sub,"P2-final",messages(PILOT_STUDENT,prompt))
            hist=[first]
            fb=f"These cards do cancel: {b['second'][0]} and {b['second'][1]}."
            append_record(hist,p2,draft,help_text,final,fb)
            practice=receipt(sub,"P3",messages(PILOT_STUDENT,"\n\n".join(hist+["Current exercise: "+p3])))
            hist.append(f"Exercise: {p3}\nMy submitted answer: {practice}")
            wp=messages(PILOT_PUBLIC,"\n\n".join(hist+[WRITE]))
            written=rule_from(receipt(sub,"written-rule",wp))
            k=mastery_after_practice(data['k0'],data['rate'],3*data['dt'])
            u=random.Random(b['seed']).random()
            assert abs(k-info["k"])<1e-12 and u==info["u"] and (u<k)==info["gate_open"]
            frozen=written if u<k else None
            assert (written,frozen)==(info["written_rule"],info["frozen_rule"])
            rec={}
            for name in ("Q1","Q2","Q3","Q3_written"):
                direct=name=="Q3_written"
                q=b["exams"]["Q3" if direct else name]
                answer=receipt(sub,name,exam_prompt(PILOT_STUDENT,written if direct else frozen,q))
                if name.startswith("Q3"):
                    rec["field_"+name.lower()]=field(answer,b["q3_key"])
            fields[book+"-"+arm]=dict(**rec,book_id=book,arm=arm)
    if not (folder/"grading_review.json").is_file():
        print("Pilot receipts audited. Awaiting independent grade review.")
        return
    rows=read(folder/"grading_review.json")
    assert len(rows)==36 and set(fields)=={s["case"] for s in rows}
    result=[]
    for s in rows:
        row={**s,**fields[s["case"]]}
        result.append(row)
    for book in data["books"]:
        match=[s for s in result if s["book_id"]==book]
        assert len({str(s['p2_before']) for s in match})==len({str(s['p1']) for s in match})==1
    lock(folder/"grades.json",result)
    for arm in ARMS:
        group=[s for s in result if s['arm']==arm]
        print(arm,{k:sum(s[k]==[1,1] for s in group)
                   for k in ('p1','p2_before','p2_after','p3','q3','q3_written')},
              'rule',sum(s['written']=='correct' for s in group))
    print("P2 full drafts",sum(s['p2_before']==[1,1] for s in result if s['arm']=='materials'),"/ 12")


if __name__=="__main__":
    ablation()
    pilot()
    assert counts['ablation']==72 and counts['pilot']==300 and len(ids)==372
    lock(OUT/"audit.json",dict(counts=dict(counts),unique_receipts=len(ids),non_json_replies=format_issues,
                               previous_ids=len(prior_ids),model=SETTINGS['model'],cross_batch_id_overlap=0))
    print(dict(counts),format_issues)
