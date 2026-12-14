"""Run the 60-workbook experiment offline. Only standard Python is needed."""

import csv
from pathlib import Path

from analysis import compute_summary
from simulation import run_experiment

OUTPUT = Path(__file__).resolve().parent / "results"


def save_table(filename, rows):
    OUTPUT.mkdir(exist_ok=True)
    with open(OUTPUT / filename, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def save_results(scores, memories, summary):
    # A new run needs its own comparison with the archived results.
    previous_check = OUTPUT / "comparison.json"
    if previous_check.exists():
        previous_check.unlink()
    save_table("scores.csv", scores)
    save_table("memories.csv", memories)
    save_table("summary.csv", summary)

    print("Full-credit counts and four-mark exam totals")
    print("Group         Books    Rule    Direct Q3    Exam Q3    Exam marks")
    for row in summary:
        print(f"{row['arm']:<13} {row['books']:>5} {row['written']:>7}"
              f" {row['direct']:>12} {row['q3']:>10} {row['total']:>8}/{4 * row['books']}")
    print("Detailed scores and memory records are in results/.")


def main():
    scores, memories = run_experiment()
    summary = compute_summary(scores)
    save_results(scores, memories, summary)


if __name__ == "__main__":
    main()
