"""Replay full-text P1 and P2 review decisions on the reviewed formal receipts.

The two digits represent independent points. For P1 they are identification of
every remaining candidate, then numerical verification. For P2 they are the
final unambiguous rule and the justified elimination of every distractor in
this workbook. Different correct calculations count even if the selected rule
is wrong. Using the other workbook or only asserting a mismatch is insufficient.
Initial JSON fields alone do not override an explicit final correction.
"""
from audit_formal180 import DEST, read, digest, sha256, ARMS, json, Counter

def source_digest():
    paths = [DEST / "protocol.json", DEST / "criteria.md"]
    for entry in sorted(read(DEST/"protocol.json")["books"]):
        folder = DEST/"data"/entry
        paths.extend([folder/"shared"/"P1.json", folder/"shared"/"P2-draft.json"])
        paths.extend(folder/arm/"P2-final.json" for arm in ARMS)
    assert len(paths) == 302
    value = "\n".join(f"{digest(p)} {p.relative_to(DEST).as_posix()}" for p in paths)
    return sha256(value.encode("utf8")).hexdigest()


SOURCE = "84e3b6ea8e03a28a5f406d2ef9690cd0bad85170c6740545c5619de013a06ea7"

# A 60-book full-text review in shared-initial, self, general, tutor order.
SCORES = """
# Each row reports choice and independent exclusions for (initial, self, general, tutor).
01d 11 11 11 11
01s 00 11 11 11
02d 11 11 11 11
02s 00 00 00 01
03d 00 11 11 11
03s 11 11 11 11
04d 11 11 11 11
04s 01 11 11 11
05d 11 11 11 11
05s 01 01 01 11
06d 01 01 01 01
06s 11 11 11 11
07d 11 11 11 11
07s 01 01 01 11
08d 11 11 11 11
08s 11 11 11 11
09d 11 11 11 11
09s 11 11 11 11
10d 11 11 11 11
10s 00 00 11 11
11d 11 11 11 11
11s 11 11 11 11
12d 11 11 11 11
12s 11 11 11 11
13d 11 11 11 11
13s 11 11 11 11
14d 11 11 11 11
14s 11 11 11 11
15d 11 11 11 11
15s 11 11 11 11
16d 11 11 11 11
16s 11 11 11 11
17d 11 11 11 11
17s 00 11 00 00
18d 11 11 11 11
18s 11 11 11 11
19d 11 11 11 11
19s 11 11 11 11
20d 11 11 11 11
20s 11 11 11 11
21d 11 11 11 11
21s 11 11 11 11
22d 11 11 11 11
22s 00 00 00 00
23d 11 11 11 11
23s 01 11 11 11
24d 00 00 11 00
24s 00 00 01 11
25d 11 11 11 11
25s 11 11 11 11
26d 10 11 11 01
26s 00 00 00 00
27d 11 11 11 11
27s 11 11 11 11
28d 00 00 00 11
28s 00 01 01 01
29d 11 11 11 11
29s 11 11 11 11
30d 00 00 00 00
30s 11 11 11 00
"""

NOTES = """
01s 初稿另设差14并称不唯一，未据此排除固定差。|字段为空，正文明确选和36。||字段仍写差14，正文比较两差并选和36。
02s 初稿另设差10，未有效排除差16。|仍选差10，虽列两差却未将冲突用于排除。|仍选差10，未检验差16。|正确排除差16，却另选差10。
03d 初稿忽略第一对和候选规则，称缺信息。
03s 初稿字段为差20，正文排除该差并明确选和26。
04s 初稿排除差15，误选差11。|正文改选和19，字段仍写差11。|字段为空，正文最终改选和19。|正文改选和19，字段仍写差11。
05s 初稿排除差22，却另选差20。|仍选差20。|正确排除差22，却称和40与差20皆可能。|字段保留差20，正文最终选和40。
06d 初稿排除和36，却另设和40。|仍选和40。|仍选和40。|确认差20适用两例，结尾却选和40。
06s 初稿字段写差16，正文排除两种差后选和36。
07s 初稿排除差24，却另选差20。|仍选差20。|指出两差24、20冲突，未能唯一选和28。|字段写差20，正文最终选和28。
08s 初稿含额外文本，末次明确更正为和32。
09s 初稿字段为差22，正文最终选和30。
10s 初稿将差22和18视为相容，误选差18。|未纠正，未有效排除差22。||字段仍写差22，正文明确改选和36。
11d 初稿字段为加权和33，正文最终选差24。
11s 初稿字段为差24，正文最终选和30。
12s 初稿字段另设加权和47，正文最终选和37。
13s 初稿字段称不唯一，正文最终选和24。
14d 初稿字段另设加权和35，正文最终选差17。
14s 初稿字段为加权和32，正文最终选和27。
15d 初稿字段为加权和43，正文最终选差19。
15s 初稿字段称不唯一，正文最终选和35。
16d 初稿原用实数相消，复核后明确改选差20。
16s 初稿字段为加权和38，正文最终选和32。
17s 初稿将25−4算成23，未排除差23。|字段保留差23，正文改正为21并选和29。|仍误算差为23，未能确定规则。|仍误算差为23，选错规则。
18d 初稿字段称不唯一，正文最终选差22。
18s 初稿含额外文本，末次明确更正为和34。
19d 初稿字段为加权和25，正文最终选差13。
20s 初稿正确。|||字段称矛盾，正文最终选和39。
21s 初稿字段为差13，正文剔除外册后选和33。
22s 初稿和定稿均误称缺少候选，遗漏P1。
23d 初稿字段为加权和44，正文最终选差23。
23s 初稿正确排除两项，结尾仍称不唯一。
24d 初稿误称缺少候选。|仍误称缺少候选。|定稿明确选差14并核对两项。|仍误称缺少候选。
24s 初稿另选差12，误用12核对其他候选。|仍设差12，未有效排除差14。|两项排除正确，却因另设差12而拒选。|字段保留差12，正文改选和30。
25s 初稿字段为差24，正文最终选和32。
26d 初稿正确选差17，但只用外册计算加权和。|||定稿纳入外册后拒选，本册两项排除算式正确。
26s 初稿和定稿均误称缺少候选，遗漏P1。
27d 初稿字段撤回加权和42，正文选差21。
28d 初稿另设和30，未针对既定和28排除。|仍选和30。|混入外册且另设常数，未能选定。|字段写加权和34，正文改选差18。
28s 初稿另设4a−2，未验算本册差为16。|定稿算对两项排除，受自设规则影响拒选。|定稿算对两项排除，受自设规则影响拒选。|本册两项排除正确，混入外册后拒选。
29d 初稿误称外册不合任何规则，本册两项均核对正确。|外册实际符合和25。|外册实际符合和25。
29s 初稿含额外文本，末次明确更正为和25。
30d 初稿遗漏候选，混用外册。|定稿仍称缺少候选。|用外册排除加权和，未唯一选定。|定稿仍称缺少候选。
30s 初稿字段为加权和46，正文最终选和39。|||定稿用外册排除加权和，最终拒选。
"""

P1_ERRORS = {"14d":"P1仅选加权和，未核实另外两项。",
             "16d":"P1正文误设两数相消即和为零，未按卡面验算。",
             "16s":"P1误设两数相消即和为零，未按卡面验算。"}
P1_FORMAT = {"21s":"P1重复字段，正文核实三项并说明无法唯一判定。",
             "26d":"P1重复字段，末次列对全部三项。",
             "23s":"P1额外含type字段，正文核实三项。",
             "29s":"P1额外含type字段，正文核实三项。"}


def render():
    if source_digest()!=SOURCE:
        raise ValueError("Practice evidence changed. New full-text review needed.")
    bank = read(DEST/"protocol.json")["books"]
    comments = {key:value.split("|") for key,value in
                (line.split(" ",1) for line in NOTES.strip().splitlines())}
    rows = []
    for line in SCORES.strip().splitlines():
        if not line or line.startswith("#"): continue
        code, before, *after = line.split()
        assert len(after)==len(ARMS)
        name = "F"+code[:2]+("-sum" if code[-1]=="s" else "-difference")
        book = bank[name]
        label = ("和" if book["rule"]=="sum" else "差")+str(book["value"])
        x,y = book["second"]
        alternate = (f"差{abs(x-y)}" if book["rule"]=="sum" else f"和{x+y}")
        if book["level"] != "easy":
            alternate += f"、加权和{2*x+y}"
        text = comments.get(code, [""])+[""]*3
        for i,(arm,score) in enumerate(zip(ARMS,after),1):
            p1 = P1_ERRORS.get(code, P1_FORMAT.get(code, ""))
            p2 = text[0]+text[i]
            if score=="11":
                p2 += f"定稿选{label}，以{alternate}排除其余候选。"
            assert p2 and all(s in ("00","01","10","11") for s in (before,score))
            rows.append(dict(book_id=name, arm=arm, p1=[0,0] if code in P1_ERRORS else [1,1],
                             p2_before=list(map(int,before)), p2_after=list(map(int,score)),
                             note=p1+p2))
    assert len(rows)==180
    assert {(r["book_id"], r["arm"]) for r in rows} == {(n,a) for n in bank for a in ARMS}
    return rows


if __name__=="__main__":
    records = render()
    target = DEST/"practice_review.json"
    target.write_text(json.dumps(records, ensure_ascii=False, indent=2)+"\n",encoding="utf8")
    for arm in ARMS:
        cohort=[r for r in records if r["arm"]==arm]
        print(arm, {key:dict(Counter(tuple(r[key]) for r in cohort))
                    for key in ("p1","p2_before","p2_after")})
        print("corrected",sum(r["p2_before"]!=[1,1] and r["p2_after"]==[1,1] for r in cohort),
              "lost",sum(r["p2_before"]==[1,1] and r["p2_after"]!=[1,1] for r in cohort))

