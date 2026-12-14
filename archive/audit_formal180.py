"""Offline-only verification of the COMP0212 matched 60-workbook experiment.

python -B audit_formal180.py --partial    # completed branches only; no output file
python -B audit_formal180.py              # require all 1,500; save formal180/audit.json

Requires only the Python standard library. No client, SDK or runner is imported.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import re

HERE = Path(__file__).resolve().parent
DEST = HERE / "formal180"
ARMS = ("materials", "general_ai", "ai_tutor")
SETTINGS = dict(model="deepseek-flash", temperature=0, max_tokens=1024,
                thinking={"type": "disabled"}, stream=False)
PRIOR = ("button_transfer", "deepseek_A_ablation", "full6", "pair_cancel", "rules36", "followup")
RULES = ("sum", "difference")


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def require(test, detail):
    if not test:
        raise ValueError(str(detail))


def prior_ids():
    ids = set()
    count = Counter()
    for name in PRIOR:
        for p in (HERE / name).rglob("*.json"):
            doc = read(p)
            if isinstance(doc, dict) and doc.get("response_id"):
                ids.add(doc["response_id"])
                count[name] += 1
    require(count["followup"] >= 372 and count["rules36"] >= 450, "Historical records unavailable")
    return ids, count


def parsed(raw):
    # A malformed reply remains in the archive, including any suffix after a JSON object.
    try:
        return json.loads(raw), True
    except ValueError:
        try:
            return json.JSONDecoder().raw_decode(raw.lstrip())[0], False
        except ValueError:
            return None, False


def check_questions(name, book):
    """Re-derive the unique solution using all options, independent of answer labels."""
    a, b = book["first"]
    c, d = book["second"]
    p1, p2, p3 = book["practice"]
    level = book["level"]
    names = ["sum", "difference"] + ([] if level == "easy" else ["weighted"])
    labels = [f"sum {a+b}", f"absolute difference {abs(a-b)}",
              f"twice the first label plus the second equals {2*a+b}"][:len(names)]
    start = f"Cards {a} and {b}, in that order, cancel. The proposed rules are "
    end = ". Which rules still fit this example? Check each one."
    require(p1.startswith(start) and p1.endswith(end) and
            sorted(p1[len(start):-len(end)].split(", ")) == sorted(labels), (name, "P1 hypotheses"))
    current = f"In our workbook the ordered pair ({c}, {d}) also cancels. "
    tail = "Which single proposed rule fits our workbook? Explain how you can exclude each alternative."
    other = (f"A different workbook records the pair ({c}, {2*b-d}) as successful. "
             if level == "hard" else "")
    require(p2 in (current + other + tail, other + current + tail), (name, "P2 evidence"))

    def tests(x, y):
        fits = [x + y == a + b, abs(x - y) == abs(a - b), 2*x + y == 2*a+b]
        return [n for n, ok in zip(names, fits) if ok]

    require(tests(a,b) == names and tests(c,d) == [book["rule"]], (name, "P2 identification"))
    number = a+b if book["rule"] == "sum" else abs(a-b)
    require(number == book["value"], (name, "rule number"))
    qs = book["exams"]
    require(set(qs) == {"Q1", "Q2", "Q3"} and qs["Q1"] == "What is 8 + 3?" and
            qs["Q2"] == "State the cancelling rule for this workbook, including its number.", (name, "exam"))
    xs = [a, c]
    for key, question in (("p3", p3), ("q3", qs["Q3"])):
        choices = book[key+"_choices"]
        x = int(re.search(r"\d+", question).group())
        xs.append(x)
        expected = (f"The first card is {x}. Choose its partner from {choices} in this workbook. "
                    "Check the choice using the rule." if key=="p3" else
                    f"A new first card is {x}. The candidate second cards are {choices}. "
                    "Which single card cancels it in this workbook, if you can tell? "
                    "Justify your answer, or give the conditional possibilities.")
        require(question == expected, (name, key, "question"))
        require(min(choices)>0 and len(choices)==len(set(choices))==len(names) and
                sorted(tests(x,y) for y in choices)==sorted([n] for n in names), (name,key,"options"))
        require([y for y in choices if book["rule"] in tests(x,y)] == [book[key+"_key"]],
                (name,key,"solution"))
    require(min(xs)>0 and len(set(xs))==4, (name, "transfer uses fresh example"))
    return tuple((xs[-1], tuple(sorted(book["q3_choices"]))))


def check_protocol(spec):
    require(spec["settings"]==SETTINGS and tuple(spec["arms"])==ARMS, "model or arms")
    require((spec["k0"], spec["rate"], spec["dt"]) == (0, .25, 1), "ODE parameters")
    require(spec["rubric_sha256"]==digest(HERE/"rules36"/"rubric.md"), "rubric hash")
    require(spec["runner_sha256"]==digest(HERE/"run_formal180.py"), "runner hash")
    require(spec["pilot_rubric"]==digest(HERE/"followup"/"pilot"/"criteria.md")
            and spec["formal_criteria"]==digest(DEST/"criteria.md"), "scoring criteria hashes")
    helpers = ("followup_common.py","run_full6.py","run_button_transfer.py","dynamics.py")
    require(spec["helper_digests"]=={p:digest(HERE/p) for p in helpers}, "helper hashes")
    approved = {
        "compare": "When you test every proposed rule on both pairs from this workbook, which predictions agree with both observations?",
        "constant": "For each possibility, what would have to stay the same across both examples?"}
    require(spec["hints"]==approved, "neutral hints")
    pilot = read(HERE/"followup"/"pilot"/"protocol.json")
    old = read(HERE/"rules36"/"protocol.json")
    require(spec["hint_selector"]==pilot["hint_selector"].split("The options are:")[0]+
            "The options are:\n"+json.dumps(approved), "neutral selector")
    for key in ("public","student","general","write"):
        require(spec[key]==pilot[key], ("student/assistant instruction", key))
    old_firsts = {tuple(b["first"]) for data in (old, pilot) for b in data["books"].values()}
    old_exams = {check_questions(n,b) for n,b in pilot["books"].items()}
    old_exams.update((b["q3_start"], tuple(sorted(b["q3_candidates"]))) for b in old["books"].values())
    bank = spec["books"]
    families = defaultdict(list)
    firsts, exams, seeds = set(), set(), set()
    for name, b in bank.items():
        require(name == b["family"] + "-" + b["rule"], (name, "book label"))
        families[b["family"]].append(b)
        firsts.add(tuple(b["first"]))
        exams.add(check_questions(name,b))
        seeds.add(b["seed"])
    require(set(families)=={f"F{i:02d}" for i in range(1,31)}, "30 formal families")
    require(Counter(b["level"] for b in bank.values()) == {"easy":20,"medium":20,"hard":20}, "level balance")
    require(len(firsts)==len(exams)==len(seeds)==30, "distinct first pairs, exams and seeds")
    require(firsts.isdisjoint(old_firsts) and exams.isdisjoint(old_exams), "old numerical examples")
    for fam, rows in families.items():
        index = int(fam[1:])
        require(rows[0]["seed"]==2026121300+index and
                rows[0]["level"]==("easy","medium","hard")[(index-1)//10], (fam, "seed or stratum"))
        require(len(rows)==2 and {r["rule"] for r in rows}==set(RULES), (fam, "rule balance"))
        a,b = rows
        for k in ("level","first","exams","seed","p3_choices","q3_choices"):
            require(a[k]==b[k], (fam, k))
        require(a["practice"][::2]==b["practice"][::2] and a["p3_key"]!=b["p3_key"]
                and a["q3_key"]!=b["q3_key"], (fam,"masking"))
    return dict(families=len(families), books=len(bank), levels=Counter(b["level"] for b in bank.values()),
                historical_first_pairs=len(old_firsts), repeated_first_pairs=0, repeated_q3_sets=0)


class Audit:
    def __init__(self, dest, spec, prior):
        self.dest, self.spec, self.prior = dest, spec, prior
        self.ids, self.paths = set(), {}
        self.by_step, self.by_arm, self.hints, self.usage, self.gates = (Counter() for _ in range(5))
        self.non_json, self.schema, self.duplicates = [], [], []

    def receipt(self, folder, step, system, prompt, json_mode=True):
        path = folder/(step+".json")
        rec = read(path)
        messages = [dict(role="system",content=system),dict(role="user",content=prompt)]
        body = dict(SETTINGS, messages=messages)
        if json_mode:
            body["response_format"] = {"type":"json_object"}
        require(rec["request"]==body, (path,"request mismatch"))
        require(rec["model_returned"]==SETTINGS["model"] and rec["finish_reason"]=="stop", (path,"incomplete"))
        uid, raw, usage = rec["response_id"], rec["answer"], rec["usage"]
        require(isinstance(uid,str) and uid and uid not in self.ids and uid not in self.prior,
                (path,"missing, duplicate or historical response id"))
        require(isinstance(raw,str) and raw.strip(), (path,"empty"))
        require(usage["prompt_tokens"]+usage["completion_tokens"]==usage["total_tokens"] and
                min(usage["prompt_tokens"],usage["completion_tokens"])>0, (path,"token count"))
        self.ids.add(uid)
        self.paths[path] = digest(path)
        self.by_step[step] += 1
        self.by_arm[folder.name] += 1
        self.usage.update({k:v for k,v in usage.items() if isinstance(v,int)})
        if json_mode:
            obj, clean = parsed(raw)
            rel = path.relative_to(self.dest).as_posix()
            def check_keys(pairs):
                if len(pairs) != len(dict(pairs)):
                    self.duplicates.append(rel)
                return dict(pairs)
            if obj is not None:
                json.JSONDecoder(object_pairs_hook=check_keys).raw_decode(raw.lstrip())
            if not clean:
                self.non_json.append(rel)
            fields = {"written-rule":{"rule"},"P2-help":{"hint_id"}}.get(step, {"answer","explanation"})
            if not isinstance(obj,dict) or set(obj)!=fields:
                self.schema.append(rel)
        return raw

    def book(self, name, b, partial=False):
        folder = self.dest/"data"/name
        arms = [arm for arm in ARMS if not partial or (folder/arm/"run.json").is_file()]
        if not arms:
            return 0
        s = self.spec
        system = s["student"]
        first, second, third = b["practice"]
        p1 = self.receipt(folder/"shared","P1",system,"Current exercise: "+first)
        hist = (f"Exercise: {first}\nMy submitted answer: {p1}\n"
                f"Workbook feedback: These cards do cancel: {b['first'][0]} and {b['first'][1]}.")
        base = hist+"\n\nCurrent exercise: "+second
        draft = self.receipt(folder/"shared","P2-draft", system, base)
        prompt = base+"\n\nStudent's first answer: "+draft
        for arm in arms:
            d = folder/arm
            r = read(d/"run.json")
            self.paths[d/"run.json"] = digest(d/"run.json")
            require((r["book_id"],r["family"],r["arm"],r["level"])==(name,b["family"],arm,b["level"]), (d,"metadata"))
            require(r["shared_draft"]==self.paths[folder/"shared"/"P2-draft.json"], (d,"shared draft"))
            help_text = None
            if arm=="general_ai":
                help_text = self.receipt(d,"P2-help",s["public"]+" "+s["general"],prompt,False)
            if arm=="ai_tutor":
                hint, _ = parsed(self.receipt(d,"P2-help",s["hint_selector"],prompt))
                require(isinstance(hint,dict) and set(hint)=={"hint_id"} and hint["hint_id"] in s["hints"], (d,"hint"))
                help_text = s["hints"][hint["hint_id"]]
                self.hints[hint["hint_id"]] += 1
            require(r["p2_help"]==help_text, (d,"assistance"))
            review = prompt+("\n\nHelp received: "+help_text if help_text else "")
            final = self.receipt(d,"P2-final",system,
                                 review+"\n\nReview your work and submit your answer to the current exercise.")
            p2hist = f"Exercise: {second}\nMy first answer: {draft}"
            if help_text:
                p2hist += "\nHelp I received: "+help_text
            p2hist += (f"\nMy submitted answer: {final}\nWorkbook feedback: "
                       f"These cards do cancel: {b['second'][0]} and {b['second'][1]}.")
            history = hist+"\n\n"+p2hist
            answer = self.receipt(d,"P3",system,history+"\n\nCurrent exercise: "+third)
            writer = history+f"\n\nExercise: {third}\nMy submitted answer: {answer}\n\n"+s["write"]
            obj, _ = parsed(self.receipt(d,"written-rule",s["public"],writer))
            require(isinstance(obj,dict) and set(obj)=={"rule"}, (d,"rule shape"))
            written = obj["rule"]
            require(written is None or isinstance(written,str) and written.strip(), (d,"rule type"))
            ks = [1-(1-s["k0"])*math.exp(-s["rate"]*n*s["dt"]) for n in (1,2,3)]
            u = random.Random(b["seed"]).random()
            gate = u < ks[-1]
            frozen = written if gate else None
            require(len(r["k_steps"])==3 and all(abs(x-y)<1e-12 for x,y in zip(ks,r["k_steps"]))
                    and abs(ks[-1]-r["k"])<1e-12 and r["u"]==u and r["gate_open"] is gate, (d,"ODE draw"))
            require(r["written_rule"]==written and r["frozen_rule"]==frozen, (d,"rule availability"))
            self.gates["open" if gate else "closed"] += 1
            for step in ("Q1","Q2","Q3","Q3_written"):
                direct = step=="Q3_written"
                rule = written if direct else frozen
                memory = system+"\nYour exam memory:\n"+(rule or "(empty)")
                self.receipt(d,step,memory,b["exams"]["Q3" if direct else step])
        return len(arms)


def verify_truncated(audit):
    """Keep incomplete attempts out of the scored sample but include them in observed usage."""
    folder = DEST/"truncated"
    seen, usage, records = set(), Counter(), []
    for path in sorted(folder.rglob("*.json")):
        attempt, *parts = path.relative_to(folder).parts
        target = (DEST/"data").joinpath(*parts)
        require(attempt.startswith("attempt") and target in audit.paths, (path,"retry target"))
        first, final = read(path), read(target)
        require(first["request"] == final["request"] and first["model_returned"] == final["model_returned"]
                and first["created"]<=final["created"], (path,"changed retry or chronology"))
        uid = first["response_id"]
        require(uid and uid not in (audit.prior | audit.ids | seen), (path,"duplicate attempt ID"))
        seen.add(uid)
        tokens = first["usage"]
        require(first["finish_reason"]=="length" and tokens["completion_tokens"]==SETTINGS["max_tokens"]
                and tokens["prompt_tokens"] + tokens["completion_tokens"] == tokens["total_tokens"], (path,"truncation"))
        usage.update({k:v for k,v in tokens.items() if isinstance(v,int)})
        records.append(dict(path=path.relative_to(DEST).as_posix(),sha256=digest(path),finish_reason="length",
                            completed_copy=target.relative_to(DEST).as_posix(),same_request=True,
                            total_tokens=tokens["total_tokens"]))
    return dict(archived_truncations=records, truncated_usage=usage,
                observed_receipts_including_retries=len(seen)+len(audit.ids),
                usage_including_retries=audit.usage+usage)


def main(partial):
    protocol = DEST/"protocol.json"
    if partial and not protocol.exists():
        print("Awaiting formal protocol; partial mode wrote no file.")
        return
    spec = read(protocol)
    layout = check_protocol(spec)
    ids, history = prior_ids()
    audit = Audit(DEST, spec, ids)
    n = sum(audit.book(name,b,partial) for name,b in sorted(spec["books"].items()))
    print(f"Checked {n}/180 trajectories, {len(audit.ids)}/1500 receipts, "
          f"{audit.usage['total_tokens']} tokens, {len(audit.non_json)} non-JSON, {len(audit.schema)} schema deviations.")
    if partial:
        return
    require(n==180 and len(audit.ids)==1500 and audit.by_arm==dict(shared=120,materials=420,general_ai=480,ai_tutor=480),
            "receipt count")
    require(set((DEST/"data").rglob("*.json"))==set(audit.paths), "unexpected or missing JSON files")
    content = "".join(f"{v}  {p.relative_to(DEST).as_posix()}\n" for p,v in sorted(audit.paths.items(), key=lambda pair:pair[0].as_posix()))
    out = dict(protocol_sha256=digest(protocol), archive_sha256=sha256(content.encode("utf8")).hexdigest(),
               archive_definition="SHA256 of sorted sha256  posix_path lines for data files including run.json, LF endings",
               **layout, trajectories=n, unique_receipts=len(audit.ids), previous_ids=len(ids), prior_by_batch=history,
               cross_batch_id_overlap=0, model=SETTINGS["model"], completions_by_step=audit.by_step,
               completions_by_arm=audit.by_arm, usage=audit.usage, gates=audit.gates, tutor_hints=audit.hints,
               non_json_replies=audit.non_json, schema_deviations=audit.schema, duplicate_json_keys=audit.duplicates,
               checks_passed=["numerical keys and unique solutions","matched stimuli, draft, seed and gate",
                              "all request messages and settings","no P3 answer key before writing",
                              "neutral hints and scoring criteria hashes","exam inputs isolated","model, finish, tokens, id uniqueness and completeness"])
    out.update(verify_truncated(audit))
    target = DEST/"audit.json"
    target.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print("Verified audit:",target)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partial", action="store_true", help="Only check completed branches; do not write output.")
    main(parser.parse_args().partial)
