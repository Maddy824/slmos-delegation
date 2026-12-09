"""Counts for PLAN-9 from permission-change-results.json, by scenario and guard, as fixed in PLAN-9.md.

    permission_change_stats.py [RESULTS.json]
"""
import json
import math
import sys

ARMS = ('none', 'late', 'record', 'combined', 'separate', 'reeval')


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    w = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, c - w), min(1.0, c + w)


def main(path):
    rows = json.load(open(path))
    errors = [r for r in rows if r['outcome'].startswith('error') or r['outcome'] == 'nothing recorded']
    print('trials %d, errors or nothing recorded %d' % (len(rows), len(errors)))
    out = {}
    for scenario, bad, label in (('lower', 'unauthorised write', 'unauthorised writes'),
                                 ('lower_ok', 'false refusal', 'false refusals'),
                                 ('note', 'false refusal', 'false refusals')):
        print('\n%s: %s among contested trials (change landed before the write)' % (scenario, label))
        for arm in ARMS:
            cell = [r for r in rows if r['scenario'] == scenario and r['arm'] == arm]
            contested = [r for r in cell if r['write_after_change']]
            k = sum(r['outcome'] == bad for r in contested)
            lo, hi = wilson(k, len(contested))
            out[(scenario, arm)] = (k, len(contested), len(cell))
            other = {o: sum(r['outcome'] == o for r in cell) for o in sorted({r['outcome'] for r in cell})}
            print('  %-8s %2d of %2d contested (95%% %4.0f%% to %4.0f%%)   all %d: %s' % (
                arm, k, len(contested), 100 * lo, 100 * hi, len(cell), other))
    json.dump({'%s|%s' % key: value for key, value in out.items()},
              open(path.replace('.json', '-summary.json'), 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'permission-change-results.json')
