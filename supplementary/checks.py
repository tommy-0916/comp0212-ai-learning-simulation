"""Compare each step against the frozen experiment, including the review notes."""

import csv
import math

from grading import load_reviews
from questions import make_workbooks
from recordings import ARCHIVE, INSTRUCTIONS, read_json

FORMAL = ARCHIVE / "formal180"


def check(condition, description):
    if not condition:
        raise ValueError("Mismatch in " + str(description))


def check_inputs():
    protocol = read_json(FORMAL / "protocol.json")
    check(make_workbooks() == protocol["books"], "workbooks and answer keys")
    for name, value in INSTRUCTIONS.items():
        check(value == protocol[name], name)

    reviews = load_reviews()
    for stage in ["practice_review", "p3_review"]:
        for record in read_json(FORMAL / (stage + ".json")):
            key = (record["book_id"], record["arm"])
            review = reviews[key]
            names = {"p1": "p1", "draft": "p2_before", "revised": "p2_after"}
            note = "p1_p2_note"
            if stage == "p3_review":
                names = {"p3": "p3"}
                note = "p3_note"
            for new, old in names.items():
                marks = [review[new + "_choice"], review[new + "_check"]]
                check(marks == record[old], (key, old))
            check(review[note] == record["note"], (key, note))


def check_memories(memories):
    seen = set()
    for row in memories:
        book = row["book"]
        group = row["arm"]
        pair = (book, group)
        check(pair not in seen, pair)
        seen.add(pair)
        original = read_json(FORMAL / "data" / book / group / "run.json")
        check(row["draw"] == original["u"], pair)
        for index, name in enumerate(["k1", "k2", "k3"]):
            check(abs(row[name] - original["k_steps"][index]) < 1e-12, (pair, name))
        check(row["advice"] == original["p2_help"], (pair, "advice"))
        check(row["written_rule"] == original["written_rule"], (pair, "rule"))
        check(row["exam_memory"] == original["frozen_rule"], (pair, "recall"))
    check(len(seen) == 180, "memory count")


def read_table(name):
    with open(FORMAL / name, encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def index_rows(rows, columns):
    indexed = {}
    for row in rows:
        parts = []
        for column in columns:
            parts.append(str(row[column]))
        key = tuple(parts)
        check(key not in indexed, ("duplicate", key))
        indexed[key] = row
    return indexed


def compare_table(rows, filename, keys, column_count):
    expected = read_table(filename)
    if filename == "analysis/counts.csv":
        expected = [row for row in expected if row["subset"] == "all"]
    original = index_rows(expected, keys)
    current = index_rows(rows, keys)
    check(original.keys() == current.keys(), filename)
    max_error = 0
    for key, row in current.items():
        check(len(row) == column_count, (filename, "column count"))
        for column, value in row.items():
            reference = original[key][column]
            if isinstance(value, str):
                check(value == reference, (filename, key, column))
            else:
                error = abs(float(value) - float(reference))
                check(math.isfinite(error) and error < 1e-12, (filename, key, column))
                max_error = max(max_error, error)
    print(f"PASS  {filename}  {len(rows)} rows, {column_count} fields, max error {max_error}")
    return {"rows": len(rows), "fields": column_count, "max_error": max_error}


def verify(scores, memories, summary, intervals, scenarios):
    check_inputs()
    check_memories(memories)
    print("PASS  60 workbooks, 180 reviewed records, 180 memory traces")
    return {
        "scores": compare_table(scores, "analysis/by_trajectory.csv", ["book", "arm"], 25),
        "summary": compare_table(summary, "analysis/counts.csv", ["arm"], 15),
        "contrasts": compare_table(intervals, "analysis/paired_intervals.csv",
                                   ["outcome", "arm", "reference"], 12),
        "sensitivity": compare_table(scenarios, "replay/ode-grid.csv",
                                     ["k0", "rate", "units"], 17)
    }
