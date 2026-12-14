"""Recompute the report from saved scores. No model calls or network access.

Python 3.10+, NumPy and (for --figures) Matplotlib. Use --pilot to specify the
ai_learning_pilot folder. --human accepts the course data pack or the public
Bastani et al. final_data.csv. Statistics use rows with complete main-model data.
"""
import argparse
import csv
import io
import json
import math
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

import numpy as np


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def human_means(path):
    if path.suffix.lower() == ".zip":
        with ZipFile(path) as pack:
            name = next(f for f in pack.namelist() if f.endswith("main_regressions/final_data.csv"))
            data = pack.read(name).decode("utf-8-sig")
    else:
        data = path.read_text(encoding="utf-8-sig")
    keys = ["Part2Tot", "Part3Tot", "gpa_prev", "Session", "Grader", "Year",
            "Class", "teacher", "GPTBase", "GPTTutor", "Student ID"]
    groups = defaultdict(list)
    pairs = set()
    for row in csv.DictReader(io.StringIO(data)):
        if row["Honors"] != "0" or any(row[k].strip() in {"", "NA", "NaN"} for k in keys):
            continue
        key = row["Student ID"], row["Session"]
        if key in pairs:
            raise ValueError("Duplicate student-session record")
        pairs.add(key)
        groups[row["Treatment arm"]].append(row)

    rng = np.random.default_rng(20261212)
    results = {}
    for arm in ["control", "vanilla", "augmented"]:
        rows = groups[arm]
        # One cluster contains all eligible student-sessions in the class.
        classes = defaultdict(lambda: np.zeros(3))
        for row in rows:
            classes[row["Class"]] += [1, float(row["Part2Tot"]), float(row["Part3Tot"])]
        stats = np.array([classes[c] for c in sorted(classes)])
        indices = rng.integers(len(stats), size=(10000, len(stats)))
        samples = stats[indices].sum(axis=1)
        means = samples[:, 1:] / samples[:, :1]
        limits = np.quantile(means, [.025, .975], axis=0)
        results[arm] = dict(classes=len(classes), students=len({r["Student ID"] for r in rows}),
                            sessions=len(rows), mean=(stats.sum(axis=0)[1:] / len(rows)).tolist(),
                            low=limits[0].tolist(), high=limits[1].tolist())
    return results


def exam_results(root):
    protocol = read(root / "protocol.json")
    base = [r for r in read(root / "grades.json") if r["arm"] != "ai_tutor"]
    rows = base + read(root / "hint_repair" / "grades.json")
    keys = {(r["arm"], r["book_id"]) for r in rows}
    arms = ["materials", "general_ai", "ai_tutor"]
    if len(rows) != 36 or keys != {(a, b) for a in arms for b in protocol["books"]}:
        raise ValueError("Unexpected number of matched workbooks")
    empty = {r["family"]: r for r in read(root / "empty_check" / "grades.json")}
    empty_prompts = read(root / "empty_check" / "protocol.json")["prompts"]
    if len(empty) != 6 or any(r["choice"] != 0 for r in empty.values()):
        raise ValueError("Reassess workbook-specific grading of any empty-memory choice")
    counts = {}
    for arm in arms:
        group = [r for r in rows if r["arm"] == arm]
        counts[arm] = {k: sum(r[k] == [1, 1] for r in group)
                       for k in ("p2_before", "p2_after", "p3", "q3", "q3_written")}
        counts[arm]["correct_rule"] = sum(r["written"] == "correct" for r in group)
        counts[arm]["q3_field"] = sum(r["field_choice"]["q3"] for r in group)
        counts[arm]["q3_written_field"] = sum(r["field_choice"]["q3_written"] for r in group)
        counts[arm]["corrected_p2"] = sum(r["p2_before"] != [1, 1] and r["p2_after"] == [1, 1]
                                          for r in group)
    family_weights = defaultdict(int)
    draws = defaultdict(set)
    for row in rows:
        folder = root / "hint_repair" if row["arm"] == "ai_tutor" else root
        run = read(folder / "data" / (row["book_id"] + "-" + row["arm"]) / "run.json")
        family = run["family"]
        question = next(q["question"] for q in run["exam"] if q["qid"] == "Q3_written")
        if question != empty_prompts[family]:
            raise ValueError("Empty and rule-visible prompts do not match")
        family_weights[family] += int(row["q3_written"] == [1, 1])
        draws[family].add(run["recall"]["u"])
        if not run["recall"]["gate_open"]:
            raise ValueError("Stored run has changed")
    if any(len(draw) != 1 for draw in draws.values()):
        raise ValueError("The assumed shared-draw design has changed")
    return counts, np.array([family_weights[f] for f in sorted(empty)]), len(rows)


def sensitivity(weights, n):
    # Each column is one family. Both workbooks and all three arms share a draw.
    uniforms = np.random.default_rng(20261211).random((100000, len(weights)))
    results = []
    for rate in [0, .10, .25, .50, 1]:
        k = -math.expm1(-3 * rate)
        fractions = ((uniforms < k) * weights).sum(axis=1) / n
        analytic_mean = k * weights.sum() / n
        sd = math.sqrt(k * (1 - k) * (weights @ weights)) / n
        if abs(fractions.mean() - analytic_mean) > 6 * sd / math.sqrt(len(fractions)) + 1e-12:
            raise ValueError("Monte Carlo and analytic mean disagree")
        results.append(dict(rate=rate, k=k, expected=analytic_mean, simulated=fractions.mean(),
                            sd=sd, interval=np.quantile(fractions, [.025, .975]).tolist(),
                            all_open=k ** len(weights)))
    return results


def plot(human, weights, n, sim, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.spines.left": False, "axes.edgecolor": "#b8c4d2",
                         "text.color": "#142d45", "axes.labelcolor": "#142d45",
                         "xtick.color": "#142d45", "ytick.color": "#142d45"})
    fig, ax = plt.subplots(figsize=(7, 2.65), layout="constrained")
    for i, (label, colour) in enumerate([("Practice", "#007675"), ("Independent exam", "#a0461f")]):
        m = np.array([s["mean"][i] for s in human.values()])
        lo = np.array([s["low"][i] for s in human.values()])
        hi = np.array([s["high"][i] for s in human.values()])
        x = np.arange(3) + (i - .5) * .36
        ax.bar(x, m, .315, color=colour, label=label)
        ax.errorbar(x, m, yerr=[m-lo, hi-m], fmt="none", capsize=4, color="#18202e", lw=1.2)
        for pos, value, top in zip(x, m, hi):
            ax.text(pos, top+.02, f"{value:.1%}", ha="center", fontsize=9)
    ax.set_xticks(range(3), ["Control", "GPT Base", "GPT Tutor"])
    ax.set_ylim(0, .90)
    ax.set_yticks(np.arange(0, .81, .2))
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_ylabel("Mean score")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#dae1e6", lw=.6)
    ax.legend(frameon=False, loc="upper left", ncol=2, fontsize=9)
    fig.savefig(out / "classrooms.png", dpi=300)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(7.15, 3), layout="constrained")
    for ax in axes:
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dae1e6", lw=.6)
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.tick_params(labelsize=9)
    t = np.linspace(0, 3, 201)
    for rate, colour in [(.1,"#6f538a"),(.25,"#007675"),(.5,"#a0461f")]:
        axes[0].plot(t, -np.expm1(-rate*t), color=colour, lw=2, label=f"λ = {rate:.2f}")
    axes[0].set_xticks([0,1,2,3])
    axes[0].set_ylim(0, 1)
    axes[0].set_xlabel("Practice units")
    axes[0].set_title("A    Rule availability K",fontsize=11,loc="left")
    axes[0].legend(frameon=False, fontsize=8, loc="upper left")
    rates = np.linspace(0,1,251)
    axes[1].plot(rates, -np.expm1(-3*rates)*weights.sum()/n, lw=2, color="#007675",label="Exact mean")
    axes[1].scatter([s["rate"] for s in sim], [s["simulated"] for s in sim], color="#a0461f",
                    edgecolor="white",s=32, zorder=3,label="Simulated mean")
    axes[1].set_ylim(-.02,1.01)
    axes[1].set_title("B    Q3 full credit after P3",fontsize=11,loc="left")
    axes[1].set_xlabel("Rate λ per practice unit")
    axes[1].set_xticks([0,.25,.5,.75,1])
    axes[1].legend(frameon=False,fontsize=8,loc="lower right")
    fig.savefig(out / "sensitivity.png", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    project = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path, default=project / "COMP0212 Modelling and Simulation" / "ai_learning_pilot")
    parser.add_argument("--human", type=Path, default=Path.home() / "Downloads" / "AI_Learning_Research_Data_Pack.zip")
    parser.add_argument("--figures", type=Path)
    args = parser.parse_args()
    human = human_means(args.human)
    counts, weights, n = exam_results(args.pilot / "rules36")
    sim = sensitivity(weights, n)
    pilot = read(args.pilot / "pair_cancel" / "graded.json")
    scores = [(r["book"], r["condition"], r["total"]) for r in pilot["exam"]]
    print(json.dumps(dict(human=human, target_pilot=scores, groups=counts, weights=weights.tolist(),
                          sensitivity=sim), indent=2))
    if args.figures:
        plot(human, weights, n, sim, args.figures)
