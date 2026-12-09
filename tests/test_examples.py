"""The worked examples in the paper: the cake request, the missing free-delivery reading, the all-yes limit, and the
cost of confirming a reading that widens the strictest one."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from slmos_delegation import cake  # noqa: E402
from slmos_delegation import suites as s  # noqa: E402


class Cake(unittest.TestCase):
    def test_published_suite_is_the_unique_minimum(self):
        rows = list(cake.rows().values())
        size, optima = s.min_suite(rows, plus=True, want_all=True)
        self.assertEqual(size, 4)
        self.assertEqual([[cake.GRID[j] for j in o] for o in optima], [cake.PUBLISHED_SUITE])

    def test_adaptive_three_questions(self):
        self.assertEqual(s.adaptive_depth(list(cake.rows().values()), plus=True), 3)

    def test_unlisted_cap_answers_like_the_dropped_condition(self):
        cap850 = [int(t <= 850) for _, t in cake.PUBLISHED_SUITE]
        self.assertEqual(cap850, [1] * len(cake.PUBLISHED_SUITE))

    def test_all_yes_path_cannot_rule_out_a_cap(self):
        for M in (801, 5000, 10 ** 6):
            asked = [799, 800, 801, M]
            self.assertTrue(all(t <= M for t in asked))
            self.assertFalse(M + 1 <= M)


class FreeDelivery(unittest.TestCase):
    def test_published_suite_cannot_see_it(self):
        both = dict(cake.READINGS, **cake.FREE_DELIVERY)
        at_most = [both['total at most 800'](q) for q in cake.PUBLISHED_SUITE]
        free = [both['total at most 800, delivery free'](q) for q in cake.PUBLISHED_SUITE]
        self.assertEqual(at_most, free)
        self.assertNotEqual(both['total at most 800']((799, 800)), both['total at most 800, delivery free']((799, 800)))

    def test_one_more_fixed_case_same_adaptive_depth(self):
        rows = list(cake.rows(dict(cake.READINGS, **cake.FREE_DELIVERY)).values())
        self.assertEqual(s.min_suite(rows, plus=True)[0], 5)
        self.assertEqual(s.adaptive_depth(rows, plus=True), 3)


class Confirmation(unittest.TestCase):
    def test_cake_bound_is_attained(self):
        r = cake.rows()
        base = cake.baseline()
        self.assertEqual(base, r['total under 800'])
        behaviours = list(r.values()) + [tuple(0 for _ in cake.GRID)]
        costs = [cake.widens(b, base) for b in behaviours]
        self.assertEqual(sum(costs), 4)
        self.assertEqual(s.confirmation_bound(costs), 4)
        self.assertEqual(s.best_total_cost(behaviours, costs), 4)

    def test_questions_plus_one_is_not_exact_in_general(self):
        """With readings {strictest, whole} and never-act: two steps suffice, the same as identification alone."""
        rows = [(1, 0), (1, 1), (0, 0)]
        costs = [0, 1, 0]
        self.assertEqual(s.adaptive_depth(rows, plus=False), 2)
        self.assertEqual(s.best_total_cost(rows, costs), 2)


if __name__ == '__main__':
    unittest.main()
