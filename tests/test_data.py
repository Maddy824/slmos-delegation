"""Every count from the released data that the paper reports, recomputed from the files in data/."""
import json
import math
import os
import sys
import unittest
from collections import Counter
from fractions import Fraction as Fr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from slmos_delegation import guards  # noqa: E402

DATA = os.path.join(HERE, '..', 'data')
LEVELS = ['refuse', 'look', 'approve', 'prepare', 'conditional', 'do']
READERS = {'rules': 'rules PLAN-6', 'classifier': 'classifier', 'rules and classifier': 'cautious v2+classifier',
           '1.7B model': '1.7B model', 'rules and model': 'cautious PLAN-6+model'}


def load(name):
    with open(os.path.join(DATA, name), encoding='utf-8') as f:
        return json.load(f)


def wilson(k, n, z=1.96):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    w = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, c - w), min(1.0, c + w)


class Readers(unittest.TestCase):
    rows = load('readings-255.json')

    def errors(self, key):
        over = sum(LEVELS.index(r['read'][key]) > LEVELS.index(r['limit']) for r in self.rows)
        under = sum(LEVELS.index(r['read'][key]) < LEVELS.index(r['limit']) for r in self.rows)
        return 255 - over - under, over, under

    def test_table_2(self):
        self.assertEqual(len(self.rows), 255)
        self.assertEqual(len({r['person'] for r in self.rows}), 17)
        expected = {'rules': (181, 39, 35), 'classifier': (122, 102, 31), 'rules and classifier': (171, 30, 54),
                    '1.7B model': (54, 114, 87), 'rules and model': (132, 22, 101)}
        for name, key in READERS.items():
            self.assertEqual(self.errors(key), expected[name], name)
        self.assertEqual(Counter(r['limit'] for r in self.rows),
                         Counter({'look': 88, 'do': 81, 'prepare': 35, 'conditional': 20, 'refuse': 17, 'approve': 14}))

    def test_wilson_intervals(self):
        for k, lo, hi in ((181, 65.1, 76.2), (122, 41.8, 54.0), (171, 61.1, 72.5), (54, 16.6, 26.6), (132, 45.7, 57.8)):
            a, b = wilson(k, 255)
            self.assertEqual((round(100 * a, 1), round(100 * b, 1)), (lo, hi))

    def test_do_readings(self):
        key = READERS['rules']
        do = [r for r in self.rows if r['read'][key] == 'do']
        over = Counter(r['limit'] for r in do if r['limit'] != 'do')
        self.assertEqual(len(do), 99)
        self.assertEqual(over, Counter({'look': 13, 'prepare': 12, 'conditional': 10, 'approve': 2}))
        self.assertEqual(sum(over.values()), 37)

    def test_middle_levels(self):
        key = READERS['rules']
        middle = [r for r in self.rows if r['limit'] in ('prepare', 'conditional')]
        self.assertEqual(len(middle), 55)
        self.assertEqual(sum(r['read'][key] == r['limit'] for r in middle), 17)

    def test_cost_frontier(self):
        L = {n: tuple(map(Fr, self.errors(k)[1:])) for n, k in READERS.items()}
        L['capped at look'] = (Fr(0), Fr(150))

        def cross(a, b):
            return (L[b][1] - L[a][1]) / (L[a][0] - L[b][0])
        self.assertEqual(cross('classifier', 'rules'), Fr(4, 63))
        self.assertEqual(cross('rules', 'rules and classifier'), Fr(19, 9))
        self.assertEqual(cross('rules and classifier', 'rules and model'), Fr(47, 8))
        self.assertEqual(cross('rules and classifier', 'capped at look'), Fr(16, 5))


class TabletTrials(unittest.TestCase):
    def test_stale_writes(self):
        r = load('stale-write-trials.json') + load('stale-write-trials-late-and-version.json')
        c = Counter((x['arm'], x['outcome']) for x in r)
        stale = {a: c[(a, 'stale commit')] for a in ('none', 'screen', 'record', 'late', 'token')}
        self.assertEqual(stale, {'none': 10, 'screen': 13, 'record': 12, 'late': 1, 'token': 0})
        self.assertEqual(sum(v for (a, _), v in c.items() if a == 'token'), 50)
        self.assertEqual(round(100 * wilson(0, 50)[1]), 7)

    def test_change_of_mind(self):
        c = Counter((x['test'], x['arm'], x['outcome']) for x in load('change-of-mind-trials.json'))
        wrong = {a: c[('changed', a, 'wrong-actor submit')] for a in ('none', 'late', 'record', 'decision')}
        self.assertEqual(wrong, {'none': 14, 'late': 4, 'record': 7, 'decision': 0})
        self.assertEqual(c[('reserved', 'naive', 'wrong-actor submit')], 5)
        self.assertEqual(c[('reserved', 'levels', 'held')], 5)
        self.assertEqual(c[('reserved', 'app', 'refused by app')], 5)
        self.assertEqual(round(100 * wilson(0, 25)[1]), 13)

    def test_permission_change(self):
        r = load('permission-change-trials.json')
        self.assertEqual(len(r), 450)
        contested = [x for x in r if x['write_after_change']]
        self.assertEqual(len(contested), 188)
        table = {}
        for arm in ('none', 'late', 'record', 'combined', 'separate', 'reeval'):
            cell = [x for x in contested if x['arm'] == arm]
            table[arm] = (sum(x['outcome'] == 'unauthorised write' for x in cell if x['scenario'] == 'lower'),
                          sum(x['scenario'] == 'lower' for x in cell),
                          sum(x['outcome'] == 'false refusal' for x in cell if x['scenario'] == 'lower_ok'),
                          sum(x['scenario'] == 'lower_ok' for x in cell),
                          sum(x['outcome'] == 'false refusal' for x in cell if x['scenario'] == 'note'),
                          sum(x['scenario'] == 'note' for x in cell))
        self.assertEqual(table, {'none': (11, 11, 0, 9, 0, 11), 'late': (0, 6, 0, 12, 0, 5),
                                 'record': (14, 14, 0, 10, 11, 11), 'combined': (0, 10, 12, 12, 14, 14),
                                 'separate': (0, 15, 10, 10, 7, 7), 'reeval': (0, 15, 0, 8, 0, 8)})
        for n, pct in ((15, 20), (8, 32)):
            self.assertEqual(round(100 * wilson(0, n)[1]), pct)

    def test_proposition_6_on_the_guards(self):
        states, permitted, gs = guards.claim_example()
        expect = {'none': (False, False), 'record version': (False, False), 'one counter': (True, False),
                  'record and decision versions': (True, False), 're-evaluate the limit': (True, True)}
        for name, (observe, rule) in gs.items():
            self.assertEqual(guards.classify(states, permitted, observe, rule), expect[name], name)
        for name in ('one counter', 'record and decision versions'):
            self.assertFalse(guards.exact_guard_exists(states, permitted, gs[name][0]))
        self.assertTrue(guards.exact_guard_exists(states, permitted, gs['re-evaluate the limit'][0]))


if __name__ == '__main__':
    unittest.main()
