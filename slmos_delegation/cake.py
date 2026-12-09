"""The worked example: "order a cake for Saturday, only if it's under 800".

Scenarios are (item price, delivered total) pairs at the boundary, with the total never below the item price.
Readings differ on the field (item price or total) and on whether 800 itself is included; the condition may also be
dropped. FREE_DELIVERY is a reading the generator does not produce, used to show what a missing reading costs.
"""

LIMIT = 800
GRID = [(p, t) for p in (799, 800, 801) for t in (799, 800, 801) if p <= t]

READINGS = {
    'total under 800': lambda q: q[1] < LIMIT,
    'total at most 800': lambda q: q[1] <= LIMIT,
    'item under 800': lambda q: q[0] < LIMIT,
    'item at most 800': lambda q: q[0] <= LIMIT,
    'condition dropped': lambda q: True,
}
FREE_DELIVERY = {'total at most 800, delivery free': lambda q: q[1] <= LIMIT and q[0] == q[1]}
PUBLISHED_SUITE = [(799, 799), (799, 801), (800, 800), (801, 801)]


def rows(readings=None):
    """Behaviour of each reading on GRID, as a dict name -> 0/1 tuple."""
    readings = readings or READINGS
    return {name: tuple(int(f(q)) for q in GRID) for name, f in readings.items()}


def baseline(readings=None):
    """The scenarios every candidate reading accepts (for the cake: total under 800)."""
    r = list(rows(readings).values())
    return tuple(int(all(x[j] for x in r)) for j in range(len(GRID)))


def widens(row, base):
    """1 if the reading accepts a scenario outside the baseline, so it needs an explicit confirmation."""
    return int(any(x and not b for x, b in zip(row, base)))
