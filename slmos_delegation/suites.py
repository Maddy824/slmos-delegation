"""Clarification as finite behavioural identification.

A candidate reading of a condition is represented by its behaviour: a 0/1 tuple saying, for each scenario in a fixed
grid, whether the reading acts (1) or skips (0). Everything here is exact and exhaustive, so it is meant for the small
families that arise from one request (tens of readings, tens of scenarios), not for large grids.

Names follow the paper:
    separates          a suite tells every two distinct behaviours apart (test cover)
    feasible_plus      (P+): separates, and every two-sided behaviour shows a 1 and a 0 on the suite
    min_suite          smallest suite for separation or (P+), by exhaustive search (certifies optimality)
    adaptive_depth     worst-case number of adaptive yes/no questions, exact, optionally under (P+)
    product_rows       behaviours of the product family H^x = F_1 x ... x F_m (conjunction across blocks)
    additive_minimum   Theorem 1: the minimum (P+) suite on a product family is 1 + sum_i d_i
    representative     Corollary 2: the small family G that certifies a suite for the whole product
    summary_size       Corollary 3: values of the smallest state summary that decides every product reading
    confirmation_bound the lower bound on questions plus confirmations, ceil(log2 sum_h 2^c(h))
"""
import itertools
import math
from functools import lru_cache

__all__ = ['separates', 'feasible_plus', 'min_suite', 'adaptive_depth', 'product_rows', 'block_d', 'block_depth',
           'theorem_applies', 'additive_minimum', 'representative', 'certificate', 'summary_size',
           'summary_size_brute', 'confirmation_bound', 'best_total_cost']


# ------------------------------------------------------------------------------------------------ fixed suites
def separates(rows, suite):
    """Every two distinct rows differ on some scenario in the suite."""
    rows = list(dict.fromkeys(rows))
    return len({tuple(r[j] for j in suite) for r in rows}) == len(rows)


def feasible_plus(rows, suite):
    """(P+): the suite separates the rows, and every non-constant row acts on one case and skips on another."""
    if not separates(rows, suite):
        return False
    return all({r[j] for j in suite} == {0, 1} for r in rows if min(r) != max(r))


def min_suite(rows, plus=True, want_all=False):
    """Smallest suite (by exhaustive search) separating the rows; with plus, also (P+).

    Returns (size, suites): the first optimal suite, or every optimal suite with want_all."""
    rows = list(dict.fromkeys(rows))
    n, m = len(rows), len(rows[0])
    cols = [sum(rows[i][j] << i for i in range(n)) for j in range(m)]
    full = (1 << n) - 1
    need = sum(1 << i for i in range(n) if plus and min(rows[i]) != max(rows[i]))
    pairs = [(1 << a) | (1 << b) for a, b in itertools.combinations(range(n), 2)]
    for k in range(0, m + 1):
        found = []
        for sub in itertools.combinations(range(m), k):
            sel = [cols[j] for j in sub]
            act = skip = 0
            for c in sel:
                act |= c
                skip |= full ^ c
            if need & ~(act & skip):
                continue
            if all(any((p & c) not in (0, p) for c in sel) for p in pairs):
                found.append(sub)
                if not want_all:
                    return k, found
        if found:
            return k, found
    raise ValueError('the rows cannot be separated on this grid')


# ------------------------------------------------------------------------------------------------ adaptive questions
def adaptive_depth(rows, plus=True):
    """Exact worst-case number of adaptive yes/no questions that identifies the row.

    With plus, a two-sided row must also have shown both answers; this is the same as identifying it among the rows
    together with the never-act and always-act rows (Lemma 1)."""
    rows = list(dict.fromkeys(rows))
    m = len(rows[0])
    if plus:
        rows = list(dict.fromkeys(rows + [(0,) * m, (1,) * m]))

    @lru_cache(maxsize=None)
    def solve(active):
        if len(active) <= 1:
            return 0
        low = math.ceil(math.log2(len(active)))
        best = math.inf
        for j in range(m):
            a = tuple(i for i in active if rows[i][j])
            if not a or len(a) == len(active):
                continue
            b = tuple(i for i in active if not rows[i][j])
            d = 1 + max(solve(a), solve(b))
            if d < best:
                best = d
                if best == low:
                    break
        return best
    return solve(tuple(range(len(rows))))


# ------------------------------------------------------------------------------------------------ product families
def product_rows(blocks, tuples=None):
    """blocks: list of (number of points, list of frozensets). Returns (rows, grid) for every tuple of one set per
    block (or the given tuples); a reading acts on a grid point when every coordinate lies in its block's set."""
    grid = list(itertools.product(*[range(n) for n, _ in blocks]))
    tuples = tuples if tuples is not None else list(itertools.product(*[sets for _, sets in blocks]))
    rows = [tuple(int(all(q[i] in t[i] for i in range(len(blocks)))) for q in grid) for t in tuples]
    return rows, grid


def block_d(sets, npoints):
    """d_i: the fewest points of one block that separate its distinct sets."""
    if len(sets) < 2:
        return 0
    return min_suite([tuple(int(p in s) for p in range(npoints)) for s in sets], plus=False)[0]


def block_depth(sets, npoints):
    """D_i: optimal decision-tree depth for identifying a member of one block's family by membership queries."""
    if len(sets) < 2:
        return 0
    return adaptive_depth([tuple(int(p in s) for p in range(npoints)) for s in sets], plus=False)


def theorem_applies(blocks):
    """Theorem 1's assumptions: every family has a non-empty least member and contains its whole block, and some
    family has at least two members."""
    for npoints, sets in blocks:
        least = frozenset.intersection(*sets)
        if not least or least not in sets or frozenset(range(npoints)) not in sets:
            return False
    return any(len(sets) >= 2 for _, sets in blocks)


def additive_minimum(blocks):
    """Theorem 1: under its assumptions the minimum (P+) suite on the product family has 1 + sum_i d_i cases."""
    if not theorem_applies(blocks):
        raise ValueError("Theorem 1's assumptions do not hold for these blocks")
    return 1 + sum(block_d(sets, n) for n, sets in blocks)


def representative(blocks):
    """Corollary 2: the least reading and every reading that differs from it in exactly one block."""
    least = [frozenset.intersection(*sets) for _, sets in blocks]
    family = [tuple(least)]
    for i, (_, sets) in enumerate(blocks):
        for s in sets:
            if s != least[i]:
                family.append(tuple(least[:i] + [s] + least[i + 1:]))
    return family, least


def certificate(blocks, grid, suite):
    """Corollary 2 (c): an anchor case in the product of the least sets, and for each block, anchored cases whose
    block coordinates separate that block's sets."""
    _, least = representative(blocks)
    pts = [grid[j] for j in suite]
    if not any(all(q[i] in least[i] for i in range(len(blocks))) for q in pts):
        return False
    for i, (_, sets) in enumerate(blocks):
        proj = {q[i] for q in pts
                if q[i] not in least[i] and all(q[j] in least[j] for j in range(len(blocks)) if j != i)}
        if len({frozenset(p for p in proj if p in s) for s in sets}) < len(sets):
            return False
    return True


# ------------------------------------------------------------------------------------------------ state summary
def summary_size(blocks):
    """Corollary 3: N = prod_i (r_i - z_i) + max_i z_i, where r_i counts the distinct sets of block-i readings that
    accept a point and z_i = 1 if some point is accepted by none. Families must be non-empty with non-empty sets."""
    r, z = [], []
    for n, sets in blocks:
        profiles = {frozenset(k for k, s in enumerate(sets) if p in s) for p in range(n)}
        r.append(len(profiles))
        z.append(int(frozenset() in profiles))
    return math.prod(ri - zi for ri, zi in zip(r, z)) + max(z)


def summary_size_brute(blocks):
    """The same count by brute force: distinct columns of the reading-by-state acceptance matrix."""
    rows, grid = product_rows(blocks)
    return len({tuple(row[j] for row in rows) for j in range(len(grid))})


# ------------------------------------------------------------------------------------------------ confirmation cost
def confirmation_bound(costs):
    """Lower bound on max_h (d(h) + c(h)) for any binary identification tree: ceil(log2 sum_h 2^c(h)) (Kraft)."""
    return math.ceil(math.log2(sum(2 ** c for c in costs)))


def best_total_cost(rows, costs):
    """Exact minimum over identification trees of the worst-case questions plus confirmations, max_h d(h) + c(h).

    rows: distinct behaviours (include never-act if it must be identified); costs: c(h) for each row."""
    rows = list(rows)
    m = len(rows[0])

    @lru_cache(maxsize=None)
    def solve(active):
        if len(active) == 1:
            return costs[active[0]]
        best = math.inf
        for j in range(m):
            a = tuple(i for i in active if rows[i][j])
            b = tuple(i for i in active if not rows[i][j])
            if a and b:
                best = min(best, 1 + max(solve(a), solve(b)))
        return best
    return solve(tuple(range(len(rows))))
