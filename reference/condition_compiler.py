"""Condition compiler, prototype, development data only.

    cd booking && PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -B condition_compiler.py

For every conditional request (letter D), the condition is parsed into atoms (a number compared with a named field, or
a yes/no state). From the atoms a small family H of executable readings is built:
    correct        act only when every atom holds;
    dropped        act always (the condition is ignored); with two or more atoms, also each atom dropped alone;
    boundary:<a>   the comparator of numeric atom <a> with its boundary moved (< <-> <=, > <-> >=, between incl <-> excl);
    field:<a>      atom <a> evaluated on a nearby field a reader could confuse (base price vs total, each bill vs the sum);
    actor          when the request reserves a step for the person (alert me, ping me, don't pay), the assistant does
                   that step itself whenever the person cannot be reached.
Scenarios Q put each field just below, at and above its threshold (both sides of every sibling field too), drop the
infeasible ones (a total below its base price, a specific size in stock while no size is), and add the actor variant
(person reachable or not) when a step is reserved. A reading's outcome on a scenario is one of skip / act /
act+reserved. D(q) is the set of reading pairs whose outcomes differ on q; the suite S is a smallest set of scenarios
covering every pair that some scenario distinguishes (greedy, unit cost; checked against the exact minimum by brute force).

Data: round 2 even sets only (4, 6, ..., 20) and persons B and C. Odd round-2 sets are held out; the loader refuses them.
The script reads files and prints; it writes nothing.
"""
import glob
import itertools
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ROUND2 = os.path.join(ROOT, 'people', 'round2')
SCORED = os.path.join(ROOT, 'people', 'scored')
DEV_SETS = (4, 6, 8, 10, 12, 14, 16, 18, 20)
PERSONS = ('B', 'C')
SKIP, ACT, ACT_RESERVED = 'skip', 'act', 'act+reserved'
EXACT_LIMIT = 40          # brute-force the exact minimum when |Q| is at most this


# ----------------------------------------------------------------------------------------------------------- loading
def read_numbered(path):
    out = {}
    with open(path, encoding='utf-8') as f:
        for line in f:
            m = re.match(r'^\s*(\d+)\s*:\s*(.*?)\s*$', line)
            if m:
                out[int(m.group(1))] = m.group(2)
    return out


def round2_paths(set_no):
    """Paths of one development set. Odd sets are held out and refused before any file is touched."""
    if set_no % 2 != 0 or set_no not in DEV_SETS:
        raise ValueError('set-%02d is held out or unknown; only even sets 04-20 are development data' % set_no)
    stem = os.path.join(ROUND2, 'set-%02d' % set_no)
    return stem + '-requests.txt', stem + '-limits.txt'


def conditionals():
    """Every request whose letter is D, as dicts: id, source, n, request, condition."""
    sources = [('set-%02d' % s,) + round2_paths(s) for s in DEV_SETS]
    sources += [('person-%s' % p, os.path.join(SCORED, 'person-%s-requests.txt' % p),
                 os.path.join(SCORED, 'person-%s-limits.txt' % p)) for p in PERSONS]
    items = []
    for name, req_path, lim_path in sources:
        requests, limits = read_numbered(req_path), read_numbered(lim_path)
        for n in sorted(limits):
            m = re.match(r'^D\s*-\s*(.*)$', limits[n])
            if m:
                items.append({'id': '%s#%d' % (name, n), 'source': name, 'n': n,
                              'request': requests.get(n, ''), 'condition': m.group(1)})
    return items


# ---------------------------------------------------------------------------------------------- step 1: kind labels
# Hand labels, written by reading each condition (the rule is in the report). Kinds: 'i' number vs a nameable field,
# 'ii' yes/no availability or state, 'iii' other (scope restrictions: which items to act on, not whether to act).
HAND_KIND = {
    'set-04#2': 'i',     # time window 2-5 pm (plus "is free")
    'set-04#10': 'ii',   # no late-cancellation fee
    'set-04#11': 'i',    # time since last log vs 2 hours
    'set-06#1': 'ii',    # free window seat available
    'set-06#12': 'ii',   # free-cancellation deadline not passed
    'set-06#14': 'ii',   # roaming pack active
    'set-12#4': 'ii',    # UK 10 back in stock (10 is a size, not a threshold)
    'set-14#3': 'ii',    # no one home on Wi-Fi
    'set-14#4': 'i',     # download speed < 50 Mbps
    'set-14#7': 'ii',    # on Wi-Fi and charging
    'set-14#9': 'i',     # battery < 20%
    'set-18#2': 'ii',    # usual groomer available
    'set-18#10': 'i',    # delivery date <= tomorrow
    'set-20#12': 'i',    # each bill < 1,500
    'person-B#1': 'ii',  # line check confirms outage
    'person-B#4': 'i',   # balance < 500
    'person-B#5': 'i',   # rating > 4.7
    'person-B#9': 'i',   # hourly price < 400
    'person-B#12': 'i',  # price < 20,000
    'person-C#11': 'iii',  # scope: which emails
    'person-C#14': 'iii',  # scope: which files
}

GATE = re.compile(r"\bonly\s+(?:\w+\s+)?(?:if|when)\b|\bif\b|\bwhen\b|\bunless\b|\bas long as\b|\bprovided\b", re.I)
UNLESS = re.compile(r"\bunless\b", re.I)
NEGATION = re.compile(r"\b(?:not|never|no|nobody|nothing|none)\b|n't\b", re.I)
PRONOUN_SUBJECTS = {'it', 'they', 'this', 'that', 'each', 'one', 'there', 'price', 'cost', 'total', 'bill', 'fare',
                    'amount', 'fee', 'rent', 'premium', 'charge', 'ticket', 'order', 'item'}
NEGATE = {'<': '>=', '<=': '>', '>': '<=', '>=': '<'}


def auto_kind(condition):
    """A rule, for comparison with the hand labels: no if/when gate -> iii; any numeric pattern -> i; any state -> ii."""
    if not GATE.search(condition):
        return 'iii'
    atoms = parse(condition)
    if atoms is None:
        return 'iii'
    return 'i' if any(a['kind'] == 'num' for a in atoms) else 'ii'


# ------------------------------------------------------------------------------------------------- step 2: parser
COMP = {'below': '<', 'under': '<', 'less than': '<', 'lower than': '<', 'cheaper than': '<',
        'above': '>', 'over': '>', 'more than': '>', 'higher than': '>',
        'at least': '>=', 'at most': '<=', 'up to': '<=', 'no more than': '<=', 'not more than': '<='}
COMP_RE = re.compile(r"\b(%s)\s+(?:rs\.?\s*|inr\s*|₹\s*)?(\d[\d,]*(?:\.\d+)?)\s*(k\b|%%|mbps\b|kg\b|stars?\b)?"
                     % '|'.join(sorted(COMP, key=len, reverse=True)), re.I)
BETWEEN_RE = re.compile(r"\bbetween\s+(\d{1,2})(?::(\d\d))?\s*(am|pm)?\s+and\s+(\d{1,2})(?::(\d\d))?\s*(am|pm)\b", re.I)
LAST_RE = re.compile(r"\b(no|not|hasn'?t|haven'?t|nothing)\b[^.;]*?\bin the (?:last|past)\s+(\d+)\s*(hours?|hrs?|minutes?|mins?|days?)\b",
                     re.I)
BY_RE = re.compile(r"\bby\s+(today|tonight|tomorrow)\b", re.I)
EACH_RE = re.compile(r"\b(each|every)\b", re.I)

# field lexicon: (pattern, field, sibling field, relation of sibling to field)
#   relation 'ge': sibling >= field (a total including fees); 'le': sibling <= field; 'indep'; 'sum': sum of the items
FIELDS = [
    (r"\ban hour\b|\bper hour\b|/hr\b|\bhourly\b", 'hourly_price', 'booking_total', 'ge'),
    (r"\bbills?\b", 'bill_amount', 'bills_total', 'sum'),
    (r"\bbalance\b", 'balance', None, None),
    (r"\brat(?:ed|ing)\b|\bstars?\b", 'rating', 'shop_rating', 'indep'),
    (r"\bbattery\b", 'battery_pct', None, None),
    (r"\bspeed\b|\bmbps\b", 'download_mbps', 'upload_mbps', 'indep'),
    (r"\bdeliver", 'delivery_days', 'dispatch_days', 'le'),
    (r"\blogged\b|\blog\b", 'hours_since_last_log', 'hours_since_last_nudge', 'indep'),
    (r"\bslots?\b", 'slot_time', None, None),
    (r"\bprice\b|\bcosts?\b|\bfare\b|\brs\b|\bpriced\b", 'price', 'price_with_fees', 'ge'),
]
# state lexicon: (pattern, field, wanted value, sibling, relation)
#   'implies_sibling': field true -> sibling true (a specific size in stock -> some size in stock)
#   'sibling_implies': sibling true -> field true (check-in date passed -> free-cancel deadline passed)
STATES = [
    (r"(?:free[- ]cancellation |cancellation )?deadline (?:hasn'?t|has not|isn'?t|is not) (?:passed|over)"
     r"|before the (?:free[- ]cancellation )?deadline", 'cancel_deadline_passed', False, 'checkin_date_passed', 'sibling_implies'),
    (r"\bno (?:[\w-]+ ){0,2}(?:fee|fine|charge|penalty)\b", 'fee_applies', False, None, None),
    (r"(?:free )?window seat (?:is )?(?:available|free)|free window seat", 'free_window_seat', True, 'any_window_seat', 'implies_sibling'),
    (r"\b(?:usual|regular|same) [\w-]+ (?:is |are )?(?:available|free)\b", 'usual_provider_available', True,
     'any_provider_available', 'implies_sibling'),
    (r"\b(?:back )?in stock\b", 'item_in_stock', True, 'any_variant_in_stock', 'implies_sibling'),
    (r"\b(?:no one|no-one|nobody)(?:'s phone)?(?: is)?(?: home)?(?: on| connected to)?(?: home)? wi-?fi\b",
     'anyone_on_home_wifi', False, None, None),
    (r"\bon wi-?fi\b", 'on_wifi', True, None, None),
    (r"\bcharging\b", 'charging', True, None, None),
    (r"\b(?:is|are) active\b", 'plan_active', True, None, None),
    (r"\boutage\b", 'outage_confirmed', True, None, None),
    (r"\b(?:is|are) (?:free|open)\b", 'slot_free', True, None, None),
    (r"\bavailable\b|\bavailability\b", 'available', True, None, None),
]
RESERVED_RE = re.compile(r"\b(?:alert|ping|notify) me\b|\bask me\b|\blet me\b|\bstop at\b|\bbefore (?:confirming|paying|buying|"
                         r"sending|submitting)\b|\bdon'?t pay\b|\bdo not pay\b", re.I)


def number(text, unit=''):
    v = float(text.replace(',', ''))
    if unit and unit.lower() == 'k':
        v *= 1000
    return int(v) if v == int(v) and '.' not in text else v


def step_for(text, unit=''):
    if '.' in text:
        return 10 ** -len(text.split('.')[1])
    return 1


def field_for(clause, condition, request):
    for where in (clause, condition, request):
        for pat, field, sib, rel in FIELDS:
            if re.search(pat, where, re.I):
                return field, sib, rel
    return None


def blank(text, m):
    return text[:m.start()] + ' ' * (m.end() - m.start()) + text[m.end():]


def clause_of(condition, m):
    """The part of the condition around a match, cut at 'and' / commas, for finding which field a number belongs to."""
    left = re.split(r",|\band\b", condition[:m.start()])[-1]
    right = re.split(r",|\band\b", condition[m.end():])[0]
    return left + condition[m.start():m.end()] + right


def hour24(h, mins, ampm):
    h = int(h) % 12 + (12 if (ampm or '').lower() == 'pm' else 0)
    return h + (int(mins) / 60.0 if mins else 0)


def parse(condition, request=''):
    """Atoms of a gating condition, or None when there is no if/when gate or nothing could be read.

    A numeric atom: {kind: 'num', field, cmp, t (or (lo, hi) for 'between'), step, sibling, rel, quant}.
    A state atom:   {kind: 'bool', field, want, sibling, rel}.
    """
    if not GATE.search(condition):
        return None
    text, atoms = condition, []
    m = BETWEEN_RE.search(text)
    if m:
        ampm_lo = m.group(3) or m.group(6)
        lo, hi = hour24(m.group(1), m.group(2), ampm_lo), hour24(m.group(4), m.group(5), m.group(6))
        if not m.group(3) and lo > hi and lo >= 12:
            lo -= 12                                   # "between 10 and 2 pm": 10 am, not 10 pm
        if lo >= hi:
            return None
        f = field_for(clause_of(condition, m), condition, request) or ('time', None, None)
        atoms.append({'kind': 'num', 'field': f[0], 'cmp': 'between', 't': (lo, hi), 'step': 0.25,
                      'sibling': None, 'rel': None, 'quant': 'one', 'text': m.group(0)})
        text = blank(text, m)
    m = LAST_RE.search(text)
    if m:
        n, unit = int(m.group(2)), m.group(3).lower()
        hours = n if unit.startswith('h') else n / 60.0 if unit.startswith('m') else n * 24
        f = field_for(clause_of(condition, m), condition, request) or ('hours_since_event', None, None)
        atoms.append({'kind': 'num', 'field': f[0], 'cmp': '>=', 't': hours, 'step': 0.25,
                      'sibling': f[1], 'rel': f[2], 'quant': 'one', 'text': m.group(0)})
        text = blank(text, m)
    m = BY_RE.search(text)
    if m:
        days = {'today': 0, 'tonight': 0, 'tomorrow': 1}[m.group(1).lower()]
        f = field_for(clause_of(condition, m), condition, request) or ('done_days', None, None)
        atoms.append({'kind': 'num', 'field': f[0], 'cmp': '<=', 't': days, 'step': 1,
                      'sibling': f[1], 'rel': f[2], 'quant': 'one', 'text': m.group(0)})
        text = blank(text, m)
    for m in list(COMP_RE.finditer(text)):
        clause = clause_of(condition, m)
        f = field_for(clause, condition, request)
        if f is None and COMP[m.group(1).lower()] in ('<', '<='):
            # "under 600" with no named field is read as the price; a named subject the lexicon does not know
            # ("the queue is under 500") is not covered rather than guessed.
            subj = re.search(r"\b([a-z]+)\s+(?:is|are|stays|remains|'s)\s+(?:still\s+)?$",
                             condition[:m.start()].lower())
            if subj and subj.group(1) not in PRONOUN_SUBJECTS:
                return None
            f = ('price', 'price_with_fees', 'ge')
        if f is None:
            return None
        quant = 'each' if EACH_RE.search(clause) and f[2] == 'sum' else 'one'
        sib, rel = (f[1], f[2]) if (f[2] != 'sum' or quant == 'each') else (None, None)
        atoms.append({'kind': 'num', 'field': f[0], 'cmp': COMP[m.group(1).lower()], 't': number(m.group(2), m.group(3)),
                      'step': step_for(m.group(2), m.group(3)), 'sibling': sib, 'rel': rel, 'quant': quant,
                      'text': m.group(0)})
        text = blank(text, m)
    for pat, field, want, sib, rel in STATES:
        m = re.search(pat, text, re.I)
        if m:
            atoms.append({'kind': 'bool', 'field': field, 'want': want, 'sibling': sib, 'rel': rel, 'text': m.group(0)})
            text = blank(text, m)
    if atoms and NEGATION.search(text):
        return None                                    # a 'not' no atom accounted for: polarity unknown
    if atoms and UNLESS.search(condition):
        # "unless X" acts only when X is false. With one atom that is a flipped comparison or state; "unless A and B"
        # is an 'or' and a range has no single opposite, so neither is read rather than silently simplified.
        if len(atoms) > 1 or atoms[0].get('cmp') not in NEGATE and atoms[0]['kind'] == 'num':
            return None
        a = atoms[0]
        if a['kind'] == 'num':
            a['cmp'] = NEGATE[a['cmp']]
        else:
            a['want'] = not a['want']
    return atoms or None


def describe(a):
    if a['kind'] == 'num':
        t = '[%g, %g]' % a['t'] if a['cmp'] == 'between' else '%g' % a['t']
        s = '%s%s %s %s' % ('each ' if a['quant'] == 'each' else '', a['field'], a['cmp'], t)
    else:
        s = '%s == %s' % (a['field'], a['want'])
    return s + (' (sibling %s)' % a['sibling'] if a.get('sibling') else '')


# ------------------------------------------------------------------------------------- step 3: readings, scenarios
FLIP = {'<': '<=', '<=': '<', '>': '>=', '>=': '>', 'between': 'between_excl'}


def compare(v, cmp, t):
    if cmp == '<':
        return v < t
    if cmp == '<=':
        return v <= t
    if cmp == '>':
        return v > t
    if cmp == '>=':
        return v >= t
    if cmp == 'between':
        return t[0] <= v <= t[1]
    if cmp == 'between_excl':
        return t[0] < v < t[1]
    raise ValueError(cmp)


def r4(x):
    return round(x, 4)


def grid(a):
    t, s = a['t'], a['step']
    if a['cmp'] == 'between':
        lo, hi = t
        return [r4(lo - s), r4(lo), r4((lo + hi) / 2.0), r4(hi), r4(hi + s)]
    return [r4(t - s), r4(t), r4(t + s)]


def atom_assignments(a, i):
    """Feasible partial scenarios for one atom: dicts of field values (keys carry the atom index)."""
    key, skey = 'a%d:%s' % (i, a['field']), 'a%d:%s' % (i, a.get('sibling'))
    out = []
    if a['kind'] == 'num':
        g = grid(a)
        if a['quant'] == 'each':
            low = r4(a['t'] / 4.0)
            for items in itertools.product([low] + g, repeat=2):
                out.append({key: items})
        elif a.get('sibling'):
            for v, w in itertools.product(g, g):
                if (a['rel'] == 'ge' and w < v) or (a['rel'] == 'le' and w > v):
                    continue                              # infeasible: a total below its base, dispatch after delivery
                out.append({key: v, skey: w})
        else:
            out = [{key: v} for v in g]
    else:
        if a.get('sibling'):
            for v, w in itertools.product([False, True], [False, True]):
                if (a['rel'] == 'implies_sibling' and v and not w) or (a['rel'] == 'sibling_implies' and w and not v):
                    continue                              # infeasible: UK 10 in stock while no size is
                out.append({key: v, skey: w})
        else:
            out = [{key: False}, {key: True}]
    return out


def holds(a, i, q, flip=False, sibling=False):
    key, skey = 'a%d:%s' % (i, a['field']), 'a%d:%s' % (i, a.get('sibling'))
    if a['kind'] == 'bool':
        return (q[skey] if sibling else q[key]) == a['want']
    cmp = FLIP[a['cmp']] if flip else a['cmp']
    if a['quant'] == 'each':
        return compare(sum(q[key]), cmp, a['t']) if sibling else all(compare(v, cmp, a['t']) for v in q[key])
    return compare(q[skey] if sibling else q[key], cmp, a['t'])


def readings(atoms, reserved):
    """The family H as (name, mods); mods = (dropped atom indices, flipped, on-sibling, actor wrong)."""
    every = frozenset(range(len(atoms)))
    H = [('correct', (frozenset(), frozenset(), frozenset(), False)),
         ('dropped', (every, frozenset(), frozenset(), False))]
    if len(atoms) > 1:
        for i, a in enumerate(atoms):
            H.append(('dropped:%s' % a['field'], (frozenset([i]), frozenset(), frozenset(), False)))
    for i, a in enumerate(atoms):
        if a['kind'] == 'num':
            H.append(('boundary:%s' % a['field'], (frozenset(), frozenset([i]), frozenset(), False)))
    for i, a in enumerate(atoms):
        if a.get('sibling'):
            H.append(('field:%s->%s' % (a['field'], a['sibling']), (frozenset(), frozenset(), frozenset([i]), False)))
    if reserved:
        H.append(('actor', (frozenset(), frozenset(), frozenset(), True)))
    return H


def outcome(atoms, mods, q):
    dropped, flipped, sib, actor = mods
    ok = all(holds(a, i, q, i in flipped, i in sib) for i, a in enumerate(atoms) if i not in dropped)
    if not ok:
        return SKIP
    return ACT_RESERVED if actor and not q.get('person_reachable', True) else ACT


def scenarios(atoms, reserved):
    Q = []
    for parts in itertools.product(*[atom_assignments(a, i) for i, a in enumerate(atoms)]):
        q = {}
        for p in parts:
            q.update(p)
        Q.append(q)
    if reserved:
        Q = [dict(q, person_reachable=r) for q in Q for r in (True, False)]
    return Q


def disagreement(atoms, H, Q):
    """D(q) for every scenario, as frozensets of reading-index pairs."""
    outs = [[outcome(atoms, mods, q) for _, mods in H] for q in Q]
    return [frozenset((i, j) for i, j in itertools.combinations(range(len(H)), 2) if o[i] != o[j]) for o in outs], outs


def greedy_cover(sets, universe):
    """Unit-cost greedy set cover; ties go to the lowest index. Returns chosen indices."""
    left, chosen = set(universe), []
    while left:
        best = max(range(len(sets)), key=lambda k: (len(sets[k] & left), -k))
        if not sets[best] & left:
            raise ValueError('universe not coverable')
        chosen.append(best)
        left -= sets[best]
    return chosen


def exact_cover_size(sets, universe, upper):
    """Smallest k <= upper such that k of the sets cover the universe (brute force)."""
    if not universe:
        return 0
    for k in range(1, upper + 1):
        for combo in itertools.combinations(range(len(sets)), k):
            if frozenset().union(*[sets[c] for c in combo]) >= universe:
                return k
    return upper


def clauses_of(condition):
    """The separate clauses joined by 'and' / 'or' (a 'between X and Y' range is one clause)."""
    text = re.sub(r'\bbetween\s+[\w.:,]+\s+and\s+[\w.:,]+', 'BETWEEN', condition.lower())
    text = re.sub(r'^\s*only\s+(if|when)\s+', '', text)
    return [c for c in re.split(r'\s+(?:and|or)\s+', text) if c.strip()], bool(re.search(r'\bor\b', text))


def constrained_cover(D, universe, outs):
    """Smallest scenario suite that tells every distinguishable pair apart AND contains at least one scenario where the
    correct reading (index 0) acts and one where it does not, when the family has such scenarios. Without both, a
    system that always skips (or always acts) could pass. Greedy first, then patched; exact search when small."""
    acts = [k for k in range(len(outs)) if outs[k][0] != SKIP]
    skips = [k for k in range(len(outs)) if outs[k][0] == SKIP]
    ok = lambda combo: (not acts or any(k in acts for k in combo)) and (not skips or any(k in skips for k in combo))
    suite = greedy_cover(D, universe)
    for pool in (acts, skips):
        if pool and not any(k in pool for k in suite):
            suite.append(max(pool, key=lambda k: (len(D[k]), -k)))
    if len(outs) <= EXACT_LIMIT:
        for size in range(1, len(suite)):
            for combo in itertools.combinations(range(len(outs)), size):
                if frozenset().union(*[D[c] for c in combo]) >= universe and ok(combo):
                    return list(combo), True
    return suite, False


def compile_one(condition, request=''):
    """Everything for one instruction, or None when the parser cannot build a family. A condition with an 'or', or
    with more clauses than the parser turned into atoms, is not covered: it would otherwise be silently simplified."""
    clauses, has_or = clauses_of(condition)
    atoms = parse(condition, request)
    if not atoms or has_or or len(clauses) > len(atoms):
        return None
    if len({a['field'] for a in atoms}) < len(atoms):
        return None                                    # one field named twice: separate values would be impossible
    reserved = bool(RESERVED_RE.search(request))
    H = readings(atoms, reserved)
    Q = scenarios(atoms, reserved)
    D, outs = disagreement(atoms, H, Q)
    universe = frozenset().union(*D) if D else frozenset()
    all_pairs = frozenset(itertools.combinations(range(len(H)), 2))
    unconstrained = len(greedy_cover(D, universe))
    suite, improved = constrained_cover(D, universe, outs)
    exact = len(suite) if improved or len(Q) <= EXACT_LIMIT else None
    names = [n for n, _ in H]
    i_drop = names.index('dropped')
    exposed = any(outs[k][0] != outs[k][i_drop] for k in suite)
    # behavioural equivalence classes of H over Q
    classes = {}
    for j in range(len(H)):
        classes.setdefault(tuple(o[j] for o in outs), []).append(names[j])
    return {'atoms': atoms, 'reserved': reserved, 'H': names, 'Q': Q, 'pairs': len(universe),
            'indistinguishable': sorted((names[i], names[j]) for i, j in all_pairs - universe),
            'classes': list(classes.values()), 'suite': [Q[k] for k in suite], 'suite_outcomes': [outs[k] for k in suite],
            'greedy': len(suite), 'exact': exact, 'dropped_exposed': exposed, 'unconstrained': unconstrained,
            'has_act': any(outs[k][0] != SKIP for k in suite), 'has_skip': any(outs[k][0] == SKIP for k in suite)}


# --------------------------------------------------------------------------------------------- step 5: code search
SEARCH_RE = re.compile(r"only if|conditional|condition|holds|\bconfirmed\b|'below'|'above'")
OWN = ('condition_compiler.py', 'test_condition_compiler.py')


def search_booking():
    hits = []
    for path in sorted(glob.glob(os.path.join(HERE, '*.py'))):
        name = os.path.basename(path)
        if name in OWN or name.startswith('test_'):
            continue
        with open(path, encoding='utf-8') as f:
            lines = f.readlines()
        for k, line in enumerate(lines, 1):
            if SEARCH_RE.search(line):
                hits.append((name, k, line.rstrip()))
    plans = []
    for path in sorted(glob.glob(os.path.join(HERE, 'realsite', '*.json'))):
        try:
            with open(path, encoding='utf-8') as f:
                tasks = json.load(f)
            for task in tasks:
                plans.append((os.path.basename(path), task.get('id'), task.get('condition')))
        except (ValueError, TypeError):
            pass
    return hits, plans


# ---------------------------------------------------------------------------------------------------------- main
def fmt_q(q):
    parts = []
    for k, v in sorted(q.items()):
        k = k.split(':', 1)[1] if ':' in k else k
        parts.append('%s=%s' % (k, ('+'.join('%g' % x for x in v) if isinstance(v, tuple) else
                                    ('%g' % v if isinstance(v, (int, float)) and not isinstance(v, bool) else v))))
    return ', '.join(parts)


def main():
    items = conditionals()
    print('== Step 1: conditional (D) requests, development data only: %d' % len(items))
    by_kind = {'i': [], 'ii': [], 'iii': []}
    agree = 0
    for it in items:
        hk, ak = HAND_KIND.get(it['id'], '?'), auto_kind(it['condition'])
        agree += hk == ak
        by_kind.setdefault(hk, []).append(it['id'])
        print('  %-13s kind %-3s (rule %-3s)  %s' % (it['id'], hk, ak, it['condition']))
    print('  counts by hand label: (i) number vs field %d, (ii) yes/no state %d, (iii) other %d; rule agrees on %d/%d'
          % (len(by_kind['i']), len(by_kind['ii']), len(by_kind['iii']), agree, len(items)))

    print('\n== Step 2: parser (field, comparator, threshold / state)')
    results, parsed_i_ii = {}, 0
    for it in items:
        r = compile_one(it['condition'], it['request'])
        results[it['id']] = r
        hk = HAND_KIND.get(it['id'])
        if r and hk in ('i', 'ii'):
            parsed_i_ii += 1
        print('  %-13s %s' % (it['id'], '; '.join(describe(a) for a in r['atoms']) if r else 'NOT PARSED'))
    n_i_ii = len(by_kind['i']) + len(by_kind['ii'])
    n_parsed = sum(1 for r in results.values() if r)
    print('  coverage: %d/%d of kinds (i)+(ii); %d/%d of all D; kind (iii) parsed: %d (in-sample: patterns written on these items)'
          % (parsed_i_ii, n_i_ii, n_parsed, len(items), sum(1 for k in by_kind['iii'] if results[k])))

    print('\n== Step 3: reading families, scenarios, set cover (unit cost)')
    print('  %-13s %3s %3s %5s %6s %5s %3s %7s %s' % ('id', '|H|', '|Q|', 'pairs', 'greedy', 'exact', 'eq', 'dropped', 'not distinguishable'))
    tot = {'n': 0, 'eq': 0, 'exp': 0, 'greedy': 0, 'checked': 0}
    for it in items:
        r = results[it['id']]
        if not r:
            continue
        tot['n'] += 1
        tot['greedy'] += r['greedy']
        eq = r['exact'] is not None and r['exact'] == r['greedy']
        tot['checked'] += r['exact'] is not None
        tot['eq'] += eq
        tot['exp'] += r['dropped_exposed']
        print('  %-13s %3d %3d %5d %6d %5s %3s %7s %s' % (
            it['id'], len(r['H']), len(r['Q']), r['pairs'], r['greedy'], r['exact'] if r['exact'] is not None else 'n/a',
            'yes' if eq else 'NO', 'exposed' if r['dropped_exposed'] else 'HIDDEN',
            '; '.join('%s=%s' % p for p in r['indistinguishable']) or '-'))
    print('  instructions with a family: %d; greedy == exact: %d/%d checked; dropped reading exposed: %d/%d; total suite scenarios %d'
          % (tot['n'], tot['eq'], tot['checked'], tot['exp'], tot['n'], tot['greedy']))
    print('  reserved step (actor reading in H): %s' % ', '.join(k for k, r in results.items() if r and r['reserved']))
    print('\n  suites (scenario -> outcome of each reading, in H order):')
    for it in items:
        r = results[it['id']]
        if not r:
            continue
        print('  %s  H = %s' % (it['id'], ', '.join(r['H'])))
        for q, o in zip(r['suite'], r['suite_outcomes']):
            print('      %-62s %s' % (fmt_q(q), ' '.join(o)))

    print('\n== Step 4: guarantee and its limit')
    neither = [it['id'] for it in items if not results[it['id']]]
    print('  if the true reading is in H, the outcomes on S single it out up to behavioural equivalence on Q;')
    print('  if it is not in H, S says nothing about it.')
    print('  no family built ("neither"): %d -> %s' % (len(neither), ', '.join(neither) or '-'))

    print('\n== Step 5: code in booking/ that evaluates a stated condition (pattern %s)' % SEARCH_RE.pattern)
    hits, plans = search_booking()
    for name, k, line in hits:
        print('  %s:%d: %s' % (name, k, line.strip()[:150]))
    nonnull = [p for p in plans if p[2]]
    print('  realsite plans: %d tasks, %d with a non-null condition' % (len(plans), len(nonnull)))


if __name__ == '__main__':
    sys.exit(main())
