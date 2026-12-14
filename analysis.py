"""Summarise practice, rule formation and exam scores by group."""

ARMS = ["materials", "general_ai", "ai_tutor"]


def compute_summary(rows):
    """Count full-credit answers and add the actual exam marks separately."""
    columns = ["p1", "draft", "revised", "p3", "written", "direct", "gate",
               "visible", "q1", "q2", "q3", "q3_points", "total"]
    results = []
    for arm in ARMS:
        totals = {"arm": arm, "books": 0}
        for column in columns:
            totals[column] = 0
        for row in rows:
            if row["arm"] == arm:
                totals["books"] += 1
                for column in columns:
                    totals[column] += row[column]
        results.append(totals)
    return results
