"""iphone_walk.py <udid>: walks Agenity's page in Safari on an iPhone (simulator) as a person does: taps by place, types on the keyboard on the screen.
Every tap says whether its goal was in sight. Pictures and texts go to out/."""
import json, os, re, subprocess, sys, time, traceback, urllib.error, urllib.request
UD = sys.argv[1]; A = 'http://127.0.0.1:4723'; os.makedirs('out', exist_ok=True); n = 0; faults = []


def call(way, path, body=None, wait=240):
    r = urllib.request.Request(A + path, method=way, data=None if body is None else json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=wait) as x: return json.loads(x.read())['value']
    except urllib.error.HTTPError as e: raise RuntimeError(e.read().decode()[:500]) from None


sid = call('POST', '/session', {'capabilities': {'alwaysMatch': {'platformName': 'iOS', 'appium:automationName': 'XCUITest', 'appium:udid': UD, 'appium:bundleId': 'com.apple.mobilesafari', 'appium:noReset': True,
    'appium:connectHardwareKeyboard': False, 'appium:forceSimulatorSoftwareKeyboardPresence': True, 'appium:wdaLaunchTimeout': 420000, 'appium:wdaConnectionTimeout': 420000, 'appium:newCommandTimeout': 600}}}, 900)['sessionId']
S = '/session/' + sid
size = call('GET', S + '/window/rect'); W, H = size['width'], size['height']; print('screen', W, H)


def find(pred):
    out = []
    for e in call('POST', S + '/elements', {'using': '-ios predicate string', 'value': pred}):
        i = list(e.values())[0]
        try: out.append((call('GET', f'{S}/element/{i}/rect'), call('GET', f'{S}/element/{i}/name') if False else i))
        except RuntimeError: pass
    return out


def keyboard():
    k = find("type == 'XCUIElementTypeKeyboard'"); return k[0][0]['y'] if k else H


def bars():
    """what Safari itself covers: everything below its toolbar's top, when that stands at the bottom"""
    t = [r['y'] for r, _ in find("type == 'XCUIElementTypeToolbar' OR name == 'BottomBrowserToolbar'") if r['y'] > H / 2 and r['height'] > 0]
    return min(t + [H])


def at(x, y): call('POST', S + '/execute/sync', {'script': 'mobile: tap', 'args': [{'x': x, 'y': y}]})


def swipe(up=True):
    a, b = (H * .6, H * .35) if up else (H * .35, H * .6)
    call('POST', S + '/execute/sync', {'script': 'mobile: dragFromToForDuration', 'args': [{'duration': .1, 'fromX': W / 2, 'fromY': a, 'toX': W / 2, 'toY': b}]}); time.sleep(1)


def sight(pred, what):
    end = time.time() + 25; e = []
    while not e and time.time() < end: e = [x for x in find(pred) if x[0]['width'] > 0]; time.sleep(.5)
    if not e: raise RuntimeError(f'nothing on the page: {what}')
    floor = min(keyboard(), bars()); r = e[-1][0] if what.startswith('last ') else e[0][0]; y = r['y'] + r['height'] / 2; ok = 40 < y < floor and 0 <= r['x'] + r['width'] / 2 <= W
    print(f"   {'in sight' if ok else 'NOT IN SIGHT'}: {what} at {r} (free down to {floor:.0f})")
    if not ok: faults.append(what)
    return r, y, ok


def tap(pred, what):
    for t in range(6):
        r, y, ok = sight(pred, what)
        if ok: break
        swipe(y > H / 2)
    at(r['x'] + r['width'] / 2, y); time.sleep(1.2)


def text(t, kinds=''): return f"(label == '{t}' OR name == '{t}' OR label BEGINSWITH '{t}')" + (f" AND type IN {{{kinds}}}" if kinds else '')


BUTTON = "'XCUIElementTypeButton','XCUIElementTypeLink','XCUIElementTypeStaticText','XCUIElementTypeOther','XCUIElementTypeRadioButton'"


def keys(word):
    said = ''
    for c in word:
        name = {' ': 'space', '\n': 'return'}.get(c, c)
        k = find(f"type IN {{'XCUIElementTypeKey','XCUIElementTypeButton'}} AND (name ==[c] '{name}' OR label ==[c] '{name}') AND visible == 1") or (find("type == 'XCUIElementTypeButton' AND (name ==[c] 'go' OR name == 'Return')") if c == '\n' else [])
        if not k: raise RuntimeError(f'no key {c!r}')
        said += call('GET', f'{S}/element/{k[-1][1]}/attribute/label') or '?'; r = k[-1][0]; at(r['x'] + r['width'] / 2, r['y'] + r['height'] / 2)
    print('   typed on the keyboard:', said); time.sleep(.8)


def look(name):
    global n; n += 1; p = f'out/{n:02d}-{name}'
    subprocess.run(['xcrun', 'simctl', 'io', UD, 'screenshot', '--type=jpeg', p + '.jpg'], capture_output=True)
    src = call('GET', S + '/source'); open(p + '.xml', 'w').write(src)
    seen = []
    for m in re.finditer(r'<XCUIElementType(StaticText|Button|TextField|TextView|Link|Image|Other) ([^>]*)', src):
        g = dict(re.findall(r'(\w+)="([^"]*)"', m[2])); t = (g.get('label') or '') + (' = ' + g['value'] if g.get('value') and g.get('value') != g.get('label') else '')
        if t and m[1] != 'Other' and int(g.get('y', 0)) < H and (not seen or seen[-1][1] != t): seen.append((m[1], t, g.get('x'), g.get('y')))
    print(f'== {n:02d} {name} | keyboard from {keyboard():.0f} of {H}'); print('\n'.join(f'     {k:10} {x:>4},{y:<4} {t[:110]}' for k, t, x, y in seen[:60]))


def step(name, *do):
    print('##', name, flush=True)
    try:
        for d in do: d()
    except Exception as e: faults.append(f'{name}: {e}'); print('!!', name, str(e)[:400]); look('fault'); return False
    look(name); return True


subprocess.run(['xcrun', 'simctl', 'openurl', UD, 'http://127.0.0.1:8080/'], check=True); time.sleep(8)
nxt = lambda: tap(text('Next', "'XCUIElementTypeButton'"), 'Next')
try:
    step('first-page')
    step('wizard', lambda: tap(text('Start agents', "'XCUIElementTypeButton'"), 'Start agents'))
    step('solo', lambda: tap(text('Solo'), 'the card Solo'), nxt)
    step('built-in', lambda: tap(text('Built-in'), 'the card Built-in'))
    step('name', lambda: tap("type == 'XCUIElementTypeTextField' AND NOT (name CONTAINS 'Address' OR name CONTAINS 'URL')", 'the field for the name'), lambda: keys('First'))
    step('skills', nxt)
    step('types', nxt)
    step('accounts', nxt)
    step('connect', lambda: tap("label CONTAINS 'Connect Claude account'", '+ Connect Claude account'), lambda: time.sleep(9))
    step('link', lambda: sight("type == 'XCUIElementTypeLink' AND (label CONTAINS 'claude' OR label CONTAINS 'link' OR label CONTAINS 'Open')", 'the link to Claude'))
    step('code', lambda: tap("type == 'XCUIElementTypeTextField' AND NOT (name CONTAINS 'Address' OR name CONTAINS 'URL')", 'last field for the code'), lambda: keys('abc'))
    step('save', lambda: sight(text('Save + Connect'), 'Save + Connect'))
    step('cancel', lambda: tap("type == 'XCUIElementTypeButton' AND label ==[c] 'cancel'", 'Cancel'))
    step('launch-step', nxt)
    step('launch', lambda: tap("type == 'XCUIElementTypeButton' AND label CONTAINS 'Launch'", 'Launch'), lambda: time.sleep(8))
    step('agent')
    step('type', lambda: at(W / 2, H * .45), lambda: time.sleep(1.5), lambda: keys('hello\n'))
    step('answer', lambda: time.sleep(2))
    step('keyboard-away', lambda: tap("type == 'XCUIElementTypeButton' AND (label == 'Done' OR name == 'Done' OR label == 'selected')", 'Done of the keyboard'))
    for t in ('Talk', 'Changes'): step(t.lower(), lambda: tap(text(t), 'the tab ' + t))
except Exception: traceback.print_exc()
print('\nFAULTS', len(faults)); print('\n'.join('  - ' + f[:300] for f in faults))
