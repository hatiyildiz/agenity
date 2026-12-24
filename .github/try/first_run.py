"""What does claude-code ask an agent at its start, who answers, and does the model hear the agent? Real programs, a stand-in for the model, a made-up sign-in.

  first_run.py podman|bare  nobody|person  [old-image|old-daemon]

podman: the agents run in containers.  bare: beside the daemon.
person: the person who runs the daemon has a ~/.claude.json (bare: and has accepted the mode without permissions).  nobody: not so.
The daemon was started on a text console, in an editor's terminal and in GNU screen (nobody), or claude-code takes 14 s until it prints anything (person, bare).
old-image, old-daemon: the other half is new. Then the facts that need both are printed and not judged.
A line RESULT for each fact; exit 1 when one is not as it must be."""
import os, sys
WAY, PERSON, HALF = sys.argv[1], sys.argv[2] == 'person', (sys.argv[3:] or [''])[0]
sys.argv = ['first_run.py', WAY]
src = open(os.path.dirname(os.path.abspath(__file__)) + '/come_back.py').read()
exec(src[:src.index('def they_come_back')])
MINE = {'hasCompletedOnboarding': True, 'theme': 'light', 'mcpServers': {'of-the-person': {'command': '/bin/cat'}}, 'projects': {'/secret': {'hasTrustDialogAccepted': True}}}


if not PERSON: os.environ.update(TERM='linux', TERM_PROGRAM='vscode', TERM_PROGRAM_VERSION='1.106.0', STY='1.pts-0.here')
elif WAY == 'bare':
    import shutil
    write(TOP + '/slow/claude', f'#!/bin/sh\nsleep 14\nexec {shutil.which("claude")} "$@"\n'); os.chmod(TOP + '/slow/claude', 0o755); os.environ['PATH'] = TOP + '/slow:' + os.environ['PATH']


def machine():
    """a new machine and its folder; what its person has of claude-code"""
    global D
    D = Machine()
    real = os.path.expanduser('~/.claude.json')
    if WAY == 'podman':
        if PERSON: write(real, MINE)
        else: assert not os.path.exists(real), 'this machine has settings of claude-code'
    else: write(D.vol + '/home/.claude.json', {**MINE, 'bypassPermissionsModeAccepted': True} if PERSON else {'hasCompletedOnboarding': True})


def new(name): return next((b for b in re.findall(r'^\S*?(chepherd-agent-\S*-' + name + r')$', sh('podman', 'ps', '--format', '{{.Names}}'), re.M)), None)
def inside(name, *c):
    """runs c where the agent is, as the agent"""
    if WAY == 'podman': return sh('podman', 'exec', '-w', D.folder, new(name), *c, must=False)
    r = subprocess.run(c, capture_output=True, text=True, cwd=D.folder, env={**os.environ, 'HOME': D.vol + '/home'}); return r.stdout + r.stderr
def settings(name): return json.loads(inside(name, 'cat', '/home/agent/.claude.json' if WAY == 'podman' else D.vol + '/home/.claude.json'))
def said(since=0): return [l.split('] ', 1)[-1][:330] for l in D.log()[since:].split('\n') if 'first-questions]' in l or 'auto-dismiss]' in l]


def works(what, name, word, since, judge=True):
    """the agent takes messages, nobody had to answer, and the model hears it"""
    t = time.time(); there = wait(40, lambda: 'bypass permissions on' in screen(name) or not (agents().get(name) or {}).get('live'), .5); took = round(time.time() - t, 1)
    try: r = types(name, f'the word is {word}', 30)
    except Exception as e: r = None; print(name, type(e).__name__, e)
    lines = said(since); answers = [l for l in lines if 'answered' in l or 'matched' in l or 'sent' in l]
    out(what, bool(r) if judge else None, f'{"the model hears it" if r else "the model does NOT hear it"}; {show(agents().get(name))} {took} s after I looked; answered: {answers or "nothing"}' + ('' if r else '; screen: ' + screen(name)))
    if WAY == 'podman' and not HALF: out(what + ': claude-code asked nothing', not answers and not any('open the terminal' in l for l in lines), lines)
    return r


def first_start_and_a_second_one():
    t = len(D.log()); start('ann'); start('bob')
    for n, w in (('ann', 'walnut'), ('bob', 'hazel')): works('the first start of ' + n, n, w, t, HALF != 'old-daemon')
    if HALF == 'old-daemon': return
    s = settings('ann'); out('its settings', None, {k: s.get(k) for k in ('hasCompletedOnboarding', 'bypassPermissionsModeAccepted', 'theme', 'mcpServers')} | {'trusts': [k for k, v in s.get('projects', {}).items() if v.get('hasTrustDialogAccepted')]})
    if WAY == 'podman':
        out('it trusts its own folder and no other', [k for k, v in s['projects'].items() if v.get('hasTrustDialogAccepted')] == [D.folder], D.folder)
        out('it has the theme of the person, and not the tool servers', s.get('theme') == ('light' if PERSON else None) and 'mcpServers' not in s, [s.get('theme'), s.get('mcpServers')])
    print(inside('ann', 'claude', 'mcp', 'add', '--scope', 'user', 'its-own', '--', '/bin/cat').strip())
    t = len(D.log()); api('POST', '/api/v1/sessions/ann/restart'); time.sleep(2)
    works('ann after a restart from the dashboard', 'ann', 'maple', t)
    s = settings('ann'); out('the tool server that ann added is still there', 'its-own' in s.get('mcpServers', {}) if not HALF else None, s.get('mcpServers'))
    print(inside('ann', 'claude', 'mcp', 'list').strip()[-300:])


def tool(name, /, **arguments):
    """ann calls a tool of Agenity"""
    q = urllib.request.Request(f'http://127.0.0.1:{TOOLS}/mcp/rpc', method='POST', headers={'Content-Type': 'application/json', 'X-Chepherd-Agent': 'ann'},
                               data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': arguments}}).encode())
    return urllib.request.urlopen(q, timeout=60).read().decode()[:200]


def by_another_agent():
    """into a folder that nobody used, and with a message at once: its Enter must wait"""
    n, t = len(asked), len(D.log()); f = D.vol + '/home/proof/of-cid'; write(f + '/README', '')
    print('ann starts cid:', tool('agenity.spawn', name='cid', agent='claude-code', team='crew', **({'cwd': f} if WAY == 'bare' else {})))
    print('ann writes to cid:', tool('agenity.send_to_session', name='cid', body='hello'))
    r = wait(60, lambda: next((r for r in asked[n:] if '[agenity-knock ' in r['text']), None))
    out('the message that ann sent at once arrives', bool(r) if HALF != 'old-daemon' else None, f'{said(t)}' + ('' if r else '; screen: ' + screen('cid')))
    works('an agent that another agent started', 'cid', 'birch', t)


def after_the_sign_in():
    """The pages after the sign-in. An access token of the daemon stands for it, because nobody signs in here. Bare: "Yes" at the offer to change the editor would leave files."""
    D.remove(); machine(); home = D.vol + '/home'
    for f in ('.claude.json', '.claude/.credentials.json'): os.remove(f'{home}/{f}')
    os.environ['ANTHROPIC_AUTH_TOKEN'] = 'made-up'
    if not PERSON: os.environ['VSCODE_GIT_ASKPASS_MAIN'] = '/x/.cursor-server/extensions/git/dist/askpass-main.js' # stays, and 2.1.185 asks about the editor for it
    try: D.run(); up()
    finally: del os.environ['ANTHROPIC_AUTH_TOKEN']; os.environ.pop('VSCODE_GIT_ASKPASS_MAIN', None)
    name = api('POST', '/api/v1/claude-tokens/login-begin', {})['name']
    done = lambda: os.path.exists(home + '/.claude.json') and json.load(open(home + '/.claude.json')).get('hasCompletedOnboarding')
    t = time.time(); ok = wait(60, done, .5); took = round(time.time() - t, 1); time.sleep(1); api('POST', '/api/v1/claude-tokens/login-cancel/' + name)
    out('the first run is finished and noted', bool(ok), f'{took} s; {said()}')
    out('the settings of the editor are as they were', not os.path.exists(home + '/.config'), os.listdir(home))


def a_new_folder():
    t = len(D.log()); f = D.vol + '/home/never-used'; write(f + '/README', '')
    api('POST', '/api/v1/sessions', {'name': 'dora', 'agent': 'claude-code', 'cwd': f, 'team': 'crew', 'role': 'worker'})
    works('an agent in a folder that was never used', 'dora', 'cedar', t)


def in_a_repository():
    """2.1.357 asks there about the repository, not about the folder"""
    t = len(D.log()); f = D.vol + '/home/shop'; write(f + '/part/README', '')
    for c in (['init', '-q'], ['add', '.'], ['-c', 'user.name=a', '-c', 'user.email=a@example.org', 'commit', '-qm', 'a']): sh('git', '-C', f, *c)
    api('POST', '/api/v1/sessions', {'name': 'eli', 'agent': 'claude-code', 'cwd': f + '/part', 'team': 'crew', 'role': 'worker'})
    works('an agent in a folder of a repository', 'eli', 'alder', t)


def a_team_with_a_shepherd():
    n, t = len(asked), len(D.log())
    print(json.dumps(api('POST', '/api/v1/templates/solo-supervised/apply', {'team': 'pair', 'cwd': D.folder}, 120))[:300])
    r = wait(70, lambda: next((r for r in asked[n:] if 'You are the shepherd named' in r['text']), None))
    out('the shepherd of a team begins its rounds', bool(r), f'{said(t)}' + ('' if r else '; screen: ' + screen('shepherd-1')))
    works('its worker', 'worker-1', 'willow', t)


def the_address_to_sign_in():
    if WAY == 'bare': # there the person's own home is used: one that nobody has signed in
        D.remove(); machine()
        for f in ('.claude.json', '.claude/.credentials.json'): os.remove(f'{D.vol}/home/{f}')
        D.run(); up()
    name = api('POST', '/api/v1/claude-tokens/login-begin', {})['name']
    try:
        u = wait(60, lambda: api('GET', '/api/v1/claude-tokens/login-url/' + name).get('url'), 1) or ''
        # The older form is printed and not judged: another, older fault of Agenity cuts one of its two values in one of three sign-ins (they have 43 characters).
        old = re.fullmatch(r'https://claude\.com/cai/oauth/authorize\?[!-~]*', u)
        new = re.fullmatch(r'https://claude\.ai/oauth/authorize\?z-[\w-]{43}', u)
        out('the address to sign in', None if old else bool(new), ({k: len(v) for k, v in re.findall(r'(code_challenge|state)=([\w-]+)', u)} if old else re.sub(r'z-[\w-]{40}', 'z-...', u)) or f'none; {said()}')
    finally: api('POST', '/api/v1/claude-tokens/login-cancel/' + name)


def the_shepherd_of_the_daemon():
    n = len(asked); machine(); D.run('--no-shepherd=false'); up()
    r = wait(70, lambda: next((r for r in asked[n:] if 'Begin the tick loop from your system brief' in r['text']), None))
    out('the shepherd that the daemon starts begins its rounds', bool(r) if HALF != 'old-daemon' else None, f'{show(agents().get("shepherd"))}; {said()}' + ('' if r else '; screen: ' + screen('shepherd')))


os.makedirs(TOP, exist_ok=True)
srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), Model); srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start()
machine(); D.run(); up()
print(sh(*(['podman', 'run', '--rm', '--entrypoint', 'claude', 'chepherd-agent:latest'] if WAY == 'podman' else ['claude']), '--version').strip(), '| the person has settings:', PERSON, '|', HALF or 'both new')
for f in [first_start_and_a_second_one] + ([] if HALF == 'old-daemon' else [by_another_agent, a_new_folder, in_a_repository, a_team_with_a_shepherd, the_address_to_sign_in] + [after_the_sign_in] * (WAY == 'bare')) + ['end', the_shepherd_of_the_daemon]:
    try: D.remove() if f == 'end' else f()
    except Exception as e: out(getattr(f, '__name__', f), False, f'could not be checked: {type(e).__name__}: {str(e)[:900]}')
D.remove()
print('\n'.join(l[:300] for l in D.saved.split('\n') if 'image-check' in l or 'settings in' in l or 'panic' in l))
print('BAD:', bad or 'nothing'); sys.exit(bool(bad))
