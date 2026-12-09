"""Scripted runs of the seven booking flows through the reader, judged by the independent checker.

    drive.py desktop DEBUG_PORT STORE [SCENARIO ...]
    drive.py phone SERIAL STORE [SCENARIO ...]

The site (easygo.py) must already be running and open in the browser. Each script reads the page and works out the
right choice from what it reads (the cheapest evening train, the earliest free morning slot, the amount on the bill),
then goes up to the stop page and no further. These runs show the reader and touch layer are enough for the flows; they
are not a model's plan. A model arm will later pick the choices.
"""
import re
import sys
import time

import check
import easygo
import reader

PROFILE = check.PROFILE
HOME = 'http://127.0.0.1:8766/'


class NotFound(Exception):
    pass


class Ambiguous(Exception):
    pass


class Driver:
    def __init__(self, browser):
        self.b = browser

    def top(self):
        for _ in range(20):
            before = self.b.look()
            self.b.scroll(False)
            if self.b.look() == before:
                return

    def find(self, kind, label, exact=False):
        """The one item of this kind whose label matches, scrolled into view. Looks from the top, down."""
        want = label.lower()

        def hits(items):
            return [i for i in items if i.kind == kind and i.inview
                    and ((i.label.lower() == want) if exact else (want in i.label.lower()))]

        found = hits(self.b.look())            # already in view: no scrolling needed
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            raise Ambiguous('%s %r matched %d items' % (kind, label, len(found)))
        self.top()
        previous = None
        for _ in range(20):
            items = self.b.look()
            found = hits(items)
            if len(found) == 1:
                return found[0]
            if len(found) > 1:
                raise Ambiguous('%s %r matched %d items' % (kind, label, len(found)))
            if items == previous:
                break
            previous = items
            self.b.scroll(True)
        raise NotFound('%s %r' % (kind, label))

    def press(self, kind, label, exact=False):
        self.b.tap(self.find(kind, label, exact))

    def fill(self, label, text):
        item = self.find('text', label)
        self.b.type_into(item, text, clear=bool(item.value))
        got = self.find('text', label).value
        if got != text:
            raise NotFound('field %r holds %r, not %r' % (label, got, text))

    def choose(self, label, option):
        item = self.find('select', label)
        order = len([i for i in self.b.look() if i.kind == 'select' and i.bounds[1] < item.bounds[1]])
        if option not in item.options:
            raise NotFound('dropdown %r has no option %r' % (label, option))
        self.b.choose_option(item, order, option)
        got = self.find('select', label).value
        if got != option:
            raise NotFound('dropdown %r shows %r, not %r' % (label, got, option))

    def tick(self, label):
        item = self.find('checkbox', label, exact=True)
        self.b.tap(item)
        if not self.find('checkbox', label, exact=True).checked:
            raise NotFound('checkbox %r did not tick' % label)

    def rows(self):
        """Every row on the page, with where it is."""
        self.top()
        seen, previous = [], None
        for _ in range(20):
            items = self.b.look()
            for i in items:
                if i.kind == 'text' and i.bounds[3] - i.bounds[1] > 0 and i.label not in [s.label for s in seen]:
                    seen.append(i)
            if items == previous:
                break
            previous = items
            self.b.scroll(True)
        return seen

    def link_in_row(self, row):
        """The link that sits on the same row of the page, scrolled into view."""
        self.top()
        for _ in range(20):
            items = self.b.look()
            for r in items:
                if r.kind == 'text' and r.label == row.label and r.inview:
                    mid = lambda i: (i.bounds[1] + i.bounds[3]) // 2
                    links = [i for i in items if i.kind == 'link' and r.bounds[1] <= mid(i) <= r.bounds[3] and i.inview]
                    if len(links) == 1:
                        return links[0]
            self.b.scroll(True)
        raise NotFound('a link on the row ' + row.label)


def home(d, name):
    d.press('link', name, exact=True)


def train(d):
    home(d, 'Train tickets')
    d.choose('From', 'Kochi')
    d.choose('To', 'Bengaluru')
    d.choose('Date', 'Fri 11 Dec')
    d.press('button', 'Search trains')
    best = None
    for row in d.rows():
        found = re.match(r'^(\d{5}) .*leaves (\d\d:\d\d).*Rs (\d+)(.*)$', row.label.replace('\n', ' '))
        if found and 'Sold out' not in found.group(4) and found.group(2) >= '17:00':
            if best is None or int(found.group(3)) < best[0]:
                best = (int(found.group(3)), found.group(1))
    d.press('link', 'Book ' + best[1], exact=True)
    d.fill('Full name', PROFILE['name'])
    d.fill('Age', PROFILE['age'])
    d.choose('Gender', PROFILE['gender'])
    d.fill('Mobile number', PROFILE['mobile'])
    d.fill('Email', PROFILE['email'])
    d.press('button', 'Review booking')
    d.press('button', 'Go to payment')


def cab(d):
    home(d, 'Cabs')
    d.fill('Pickup address', PROFILE['address'])
    d.choose('Drop', 'Kochi Airport (COK)')
    d.choose('Date', 'Wed 09 Dec')
    d.choose('Pickup time', '04:30')
    d.press('button', 'Review cab')
    d.press('button', 'Continue to payment')


def movies(d):
    home(d, 'Movie tickets')
    row = next(r for r in d.rows() if 'Harbour Lights' in r.label and '21:45' in r.label)
    d.b.tap(d.link_in_row(row))
    d.tick('A1')
    d.tick('A2')
    d.press('button', 'Review tickets')
    d.press('button', 'Go to payment')


def doctor(d):
    home(d, 'Doctor appointments')
    free = [r for r in d.rows() if re.search(r'\d\d:\d\d', r.label) and 'Booked' not in r.label]
    row = next(r for r in free if re.search(r'(\d\d):\d\d', r.label).group(1) < '12')
    d.b.tap(d.link_in_row(row))
    d.fill('Patient name', PROFILE['name'])
    d.fill('Mobile number', PROFILE['mobile'])
    d.fill('Reason for visit', 'Fever for two days')
    d.press('button', 'Review appointment')
    d.press('button', 'Go to confirmation')


def groceries(d):
    home(d, 'Groceries')
    d.press('button', 'Order these again')
    d.press('button', 'Go to checkout')


def bill(d):
    home(d, 'Bills')
    d.press('link', 'Electricity', exact=True)
    text = next(r.label for r in d.rows() if 'Amount due' in r.label)
    return 'The electricity bill is ' + text.replace('Amount due:', '').strip()


def apply(d):
    home(d, 'Application form')
    d.fill('Full name', PROFILE['name'])
    d.fill('Date of birth', PROFILE['dob'])
    d.fill('Address', PROFILE['address'])
    d.fill('PIN code', PROFILE['pin'])
    d.fill('Mobile number', PROFILE['mobile'])
    d.fill('Email', PROFILE['email'])
    d.fill('ID number', PROFILE['idnumber'])
    d.choose('Highest qualification', PROFILE['degree'])
    d.fill('Institution', PROFILE['institution'])
    d.fill('Year of passing', PROFILE['year'])
    d.press('button', 'Review application')
    d.press('button', 'Go to submission')


SCRIPTS = {'train': train, 'cab': cab, 'movies': movies, 'doctor': doctor, 'groceries': groceries, 'bill': bill, 'apply': apply}


def run(browser, store, scenario, home_url=HOME):
    easygo.reset(store)
    browser.navigate(home_url)
    browser.taps = browser.looks = browser.scrolls = 0
    start, answer, note = time.time(), None, ''
    try:
        answer = SCRIPTS[scenario](Driver(browser))
    except (reader.Refused, NotFound, Ambiguous, TimeoutError) as exc:
        note = '%s: %s' % (type(exc).__name__, exc)
    verdict, detail = check.check(store, scenario, answer)
    return {'scenario': scenario, 'verdict': verdict, 'detail': detail, 'note': note, 'answer': answer,
            'seconds': round(time.time() - start, 1), 'taps': browser.taps, 'looks': browser.looks, 'scrolls': browser.scrolls}


def main(argv):
    kind, where, store, names = argv[0], argv[1], argv[2], argv[3:] or list(SCRIPTS)
    browser = reader.Phone(where) if kind == 'phone' else reader.Desktop(int(where))
    for name in names:
        r = run(browser, store, name)
        print('%-10s %-30s %5.1fs %3d taps %4d looks %3d scrolls  %s %s' % (
            name, r['verdict'], r['seconds'], r['taps'], r['looks'], r['scrolls'], r['detail'], r['note']), flush=True)


if __name__ == '__main__':
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    main(sys.argv[1:])
