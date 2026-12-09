"""The paper's mathematical results, checked by exhaustive search on random small instances."""
import itertools
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from slmos_delegation import suites as s  # noqa: E402

SEED = 20261209


def random_rows(rng, n_rows, n_cols):
    return list({tuple(rng.randint(0, 1) for _ in range(n_cols)) for _ in range(n_rows)})


def theorem_family(rng, npoints):
    """A family with a non-empty least member and the whole block."""
    core = frozenset(rng.sample(range(npoints), rng.randint(1, max(1, npoints - 1))))
    sets = {core, frozenset(range(npoints))}
    for _ in range(rng.randint(0, 3)):
        sets.add(core | frozenset(p for p in range(npoints) if p not in core and rng.random() < 0.5))
    return list(sets)


def random_blocks(rng, gen, max_grid=36, max_readings=40):
    while True:
        m = rng.choice([1, 2, 2, 3])
        blocks = [(n, gen(rng, n)) for n in (rng.randint(2, 4 if m < 3 else 3) for _ in range(m))]
        if math.prod(n for n, _ in blocks) <= max_grid and math.prod(len(x) for _, x in blocks) <= max_readings:
            return blocks


def chain(k):
    return (k, [frozenset(range(j + 1)) for j in range(k)])


class Reduction(unittest.TestCase):
    def test_lemma_1(self):
        """(P+) on H is test cover on H plus never-act and always-act, when some reading is two-sided."""
        rng = random.Random(SEED)
        checked = 0
        while checked < 300:
            m = rng.randint(2, 5)
            rows = random_rows(rng, rng.randint(2, 6), m)
            if not any(min(r) != max(r) for r in rows):
                continue
            aug = list(dict.fromkeys(rows + [(0,) * m, (1,) * m]))
            for k in range(0, m + 1):
                for suite in itertools.combinations(range(m), k):
                    self.assertEqual(s.feasible_plus(rows, suite), s.separates(aug, suite))
            checked += 1

    def test_proposition_2_bounds(self):
        rng = random.Random(SEED + 1)
        for _ in range(200):
            m = rng.randint(2, 6)
            rows = random_rows(rng, rng.randint(2, 7), m)
            two_sided = sum(min(r) != max(r) for r in rows)
            try:
                sep = s.min_suite(rows, plus=False)[0]
            except ValueError:
                continue
            self.assertGreaterEqual(sep, math.ceil(math.log2(len(rows))))
            if two_sided >= 1:
                self.assertGreaterEqual(s.min_suite(rows, plus=True)[0], math.ceil(math.log2(two_sided + 2)))

    def test_proposition_2_needs_a_two_sided_reading(self):
        self.assertEqual(s.min_suite([(1, 1, 1)], plus=True)[0], 0)

    def test_proposition_3_chains(self):
        for k in range(2, 7):
            n, sets = chain(k)
            rows = [tuple(int(p in x) for p in range(n)) for x in sets]
            self.assertEqual(s.min_suite(rows, plus=False)[0], k - 1)
            self.assertEqual(s.adaptive_depth(rows, plus=False), math.ceil(math.log2(k)))


class Products(unittest.TestCase):
    def test_theorem_1(self):
        """Minimum separation is sum d_i and minimum (P+) is 1 + sum d_i on product families."""
        rng = random.Random(SEED + 2)
        for _ in range(150):
            blocks = random_blocks(rng, theorem_family)
            if not s.theorem_applies(blocks):
                continue
            rows, _ = s.product_rows(blocks)
            d = sum(s.block_d(x, n) for n, x in blocks)
            self.assertEqual(s.min_suite(rows, plus=False)[0], d)
            self.assertEqual(s.min_suite(rows, plus=True)[0], s.additive_minimum(blocks))

    def test_corollary_1(self):
        self.assertEqual(1 + 10 * (4 - 1), 31)
        rows, _ = s.product_rows([chain(4), chain(3)])
        self.assertEqual(s.min_suite(rows, plus=True)[0], 1 + 3 + 2)

    def test_corollary_2_certificate(self):
        """A suite is (P+) on the product iff (P+) on the representative family iff the certificate holds."""
        rng = random.Random(SEED + 3)
        agree = total = 0
        for _ in range(120):
            blocks = random_blocks(rng, theorem_family)
            if not s.theorem_applies(blocks):
                continue
            rows, grid = s.product_rows(blocks)
            g, _ = s.representative(blocks)
            grows, _ = s.product_rows(blocks, g)
            size = s.additive_minimum(blocks)
            for _ in range(10):
                k = max(1, min(len(grid), rng.choice([size - 1, size, size, size + 1])))
                suite = tuple(sorted(rng.sample(range(len(grid)), k)))
                a, b, c = s.feasible_plus(rows, suite), s.feasible_plus(grows, suite), s.certificate(blocks, grid, suite)
                agree += a == b == c
                total += 1
        self.assertEqual(agree, total)

    def test_proposition_4_bounds(self):
        rng = random.Random(SEED + 4)
        for _ in range(80):
            blocks = random_blocks(rng, theorem_family, max_grid=27, max_readings=27)
            if not s.theorem_applies(blocks):
                continue
            rows, _ = s.product_rows(blocks)
            d_plus = s.adaptive_depth(rows, plus=True)
            D = [s.block_depth(x, n) for n, x in blocks]
            E = [s.adaptive_depth([tuple(int(p in y) for p in range(n)) for y in list(x) + [frozenset()]], plus=False)
                 for n, x in blocks]
            upper = min(E[j] + sum(D) - D[j] for j in range(len(blocks)))
            self.assertLessEqual(math.ceil(math.log2(len(set(rows)) + 1)), d_plus)
            self.assertLessEqual(d_plus, upper)
            self.assertLessEqual(upper, 1 + sum(D))

    def test_proposition_4_examples(self):
        rows, _ = s.product_rows([chain(3)] * 3)
        self.assertEqual(s.adaptive_depth(rows, plus=True), 6)
        self.assertEqual(math.ceil(math.log2(27 + 1)), 5)
        n, sets = chain(4)
        D = s.block_depth(sets, n)
        E = s.adaptive_depth([tuple(int(p in y) for p in range(n)) for y in sets + [frozenset()]], plus=False)
        self.assertEqual(E + 9 * D, 21)
        self.assertEqual(math.ceil(math.log2(4 ** 10 + 1)), 21)


class Summary(unittest.TestCase):
    def test_corollary_3_exhaustive(self):
        """Every pair of non-empty families of non-empty subsets of two three-point blocks (16,129 pairs)."""
        subsets = [frozenset(c) for k in range(1, 4) for c in itertools.combinations(range(3), k)]
        families = [[x for j, x in enumerate(subsets) if mask >> j & 1] for mask in range(1, 2 ** len(subsets))]
        total = 0
        for f1 in families:
            for f2 in families:
                blocks = [(3, f1), (3, f2)]
                self.assertEqual(s.summary_size(blocks), s.summary_size_brute(blocks))
                total += 1
        self.assertEqual(total, 16129)

    def test_corollary_3_whole_block(self):
        rng = random.Random(SEED + 5)
        for _ in range(200):
            blocks = random_blocks(rng, theorem_family)
            self.assertEqual(s.summary_size(blocks), s.summary_size_brute(blocks))
        n, sets = chain(4)
        self.assertEqual(s.summary_size([(n, sets)]), 4)
        self.assertEqual(math.ceil(10 * math.log2(4)), 20)


class ConfirmationCost(unittest.TestCase):
    def test_kraft_bound(self):
        rng = random.Random(SEED + 6)
        for _ in range(200):
            m = rng.randint(2, 6)
            rows = random_rows(rng, rng.randint(2, 7), m)
            if len(rows) < 2:
                continue
            costs = [rng.randint(0, 1) for _ in rows]
            self.assertGreaterEqual(s.best_total_cost(rows, costs), s.confirmation_bound(costs))


if __name__ == '__main__':
    unittest.main()
