"""Summarise one score per workbook and compare methods on the same families."""

import numpy as np

from analysis import ARMS

PAIRS = [("general_ai", "materials"), ("ai_tutor", "materials"),
         ("ai_tutor", "general_ai")]


def group_books(rows):
    """Keep both workbooks and all three arms of a family together."""
    levels = {"easy": {}, "medium": {}, "hard": {}}
    for row in rows:
        families = levels[row["level"]]
        family = row["family"]
        book = row["book"]
        if family not in families:
            families[family] = {}
        books = families[family]
        if book not in books:
            books[book] = {}
        entries = books[book]
        if row["arm"] in entries:
            raise ValueError("Repeated arm in " + row["book"])
        entries[row["arm"]] = row

    ordered = []
    for families in levels.values():
        if len(families) != 10:
            raise ValueError("Each level needs ten families.")
        for family in sorted(families):
            books = families[family]
            if len(books) != 2:
                raise ValueError("Each family needs two workbooks.")
            for entries in books.values():
                if set(entries) != set(ARMS):
                    raise ValueError("Each workbook needs all three arms.")
            ordered.append(books)
    return ordered


def sign_probability(differences):
    """Swap the two arms together for both books in each family."""
    counts = {0: 1}
    for difference in differences:
        new_counts = {}
        for total, count in counts.items():
            for change in [difference, -difference]:
                value = total + change
                new_counts[value] = new_counts.get(value, 0) + count
        counts = new_counts

    observed = abs(sum(differences))
    extreme = 0
    for total, count in counts.items():
        if abs(total) >= observed:
            extreme += count
    return extreme / sum(counts.values())


def paired_intervals(rows, repeats=100000):
    """Sample ten families per level with replacement for each bootstrap repeat."""
    if repeats < 1:
        raise ValueError("Use at least one bootstrap sample.")
    families = group_books(rows)
    outcomes = ["written", "direct", "q3", "total", "revised", "p3",
                "field_direct", "field_q3", "q2"]
    rng = np.random.default_rng(212180)
    # Each row selects ten families per level. Keep the original 16-bit draws.
    draws = np.zeros((repeats, len(families)), dtype=np.int16)
    for start in range(0, len(families), 10):
        end = start + 10
        draws[:, start:end] = rng.integers(start, end, (repeats, 10), dtype=np.int16)

    results = []
    for outcome in outcomes:
        unit, scale = "pp", 100
        if outcome == "total":
            unit, scale = "marks / 4", 1

        for arm, reference in PAIRS:
            wins = losses = ties = 0
            differences = []
            for books in families:
                difference = 0
                for entries in books.values():
                    change = int(entries[arm][outcome]) - int(entries[reference][outcome])
                    difference += change
                    if change > 0:
                        wins += 1
                    elif change < 0:
                        losses += 1
                    else:
                        ties += 1
                differences.append(difference)

            # Each repeat sums 30 family differences across the 60 workbooks.
            samples = np.array(differences)[draws].sum(axis=1)
            book_count = wins + losses + ties
            low, high = np.percentile(samples * scale / book_count, [2.5, 97.5])
            results.append({
                "outcome": outcome, "arm": arm, "reference": reference, "unit": unit,
                "wins": wins, "losses": losses, "ties": ties,
                "nonzero_clusters": len(differences) - differences.count(0),
                "difference": round(sum(differences) * scale / book_count, 7),
                "low": round(float(low), 7), "high": round(float(high), 7),
                "two_sided_family_sign_p": round(sign_probability(differences), 7)
            })
    return results
