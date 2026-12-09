"""What a check at the moment of the write must observe (Proposition 6 of the paper).

A write is permitted or not, A(state). A guard sees only an observation O(state) and applies a rule to it.
    safe   the guard never permits a write that is not permitted
    exact  safe, and it never refuses a write that is permitted
An exact guard on an observation exists if and only if equal observations always come with equal decisions.
"""

__all__ = ['classify', 'exact_guard_exists', 'claim_example']


def classify(states, permitted, observe, rule):
    """(safe, exact) for a guard that permits when rule(observe(state)) is true."""
    safe = all(permitted[s] or not rule(observe(s)) for s in states)
    exact = all(rule(observe(s)) == permitted[s] for s in states)
    return safe, exact


def exact_guard_exists(states, permitted, observe):
    """Proposition 6: some rule on this observation is exact iff equal observations imply equal decisions."""
    return all(permitted[s] == permitted[t] for s in states for t in states if observe(s) == observe(t))


def claim_example():
    """The tablet trial's setting: a claim of 900 under a limit of 1,000, and three changes that can land before the
    write. Returns (states, permitted, guards), each guard as (observe, rule) as the stand-in app applied it."""
    amount, version = 900, 1
    # state: (limit, record version, decision version, one counter for any change)
    states = {'no change': (1000, 1, 1, 1), 'limit to 800': (800, 1, 2, 2),
              'limit to 950': (950, 1, 2, 2), 'note added': (1000, 2, 1, 2)}
    permitted = {s: amount < v[0] for s, v in states.items()}
    guards = {
        'none': (lambda s: (), lambda o: True),
        'record version': (lambda s: (states[s][1],), lambda o: o == (version,)),
        'one counter': (lambda s: (states[s][3],), lambda o: o == (version,)),
        'record and decision versions': (lambda s: (states[s][1], states[s][2]), lambda o: o == (version, version)),
        're-evaluate the limit': (lambda s: (amount, states[s][0]), lambda o: o[0] < o[1]),
    }
    return list(states), permitted, guards
