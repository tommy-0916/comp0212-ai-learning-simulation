"""Plot the share of students who wrote or applied the correct rule."""

import matplotlib.pyplot as plt

from analysis import compute_summary
from main import OUTPUT
from simulation import run_experiment


def plot_summary(summary):
    labels = ["Self-review", "General AI", "Tutor hint"]
    measures = ["written", "direct", "q3"]
    titles = ["Correct rule", "Direct Q3", "Q3 after recall"]
    colours = ["#205776", "#14877A", "#BB5A2D"]
    positions = [0, 1, 2]

    plt.figure(figsize=(8, 4.6))
    for i in range(3):
        heights = []
        centres = []
        for j, group in enumerate(summary):
            count = group[measures[i]]
            heights.append(100 * count / group["books"])
            centres.append(j + (i - 1) * 0.24)
        bars = plt.bar(centres, heights, width=0.22, color=colours[i], label=titles[i])
        plt.bar_label(bars, fmt="%.1f", padding=3)

    plt.xticks(positions, labels)
    plt.ylabel("Full credit (%)")
    plt.ylim(0, 106)
    plt.title("Rule formation and transfer across 60 matched workbooks", pad=32)
    plt.legend(ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1), frameon=False)
    plt.tight_layout()
    OUTPUT.mkdir(exist_ok=True)
    plt.savefig(OUTPUT / "comparison.png", dpi=160)
    plt.close()


if __name__ == "__main__":
    scores, memories = run_experiment()
    plot_summary(compute_summary(scores))
