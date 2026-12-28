"""Agenity with real containers: what each role may do, terminals that end, slow starts, the end, and port 9090. All data is made up.

  join.py podman|docker  `agenity run` as a person starts it
  join.py start.sh       scripts/start.sh with the image chepherd:this, first with podman's own network plugin and then as if it had none
  join.py bare           without containers, with a stand-in for claude: tries this script itself

A line RESULT for each fact; exit 1 when one is not as it must be. No credential is printed."""
import base64, json, os, re, shutil, signal, socket, stat, struct, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request

WAY = sys.argv[1]
RUN = WAY != 'start.sh'
ENGINE = {'podman': 'podman', 'docker': 'docker', 'start.sh': 'podman'}.get(WAY, '')
WEB, TOOLS = map(int, os.environ.get('TRY_PORTS', '8080 9090' if RUN else '8083 9090').split())
HOME = os.path.expanduser('~') if ENGINE else os.path.abspath('zz-home')
STATE, WORK, LOG = HOME + '/.local/state/chepherd' + '-v05' * RUN, HOME + '/repos/proof', HOME + '/run.log'
API, MCP = f'http://127.0.0.1:{WEB}', f'http://127.0.0.1:{TOOLS}/mcp'
OPEN = 12  # seconds that a terminal stays open here
cwd = WORK if RUN else '/home/chepherd/repos/proof'
bad = []


def out(what, ok, v=''):
    if ok is False: bad.append(what)
    print(f'RESULT {WAY:8} {"    " if ok is None else "ok  " if ok else "BAD "} {what}: {" ".join(str(v).split())[:500]}', flush=True)


def sh(*c, must=False, limit=120, **k):
    r = subprocess.run(c, capture_output=True, text=True, timeout=limit, **k)
    if must and r.returncode: raise RuntimeError(f'{" ".join(c)[:200]}: exit {r.returncode}: {(r.stdout + r.stderr)[-1500:]}')
    return (r.stdout + r.stderr).strip()


def wait(limit, f):
    end = time.time() + limit
    while time.time() < end:
        try:
            if v := f(): return v
        except (OSError, RuntimeError, ValueError): pass
        time.sleep(.5)


def write(path, v, program=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f: f.write(v if isinstance(v, str) else json.dumps(v))
    if program: os.chmod(path, 0o755)


def ask(method, url, token='', body=None, **headers):
    q = urllib.request.Request(url, data=body and json.dumps(body).encode(), method=method, headers={'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
                               **({'Authorization': 'Bearer ' + token} if token else {}), **{k.replace('_', '-'): v for k, v in headers.items()}})
    try:
        with urllib.request.urlopen(q, timeout=600) as r: return r.status, r.read().decode(errors='replace')
    except urllib.error.HTTPError as e: return e.code, e.read().decode(errors='replace')


# The engine makes the container of the agent "slow" at once and starts it 32 seconds later, as when it has very many files to go through.
SLOW = """case "$1 $*" in "run "*-slow\\ *)
  shift; n=$#; name=; last=; proxy=
  for a; do
    [ "$last" = --name ] && name=$a
    last=$a
    if [ "$a" = --sig-proxy=false ]; then proxy=$a; else set -- "$@" "$a"; fi
  done
  shift $n
  $real create "$@" > /dev/null || exit
  sleep 32
  exec $real start --attach --interactive $proxy "$name";;
esac"""


def in_front(engine, lines):
    """a program with the name of the engine that does something first; gives the PATH with it"""
    write(HOME + '/in-front/' + engine, f'#!/bin/sh\nreal={shutil.which(engine)}\n{lines}\nexec $real "$@"\n', True)
    return HOME + '/in-front:' + os.environ['PATH']


class Daemon:
    token = said = ''; path = os.environ['PATH']; program = 'agenity'; image = 'localhost/chepherd:this'; more = {}; flags = []
    def up(s, mode=''):
        if RUN:
            env = {k: v for k, v in os.environ.items() if not k.startswith(('AGENITY_', 'CHEPHERD_', 'ANTHROPIC_'))} | {'HOME': HOME, 'PATH': s.path, 'AGENITY_RECONNECT_AFTER': f'{OPEN}s'}
            env |= {'HTTPS_PROXY': 'http://127.0.0.1:9'}  # so that no agent asks a real model
            if mode: env['AGENITY_AUTH_MODE'] = mode
            line = [s.program, 'run', *s.flags]; env |= s.more
            if not ENGINE: line += ['--listen', f'127.0.0.1:{WEB}', '--mcp-listen', f'127.0.0.1:{TOOLS}']; env['CHEPHERD_FORCE_BAREEXEC'] = '1'
            s.p = subprocess.Popen(line, env=env, cwd=HOME + '/repos', stdin=subprocess.DEVNULL, stdout=open(LOG, 'a'), stderr=subprocess.STDOUT, start_new_session=True)
        else: print(sh('scripts/start.sh', must=True, limit=300, env=os.environ | {'PATH': s.path, 'CHEPHERD_IMAGE': s.image, 'AGENITY_RECONNECT_AFTER': f'{OPEN}s'})[-900:])
        if not wait(60, lambda: ask('GET', API + '/healthz')[0] == 200): raise RuntimeError('Agenity does not answer: ' + s.log()[-2500:])
        s.token = open(STATE + '/auth.printed').read().strip()
    def killed(s):
        if RUN: s.p.kill(); s.p.wait()
        else: print('podman kill:', sh('podman', 'kill', '-s', 'KILL', 'chepherd')); time.sleep(3)
    def ended(s):
        t = time.time()
        if RUN: s.p.send_signal(signal.SIGTERM); s.p.wait(60)
        else: s.said = sh('scripts/stop.sh', limit=120); print(s.said)  # it removes itself what Agenity left behind, and says so
        return time.time() - t
    def log(s): return open(LOG).read() if RUN else sh('podman', 'logs', 'chepherd')
    def api(s, method, path, body=None, **h): return ask(method, API + path, s.token, body, **h)


D = Daemon()
def agents(): return {a['name']: a for a in json.loads(D.api('GET', '/api/v1/sessions')[1])['sessions'] or []}
def teams(): return sorted((m.get('agent') or m.get('agent_name') or '?', m.get('team') or m.get('team_name') or '?', m.get('role') or '') for m in json.loads(D.api('GET', '/api/v1/memberships')[1])['memberships'] or [])
def live(*names): return all((agents().get(n) or {}).get('live') for n in names)
def boxes(name=''): return [n for n in sh(ENGINE, 'ps', '-a', '--format', '{{.Names}}').split() if n.startswith('chepherd-agent') and n.endswith('-' + name if name else '')] if ENGINE else []


# Runs beside the agent, in its container: it asks as the agent does, at the address and with the credential that the agent has.
CALL = r'''import glob, json, sys, urllib.request, urllib.error
name, method, shown, params = sys.argv[1], sys.argv[2], sys.argv[3], json.loads(sys.argv[4])
def has(p):
    try: return dict(v.split("=", 1) for v in open(p).read().split("\0") if "=" in v)
    except OSError: return {}
e = next((e for e in map(has, glob.glob("/proc/[0-9]*/environ")) if e.get("CHEPHERD_TOKEN") and e.get("CHEPHERD_MCP_URL") and e.get("CHEPHERD_AGENT_NAME", name) == name and WHERE in e.get("HOME", "")), None)
if e is None: print(json.dumps({"status": 0, "text": "no process has a credential"})); sys.exit()
url = e.get("CHEPHERD_AGENT_MCP_URL") or e["CHEPHERD_MCP_URL"].replace("ws://", "http://").removesuffix("/ws")
mine = e["CHEPHERD_TOKEN"]
q = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(), headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream", **({"Authorization": "Bearer " + (shown if shown != "its own" else mine)} if shown else {})})
try: r = urllib.request.urlopen(q, timeout=60); status, text = r.status, r.read().decode()
except urllib.error.HTTPError as x: status, text = x.code, x.read().decode()
print(json.dumps({"status": status, "text": text, "url": url, "mine": mine}))
'''


def call(name, method='tools/list', shown='its own', params=None):
    """what the agent gets from the tool server"""
    at = boxes(name)
    if ENGINE and not at: return {'status': -1, 'text': 'its container is not there yet'}
    said = sh(*([ENGINE, 'exec', at[0]] if ENGINE else []), 'python3', '-c', CALL.replace('WHERE', repr('' if ENGINE else HOME)), name, method, shown, json.dumps(params or {}))
    try: return json.loads(said.split('\n')[-1])
    except ValueError: return {'status': -1, 'text': said[-400:]}
def result(r): return json.loads(re.sub(r'^(event: .*\n)?data: ', '', r['text'].strip()))['result']
def number(r):
    try: return len(result(r)['tools'])
    except (ValueError, KeyError): return 0


def tool(agent, what, /, **arguments):
    """yes, no (the role may not), or the text of another error"""
    r = call(agent, 'tools/call', params={'name': 'agenity.' + what, 'arguments': arguments})
    try: a = result(r); text = a['content'][0]['text']
    except (ValueError, KeyError, IndexError): return f'no answer: {r["status"]} {r["text"][:200]}'
    return 'yes' if not a.get('isError') else 'no' if f'may not use agenity.{what}' in text else 'error: ' + text[:1500]


def rights(when):
    """what the lead, the reviewer and the worker may do, asked from inside their containers"""
    other = {'lea': 'rev', 'rev': 'dev', 'dev': 'rev'}
    asked = [  # what lea, rev and dev must get
        ('yes yes yes', 'send a message', 'send_to_session', lambda me: dict(name=other[me], body='made up')),
        ('yes yes yes', 'read the lists', 'list_memberships', lambda me: {}),
        ('yes yes no', 'review another one', 'set_review_axis', lambda me: dict(target=other[me], axis='focus', score=3)),
        ('yes no no', 'make a team', 'create_team', lambda me: dict(name='t-' + me)),
        ('yes no no', 'put the worker into its team with its role', 'join_team', lambda me: dict(agent='dev', team='crew', role='full-stack-developer')),
        ('no no no', 'make the worker an orchestrator', 'join_team', lambda me: dict(agent='dev', team='crew', role='orchestrator')),
        ('no no no', 'move the lead', 'assign', lambda me: dict(name='lea', team='crew', role='worker')),
        ('yes no no', 'end the pause of one that a person started', 'pause', lambda me: dict(name=other[me], paused=False)),
        ('no no no', 'stop the lead', 'stop_session', lambda me: dict(name='lea')),
        ('no no no', 'start an orchestrator', 'spawn', lambda me: dict(name='boss', agent='sovereign-shell', role='orchestrator')),
        ('no no no', 'write a score', 'set_scorecard', lambda me: dict(name=other[me], g=1, v=1, f=1, e=1, d=1)),
        ('no no no', 'open a channel between teams', 'grant_channel', lambda me: dict(from_team='crew', to_team='ops')),
    ]
    for want, what, name, arguments in asked:
        got = [tool(me, name, **arguments(me)) for me in ('lea', 'rev', 'dev')]
        out(f'{when}: {what} (lead, reviewer, worker)', got == want.split(), ' | '.join(got))


class Terminal:
    """a terminal of the dashboard. With at= it asks as the page does, else as another program."""
    def __init__(s, name, at=None, origin='', **headers):
        q = {'token': D.token} if D.token else {}
        if at is not None: q |= {'run': agents()[name]['id'], 'from': at}
        s.c = socket.create_connection(('127.0.0.1', WEB), 20); s.at, s.said, s.output = at, [], b''
        path = name if name.startswith('/') else f'/api/v1/sessions/{name}/attach'
        lines = [f'GET {path}?{urllib.parse.urlencode(q)} HTTP/1.1', 'Connection: Upgrade', 'Upgrade: websocket', 'Sec-WebSocket-Version: 13', 'Sec-WebSocket-Key: ' + base64.b64encode(os.urandom(16)).decode()]
        headers = {'Host': f'127.0.0.1:{WEB}'} | ({'Origin': origin} if origin else {}) | {k.replace('_', '-'): v for k, v in headers.items()}
        s.c.sendall(('\r\n'.join(lines + [f'{k}: {v}' for k, v in headers.items()]) + '\r\n\r\n').encode())
        s.f = s.c.makefile('rb'); s.status = int((s.f.readline().split() or [0, 0])[1])
        while s.f.readline().strip(): pass
    def type(s, text):
        d = text.encode(); mask = os.urandom(4)
        s.c.sendall(bytes([0x82, 0x80 | len(d)]) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(d)))
    def read(s, limit, until=lambda s: False):
        """what comes, until the terminal is told to end; gives how it ended"""
        s.c.settimeout(limit); end = time.time() + limit
        try:
            while time.time() < end and not until(s):
                h = s.f.read(2)
                if len(h) < 2: return 'cut'
                n = h[1] & 127
                if n > 125: n = int.from_bytes(s.f.read(2 if n == 126 else 8), 'big')
                d = s.f.read(n); kind = h[0] & 15
                if kind == 8: return f'close {struct.unpack(">H", d[:2])[0]}'
                if kind == 2: s.output += d
                elif kind == 1:
                    m = json.loads(d); s.said.append(m['type'])
                    if m['type'] == 'from': s.first = s.first if hasattr(s, 'first') else m['at']; s.at = m['at']; s.base = len(s.output)
                    if m['type'] == 'again': return 'again'
        except TimeoutError: return 'open'
        return 'open'
    def has(s): return s.at + len(s.output) - s.base
    def close(s): s.c.close()


def terminals():
    """a terminal ends after a while, and a new one goes on where it was"""
    t = time.time(); one = Terminal('dev', 0); one.type('echo mark-$((40+2))\n'); how = one.read(OPEN + 15); took = time.time() - t
    out(f'a terminal of the page is asked to connect again after {OPEN} s', one.status == 101 and how == 'again' and OPEN - 2 < took < OPEN + 5, f'{one.status}, {how} after {took:.0f} s')
    out('and what was typed there had arrived', b'mark-42' in one.output, one.output[-200:])
    one.type('echo late-$((40+3))\n'); at = one.has(); time.sleep(1); one.close()
    two = Terminal('dev', at); how = two.read(8, lambda s: b'late-43' in s.output); two.type('echo next-$((40+4))\n'); two.read(8, lambda s: b'next-44' in s.output); two.close()
    out('the next one goes on at the same byte, with what was typed at the last moment, and nothing twice', two.first == at and two.output.count(b'late-43') == 1 and b'mark-42' not in two.output and b'next-44' in two.output, f'from {at}: {two.first}, {two.output[-300:]}')
    t = time.time(); how = (p := Terminal('dev')).read(OPEN + 15); took = time.time() - t; p.close()
    out('a program that knows nothing of it is told that the connection ends', how == 'close 1001' and OPEN - 2 < took < OPEN + 5, f'{how} after {took:.0f} s')


def work(when, names):
    """each agent reaches the tools with a credential of its own; gives the credentials"""
    if not wait(120, lambda: live(*names)): out(f'{when}: all run', False, {n: (agents().get(n) or {}).get('live') for n in names}); return {}
    if ENGINE: out(f'{when}: each has one container', all(wait(30, lambda n=n: len(boxes(n)) == 1) for n in names) and len(boxes()) == len(names), boxes())
    got = {n: wait(60, lambda n=n: (r := call(n))['status'] == 200 and r) or call(n) for n in names}
    for n, r in got.items(): out(f'{when}: {n} reaches the tools', r['status'] == 200 and number(r) > 20, f'{r["status"]}, {number(r)} tools at {r.get("url")}' + ('' if r['status'] == 200 else ' ' + r['text'][:300]))
    own = {n: r.get('mine', '') for n, r in got.items()}
    out(f'{when}: each has a credential of its own, and none the token of the person', len(set(own.values())) == len(names) and not {D.token, ''} & set(own.values()))
    return own


def refused(when, own):
    """credentials that agents had before"""
    got = {n: (call('lea', shown=c)['status'], ask('POST', MCP, c, {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'})[0]) for n, c in own.items() if c}
    out(f'{when}: refused, in a container and on the port', bool(got) and set(got.values()) == {(401, 401)}, got)


def doors():
    """without the sign-in token: who opens a terminal, and how often a program may ask"""
    full = {'Host': 'agenity.example', 'Origin': 'https://agenity.example'}
    for what, want, headers in (
            ('its own page opens a terminal', 101, {'Origin': API}), ('another website opens none', 403, {'Origin': 'http://elsewhere.example'}),
            ('a page over https whose connection shows nothing of https opens none', 403, full),
            ('with the cookie of the dashboard it does', 101, full | {'Cookie': '__Host-agenity-https=1'}),
            ('with what the browser says about it too', 101, full | {'Sec_Fetch_Site': 'same-origin'}),
            ('a full name over plain http opens none', 403, {'Host': f'agenity.example:{WEB}', 'Origin': f'http://agenity.example:{WEB}'})):
        t = Terminal('dev', **headers); t.close(); out(f'in the mode none: {what}', t.status == want, t.status)
    got = [ask('GET', API + '/api/v1/folders/recent')[0] for _ in range(12)]; page = {ask('GET', API + '/api/v1/folders/recent', X_Agenity_Page='1')[0] for _ in range(12)}
    out('in the mode none: a program asks for folders ten times in a minute, the page as often as it likes', got == [200] * 10 + [429] * 2 and page == {200}, f'{got}, the page {page}')


def ends(when, longest):
    """the end, while the dashboard is open: a terminal and two streams"""
    left = [Terminal('dev', 0)]
    for path in '/api/v1/events/stream', '/api/v1/teams/crew/stream':
        c = socket.create_connection(('127.0.0.1', WEB), 20); c.sendall(f'GET {path}?token={D.token} HTTP/1.1\r\nHost: 127.0.0.1:{WEB}\r\n\r\n'.encode()); left.append(c); out(f'{when}: the stream {path} is open', b' 200 ' in c.recv(200))
    took = D.ended(); time.sleep(3)
    out(f'{when}: Agenity ends in time with the dashboard open, also with a shell that ignores SIGTERM', took < longest, f'{took:.1f} s')
    out(f'{when}: no agent is left', not boxes() and 'also removed' not in D.said and (ENGINE or 'no process' in call('dev')['text']), D.said or boxes())
    for c in left: c.close()


def only_here(when):
    """port 9090 with scripts/start.sh"""
    at = sh('podman', 'port', 'chepherd'); net = sh('podman', 'inspect', 'chepherd', '--format', '{{.HostConfig.NetworkMode}}')
    out(f'{when}: podman publishes both ports on this machine only', at.count('127.0.0.1:') == 2 == len(at.split('\n')), f'{at}, network {net}')
    ips = [i for i in sh('hostname', '-I').split() if ':' not in i]; out(f'{when}: this machine has an address in a network, so that the next question is asked', bool(ips), len(ips))
    for ip in ips:
        got = []
        for port in WEB, TOOLS:
            try: socket.create_connection((ip, port), 5).close(); got.append(port)
            except OSError: pass
        out(f'{when}: at an address of the network nobody reaches them', not got, got or 'refused')
    return net


def signed_in():
    """an account as after a sign-in. Claude refuses it at the first message, and then the agents wait for a new one: so once more before each start"""
    at = STATE + '/claude-accounts/claude-tried'
    for path, what in (('/account.json', {'id': 'claude-tried', 'name': 'made up', 'added': '2026-12-28T00:00:00Z'}), ('/.claude/.credentials.json', {'claudeAiOauth': {'accessToken': 'made-up', 'refreshToken': 'made-up', 'expiresAt': 4102444800000, 'scopes': ['user:inference'], 'subscriptionType': 'max'}})):
        try: write(at + path, what)
        except PermissionError:  # with scripts/start.sh it belongs to the number that the containers have
            write(HOME + '/made-up.json', what); within = lambda *w: sh('podman', 'unshare', *w, must=True)
            within('cp', HOME + '/made-up.json', at + path); within('chown', '--reference=' + at, at + path); within('chmod', '600', at + path)


def trial():
    write(WORK + '/main.go', 'package main\n\nfunc main() {}\n'); sh('git', 'init', '-q', WORK)
    if ENGINE: out('the engine', None, sh(ENGINE, '--version')); out('no agent is there', not boxes(), boxes())
    if ENGINE and RUN: D.path = in_front(ENGINE, SLOW)
    if not RUN:  # no container asks a real model: the made-up account would be refused, and Claude Code then removes it
        conf = HOME + '/.config/containers/containers.conf'; have = open(conf).read() if os.path.exists(conf) else ''; out('podman has settings of its own here', None, have)
        if '[containers]' not in have: write(conf, have + '\n[containers]\nenv = ["HTTPS_PROXY=http://127.0.0.1:9"]\n')
    (signed_in(), D.up)[1]()
    if not RUN: out('with podman\'s own network plugin: Agenity has the network chepherd-net', only_here('with podman\'s own network plugin') == 'chepherd-net' or 'chepherd-net' in sh('podman', 'inspect', 'chepherd', '--format', '{{json .NetworkSettings.Networks}}'))

    # a team of three, as the wizard makes it: it sends "worker" for each and the real role beside it
    for name, role, kind in ('lea', 'tech-lead', 'claude-code'), ('rev', 'code-reviewer', 'claude-code'), ('dev', 'full-stack-developer', 'sovereign-shell'):
        t = time.time(); c, r = D.api('POST', '/api/v1/sessions', {'name': name, 'cwd': cwd, 'team': 'crew', 'role': 'worker', 'role_id': role, 'agent': kind}); out(f'{name} is started as {role}', c == 201, f'{c}, {time.time() - t:.0f} s' + ('' if c == 201 else ' ' + r[:400]))
    names = 'lea', 'rev', 'dev'; first = work('first start', names); in_teams = teams()
    out('they have their real roles in the team', in_teams == [('dev', 'crew', 'full-stack-developer'), ('lea', 'crew', 'tech-lead'), ('rev', 'crew', 'code-reviewer')], in_teams)
    c, r = D.api('GET', '/api/v1/teams/crew/messages'); before = json.loads(r); c2, r = D.api('POST', '/api/v1/teams/crew/messages', {'body': 'the first message'}); got = json.loads(r)
    # Agenity's own notices stand in every team, such as the one that a first container takes more than 20 s
    notices = [m for m in before['messages'] if m['author'] == 'runtime' and m['kind'].startswith('alert')]; others = [m for m in before['messages'] if m not in notices]
    out('the first message to the new team goes to the lead, and only one that writes makes the transcript', c2 == 201 and others == [] and not before['channel']['id'] and got.get('delivered') == ['lea'] == got.get('recipients'), {'code': c2, 'before': others, 'channel before': before['channel']['id'], 'notices': [m['body'][:70] for m in notices]} | {k: got.get(k) for k in ('recipients', 'delivered', 'undelivered')})
    rights('first start')

    # an agent that another one starts
    out('the worker starts a helper, and names no team', (s := tool('dev', 'spawn', name='hal', agent='sovereign-shell')) == 'yes', s)
    names += 'hal',; own = work('with the helper', names); out('the helper is in the team of the worker', (agents().get('hal') or {}).get('team') == 'crew', (agents().get('hal') or {}).get('team'))
    out('the reviewer cannot stop the helper', (s := tool('rev', 'stop_session', name='hal')) == 'no', s)
    events = json.loads(D.api('GET', '/api/v1/events?limit=500')[1])['events']; seen = {(e['kind'], e.get('actor')) for e in events}
    out('the events name who started it, and who was refused', {('agent_started', 'dev'), ('tool_refused', 'rev'), ('tool_refused', 'dev'), ('team_created', 'lea')} <= seen, sorted(k for k in seen if k[1] in names))
    terminals()

    if ENGINE and RUN:  # see SLOW
        c, r = D.api('POST', '/api/v1/sessions', {'name': 'slow', 'cwd': cwd, 'team': 'late', 'agent': 'sovereign-shell'}); t = time.time()
        inbox = lambda: [m['body'] for m in json.loads(D.api('GET', '/api/v1/inbox')[1])['inbox'] or [] if '"slow"' in m['body']]
        says = wait(60, lambda: any('does not run yet' in b for b in inbox()) and time.time() - t); runs = wait(60, lambda: any('its container runs now' in b for b in inbox()) and time.time() - t)
        out('a container that starts slowly: it is called slow and not failed, and then it runs', bool(c == 201 and says and runs and not any('failed' in b for b in inbox()) and live('slow')), f'{c}, slow after {says or 0:.0f} s, runs after {runs or 0:.0f} s: {inbox()}')
        mine = call('slow').get('mine'); t = time.time(); c, _ = D.api('DELETE', '/api/v1/sessions/slow'); took = time.time() - t; wait(20, lambda: not boxes('slow'))
        out('a shell that ignores SIGTERM is stopped, and its container is gone', c < 300 and not boxes('slow'), f'{c}, {took:.1f} s, {boxes("slow")}'); refused('the credential of an agent that was stopped', {'slow': mine})

    D.killed(); (signed_in(), D.up)[1]()
    again = work('after kill -9', names); out('after kill -9: all are in the team with their roles', teams() == [('dev', 'crew', 'full-stack-developer'), ('lea', 'crew', 'tech-lead'), ('rev', 'crew', 'code-reviewer')], teams())
    refused('after kill -9: the credentials from before', own); rights('after kill -9')
    out('after kill -9: the reviewer still cannot stop the helper', (s := tool('rev', 'stop_session', name='hal')) == 'no', s)
    out('after kill -9: the worker still can, because it started it', (s := tool('dev', 'stop_session', name='hal')) == 'yes', s)
    wait(30, lambda: 'hal' not in agents() and not boxes('hal')); out('the helper is gone', 'hal' not in agents() and not boxes('hal'), boxes('hal')); refused('the credential of the helper that ended', {'hal': again.get('hal')})
    names = names[:3]
    if RUN:
        ends('with the token', 14); (signed_in(), D.up)[1]('none'); wait(120, lambda: live(*names)); doors()
        r = wait(20, lambda: (c := call('dev'))['status'] >= 0 and c) or call('dev')  # it is live a moment before its container is there
        out('in the mode none: an agent reaches the tools, and nobody without a credential', r['status'] == 200 and number(r) > 20 and ask('POST', MCP, '', {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'})[0] == 401, (r['status'], '' if r['status'] == 200 else r['text'][:300]))
        rights('in the mode none')
    else:
        ends('with podman\'s own network plugin', 14)
        D.path = in_front('podman', 'case "$*" in *NetworkBackend*) echo cni; exit;; esac'); (signed_in(), D.up)[1](); D.token = open(STATE + '/auth.printed').read().strip()
        net = only_here('without a network plugin'); out('without a network plugin: Agenity has podman\'s usual network', 'chepherd-net' not in net + sh('podman', 'inspect', 'chepherd', '--format', '{{json .NetworkSettings.Networks}}'), net); work('without a network plugin', names)
    ends('at the end', 14)


def whole(trial):
    try: trial()
    except Exception as e: bad.append(f'the trial broke off: {type(e).__name__} in line {e.__traceback__.tb_next and e.__traceback__.tb_next.tb_lineno}: {str(e)[:1500]}')
    if bad:
        try: print('the last lines of Agenity:\n' + '\n'.join(re.sub(r'eyJ[\w.-]+', '(token)', D.log()).split('\n')[-60:]))
        except Exception as e: print(e)
    if RUN and getattr(D, 'p', None) and D.p.poll() is None: D.p.terminate()
    print('BAD:', bad or 'nothing'); sys.exit(bool(bad))


if __name__ == '__main__':
    if ENGINE and os.path.isdir(STATE): os.rename(STATE, f'{STATE}-{int(time.time())}')  # what news.py left
    whole(trial)
