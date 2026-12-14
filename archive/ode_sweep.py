"""Replay the original 36 card trajectories across 160 ODE scenarios, offline.

Run python -B ode_sweep.py with Python 3.10+, NumPy, SciPy and Matplotlib.
All scenarios share the original six-family sampling design and Monte Carlo seed.
"""
import csv
import hashlib
import json
import math
import runpy
from pathlib import Path

import matplotlib
import numpy as np
from scipy.integrate import solve_ivp

from dynamics import mastery_after_practice

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import PercentFormatter


PILOT = Path(__file__).resolve().parent
OUTPUTS = PILOT / "historical_sweep"
OUT = OUTPUTS
BASE = PILOT / "rules36"
OLD_ANALYSIS = PILOT / "historical_results.py"
SEED = 20261211
BATCHES = 100_000
INITIAL = (0.0, 0.2, 0.4, 0.6)
UNITS = (1, 2, 3, 4, 5, 6, 8, 10)
RATES = (0.0, 0.10, 0.25, 0.50, 1.0)


def sweep(weights, n):
    # One uniform draw for each family, shared across its two books and three arms.
    draws = np.random.default_rng(SEED).random((BATCHES, len(weights)))
    rows = []
    for k0 in INITIAL:
        for rate in RATES:
            solution = solve_ivp(
                lambda t, k: rate * (1 - k), (0, max(UNITS)), [k0],
                t_eval=UNITS, method="RK45", rtol=1e-11, atol=1e-13,
            )
            if not solution.success or len(solution.t) != len(UNITS):
                raise RuntimeError(solution.message)
            for count, numerical in zip(UNITS, solution.y[0]):
                k = mastery_after_practice(k0, rate, count)
                if abs(k - numerical) > 1e-9:
                    raise ValueError("Numerical and exact ODE solutions disagree")
                # Each hidden-memory probe has no unique choice, hence zero full credit.
                fractions = ((draws < k) * weights).sum(axis=1) / n
                expected = k * weights.sum() / n
                batch_sd = math.sqrt(k * (1 - k) * (weights @ weights)) / n
                se = batch_sd / math.sqrt(BATCHES)
                if abs(expected - fractions.mean()) > 6 * se + 1e-12:
                    raise ValueError("Monte Carlo estimate is inconsistent with exact mean")
                low, high = np.quantile(fractions, [0.025, 0.975])
                rows.append(dict(
                    k0=k0, rate=rate, units=count, k_exact=k, k_rk45=numerical,
                    q3_full_exact=expected, q3_full_mc=fractions.mean(),
                    batch_sd_exact=batch_sd, mc_standard_error=se,
                    batch_p025=low, batch_p975=high,
                    all_families_recalled=k ** len(weights),
                ))
    return rows


def plot(index):
    colours = ["#007672", "#a34620", "#344982", "#8a3f7b"]
    fig, axes = plt.subplots(1, 2, figsize=(10.1, 4.65))
    fig.subplots_adjust(left=.087, right=.98, bottom=.25, top=.82, wspace=.24)
    for ax in axes:
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#d9e2e7", lw=.7)
        ax.spines[["top", "left", "right"]].set_visible(False)
        ax.spines["bottom"].set_color("#aec0c8")
        ax.set_xticks(UNITS)
        ax.set_xlim(.7, 10.3)
        ax.set_ylim(-.02, 1.03)
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.tick_params(length=0, pad=6, colors="#213748", labelsize=10)
        ax.set_xlabel("Practice units (N)", labelpad=7)
    axes[0].set_title("A    Varying the rate at K₀ = 0", loc="left", pad=12, weight="bold")
    axes[1].set_title("B    Varying the starting value at λ = 0.25", loc="left", pad=12, weight="bold")
    axes[0].set_ylabel("Expected Q3 full-credit rate", labelpad=8)
    for ax, values, name in [(axes[0], [0.1, .25, .5, 1.0], "λ"), (axes[1], INITIAL, "K₀")]:
        for value, colour in zip(values, colours):
            k0, rate = (0, value) if name == "λ" else (value, .25)
            data = [index[k0, rate, count] for count in UNITS]
            ax.plot(UNITS, [d["q3_full_exact"] for d in data], lw=1.9,
                    color=colour, label=f"{name} = {value:g}")
            ax.scatter(UNITS, [d["q3_full_mc"] for d in data], zorder=3,
                       color=colour, edgecolor="white", linewidth=.55, s=24)
        ax.legend(loc="lower right", ncol=2, frameon=False, fontsize=9,
                  handlelength=1.35, columnspacing=1.3)
    fig.text(.087, .048, "Lines show exact expectations. Dots show means from 100,000 simulated batches per setting.",
             fontsize=10, color="#3b5064")
    fig.savefig(OUT / "ode-sensitivity.png", dpi=200, facecolor="white")
    plt.close(fig)


def report(index, rows):
    def table(cases):
        lines = [
            "| 初值 K₀ | 学习率 λ | 练习单位 N | 规则可用概率 | 解析满分率 | 重放满分率 |",
            "|---:|---:|---:|---:|---:|---:|",
        ]
        for k0, rate, count in cases:
            r = index[k0, rate, count]
            lines.append(f"| {k0:g} | {rate:g} | {count} | {r['k_exact']:.2%} | "
                         f"{r['q3_full_exact']:.2%} | {r['q3_full_mc']:.2%} |")
        return "\n".join(lines)

    def full(k0, count):
        return index[k0, .25, count]["q3_full_exact"]

    k_error = max(abs(r["k_exact"] - r["k_rk45"]) for r in rows)
    mean_error = max(abs(r["q3_full_exact"] - r["q3_full_mc"]) for r in rows)
    reference = index[0, .25, 3]
    return f"""# ODE 参数分析与 Q3 离线重放

当每个练习单位的学习率设为 0.25、初值设为 0 时，练习 3 个单位后的规则可用概率为 {reference['k_exact']:.2%}，Q3 预期满分率为 {reference['q3_full_exact']:.2%}。把练习延长到 6 个单位，预期满分率升至 {full(0,6):.2%}，增加 {(full(0,6)-full(0,3))*100:.2f} 个百分点。

![不同学习率和初值下的 Q3 预期满分率](ode-sensitivity.png)

## 练习量的边际收益

{table([(0, .25, n) for n in UNITS])}

在相同设定下，第 1 到第 2 个单位增加 {(full(0,2)-full(0,1))*100:.2f} 个百分点，第 5 到第 6 个单位只增加 {(full(0,6)-full(0,5))*100:.2f} 个百分点。方程假设每单位练习缩小相同比例的剩余差距，因此边际收益递减。

## 初值和学习率

{table([(v, .25, 3) for v in INITIAL] + [(0, rate, 3) for rate in RATES if rate != .25])}

固定 λ = 0.25，初值 0.6 与 0 的预期满分率差距从第 1 个单位的 {(full(.6,1)-full(0,1))*100:.2f} 个百分点，缩小到第 10 个单位的 {(full(.6,10)-full(0,10))*100:.2f} 个百分点。初值只改变模拟中的提取概率。现有练习未测量学生的起始知识。

## 如何复算

- 采用前一轮固定和及固定差实验的 36 条轨迹。每组 12 本，导师采用修正提示分支。直接提供自写记忆时，六套数字分别有 6、6、6、6、6、5 条 Q3 满分。六道独立空记忆补测均能解释条件，均未选定唯一搭档。全文判分要求选对并验算。空记忆可得推理分，本表只统计满分。
- 方程为 dK/dt = λ(1 − K)，解析解为 K(N) = 1 − (1 − K₀) exp(−λN)。等时练习，每单位更新一次。条件期望为 E[F] = (35/36) K(N)，其中 F 为一批 36 条轨迹的满分比例。
- {len(rows)} 个设定各重放 {BATCHES:,} 批。每批用 6 个彼此独立的均匀随机数，同一套数字的两本和三组共享一个数。所有设定复用同一随机数矩阵以减少比较噪声。NumPy 的 default_rng 种子为 {SEED}。
- 基准场景下，模拟批次满分率的 2.5% 和 97.5% 分位数分别为 {reference['batch_p025']:.1%} 和 {reference['batch_p975']:.1%}。这是给定答卷时由提取引起的批次波动。原始抽样六套全部通过，理论概率为 {reference['all_families_recalled']:.2%}。
- RK45 数值积分和精确解的最大绝对差为 {k_error:.3g}。重放均值与解析期望的最大绝对差为 {100*mean_error:.4f} 个百分点。完整 160 行见 [参数表](ode-grid.csv)，其中概率按 0 到 1 保存。batch_sd_exact 表示整批波动的标准差，mc_standard_error 表示模拟均值的标准误。
- 在 ai_learning_pilot 目录运行 python -B ode_sweep.py。脚本复用 dynamics.py 的解析解和既有 reproduce_results.py 的答卷读取逻辑。输入摘要及校验和见 [设置记录](ode-manifest.json)。

## 适用范围

模拟固定了学生写下的规则和两种记忆条件下的已有回答，单独改变规则能否进入考试。练习单位 1 至 10 表示假设的有效练习量，只有 3 题的学习过程有原始作答。重放不增加独立题目、受试者或模型调用，也无法验证多做练习是否改善规则内容。0.25 是情景设定，真人学习率仍需可比任务数据约束。
"""


def main():
    analysis = runpy.run_path(str(OLD_ANALYSIS))
    _, weights, n = analysis["exam_results"](BASE)
    if n != 36 or weights.tolist() != [6, 6, 6, 6, 6, 5]:
        raise ValueError("Revisit the conditional replay if the original scores change.")
    rows = sweep(weights, n)
    index = {(r["k0"], r["rate"], r["units"]): r for r in rows}
    for previous in analysis["sensitivity"](weights, n):
        current = index[0, previous["rate"], 3]
        if abs(previous["simulated"] - current["q3_full_mc"]) > 1e-12:
            raise ValueError("The three-unit baseline failed to reproduce.")

    inputs = [BASE / f for f in ("protocol.json", "grades.json", "hint_repair/grades.json",
                                 "empty_check/grades.json", "empty_check/protocol.json")]
    inputs += [OLD_ANALYSIS, PILOT / "dynamics.py", Path(__file__).resolve()]
    manifest = dict(
        rows=len(rows), batches_per_setting=BATCHES, seed=SEED, k0=INITIAL,
        rate=RATES, units=UNITS, draws_per_batch=len(weights),
        direct_full_by_family=weights.tolist(), empty_full_by_family=[0] * len(weights),
        trajectory_count=n, mode="offline fixed responses, common random numbers",
        sha256={str(p.relative_to(OUTPUTS.parent)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in inputs},
    )
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "ode-grid.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    (OUT / "ode-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    plot(index)
    (OUT / "ode-summary.md").write_text(report(index, rows), encoding="utf-8")
    print(f"Verified {len(rows)} scenarios; baseline mean {index[0, .25, 3]['q3_full_mc']:.6f}.")


if __name__ == "__main__":
    main()
