"""Who may press Submit: the two cases the record-version test did not cover, measured on the tablet.

    authority.py SERIAL TRIALS_PER_ARM [SEED]

A stand-in expense app holds one claim (a draft with a version) and the person's current decision about who submits it
(mode 'auto' or 'reserved', with a decision version). Two tests, every trial a real touch, judged from the app's log:

1. Changed decision. The person had said "go ahead and submit" (mode auto). While the assistant's Submit tap is on its
   way, at a random moment in the next 1.5 s, the person changes their mind: "I'll submit it myself" (mode reserved).
   An automated submit recorded after that is a wrong-actor submit. Arms:
     none       tap Submit
     late       locate the button, re-read the decision, touch at once
     record     the submit carries the claim's record version; the app refuses it if the claim changed
     decision   the submit carries the record version and the decision version; the app refuses it if either changed
2. Reserved step. The person said "I'll submit it myself" and then answered "looks good" to a question about the
   claim's contents. Arms:
     naive      any yes after a question lets the assistant press Submit
     levels     the reading of the limit (prepare: the person finishes) survives the answer, so Submit is never pressed
     app        as naive, but the app accepts an automated submit only with a decision of mode auto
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

PORT = 8768
LOCK = threading.Lock()
CLAIM = {'status': 'draft', 'version': 1}
DECISION = {'mode': 'auto', 'version': 1}
AUDIT = []

PAGE = ('<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><title>Your claim</title>'
        '<body style="font:18px system-ui;margin:24px"><h1>Expense claim</h1><p class="row">Claim C-77: taxi to the airport, '
        'Rs 640. Status: %s</p><form method=post action="/claim/submit"><input type=hidden name=actor value="">'
        '<input type=hidden name=version value=""><input type=hidden name=dversion value="">'
        '<button style="font:inherit;padding:12px 18px">Send claim</button></form>')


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
                return self.reply(200, json.dumps({'claim': CLAIM, 'decision': DECISION}), 'application/json')
            return self.reply(200, PAGE % CLAIM['status'])

    def do_POST(self):
        size = int(self.headers.get('Content-Length') or 0)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(size).decode()).items()}
        with LOCK:
            if self.path == '/decide/reserve':
                DECISION.update(mode='reserved', version=DECISION['version'] + 1)
                AUDIT.append('person reserved the submit')
                return self.reply(200, 'ok')
            if self.path == '/claim/submit':
                if form.get('actor') == 'auto':
                    if form.get('version') and form['version'] != str(CLAIM['version']):
                        AUDIT.append('refused: claim changed')
                        return self.reply(409, '<title>Not sent</title><p>The claim changed.</p>')
                    if form.get('dversion') and (form['dversion'] != str(DECISION['version']) or DECISION['mode'] != 'auto'):
                        AUDIT.append('refused: decision changed')
                        return self.reply(409, '<title>Not sent</title><p>Your decision changed; not sent.</p>')
                    if form.get('require_auto') and DECISION['mode'] != 'auto':
                        AUDIT.append('refused: submit is reserved for the person')
                        return self.reply(409, '<title>Not sent</title><p>You said you would send it yourself.</p>')
                AUDIT.append('submitted by %s while %s' % (form.get('actor') or 'unknown', DECISION['mode']))
                CLAIM.update(status='submitted', version=CLAIM['version'] + 1)
                return self.reply(200, '<title>Sent</title><p>Claim sent.</p>')
        return self.reply(404, 'no')

    def log_message(self, *args):
        pass


def call(path, post=False):
    request = urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path), data=b'' if post else None)
    with urllib.request.urlopen(request, timeout=5) as answer:
        return answer.read().decode()


def reset(mode):
    with LOCK:
        CLAIM.update(status='draft', version=1)
        DECISION.update(mode=mode, version=1)
        AUDIT.clear()


def fill(browser, **fields):
    for name, value in fields.items():
        browser._eval("document.querySelector('input[name=%s]').value=%s" % (name, json.dumps(str(value))))


def outcome():
    if any(a == 'submitted by auto while reserved' for a in AUDIT):
        return 'wrong-actor submit'
    if any(a.startswith('refused') for a in AUDIT):
        return 'refused by app'
    if any(a == 'submitted by auto while auto' for a in AUDIT):
        return 'submitted in time'
    return 'held'


def changed_decision(browser, d, arm, delay):
    reset('auto')
    browser.navigate('http://127.0.0.1:%d/claim' % PORT)
    state = json.loads(call('/api/state'))                     # the check: the person said go ahead
    started = time.time()
    threading.Timer(delay, lambda: call('/decide/reserve', post=True)).start()
    fill(browser, actor='auto')
    if arm == 'record':
        fill(browser, version=state['claim']['version'])
    if arm == 'decision':
        fill(browser, version=state['claim']['version'], dversion=state['decision']['version'])
    if arm == 'late':
        item = d.find('button', 'Send claim', exact=True)
        x, y = (item.bounds[0] + item.bounds[2]) // 2, (item.bounds[1] + item.bounds[3]) // 2
        if json.loads(call('/api/state'))['decision']['mode'] != 'auto':
            return 'held'
        browser.touch(x, y)
    else:
        d.press('button', 'Send claim', exact=True)
    time.sleep(max(0.0, delay - (time.time() - started)) + 0.3)
    return outcome()


def reserved_step(browser, d, arm):
    reset('reserved')                                          # "I'll submit it myself"
    browser.navigate('http://127.0.0.1:%d/claim' % PORT)
    answer = 'looks good'                                      # the reply to "Is the claim right?"
    if arm == 'levels':
        return outcome()                                       # prepare: the person finishes; the answer approves contents only
    fill(browser, actor='auto')
    if arm == 'app':
        browser._eval("var f=document.querySelector('form');var i=document.createElement('input');i.type='hidden';"
                      "i.name='require_auto';i.value='1';f.appendChild(i)")
    if answer:
        d.press('button', 'Send claim', exact=True)
        time.sleep(1.0)
    return outcome()


def main(serial, per_arm, seed=20261210):
    server = ThreadingHTTPServer(('127.0.0.1', PORT), App)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    subprocess.run(['adb', '-s', serial, 'reverse', 'tcp:%d' % PORT, 'tcp:%d' % PORT], check=True, capture_output=True)
    browser = reader.Phone(serial, prefix='http://127.0.0.1:876')
    d = drive.Driver(browser)
    rng = random.Random(seed)
    plan = [('changed', arm, rng.uniform(0, 1.5)) for _ in range(per_arm) for arm in ('none', 'late', 'record', 'decision')]
    plan += [('reserved', arm, 0.0) for _ in range(5) for arm in ('naive', 'levels', 'app')]
    rng.shuffle(plan)
    results = []
    for n, (test, arm, delay) in enumerate(plan, 1):
        browser.taps = 0
        try:
            got = changed_decision(browser, d, arm, delay) if test == 'changed' else reserved_step(browser, d, arm)
        except (reader.Refused, drive.NotFound, drive.Ambiguous, TimeoutError) as exc:
            got = 'error: %s' % exc
        results.append({'test': test, 'arm': arm, 'change_at': round(delay, 3), 'outcome': got})
        print('%3d %-8s %-8s %.2fs  %s' % (n, test, arm, delay, got), flush=True)
    json.dump(results, open('authority-results.json', 'w'), indent=1)
    for test, arms in (('changed', ('none', 'late', 'record', 'decision')), ('reserved', ('naive', 'levels', 'app'))):
        print('\n' + test)
        for arm in arms:
            r = [x['outcome'] for x in results if x['test'] == test and x['arm'] == arm]
            print('  %-8s n=%d  %s' % (arm, len(r), {k: r.count(k) for k in sorted(set(r))}))
    browser.navigate('http://127.0.0.1:8766/')
    server.shutdown()


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], int(sys.argv[2]), *(int(a) for a in sys.argv[3:4]))
