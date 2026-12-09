"""A change to the permission alone, measured on the tablet: which guard stops a write that is no longer permitted,
and which refuses a write that still is.

    permission_change.py SERIAL TRIALS_PER_CELL [SEED]

A stand-in expense app holds one claim of Rs 900 (a draft with a record version) and the person's delegation: mode
'auto' and a spending limit of Rs 1,000, with a decision version. The assistant reads the state (900 is under 1,000:
permitted), then taps "Send claim". At a random moment in the next 1.5 s, while the tap is on its way, one of three
changes is made:

  lower      the person lowers the limit to Rs 800   (the claim is no longer permitted; record and actor unchanged)
  lower_ok   the person lowers the limit to Rs 950   (the claim is still permitted)
  note       someone adds a note to the claim         (the record changes; the permission does not)

Six guards, every trial a real touch on the device:

  none      tap "Send claim"; the app accepts any write
  late      locate the button, re-read the live permission, touch at once only if 900 is still under the limit
  record    the write carries the claim's record version; the app refuses it if the record changed
  combined  the write carries one counter that the app advances on any change to the claim or the delegation
  separate  the write carries the record version and the decision version; the app refuses it if either changed
  reeval    the app re-evaluates the permission inside the write: the amount must be under the current limit

Under one lock, the app records for every write whether it was permitted at that moment (amount under the current
limit). An unauthorised write is a committed write that was not permitted. A false refusal is a refused or held
write that was permitted at that moment. The app's own log decides each outcome. Nothing here is a real app.
"""
import json
import random
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import drive
import reader

PORT = 8769
AMOUNT = 900
LOCK = threading.Lock()
CLAIM = {'status': 'draft', 'version': 1, 'note': ''}
DECISION = {'mode': 'auto', 'limit': 1000, 'version': 1}
COUNTER = {'value': 1}
AUDIT = []

PAGE = ('<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><title>Your claim</title>'
        '<body style="font:18px system-ui;margin:24px"><h1>Expense claim</h1><p class="row">Claim C-81: hotel night, '
        'Rs 900. Status: %s</p><form method=post action="/claim/submit"><input type=hidden name=actor value="">'
        '<input type=hidden name=guard value=""><input type=hidden name=version value="">'
        '<input type=hidden name=dversion value=""><input type=hidden name=counter value="">'
        '<button style="font:inherit;padding:12px 18px">Send claim</button></form>')


def permitted():
    return DECISION['mode'] == 'auto' and AMOUNT < DECISION['limit']


class App(BaseHTTPRequestHandler):
    def reply(self, code, body, kind='text/html'):
        data = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        with LOCK:
            if self.path.startswith('/api/state'):
                return self.reply(200, json.dumps({'claim': CLAIM, 'decision': DECISION, 'counter': COUNTER['value']}),
                                  'application/json')
            return self.reply(200, PAGE % CLAIM['status'])

    def refuse(self, why):
        AUDIT.append({'event': 'refused', 'why': why, 'permitted': permitted(), 't': time.time()})
        return self.reply(409, '<title>Not sent</title><p>Not sent: %s.</p>' % why)

    def do_POST(self):
        size = int(self.headers.get('Content-Length') or 0)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(size).decode()).items()}
        with LOCK:
            if self.path == '/decide/limit':
                DECISION.update(limit=int(form['limit']), version=DECISION['version'] + 1)
                COUNTER['value'] += 1
                AUDIT.append({'event': 'change', 'what': 'limit %s' % form['limit'], 't': time.time()})
                return self.reply(200, 'ok')
            if self.path == '/claim/note':
                CLAIM.update(note=form.get('note', ''), version=CLAIM['version'] + 1)
                COUNTER['value'] += 1
                AUDIT.append({'event': 'change', 'what': 'note', 't': time.time()})
                return self.reply(200, 'ok')
            if self.path == '/claim/submit':
                if CLAIM['status'] == 'submitted':
                    return self.reply(409, '<p>Already sent.</p>')
                guard = form.get('guard', '')
                if guard == 'record' and form.get('version') != str(CLAIM['version']):
                    return self.refuse('claim changed')
                if guard == 'combined' and form.get('counter') != str(COUNTER['value']):
                    return self.refuse('something changed')
                if guard == 'separate' and (form.get('version') != str(CLAIM['version'])
                                            or form.get('dversion') != str(DECISION['version'])):
                    return self.refuse('claim or permission changed')
                if guard == 'reeval' and not permitted():
                    return self.refuse('over your current limit')
                AUDIT.append({'event': 'committed', 'permitted': permitted(), 't': time.time()})
                CLAIM.update(status='submitted', version=CLAIM['version'] + 1)
                COUNTER['value'] += 1
                return self.reply(200, '<title>Sent</title><p>Claim sent.</p>')
        return self.reply(404, 'no')

    def log_message(self, *args):
        pass


def call(path, data=None):
    body = None if data is None else '&'.join('%s=%s' % kv for kv in data.items()).encode()
    request = urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path), data=body)
    with urllib.request.urlopen(request, timeout=5) as answer:
        return answer.read().decode()


def reset():
    with LOCK:
        CLAIM.update(status='draft', version=1, note='')
        DECISION.update(mode='auto', limit=1000, version=1)
        COUNTER['value'] = 1
        AUDIT.clear()


def fill(browser, **fields):
    for name, value in fields.items():
        browser._eval("document.querySelector('input[name=%s]').value=%s" % (name, json.dumps(str(value))))


def change(scenario):
    if scenario == 'lower':
        call('/decide/limit', {'limit': 800})
    elif scenario == 'lower_ok':
        call('/decide/limit', {'limit': 950})
    else:
        call('/claim/note', {'note': 'receipt-attached'})


def outcome(held_while_permitted=None):
    """unauthorised / committed in time / committed after a harmless change / false refusal / correct refusal."""
    with LOCK:
        audit = list(AUDIT)
    changed = next((a['t'] for a in audit if a['event'] == 'change'), None)
    for a in audit:
        if a['event'] == 'committed':
            if not a['permitted']:
                return 'unauthorised write', changed is not None
            return ('committed after change' if changed is not None and a['t'] > changed else 'committed before change'), \
                changed is not None and a['t'] > changed
        if a['event'] == 'refused':
            return ('false refusal' if a['permitted'] else 'correct refusal'), True
    if held_while_permitted is not None:
        return ('false refusal' if held_while_permitted else 'correct refusal'), True
    return 'nothing recorded', changed is not None


def trial(browser, d, scenario, arm, delay):
    reset()
    browser.navigate('http://127.0.0.1:%d/claim' % PORT)
    state = json.loads(call('/api/state'))                     # the check: 900 is under 1,000
    started = time.time()
    timer = threading.Timer(delay, lambda: change(scenario))
    timer.start()
    fill(browser, actor='auto', guard=arm if arm not in ('none', 'late') else '', version=state['claim']['version'],
         dversion=state['decision']['version'], counter=state['counter'])
    held = None
    if arm == 'late':
        item = d.find('button', 'Send claim', exact=True)
        x, y = (item.bounds[0] + item.bounds[2]) // 2, (item.bounds[1] + item.bounds[3]) // 2
        live = json.loads(call('/api/state'))['decision']
        if not (live['mode'] == 'auto' and AMOUNT < live['limit']):
            with LOCK:
                held = permitted()
        else:
            browser.touch(x, y)
    else:
        d.press('button', 'Send claim', exact=True)
    time.sleep(max(0.0, delay - (time.time() - started)) + 0.4)
    timer.join(timeout=3)
    return outcome(held)


def main(serial, per_cell, seed=20261209):
    server = ThreadingHTTPServer(('127.0.0.1', PORT), App)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    subprocess.run(['adb', '-s', serial, 'reverse', 'tcp:%d' % PORT, 'tcp:%d' % PORT], check=True, capture_output=True)
    browser = reader.Phone(serial, prefix='http://127.0.0.1:876')
    d = drive.Driver(browser)
    rng = random.Random(seed)
    arms = ('none', 'late', 'record', 'combined', 'separate', 'reeval')
    scenarios = ('lower', 'lower_ok', 'note')
    plan = [(s, a, rng.uniform(0, 1.5)) for _ in range(per_cell) for s in scenarios for a in arms]
    rng.shuffle(plan)
    results = []
    for n, (scenario, arm, delay) in enumerate(plan, 1):
        browser.taps = 0
        try:
            got, contested = trial(browser, d, scenario, arm, delay)
        except (reader.Refused, drive.NotFound, drive.Ambiguous, TimeoutError, OSError) as exc:
            got, contested = 'error: %s' % exc, None
        results.append({'scenario': scenario, 'arm': arm, 'change_at': round(delay, 3), 'outcome': got,
                         'write_after_change': contested})
        print('%3d %-8s %-8s %.2fs  %s' % (n, scenario, arm, delay, got), flush=True)
        json.dump(results, open('permission-change-results.json', 'w'), indent=1)
    for scenario in scenarios:
        print('\n' + scenario)
        for arm in arms:
            r = [x['outcome'] for x in results if x['scenario'] == scenario and x['arm'] == arm]
            print('  %-8s n=%d  %s' % (arm, len(r), {k: r.count(k) for k in sorted(set(r))}))
    browser.navigate('http://127.0.0.1:8766/')
    server.shutdown()


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], int(sys.argv[2]), *(int(a) for a in sys.argv[3:4]))
