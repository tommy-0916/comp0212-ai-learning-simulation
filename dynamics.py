"""Skill mastery during the six-item pilot and rule availability at exam time."""

import math
import random
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class SkillValues:
    inverse: float
    star: float


@dataclass(frozen=True)
class PracticeStep:
    item: str
    skill: str
    before: SkillValues
    after: SkillValues


@dataclass(frozen=True)
class RecallDraw:
    skill: str
    probability: float
    uniform: float
    available: bool


@dataclass(frozen=True)
class LearningRun:
    steps: tuple[PracticeStep, ...]
    final: SkillValues
    draws: tuple[RecallDraw, ...]


SKILLS = ("inverse", "star")
PRACTICE_SKILLS = ("inverse", "inverse", "inverse", "star", "star", "star")


def mastery_after_practice(mastery: float, rate: float, duration: float) -> float:
    """Exact update over one interval, given a valid state, rate and duration."""
    return mastery + (1 - mastery) * -math.expm1(-rate * duration)


def simulate(initial: SkillValues, rates: SkillValues, duration: float, seed: int) -> LearningRun:
    """Update only the practised skill, then draw availability once per rule.

    Rates are per unit of practice time. Each item takes `duration` in the
    same units. Zero duration is allowed for a no-exposure comparison.
    """
    if not math.isfinite(duration) or duration < 0:
        raise ValueError("duration must be finite and nonnegative")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    for skill in SKILLS:
        mastery = getattr(initial, skill)
        rate = getattr(rates, skill)
        if not math.isfinite(mastery) or not 0 <= mastery <= 1:
            raise ValueError(f"initial {skill} mastery must be finite and in [0, 1]")
        if not math.isfinite(rate) or rate < 0:
            raise ValueError(f"{skill} rate must be finite and nonnegative")

    state = initial
    steps = []
    for number, skill in enumerate(PRACTICE_SKILLS, start=1):
        before = state
        mastery = getattr(before, skill)
        updated = mastery_after_practice(mastery, getattr(rates, skill), duration)
        state = replace(before, **{skill: updated})
        steps.append(PracticeStep(f"P{number}", skill, before, state))

    rng = random.Random(seed)
    draws = []
    for skill in SKILLS:
        probability = getattr(state, skill)
        uniform = rng.random()
        draws.append(RecallDraw(skill, probability, uniform, uniform < probability))
    return LearningRun(tuple(steps), state, tuple(draws))
