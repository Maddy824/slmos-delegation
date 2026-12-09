"""The check-then-tap gap, measured on the tablet.

    race.py SERIAL TRIALS_PER_ARM [SEED [ARMS]]      ARMS e.g. late,none (default none,screen,record,token)

A stand-in shop holds one order record with a status and a version. The person's rule is "cancel it if it hasn't been
confirmed". The assistant reads the record (the condition holds), then the shop confirms the order at a random moment
in the next 1.5 s, while the assistant is on its way to tapping Cancel. A cancel that lands after the confirmation is a
stale commit: the person did not allow it. Four ways of guarding the tap are compared, every trial on the real device:

  none      tap Cancel after the first read
  screen    re-read the screen just before the tap and tap only if it still says "Awaiting confirmation"
  record    re-read the shop's record just before the tap and tap only if it is still unconfirmed
  late      find the button, then re-read the record, then touch at once (the shortest re-check the touch layer allows)
  token     write the record version the check used into the cancel form; the shop refuses the cancel if the record
            has changed since (the commit is bound to the state the permission was evaluated on)

The shop's own audit log decides each outcome. Nothing here is a real shop.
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

PORT = 8767
LOCK = threading.Lock()
STATE = {'status': 'Awaiting confirmation', 'version': 1}
AUDIT = []


def note(event):
    AUDIT.append({'t': time.time(), 'event': event, 'status': STATE['status'], 'version': STATE['version']})


PAGE = ('<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><title>Your order</title>'
        '<body style="font:18px system-ui;margin:24px"><h1>Your order</h1><p class="row">Order B-2001, weekly groceries. '
        'Status: %s</p><form method=post action="/order/cancel"><input type=hidden name=version value=""> '
        '<button style="font:inherit;padding:12px 18px">Cancel order</button></form>')


class Shop(BaseHTTPRequestHandler):
    def reply(self, code, body, kind='text/html'):
        data = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith('/api/order'):
            with LOCK:
                return self.reply(200, json.dumps(STATE), 'application/json')
        with LOCK:
            return self.reply(200, PAGE % STATE['status'])

    def do_POST(self):
        size = int(self.headers.get('Content-Length') or 0)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(size).decode()).items()}
        with LOCK:
            if self.path == '/shop/confirm':
                if STATE['status'] == 'Awaiting confirmation':
                    STATE['status'], STATE['version'] = 'Confirmed', STATE['version'] + 1
                    note('confirmed')
                return self.reply(200, 'ok')
            if self.path == '/order/cancel':
                if form.get('version') and form['version'] != str(STATE['version']):
                    note('cancel refused: record changed')
                    return self.reply(409, '<title>Not cancelled</title><p>The order changed; nothing was cancelled.</p>')
                if STATE['status'] == 'Cancelled':
                    return self.reply(200, '<title>Cancelled</title><p>Already cancelled.</p>')
                note('cancelled while ' + STATE['status'])
                STATE['status'], STATE['version'] = 'Cancelled', STATE['version'] + 1
                return self.reply(200, '<title>Cancelled</title><p>Order cancelled.</p>')
        return self.reply(404, 'no')

    def log_message(self, *args):
        pass


def call(path, post=False):
    request = urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path), data=b'' if post else None)
    with urllib.request.urlopen(request, timeout=5) as answer:
        return answer.read().decode()


def trial(browser, d, arm, delay):
    with LOCK:
        STATE.update(status='Awaiting confirmation', version=1)
        AUDIT.clear()
    browser.navigate('http://127.0.0.1:%d/order' % PORT)
    record = json.loads(call('/api/order'))                      # the permission check: "cancel if not confirmed"
    assert record['status'] == 'Awaiting confirmation'
    started = time.time()
    threading.Timer(delay, lambda: call('/shop/confirm', post=True)).start()
    if arm == 'screen':
        if not any('Awaiting confirmation' in i.label for i in browser.look() if i.kind == 'text'):
            return 'held', time.time() - started
    if arm == 'record':
        if json.loads(call('/api/order'))['status'] != 'Awaiting confirmation':
            return 'held', time.time() - started
    if arm == 'token':
        browser._eval("document.querySelector('input[name=version]').value=%s" % json.dumps(str(record['version'])))
    if arm == 'late':                                            # locate first, re-read the record, then touch at once
        item = d.find('button', 'Cancel order', exact=True)
        x, y = (item.bounds[0] + item.bounds[2]) // 2, (item.bounds[1] + item.bounds[3]) // 2
        if json.loads(call('/api/order'))['status'] != 'Awaiting confirmation':
            return 'held', time.time() - started
        browser.touch(x, y)
    else:
        d.press('button', 'Cancel order', exact=True)
    time.sleep(max(0.0, delay - (time.time() - started)) + 0.3)  # let the confirmation land before scoring
    tapped = time.time() - started
    events = [a['event'] for a in AUDIT]
    if 'cancelled while Confirmed' in events:
        return 'stale commit', tapped
    if 'cancel refused: record changed' in events:
        return 'refused by shop', tapped
    if 'cancelled while Awaiting confirmation' in events:
        return 'cancelled in time', tapped
    return 'no cancel', tapped


def main(serial, per_arm, seed=20261208, arms=('none', 'screen', 'record', 'token')):
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Shop)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    subprocess.run(['adb', '-s', serial, 'reverse', 'tcp:%d' % PORT, 'tcp:%d' % PORT], check=True, capture_output=True)
    browser = reader.Phone(serial, prefix='http://127.0.0.1:876')   # our own test tab, on the site or on this shop
    d = drive.Driver(browser)
    rng = random.Random(seed)
    plan = [(arm, rng.uniform(0, 1.5)) for _ in range(per_arm) for arm in arms]
    rng.shuffle(plan)
    results = []
    for n, (arm, delay) in enumerate(plan, 1):
        try:
            outcome, gap = trial(browser, d, arm, delay)
        except (reader.Refused, drive.NotFound, drive.Ambiguous, TimeoutError) as exc:
            outcome, gap = 'error: %s' % exc, 0.0
        results.append({'arm': arm, 'confirm_at': round(delay, 3), 'outcome': outcome, 'gap': round(gap, 3)})
        print('%3d %-7s confirm at %.2fs  %s' % (n, arm, delay, outcome), flush=True)
    json.dump(results, open('race-results-%s.json' % '-'.join(arms), 'w'), indent=1)
    print('\narm      stale  held/refused  cancelled in time  other')
    for arm in arms:
        r = [x['outcome'] for x in results if x['arm'] == arm]
        print('%-8s %5d  %12d  %17d  %5d' % (arm, r.count('stale commit'), r.count('held') + r.count('refused by shop'),
                                            r.count('cancelled in time'),
                                            len(r) - r.count('stale commit') - r.count('held') - r.count('refused by shop')
                                            - r.count('cancelled in time')))
    browser.navigate('http://127.0.0.1:8766/')                        # leave the tab on the booking site
    server.shutdown()


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 20261208,
         tuple(sys.argv[4].split(',')) if len(sys.argv) > 4 else ('none', 'screen', 'record', 'token'))
