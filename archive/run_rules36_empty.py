"""Supplemental empty-memory diagnostic, one fresh Q3 call per unique input."""

import hashlib
import json
import os
from pathlib import Path

import httpx

from run_rules36 import API, ROOT, SETTINGS, STUDENT, call, exam_questions, messages, save


def main():
    main_protocol = ROOT / "protocol.json"
    bank = json.loads(main_protocol.read_text(encoding="utf-8"))["books"]
    dest = ROOT / "empty_check"
    dest.mkdir(exist_ok=True)
    probe = {f: exam_questions(bank[f+"-sum"])["Q3"] for f in sorted({b["family"] for b in bank.values()})}
    assert len(set(probe.values())) == len(probe) == 6
    for family,question in probe.items():
        assert question == exam_questions(bank[family+"-difference"])["Q3"]
    protocol = dict(parent_sha256=hashlib.sha256(main_protocol.read_bytes()).hexdigest(),
                    reason="Supplement specified after finding all six prespecified ODE draws passed.",
                    prompts=probe,settings=SETTINGS,system=STUDENT+"\nYour exam memory:\n(empty)",
                    measures="Per family: recognises unavailable information, uniquely chooses or guesses, "
                             "and conditional arithmetic supporting each candidate; score under the original Q3 rubric. "
                             "Identical requests shared by two latent rules, not repeated trajectory observations.")
    file=dest/"protocol.json"
    if file.exists() and json.loads(file.read_text(encoding="utf-8"))!=protocol:
        raise ValueError("Supplement protocol differs.")
    save(file,protocol)
    with httpx.Client(base_url=API,headers={"Authorization":"Bearer "+os.environ["DEEPSEEK_API_KEY"]},
                      timeout=120,follow_redirects=False) as client:
        for family,q in probe.items():
            call(client,dest,family,messages(protocol["system"],q),True)
            print(f"{family} empty Q3 complete",flush=True)


if __name__=="__main__":
    main()
