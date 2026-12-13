import math
import unittest
from dataclasses import FrozenInstanceError

from dynamics import SkillValues, simulate


class DynamicsTests(unittest.TestCase):
    def test_exact_solution_and_untouched_skill(self):
        initial = SkillValues(0.2, 0.1)
        rates = SkillValues(0.25, 0.5)
        run = simulate(initial, rates, duration=2.0, seed=1)
        previous = initial
        for index, step in enumerate(run.steps, start=1):
            self.assertEqual(step.item, f"P{index}")
            self.assertEqual(step.before, previous)
            self.assertEqual(step.skill, "inverse" if index <= 3 else "star")
            other_skill = "star" if index <= 3 else "inverse"
            self.assertEqual(getattr(step.before, other_skill), getattr(step.after, other_skill))
            previous = step.after
        self.assertEqual(len(run.steps), 6)
        self.assertEqual(run.final, previous)
        self.assertAlmostEqual(run.final.inverse, 1 - 0.8 * math.exp(-0.25 * 6))
        self.assertAlmostEqual(run.final.star, 1 - 0.9 * math.exp(-0.5 * 6))

    def test_draws_use_final_state_and_are_reproducible_and_frozen(self):
        args = (SkillValues(0.45, 0.6), SkillValues(0.3, 0.1), 1.0)
        run = simulate(*args, seed=4)
        self.assertEqual(run, simulate(*args, seed=4))
        other = simulate(*args, seed=7)
        self.assertEqual(run.steps, other.steps)
        self.assertNotEqual(run.draws, other.draws)
        self.assertEqual([d.skill for d in run.draws], ["inverse", "star"])
        for draw in run.draws:
            self.assertEqual(draw.probability, getattr(run.final, draw.skill))
            self.assertEqual(draw.available, draw.uniform < draw.probability)
        with self.assertRaises(FrozenInstanceError):
            run.draws[0].available = False

    def test_no_exposure_and_recall_endpoints(self):
        initial = SkillValues(0.0, 1.0)
        for rates, exposure in [(SkillValues(0., 0.), 1.), (SkillValues(0.2, 0.2), 0.)]:
            run = simulate(initial, rates, exposure, seed=1)
            self.assertEqual(run.final, initial)
            self.assertEqual([draw.available for draw in run.draws], [False, True])
        tiny = simulate(SkillValues(0., 0.), SkillValues(1e-20, 0.), 1., seed=2)
        self.assertGreater(tiny.steps[0].after.inverse, 0.)

    def test_rejects_invalid_values(self):
        valid = SkillValues(0.2, 0.2)
        for initial, rate, duration in [
            (SkillValues(-0.1, 0.), valid, 1.),
            (SkillValues(0., 1.1), valid, 1.),
            (SkillValues(0., math.nan), valid, 1.),
            (valid, SkillValues(math.inf, 0.), 1.),
            (valid, SkillValues(0., -1.), 1.),
            (valid, valid, -1.),
            (valid, valid, math.inf),
        ]:
            with self.subTest(initial=initial, rate=rate, duration=duration):
                with self.assertRaises(ValueError):
                    simulate(initial, rate, duration, seed=0)


if __name__ == "__main__":
    unittest.main()
