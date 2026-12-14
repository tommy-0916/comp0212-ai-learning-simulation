"""Rule retrieval after practice, using the ODE in Section 2.2 of the report."""

import math
import random


def update_knowledge(knowledge, rate, dt):
    # dK/dt = rate * (1 - K). This is the exact solution for one time step.
    if not 0 <= knowledge <= 1:
        raise ValueError("The probability must be between zero and one.")
    if rate < 0 or dt < 0:
        raise ValueError("The rate and time step must be non-negative.")
    return 1 - (1 - knowledge) * math.exp(-rate * dt)


def draw_for_family(seed):
    # Reuse this draw for both books and all three students in the family.
    generator = random.Random(seed)
    return generator.random()


def exam_memory(written_rule, draw, knowledge):
    # The probability controls access, even if the student wrote a wrong rule.
    if draw < knowledge:
        return written_rule
    return None
