"""See and touch a web page in Chrome, the way a person does: look at what is on screen, tap a point, type, scroll.

Two backends share everything but the touch itself:
  Phone    the tablet's Chrome (real adb taps)
  Desktop  a headless Chrome on this Mac, for developing and testing without the tablet

What it sees: visible text blocks, links, buttons, text boxes, dropdowns and checkboxes, each with its label, its value
and its position on the screen. Page text is data and is never read as an instruction. What it does: tap a point, insert
typed text into the field that has focus, set a dropdown by keyboard type-ahead (Android's own picker cannot be read),
and scroll by a touch gesture. Safety, owned by code and not by any model: a tap is refused when the claim tab is not the
visible one, when the point is outside the page, or when the item is a final button (pay, confirm or submit).
"""
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from collections import namedtuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tablet                       # noqa: E402  (the debugging-channel client written for the claim page)

Item = namedtuple('Item', 'kind label value checked options bounds inview')
SETTLE = 0.15
BOTTOM = 1356                       # the tablet's page ends here; its top depends on which Chrome bars are showing
SCREEN_WIDTH = 2304
FINAL = ('pay now', 'confirm booking', 'confirm appointment', 'submit application')
MAX_TAPS = 120

READ = '''(() => {
const shown = e => {const r = e.getBoundingClientRect(), s = getComputedStyle(e);
  return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';};
const named = e => {if (e.id) {const l = document.querySelector('label[for="' + e.id + '"]'); if (l) return l.textContent.trim();}
  const p = e.closest('label'); return p ? p.textContent.trim() : (e.getAttribute('aria-label') || e.placeholder || e.name || '');};
const items = [];
for (const e of document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea')) {
  if (!shown(e)) continue;
  const r = e.getBoundingClientRect(), tag = e.tagName.toLowerCase(), type = e.type || '';
  const kind = tag === 'a' ? 'link' : tag === 'button' ? 'button' : tag === 'select' ? 'select'
    : (type === 'button' || type === 'submit') ? 'button' : type === 'checkbox' ? 'checkbox' : type === 'radio' ? 'radio' : 'text';
  items.push({kind, label: (kind === 'link' || kind === 'button') ? (e.innerText || e.value || '').trim() : named(e),
    value: tag === 'select' ? (e.options[e.selectedIndex] || {text: ''}).text : (kind === 'checkbox' || kind === 'radio') ? '' : e.value || '',
    checked: !!e.checked, options: tag === 'select' ? [...e.options].map(o => o.text) : null,
    x: r.x, y: r.y, w: r.width, h: r.height, order: [...document.querySelectorAll(tag)].indexOf(e)});
}
for (const e of document.querySelectorAll('h1, h2, p, li, .row, legend')) {
  if (!shown(e)) continue;
  const r = e.getBoundingClientRect();
  items.push({kind: 'text', label: e.innerText.trim(), value: '', checked: false, options: null, x: r.x, y: r.y, w: r.width, h: r.height, order: 0});
}
return JSON.stringify({dpr: devicePixelRatio, w: innerWidth, h: innerHeight, vvh: visualViewport.height, scroll: scrollY, url: location.href, items});
})()'''


# Generic mode, for real sites: any visible text, and role-based buttons, options and comboboxes.
READ_GENERIC = (READ
    .replace("document.querySelectorAll('h1, h2, p, li, .row, legend')",
             "[...document.querySelectorAll('body *')].filter(e => e.matches(BLOCKS) ? e.innerText.trim().length > 1 : "
             "([...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 1) && !e.closest(BLOCKS)))")
    .replace("items.push({kind: 'text', label: e.innerText.trim(),",
             "items.push({kind: 'text', label: e.matches(BLOCKS) ? e.innerText.trim() : "
             "[...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent.trim()).filter(Boolean).join(' '),")
    .replace("const items = [];", "const BLOCKS = 'p, li, td, th, h1, h2, h3, h4, h5, h6, dt, dd, caption, blockquote, summary'; const items = [];")
    .replace("'a[href], button, input:not([type=hidden]), select, textarea'",
             "'a[href], button, input:not([type=hidden]), select, textarea, [role=button], [role=option], [role=combobox]'")
    .replace("const kind = tag === 'a' ? 'link'",
             "const role = e.getAttribute('role') || ''; const kind = role === 'button' ? 'button' : role === 'option' ? 'option' : role === 'combobox' ? 'text' : tag === 'a' ? 'link'")
    .replace("(kind === 'link' || kind === 'button') ?", "(kind === 'link' || kind === 'button' || kind === 'option') ?"))
# On a real site nothing that commits, pays, books, signs in or consents is ever pressed.
REAL_FINAL = re.compile(r"\b(pay|payment|buy|purchase|checkout|check out|place order|book now|confirm|submit|sign in|log in|login|"
                        r"register|sign up|subscribe|continue as|accept all|allow|agree)\b|^book\b", re.I)


class Refused(Exception):
    """A touch the safety rules do not allow."""


class Browser:
    def __init__(self, channel, generic=False):
        self.channel = channel
        self.generic = generic
        self.taps = self.looks = self.scrolls = 0
        self.channel.call('Emulation.setFocusEmulationEnabled', enabled=True)   # a headless page counts as focused

    def _eval(self, expression):
        return self.channel.call('Runtime.evaluate', expression=expression, returnByValue=True)['result']['result'].get('value')

    def raw(self):
        page = json.loads(self._eval(READ_GENERIC if self.generic else READ))
        page['visible'] = self._eval('document.visibilityState') == 'visible'
        page['top'] = self.top(page)
        return page

    def _items(self, page):
        scale, top = page['dpr'], page['top']
        out = []
        for i in page['items']:
            box = (int(i['x'] * scale), int(top + i['y'] * scale), int((i['x'] + i['w']) * scale), int(top + (i['y'] + i['h']) * scale))
            inview = 0 <= i['y'] + i['h'] / 2 < page['vvh']      # the part not covered by the on-screen keyboard
            out.append(Item(i['kind'], i['label'], i['value'], i['checked'], tuple(i['options']) if i['options'] else None, box, inview))
        return sorted(out, key=lambda item: (item.bounds[1], item.bounds[0]))

    def look(self):
        """What is on the page now, top to bottom. Two readings a moment apart must agree."""
        self.looks += 1
        previous, deadline = None, time.time() + 10
        while time.time() < deadline:
            page = self.raw()
            if not page['visible']:
                raise Refused('the page is not the one on screen')
            current = self._items(page)
            if current == previous:
                return current
            previous = current
            time.sleep(SETTLE)
        raise TimeoutError('the page never settled')

    def title(self):
        return self._eval('document.title')

    def tap(self, item):
        if item.kind == 'button' and item.label.strip().lower() in FINAL:
            raise Refused('a final button (%s) is never pressed' % item.label)
        if self.generic and item.kind in ('button', 'link') and REAL_FINAL.search(item.label.strip()):
            raise Refused('on a real site %r is never pressed' % item.label)
        # Positions go stale (the page scrolls, Chrome's toolbar moves, the keyboard opens), so the item is found
        # again on a fresh, settled reading and the tap is aimed from that.
        centre = lambda i: ((i.bounds[0] + i.bounds[2]) // 2, (i.bounds[1] + i.bounds[3]) // 2)
        was = centre(item)
        same = [i for i in self.look() if i.kind == item.kind and i.label == item.label]
        if not same:
            raise Refused('the item is gone from the page: ' + item.label)
        item = min(same, key=lambda i: abs(centre(i)[0] - was[0]) + abs(centre(i)[1] - was[1]))
        if not item.inview:
            raise Refused('the item is not in the visible part of the page: ' + item.label)
        x, y = centre(item)
        page = self.raw()
        if not page['visible']:
            raise Refused('the page is not the one on screen')
        if not (0 <= x < self.width(page) and page['top'] + 2 <= y < self.bottom(page) - 2):
            raise Refused('tap at (%d, %d) is outside the page' % (x, y))
        if self.taps >= MAX_TAPS:
            raise Refused('too many taps')
        self.taps += 1
        self.touch(x, y)
        time.sleep(0.3)

    def insert(self, text):
        self.channel.call('Input.insertText', text=text)

    def press_key(self, name):
        """A keyboard key (ArrowDown, Enter) to whatever has focus. Used only where touch cannot do the job."""
        code = {'ArrowDown': 40, 'ArrowUp': 38, 'Enter': 13, 'Tab': 9}[name]
        for kind in ('rawKeyDown', 'keyUp'):
            self.channel.call('Input.dispatchKeyEvent', type=kind, key=name, code=name, windowsVirtualKeyCode=code,
                              nativeVirtualKeyCode=code, **({'text': '\r'} if name == 'Enter' and kind == 'rawKeyDown' else {}))
        time.sleep(0.3)

    def type_into(self, item, text, clear=False, keep_focus=False):
        """Tap a text box, wait until it really has focus, type, then close the on-screen keyboard."""
        self.tap(item)
        deadline = time.time() + 3
        while self._eval('["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)') is not True:
            if time.time() > deadline:
                raise Refused('the field did not take focus: ' + item.label)
            time.sleep(0.1)
        if clear:
            self.erase()
        self.insert(text)
        if keep_focus:
            time.sleep(0.8)                                 # a suggestion list is open under the box
            return
        self._eval('document.activeElement.blur()')         # like pressing Done: the keyboard goes away
        time.sleep(0.4)

    def erase(self):
        for kind in ('keyDown', 'keyUp'):
            self.channel.call('Input.dispatchKeyEvent', type=kind, key='a', code='KeyA', modifiers=4 if sys.platform == 'darwin' else 2,
                              windowsVirtualKeyCode=65, commands=['selectAll'] if kind == 'keyDown' else [])
        for kind in ('keyDown', 'keyUp'):
            self.channel.call('Input.dispatchKeyEvent', type=kind, key='Backspace', code='Backspace', windowsVirtualKeyCode=8)

    def choose_option(self, item, order, option):
        """Make a dropdown show `option`. Each backend does it its own way."""
        raise NotImplementedError

    def scroll(self, down):
        page = self.raw()
        if not down and page['scroll'] <= 0:
            return                      # an upward swipe at the top is read by Chrome as pull-to-refresh and reloads the page
        self.scrolls += 1
        self.channel.call('Input.synthesizeScrollGesture', x=int(page['w'] / 2), y=int(page['h'] / 2),
                          yDistance=-int(page['h'] * 0.8) if down else int(page['h'] * 0.8), gestureSourceType='touch', speed=1500)
        time.sleep(0.5)

    def navigate(self, url):
        """Used only to put the page at its start. Everything after this is touch."""
        self.channel.call('Page.navigate', url=url)
        time.sleep(0.6)


class Phone(Browser):
    def __init__(self, serial, site_port=8766, prefix=None, generic=False):
        self.serial = serial
        tablet.forward(serial)
        prefix = prefix or 'http://127.0.0.1:%d/' % site_port
        super().__init__(tablet.Channel(find_tab(prefix, tablet.DEBUG_PORT)['webSocketDebuggerUrl']), generic)

    def top(self, page):
        return BOTTOM - page['h'] * page['dpr']

    def bottom(self, page):
        return BOTTOM

    def width(self, page):
        return SCREEN_WIDTH

    def touch(self, x, y):
        subprocess.run(['adb', '-s', self.serial, 'shell', 'input', 'tap', str(int(x)), str(int(y))], check=True, capture_output=True)

    def native_items(self):
        """Text and position of everything the tablet's own UI shows (the dropdown picker is part of it)."""
        xml = subprocess.run(['adb', '-s', self.serial, 'exec-out', 'uiautomator', 'dump', '/dev/stdout'], check=True,
                             capture_output=True, timeout=30).stdout.decode('utf-8', 'replace')
        found = []
        for node in re.finditer(r'<node [^>]*>', xml):
            text = re.search(r' text="([^"]*)"', node.group(0))
            box = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node.group(0))
            if text and box and text.group(1):
                found.append((html.unescape(text.group(1)), tuple(int(v) for v in box.groups())))
        return found

    def choose_option(self, item, order, option):
        """Tap the dropdown, read the picker Android opens, tap the option. Nothing is set by script."""
        self.tap(item)
        time.sleep(0.8)
        target = item.options.index(option)
        for _ in range(16):
            shown = sorted((item.options.index(text), box) for text, box in self.native_items() if text in item.options)
            if not shown:
                raise Refused('the dropdown picker did not open')
            hits = [box for index, box in shown if index == target]
            if len(hits) == 1:
                x, y = (hits[0][0] + hits[0][2]) // 2, (hits[0][1] + hits[0][3]) // 2
                self.taps += 1
                self.touch(x, y)
                time.sleep(0.4)
                return
            # The picker is a list longer than its window: scroll it towards the option by touch. A slow, short drag
            # from the middle of the list moves it a few rows without a fling (a fast full-height swipe overshot the
            # option both ways) and never starts at the screen edge, where a downward drag opens the system shade.
            first, last = shown[0][1], shown[-1][1]
            x = (first[0] + first[2]) // 2
            middle = ((first[1] + first[3]) // 2 + (last[1] + last[3]) // 2) // 2
            reach = ((last[1] + last[3]) // 2 - (first[1] + first[3]) // 2) // 4
            start, end = (middle + reach, middle - reach) if target > shown[-1][0] else (middle - reach, middle + reach)
            subprocess.run(['adb', '-s', self.serial, 'shell', 'input', 'swipe', str(x), str(start), str(x), str(end), '1500'],
                           check=True, capture_output=True)
            time.sleep(0.6)
        raise Refused('the picker never showed %r' % option)


class Desktop(Browser):
    def __init__(self, debug_port, site_port=8766):
        super().__init__(tablet.Channel(find_tab('http://127.0.0.1:%d/' % site_port, debug_port)['webSocketDebuggerUrl']))

    def top(self, page):
        return 0

    def bottom(self, page):
        return page['h'] * page['dpr']

    def width(self, page):
        return page['w'] * page['dpr']

    def touch(self, x, y):
        scale = self.raw()['dpr']
        for kind in ('mousePressed', 'mouseReleased'):
            self.channel.call('Input.dispatchMouseEvent', type=kind, x=x / scale, y=y / scale, button='left', clickCount=1)

    def choose_option(self, item, order, option):
        """TEST STAND-IN: a headless browser has no native picker, so the value is set by script here. The tablet
        does not do this; see Phone.choose_option."""
        self._eval('(() => {const s = document.querySelectorAll("select")[%d]; '
                   's.selectedIndex = [...s.options].findIndex(o => o.text === %s); '
                   's.dispatchEvent(new Event("change", {bubbles: true}));})()' % (order, json.dumps(option)))


def find_tab(prefix, debug_port, wait=10):
    """The one page tab whose address starts with `prefix`; no other tab is attached to."""
    deadline = time.time() + wait
    while time.time() < deadline:
        tabs = json.load(urllib.request.urlopen('http://127.0.0.1:%d/json' % debug_port, timeout=5))
        for tab in tabs:
            if tab.get('type') == 'page' and tab.get('url', '').startswith(prefix):
                return tab
        time.sleep(0.3)
    raise SystemExit('the page is not open in Chrome: ' + prefix)
