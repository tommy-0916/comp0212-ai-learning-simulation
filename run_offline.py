"""Reproduce the report and compare the simplified code to the original run."""

import json
import shutil

from archive import run_offline as original
from analysis import compute_summary
from main import OUTPUT, save_results, save_table
from plot_results import plot_summary
from recordings import ARCHIVE, ROOT
from simulation import run_experiment
from supplementary.checks import verify
from supplementary.intervals import paired_intervals
from supplementary.sensitivity import replay


def reproduce():
    # The original runner verifies all source checksums, tests and report outputs.
    original.main()

    scores, memories = run_experiment()
    summary = compute_summary(scores)
    intervals = paired_intervals(scores)
    scenarios = replay(scores)
    checks = verify(scores, memories, summary, intervals, scenarios)

    save_results(scores, memories, summary)
    save_table("paired_intervals.csv", intervals)
    save_table("ode_grid.csv", scenarios)
    plot_summary(summary)

    # Keep the original report's output paths available from the project root.
    shutil.copytree(ARCHIVE / "reproduced", ROOT / "reproduced", dirs_exist_ok=True)
    with open(OUTPUT / "comparison.json", "w", encoding="utf-8") as file:
        json.dump(checks, file, indent=2)
    print("PASS  Report reproduced. Comparison saved in results/comparison.json.")


if __name__ == "__main__":
    reproduce()
