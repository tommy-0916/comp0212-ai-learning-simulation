"""Replay Q3 with the original answers and different probabilities of recall."""

import numpy as np

from analysis import ARMS
from learning_model import update_knowledge


INITIAL_VALUES = [0.0, 0.2, 0.4, 0.6]
RATES = [0.0, 0.1, 0.25, 0.5, 1.0]
PRACTICE_UNITS = [1, 2, 3, 4, 5, 6, 8, 10]


def count_by_family(rows):
    """Count direct Q3 successes in each pair of workbooks, separately by group."""
    scores = {}
    for row in rows:
        key = (row["book"], row["arm"])
        if key in scores or row["direct"] not in (0, 1):
            raise ValueError(f"Repeated or invalid Q3 score for {key}")
        family = row["family"]
        if row["book"] not in (family + "-sum", family + "-difference"):
            raise ValueError(f"Incorrect family for {key}")
        scores[key] = row["direct"]

    if len(scores) != 180:
        raise ValueError("Expected 60 workbooks with three scores each.")

    weights = np.zeros((30, 3), dtype=int)
    for i in range(30):
        family = f"F{i + 1:02d}"
        for j, group in enumerate(ARMS):
            for rule in ["sum", "difference"]:
                key = (family + "-" + rule, group)
                if key not in scores:
                    raise ValueError(f"Missing Q3 score for {key}")
                weights[i, j] += scores[key]
    return weights


def replay(rows, batches=100000):
    """Return expected and simulated full-credit rates for 160 ODE settings."""
    if batches < 1:
        raise ValueError("Use at least one batch.")
    weights = count_by_family(rows)
    books = 2 * len(weights)
    totals = weights.sum(axis=0)

    # Each column represents one family. Both books and all three groups
    # share its draw. Reuse these draws across settings for a fair comparison.
    generator = np.random.default_rng(20261211)
    draws = generator.random((batches, len(weights)))
    results = []

    for initial in INITIAL_VALUES:
        for rate in RATES:
            for units in PRACTICE_UNITS:
                # One exact ODE step spans the whole practice period.
                k = update_knowledge(initial, rate, units)
                result = {"k0": initial, "rate": rate, "units": units, "k_exact": k}

                # All 30 empty-memory controls scored zero on Q3. When access
                # succeeds, use the saved direct answer for each workbook.
                recalled = draws < k
                # Each column in recalled is one family. Matrix multiplication
                # adds that family's scores only in batches with a successful draw.
                counts = recalled @ weights
                for j, group in enumerate(ARMS):
                    result[group + "_exact"] = k * totals[j] / books
                    result[group + "_mc"] = counts[:, j].mean() / books

                result["all_exact"] = k * totals.sum() / (3 * books)
                result["all_mc"] = counts.sum(axis=1).mean() / (3 * books)

                # Compare tutor and self-review within the same batch.
                difference = counts[:, 2] - counts[:, 0]
                result["tutor_minus_self_exact"] = k * (totals[2] - totals[0]) / books
                result["tutor_minus_self_mc"] = difference.mean() / books
                result["tutor_minus_self_win_mc"] = np.mean(difference > 0)
                result["tutor_minus_self_tie_mc"] = np.mean(difference == 0)
                result["tutor_minus_self_loss_mc"] = np.mean(difference < 0)
                results.append(result)

    return results
