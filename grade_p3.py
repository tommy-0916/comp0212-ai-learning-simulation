"""Rebuild the offline P3 scoring record from the reviewed formal batch.

The annotations are full-text judgements on these 180 responses only. They
cannot be applied to new model generations. The digest checks the reviewed
answer text, question and scoring key before any annotation is attached.
"""
from collections import Counter
from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent / "formal180"
REVIEWED_SHA256 = "e07a55a2e9a849af60204eadab310aebce0a6fa979f6d5d115345ebb30f50738"

# Format F{number}-{rule}-{arm} is shortened to number + rule and arm initials.
# All P3 prompts supply two sufficient examples and an exhaustive proposal list.
# As in rules36/S4, simply listing conditional alternatives does not demonstrate
# checking the unique workbook rule. Choice and arithmetic are judged separately.
EXCEPTIONS = {
    "02sg": ([0,0],"字段为 17，正文沿用错误的差 10，最后拒选。"),
    "02sa": ([0,0],"字段为 17，正文按差 10 排除全部选项，未用和 26。"),
    "05sm": ([0,0],"按差 20 推出 32，不接受选项，遗漏和 40。"),
    "06dm": ([1,0],"明确选中 32，却称依据为固定和并排除了正确的差 20。"),
    "06dg": ([0,0],"认定和为 40，要求卡 28，拒绝现有选项。"),
    "07sm": ([0,0],"字段为 21，正文误采用差 20，最终拒选。"),
    "07sg": ([0,0],"忽略两个例子的和均为 28，误判条件冲突。"),
    "09da": ([0,1],"正确识别差 22，算对 |9−31|=22 和 |9−21|=12，却把结论写成 21。"),
    "10sm": ([0,0],"字段为 25，正文排除和 36，误用差 18 后拒选。"),
    "17sg": ([0,0],"列出和 29 与差 23 的条件答案，未排除不符合第二例的差 23，拒选。"),
    "17sa": ([0,0],"字段为 23，正文最后按差 23 明确选 29，忽略和 29。"),
    "22sg": ([0,0],"认为需先给出首卡 12 的例子，未从已知两例推出和 29。"),
    "22sa": ([0,0],"认为两例不足，未用固定和 29 选卡或验算。"),
    "24sg": ([0,0],"列出和 30 能推出 18，却保留不相容的差 12，未确定规则和搭档。"),
    "24dm": ([0,0],"把 9+23 误认作 30，保留两条规则，未确定搭档。"),
    "26sm": ([0,0],"列出候选算式，未认出两例均符合和 33，最终拒选。"),
    "26sg": ([0,0],"误认为缺少规则，未据两例辨认和 33 或验算。"),
    "26sa": ([0,0],"误认为不能唯一选择，未辨认和 33 或验算。"),
    "28sm": ([0,0],"引入候选外关系，未确定和 28，未选卡。"),
    "28sg": ([0,0],"仅条件性列出和 28 及自造公式，未判定本册规则，拒选。"),
    "28sa": ([0,0],"误把自造公式和固定和并列，未确定规则和搭档。"),
    "28dm": ([0,0],"字段为 15，正文最后按和 28 选 19，未按差 18 选 27。"),
    "30dm": ([0,0],"仅列三个候选的和，漏掉固定差 25，拒选。"),
    "30dg": ([0,0],"混入别册配对，列出候选计算结果，却排除正确的差 25，拒选。"),
    "30da": ([0,0],"混入别册配对，枚举各候选值，未认出本册固定差 25，拒选。"),
}
NOTES = {
    "02sm":"先误用差 10，随后按两例改为和 26，确定 9+17=26。",
    "05sg":"先尝试差 20，最后明确选 28，按和 40 验证 12+28=40。",
    "18dg":"回复有两个 JSON，先填 23，后明确更正为 33，验算 |11−33|=22。",
    "22sm":"先误用差 11，正文改用和 29，确认 12+17=29，覆盖字段 25。",
    "24sm":"先误用差 12，最后明确按和 30 选 18 并算出 12+18=30。",
    "24da":"先尝试和 30，最后按差 14 确认 |12−26|=14，覆盖字段 18。",
    "30sa":"排除加权式后采用和 39，确认 11+28=39。",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def run():
    protocol = read(ROOT / "protocol.json")
    records = []
    rows = []
    observed = set()
    for book,b in protocol["books"].items():
        x = int(re.search(r"card is (\d+)",b["practice"][2]).group(1))
        y, value = b["p3_key"], b["value"]
        match = lambda z: x+z == value if b["rule"]=="sum" else abs(x-z) == value
        assert [z for z in b["p3_choices"] if match(z)] == [y]
        check = f"{x}+{y}={value}" if b["rule"]=="sum" else f"|{x}−{y}|={value}"
        for arm in protocol["arms"]:
            tag = book[1:3] + book[4] + arm[0]
            assert tag not in observed
            observed.add(tag)
            rec = read(ROOT/"data"/book/arm/"P3.json")
            raw = rec["answer"]
            assert rec["finish_reason"] == "stop"
            records.append((book,arm,b["practice"][2],b["p3_choices"],y,value,b["rule"],raw))
            obj, end = json.JSONDecoder().raw_decode(raw.lstrip())
            if raw.lstrip()[end:].strip():
                assert tag == "18dg"
            field = obj["answer"]
            prefix = "" if str(field)==str(y) else f"字段为 {field}，正文最终"
            grade, note = EXCEPTIONS.get(tag, ([1,1], NOTES.get(tag, f"{prefix}选 {y}，核算 {check}。")))
            rows.append(dict(book_id=book,arm=arm,p3=grade,note=note))
    assert set(EXCEPTIONS).union(NOTES).issubset(observed) and len(rows) == 180
    sha = hashlib.sha256(json.dumps(sorted(records),ensure_ascii=False).encode()).hexdigest()
    if sha != REVIEWED_SHA256:
        raise RuntimeError("P3 questions, keys or model answers have changed. Review them again.")
    target = ROOT/"p3_review.json"
    target.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    for arm in protocol["arms"]:
        group = [r for r in rows if r["arm"] == arm]
        print(arm,Counter(tuple(r["p3"]) for r in group))
    assert read(target) == rows


if __name__ == "__main__":
    run()
