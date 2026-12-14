"""Turn sampled skills into a fixed exam memory and three independent chat requests."""

import json
from dataclasses import dataclass


SKILL_ORDER = ("inverse", "star")
INVERSE = (
    "Adding the opposite of an increment undoes that addition.",
    "To undo a real-number addition, add the opposite of the amount added.",
)
STAR = {
    "A": (
        "Pressing ★ once moves the pointer two positions clockwise.",
        "Each press of ★ advances the pointer two positions clockwise.",
    ),
    "B": (
        "Pressing ★ once moves the pointer three positions clockwise.",
        "Each press of ★ advances the pointer three positions clockwise.",
    ),
}


def _allowed(workbook: str, skills: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    if workbook not in STAR:
        raise ValueError("workbook must be A or B")
    if isinstance(skills, str) or any(skill not in SKILL_ORDER for skill in skills):
        raise ValueError("skills must contain only inverse and star")
    if len(set(skills)) != len(skills):
        raise ValueError("skills contains a duplicate")
    choices = {"inverse": INVERSE, "star": STAR[workbook]}
    return {skill: choices[skill] for skill in SKILL_ORDER if skill in skills}


@dataclass(frozen=True)
class FrozenMemory:
    rules: tuple[str, ...]

    def __post_init__(self) -> None:
        # Keep manually constructed snapshots just as restricted as parsed ones.
        if not isinstance(self.rules, tuple):
            raise ValueError("a frozen memory requires an immutable tuple")
        if any(rule not in (*INVERSE, *STAR["A"], *STAR["B"]) for rule in self.rules):
            raise ValueError("unknown rule text in memory")
        kinds = tuple("inverse" if rule in INVERSE else "star" for rule in self.rules)
        if kinds != tuple(skill for skill in SKILL_ORDER if skill in kinds):
            raise ValueError("duplicate or out-of-order rules in memory")


def memory_request(workbook: str, skills: tuple[str, ...]) -> dict:
    """Request one approved formulation for every sampled rule, in strict JSON."""
    allowed = _allowed(workbook, skills)
    schema = {
        "type": "object",
        "properties": {
            key: {"type": "string", "enum": list(choices)}
            for key, choices in allowed.items()
        },
        "required": list(allowed),
        "additionalProperties": False,
    }
    return {
        "messages": [
            {
                "role": "system",
                "content": (
                    "Write the student's exam memory as one JSON object. For each "
                    "listed key, choose one of its permitted sentences verbatim. "
                    "Use every listed key and add nothing else."
                ),
            },
            {"role": "user", "content": json.dumps(allowed, ensure_ascii=False)},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "exam_memory", "strict": True, "schema": schema},
        },
    }


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key in memory response: {key!r}")
        obj[key] = value
    return obj


def validate_memory(workbook: str, skills: tuple[str, ...], raw_json: str) -> FrozenMemory:
    """Accept model output only when it exactly matches this run's authorised rules."""
    allowed = _allowed(workbook, skills)
    if not isinstance(raw_json, str):
        raise ValueError("memory response must be JSON text")
    obj = json.loads(raw_json, object_pairs_hook=_unique_object)
    if not isinstance(obj, dict) or obj.keys() != allowed.keys():
        raise ValueError("memory keys must match the sampled skills exactly")
    for key, choices in allowed.items():
        if obj[key] not in choices:
            raise ValueError(f"unapproved wording for {key}")
    return FrozenMemory(tuple(obj[key] for key in allowed))


def canonical_memory(workbook: str, skills: tuple[str, ...]) -> FrozenMemory:
    """Use the first approved wording without a model call."""
    return FrozenMemory(tuple(choices[0] for choices in _allowed(workbook, skills).values()))


_CLOCK = "The clock positions are 0, 1, 2, 3 and 4 in clockwise order, then repeat. "
_EXAM = {
    "Q1": "You have added −7. What can you add to undo it? Check with one equation.",
    "Q2": _CLOCK + "From 0, press ★ once. Where do you land?",
    "Q3": (
        _CLOCK + "From 1, press ★ once. Where do you land? Give the fewest "
        "clockwise steps back to 1. Explain how this undoes an addition."
    ),
}


def exam_requests(memory: FrozenMemory) -> dict[str, dict]:
    """Build independent message bodies. The memory text is identical across calls."""
    rules = "\n".join(memory.rules) or "(empty)"
    system = (
        "Answer this exam question independently. You may use ordinary arithmetic "
        "and count positions. Use only the supplied memory for any task-specific "
        "symbol definitions. If information is missing, give any conditional answer "
        "you can justify or identify what you would need.\n\nFrozen memory:\n" + rules
    )
    return {
        key: {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": question},
            ],
        }
        for key, question in _EXAM.items()
    }
