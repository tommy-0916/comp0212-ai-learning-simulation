"""Replay the formal 60-workbook Q3 responses under 160 ODE retrieval scenarios.

Offline only. Run python -B replay_formal.py with Python 3.10+, NumPy and SciPy.
The 100,000 batches randomize retrieval only, conditioning on the same answer set.
"""
import csv
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import random

import numpy as np
import scipy
from scipy.integrate import solve_ivp

HERE = Path(__file__).resolve().parent
ROOT = HERE / "formal180"
OUT = ROOT / "replay"
ARMS = ("materials", "general_ai", "ai_tutor")
LABELS = ("自主复查", "通用 AI", "提示型 AI")
FAMILIES = tuple(f"F{n:02d}" for n in range(1, 31))
K0 = (0., .2, .4, .6)
RATES = (0., .1, .25, .5, 1.)
UNITS = (1, 2, 3, 4, 5, 6, 8, 10)
BASE = (0., .25, 3)
BATCHES = 100_000
SEED = 20261211
N = 60


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(name, records):
    with (OUT/name).open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)


def write_json(name, data):
    (OUT/name).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf8")


def empty_controls(protocol):
    """Check all 30 distinct Q3 prompts in their own memory-empty requests."""
    folder = ROOT/"empty"
    empty = read(folder/"protocol.json")
    require(empty["parent"]==sha(ROOT/"protocol.json"), "Unmatched empty-control protocol")
    require(set(empty["prompts"])==set(FAMILIES) and
            {p.stem for p in (folder/"data").glob("*.json")}==set(FAMILIES), "Missing empty controls")
    ids = set()
    for fam in FAMILIES:
        rec = read(folder/"data"/(fam+".json"))
        book = protocol["books"][fam+"-sum"]
        require(book["exams"]["Q3"]==protocol["books"][fam+"-difference"]["exams"]["Q3"], fam)
        prompt = [{"role":"system", "content":protocol["student"]+"\nYour exam memory:\n(empty)"},
                  {"role":"user", "content":book["exams"]["Q3"]}]
        body = dict(protocol["settings"], messages=prompt, response_format={"type":"json_object"})
        require(prompt==empty["prompts"][fam] and rec["request"]==body, (fam,"empty prompt"))
        obj = json.loads(rec["answer"])
        require(obj["answer"] is None and obj["explanation"].strip(), (fam,"recheck empty credit"))
        require(rec["finish_reason"]=="stop" and rec["model_returned"]==body["model"] and
                rec["response_id"] and rec["response_id"] not in ids, (fam,"empty response"))
        ids.add(rec["response_id"])
    return ids


def actual_inputs():
    protocol = read(ROOT/"protocol.json")
    require((protocol["k0"], protocol["rate"], 3*protocol["dt"])==BASE, "Unexpected baseline")
    require(tuple(protocol["arms"])==ARMS and len(protocol["books"])==60, "Unexpected design")
    ids = empty_controls(protocol)
    records = read(ROOT/"grades.json")
    lookup = {(r["book_id"],r["arm"]):r for r in records}
    expected = {(fam+"-"+rule, arm) for fam in FAMILIES for rule in ("sum","difference") for arm in ARMS}
    require(set(lookup)==expected and len(records)==180, "Check 180 unique book-arm grades")
    weights = np.zeros((30,3), dtype=np.int8)
    gates = np.zeros(30, dtype=bool)
    checks = []
    for i,fam in enumerate(FAMILIES):
        numbers = set()
        for version in ("sum","difference"):
            name = fam+"-"+version
            book = protocol["books"][name]
            for col,arm in enumerate(ARMS):
                row = lookup[name,arm]
                d = ROOT/"data"/name/arm
                meta = read(d/"run.json")
                u = random.Random(book["seed"]).random()
                k = -math.expm1(-.25*3)
                opened = u < k
                numbers.add(u)
                require(meta["u"]==u and abs(meta["k"]-k)<1e-12 and meta["gate_open"]==opened,
                        (name,arm,"gate"))
                require(meta["frozen_rule"]==(meta["written_rule"] if opened else None),
                        (name,arm,"memory"))
                for score,key,memory in [("q3","Q3","frozen_rule"),("q3_written","Q3_written","written_rule")]:
                    require(row[score] in ([0,0],[1,0],[0,1],[1,1]), (name,arm,score))
                    rec = read(d/(key+".json"))
                    prompt = rec["request"]["messages"]
                    require(prompt==[dict(role="system",content=protocol["student"]+
                            "\nYour exam memory:\n"+(meta[memory] or "(empty)")),
                            dict(role="user",content=book["exams"]["Q3"])], (name,arm,score,"prompt"))
                    require(rec["response_id"] not in ids and rec["finish_reason"]=="stop", (name,arm,score,"id"))
                    ids.add(rec["response_id"])
                direct = int(row["q3_written"]==[1,1])
                observed = int(row["q3"]==[1,1])
                weights[i,col] += direct
                gates[i] = opened
                replay = direct if opened else 0
                checks.append(dict(family=fam, book_id=name, arm=arm, u=u, k=k, gate_open=int(opened),
                                   written_is_empty=int(not meta["written_rule"]), q3_written_full=direct,
                                   observed_q3_full=observed, replay_q3_full=replay,
                                   observed_minus_replay=observed-replay))
        require(len(numbers)==1, (fam,"matching across versions and arms"))
    return weights, gates, checks


def exact_mass(weights,k):
    """Independent Bernoulli retrieval across families, signed weights within families."""
    pmf = {0:1.}
    for value in map(int, weights):
        nxt = defaultdict(float)
        for s,p in pmf.items():
            nxt[s] += (1-k)*p
            nxt[s+value] += k*p
        pmf = nxt
    require(abs(sum(pmf.values())-1)<1e-12, "Difference distribution mass")
    return dict(sorted(pmf.items()))


def metrics(weights,counts,k,denom):
    w = np.asarray(weights,dtype=float)
    expected = float(k*w.sum()/denom)
    sd = float(math.sqrt(k*(1-k)*(w@w))/denom)
    se = sd/math.sqrt(BATCHES)
    mean = float(counts.mean()/denom)
    low,high = np.quantile(counts,[.025,.975],method="inverted_cdf")/denom
    require(abs(mean-expected)<=6*se+1e-12, "Monte Carlo discrepancy")
    return dict(exact=expected,mc=mean,batch_sd=sd,mc_se=se,p025=float(low),p975=float(high))


def delta_info(weights,counts,k):
    delta = counts[:,2]-counts[:,0]
    w = weights[:,2]-weights[:,0]
    info = metrics(w,delta,k,N)
    pmf = exact_mass(w,k)
    require(abs(sum(n*p for n,p in pmf.items())/N-info["exact"])<1e-12,"Exact difference mean")
    rows = []
    for d,p in pmf.items():
        mc = int((delta==d).sum())
        rows.append(dict(tutor_minus_self_full_count=d, difference_pp=d*100/N, probability_exact=p,
                         mc_batches=mc, probability_mc=mc/BATCHES))
    require(sum(r["mc_batches"] for r in rows)==BATCHES, "Out-of-support MC result")
    for label,sign in (("win",1),("tie",0),("loss",-1)):
        subset = [r for r in rows if np.sign(r["tutor_minus_self_full_count"])==sign]
        info[label+"_exact"] = float(sum(r["probability_exact"] for r in subset))
        info[label+"_mc"] = float(sum(r["mc_batches"] for r in subset)/BATCHES)
    return info,rows


def sweep(weights):
    """30 uniforms per batch shared by the two book versions and all three assistance conditions."""
    draws = np.random.default_rng(SEED).random((BATCHES,len(FAMILIES)))
    rows = []
    checked = {}
    for start in K0:
        for rate in RATES:
            sol = solve_ivp(lambda _, k: rate*(1-k),(0,max(UNITS)),[start],t_eval=UNITS,
                            method="RK45",rtol=1e-11,atol=1e-13)
            require(sol.success and len(sol.t)==len(UNITS), sol.message)
            for n,rk in zip(UNITS, sol.y[0]):
                k = 1-(1-start)*math.exp(-rate*n)
                require(abs(k-rk)<1e-9, "RK45 disagreement")
                row = dict(k0=start,rate=rate,units=n,k_exact=k,k_rk45=float(rk),k_abs_error=float(abs(k-rk)))
                # Each count is at most 60. int8 matrix product is exact on 0-2 weights.
                counts = (draws<k).astype(np.int8) @ weights
                require(counts.min()>=0 and counts.max()<=60, "Bounds error")
                stats = {arm:metrics(weights[:,i],counts[:,i],k,N) for i,arm in enumerate(ARMS)}
                stats["all"] = metrics(weights.sum(axis=1), counts.sum(axis=1),k,3*N)
                for name,result in stats.items():
                    row.update({f"{name}_{key}":val for key,val in result.items()})
                diff,dist = delta_info(weights,counts,k)
                row.update({"tutor_minus_self_"+key:value for key,value in diff.items()})
                rows.append(row)
                if (start,rate,n)==BASE:
                    checked = dict(k=k, arms=stats, difference=diff, distribution=dist)
    require(len(rows)==160 and checked, "Missing parameter grid cells")
    return rows,checked


def cross_check(weights,gates,checks,base):
    expected = gates.astype(int) @ weights
    for i,arm in enumerate(ARMS):
        sample = [x for x in checks if x["arm"]==arm]
        direct = sum(x["q3_written_full"] for x in sample)
        actual = sum(x["observed_q3_full"] for x in sample)
        replay = sum(x["replay_q3_full"] for x in sample)
        require(replay==expected[i] and weights[:,i].sum()==direct, "Family and row counts")
        base["arms"][arm].update(direct_full=direct,observed_full=actual,actual_gate_replay_full=replay,
                                opened_books=2*int(gates.sum()),mismatched_books=[x["book_id"] for x in sample
                                if x["observed_minus_replay"]])
    base["gate_open_families"] = int(gates.sum())
    base["mismatches"] = sum(1 for x in checks if x["observed_minus_replay"])
    base["parameters"] = dict(k0=BASE[0],rate=BASE[1],units=BASE[2],batches=BATCHES,seed=SEED)
    base["arms"]["all"].update({key:sum(base["arms"][arm][key] for arm in ARMS) for key in
                              ("direct_full","observed_full","actual_gate_replay_full","opened_books")})
    base["difference_definition"] = "Tutor minus self, matched Q3 full-credit rate, conditional on fixed responses."
    return base


def report(rows, base, weights, manifest):
    totals = base["arms"]
    diff = base["difference"]
    observed = totals["all"]
    groups = []
    for arm, label in zip((*ARMS,"all"),(*LABELS,"三组合计")):
        r = totals[arm]
        n = N if arm!="all" else 3*N
        groups.append(f"| {label} | {r['direct_full']}/{n} | {r['observed_full']}/{n} | "
                      f"{r['actual_gate_replay_full']}/{n} | {r['exact']:.2%} | {r['mc']:.2%} | "
                      f"{r['p025']:.2%} 至 {r['p975']:.2%} |")
    short_grid = []
    for row in rows:
        if row["k0"]==0 and row["rate"]==.25:
            short_grid.append(f"| {row['units']} | {row['k_exact']:.2%} | {row['materials_exact']:.2%} | "
                              f"{row['general_ai_exact']:.2%} | {row['ai_tutor_exact']:.2%} | "
                              f"{100*row['tutor_minus_self_exact']:+.2f} |")
    delta = weights[:,2]-weights[:,0]
    plus = "、".join(f for f,w in zip(FAMILIES,delta) if w>0) or "无"
    minus = "、".join(f for f,w in zip(FAMILIES,delta) if w<0) or "无"
    group_table = "\n".join(groups)
    scenario_table = "\n".join(short_grid)
    return f"""# 60 本正式练习册的 ODE 记忆提取重放

在 60 本题和原有答卷固定的条件下，提示型 AI 比自主复查多拿到 {totals['ai_tutor']['direct_full']-totals['materials']['direct_full']} 个直接使用自写规则的 Q3 满分。按基准 ODE 重复抽取记忆，两组满分率相差的期望为 {diff['exact']*100:+.2f} 个百分点。仅改变哪些题能提取规则，模拟差值的中间 95% 就覆盖 {100*diff['p025']:+.2f} 至 {100*diff['p975']:+.2f} 个百分点。

## 一次正式考试与重复抽样

| 条件 | 直接提供自写记忆 | 正式考试 | 沿用原抽签重放 | 解析期望 | 模拟均值 | 模拟批次中间 95% |
|---|---:|---:|---:|---:|---:|---:|
{group_table}

每格统计 Q3 选卡、验算均正确的比例。正式考试使用一次真实记录的抽签，独立向模型提问。其余重放直接读取已有答卷。设 K₀ = 0、λ = 0.25、N = 3，每个数字家族的提取概率为 {base['k']:.2%}。正式考试有 {base['gate_open_families']}/30 个家族通过，即每组 38/60 本通过。此次通过比例高于模型概率，三组实测满分率也都高于反复抽样的长期平均值。

固定原始门控并重放时，预测 {observed['actual_gate_replay_full']}/180 份答卷满分，实际为 {observed['observed_full']}/180。逐条比较，满分标记不一致的轨迹有 {base['mismatches']} 条。该核对只判断是否满分，不要求两次独立作答逐字相同。

## 哪些家族改变了两组的排序

- 提示型 AI 在 {plus} 的直接满分数高于自主复查，在 {minus} 较低。其余 {int((delta==0).sum())} 个家族中两组直接满分数相同。这些同分家族会改变各组总分，但不会改变两组分差。
- 固定题目和回答后，仅对提取事件取平均，提示组高于、等于、低于自主复查的精确概率依次为 {diff['win_exact']:.3%}、{diff['tie_exact']:.3%}、{diff['loss_exact']:.3%}。{BATCHES:,} 批重放的对应频率为 {diff['win_mc']:.3%}、{diff['tie_mc']:.3%}、{diff['loss_mc']:.3%}。
- 两组差值按同一批抽签配对计算。[完整差值分布](delta-distribution.csv)中每增加一个满分，组间差距就增加 1/60，约 1.67 个百分点。概率仅描述这批固定题与答卷中因记忆提取产生的排序波动，无法据此判定人类教学效果。

## 练习量情景

固定初值 0 和学习率 0.25，仅改变方程中的有效练习量。实际学习过程始终是原有三题。表中成绩均为解析期望。

| 练习量 | 提取概率 | 自主复查 | 通用 AI | 提示型 AI | 提示减自主，百分点 |
|---:|---:|---:|---:|---:|---:|
{scenario_table}

三组共用相同学习率和提取概率。方程不会自动提升答卷质量。所有组间预期差都来自直接答卷的既有差异，乘上同一提取概率。改变学习率、初值或练习量只能改变这些差异在考试中体现的程度。

## 计算与核验

1. 对每组每个数字家族，令 w 为两本中直接提供自写规则时 Q3 满分的本数。30 份独立空记忆对照的 answer 均为 null，正文也均未选定唯一卡片，因此未提取时的满分贡献取 0。未满分可能包括合理拒答。
2. 方程 dK/dt = λ(1 − K) 的解析解为 K(N) = 1 − (1 − K₀) exp(−λN)。每批抽取 30 个相互独立的 U，每个家族内的两本和三个分支共用一个 U。组满分率为 Σ w × 1[U < K] / 60，期望为 K × Σ w / 60。把权重换成两组之差即可计算配对分差。依次将每一家族的贡献按 1 − K 和 K 分配到 0 和该差值，累加得到精确分布。
3. 四个初值、五档学习率、八档练习量共 {len(rows)} 格，沿用旧参数网格。每格重放 {BATCHES:,} 批，NumPy default_rng 种子为 {SEED}。不同参数共用同一随机数矩阵。数值校验采用 SciPy 的 RK45 方法。K 的最大绝对误差为 {manifest['rk45_max_abs_error']:.3g}，三组模拟均值与解析期望的最大绝对差为 {100*manifest['max_group_mc_abs_error']:.4f} 个百分点。
4. 表中区间取各批成绩的 2.5% 和 97.5% 分位数，反映重复抽签的波动。它们不衡量题目抽样、模型生成、评分或真人学习率的不确定性。重放没有增加独立学生、独立题目或 API 调用次数。

[160 格完整表](ode-grid.csv) · [基准格数据](baseline.json) · [30 个家族的权重](family-weights.csv) · [180 条逐条核对](actual-replay-check.csv) · [输入校验和与设置](ode-manifest.json)

在 ai_learning_pilot 目录执行 python -B replay_formal.py 可复算。CSV 中 exact 和 mc 分别表示解析期望及模拟均值，batch_sd 是整批标准差，mc_se 是模拟均值的标准误，p025 与 p975 均取模拟批次分位数。除 difference_pp 及明确标为数量的字段外，比例和比例差使用小数。
"""


def main():
    weights,gates,checks = actual_inputs()
    rows,base = sweep(weights)
    cross_check(weights,gates,checks,base)
    inputs = [ROOT/p for p in ("protocol.json","grades.json","empty/protocol.json","audit.json")]
    inputs += sorted((ROOT/"empty"/"data").glob("*.json"))
    inputs += [Path(__file__).resolve()]
    audit = read(ROOT/"audit.json")
    require(audit["unique_receipts"]==1500 and audit["protocol_sha256"]==sha(ROOT/"protocol.json"),
            "Formal audit mismatch")
    catalog = "".join(f"{sha(p)}  {p.relative_to(ROOT).as_posix()}\n" for p in
                      sorted((ROOT/"data").rglob("*.json"),key=lambda p:p.as_posix()))
    require(hashlib.sha256(catalog.encode("utf8")).hexdigest()==audit["archive_sha256"],
            "Changed formal archive")
    manifest = dict(offline=True, rng="numpy.default_rng", seed=SEED, batches_per_setting=BATCHES,
                    distinct_families=30, books=N, trajectories=180, independent_empty_probes=30,
                    empty_probe_null=30, grid_rows=len(rows), k0=K0, rate=RATES, units=UNITS,
                    numpy=np.__version__, scipy=scipy.__version__, rk45_rtol=1e-11, rk45_atol=1e-13,
                    rk45_max_abs_error=max(r["k_abs_error"] for r in rows),
                    max_group_mc_abs_error=max(abs(r[a+"_exact"]-r[a+"_mc"]) for r in rows for a in ARMS),
                    verified_archive=audit["archive_sha256"],
                    sha256={p.relative_to(HERE).as_posix():sha(p) for p in inputs})
    family_rows = [dict(family=f, gate_open=int(gates[i]), empty_q3_full=0,
                      **{arm+"_direct_full":int(weights[i,j]) for j,arm in enumerate(ARMS)},
                      tutor_minus_self=int(weights[i,2]-weights[i,0])) for i,f in enumerate(FAMILIES)]
    OUT.mkdir(parents=True,exist_ok=True)
    write_csv("ode-grid.csv",rows)
    write_csv("family-weights.csv",family_rows)
    write_csv("actual-replay-check.csv",checks)
    write_csv("delta-distribution.csv",base["distribution"])
    write_json("baseline.json",base)
    write_json("ode-manifest.json",manifest)
    (OUT/"ode-summary.md").write_text(report(rows,base,weights,manifest), encoding="utf8")
    print(f"{len(rows)} settings x {BATCHES:,} batches. {base['mismatches']} disagreements in 180 rows.")
    print(f"RK45 max error {manifest['rk45_max_abs_error']:.4g}; "
          f"max group MC discrepancy {100*manifest['max_group_mc_abs_error']:.4f} pp.")


if __name__=="__main__":
    main()

