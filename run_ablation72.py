"""Remove just the last P3 workbook feedback. Compare with the old direct-memory Q3."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from followup_common import ARMS, OUT, SETTINGS, ask, client, digest, lock, read, rule_from
from run_rules36 import ROOT, PUBLIC, STUDENT, WRITE, exam_questions
from run_button_transfer import validate_record

DEST = OUT / "ablation"


def design():
    bank = read(ROOT / "protocol.json")["books"]
    cases = {}
    for book, b in bank.items():
        for arm in ARMS:
            case = book + "-" + arm
            src = ROOT / "hint_repair" if arm == "ai_tutor" else ROOT
            d = src / "data" / case
            old = read(d / "run.json")
            files = [d / "responses" / (q + ".json") for q in ("written-rule", "Q3_written")]
            writer, exam = map(read, files)
            for record in (writer, exam):
                validate_record(record, {**SETTINGS, "response_format": {"type":"json_object"},
                                         "messages": record["request"]["messages"]})
            wp = deepcopy(writer["request"]["messages"])
            ep = deepcopy(exam["request"]["messages"])
            assert wp[0]["content"] == PUBLIC
            assert old["written_rule"] == rule_from(writer["answer"])
            assert ep[0]["content"] == STUDENT + "\nYour exam memory:\n" + (old["written_rule"] or "(empty)")
            assert ep[1]["content"] == exam_questions(b)["Q3"]
            feedback = "\nWorkbook feedback: " + old["practice"][-1]["feedback"]
            ending = feedback + "\n\n" + WRITE
            assert wp[1]["content"].endswith(ending)
            wp[1]["content"] = wp[1]["content"][:-len(ending)] + "\n\n" + WRITE
            cases[case] = dict(arm=arm, book=book, base=str(d.relative_to(ROOT)), feedback=feedback,
                               parent_hashes=[digest(p) for p in files], writer_prompt=wp,
                               exam_question=ep[1]["content"])
    assert len(cases) == 36
    spec = dict(design="Preserve the full practice record except final P3 workbook feedback. "
                "Write a new rule, then make one fresh direct-memory Q3 call. No extra gate.",
                primary="Paired differences in correct rule and Q3 full credit vs direct Q3_written. "
                "Use whole answers under the frozen rubric. Report field-only choice separately.",
                rubric_sha256=digest(ROOT/"rubric.md"), settings=SETTINGS, cases=cases)
    lock(DEST / "protocol.json", spec)
    return cases


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    cases = design()
    print("Locked 36 practice histories and 72 requests.", flush=True)
    if not args.run:
        return
    with client() as conn:
        def run(case):
            row = cases[case]
            folder = DEST / "data" / case
            rule = rule_from(ask(conn,folder,"written-rule",row["writer_prompt"]))
            prompt = [{"role":"system","content":STUDENT+"\nYour exam memory:\n"+(rule or "(empty)")},
                      {"role":"user","content":row["exam_question"]}]
            ask(conn,folder,"Q3_written",prompt)
            print(case, "complete", flush=True)
        names = list(cases)
        run(names[0])
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(run, names[1:]))


if __name__ == "__main__":
    main()
