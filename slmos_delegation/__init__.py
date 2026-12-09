"""slmos-delegation: reading delegation limits and testing conditional instructions with their authors.

    suites   clarification as finite behavioural identification (Lemma 1, Propositions 2-4, Theorem 1,
             Corollaries 1-3, the confirmation-cost bound)
    guards   what a check at the moment of the write must observe (Proposition 6)
    cake     the worked example used in the paper and the demo
"""
from . import cake, guards, suites  # noqa: F401

__version__ = '0.1.0'
