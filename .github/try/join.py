"""Version 0.10.0 with real containers: agents, their credentials, their teams, and pages of other websites. All data is made up.

  join.py podman|docker  `agenity run` as a person starts it, with nothing set
  join.py start.sh       scripts/start.sh with the image chepherd:this
  join.py bare           without containers, with a stand-in for claude: tries this script itself

A line RESULT for each fact; exit 1 when one is not as it must be. No credential is printed."""
import base64, json, os, re, signal, socket, subprocess, sys, time, urllib.error, urllib.request

WAY = sys.argv[1]
RUN = WAY != 'start.sh'
ENGINE = {'podman': 'podman', 'docker': 'docker', 'start.sh': 'podman'}.get(WAY, '')
WEB, TOOLS = map(int, os.environ.get('TRY_PORTS', '8080 9090' if RUN else '8083 9090').split())
HOME = os.path.expanduser('~') if ENGINE else os.path.abspath('zz-home')
STATE, WORK, LOG = HOME + '/.local/state/chepherd' + '-v05' * RUN, HOME + '/repos/proof', HOME + '/run.log'
API, MCP = f'http://127.0.0.1:{WEB}', f'http://127.0.0.1:{TOOLS}/mcp'
EARLIER = 'made-up-token-that-an-earlier-version-gave-to-every-agent'
OWN, OTHER_PORT, FOREIGN = API, 'http://127.0.0.1:9999', 'http://elsewhere.example'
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


def write(path, v):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f: f.write(v if isinstance(v, str) else json.dumps(v))


def ask(method, url, token='', body=None, **headers):
    q = urllib.request.Request(url, data=body and json.dumps(body).encode(), method=method, headers={'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
                               **({'Authorization': 'Bearer ' + token} if token else {}), **{k.replace('_', '-'): v for k, v in headers.items()}})
    try:
        with urllib.request.urlopen(q, timeout=600) as r: return r.status, r.read().decode(errors='replace')
    except urllib.error.HTTPError as e: return e.code, e.read().decode(errors='replace')


class Daemon:
    token = ''
    def up(s, mode=''):
        if RUN:
            env = {k: v for k, v in os.environ.items() if not k.startswith(('AGENITY_', 'CHEPHERD_', 'ANTHROPIC_'))} | {'HOME': HOME}
            env |= {'ANTHROPIC_BASE_URL': 'http://127.0.0.1:9', 'ANTHROPIC_AUTH_TOKEN': 'made-up'}  # so that no agent asks a real model
            if mode: env['AGENITY_AUTH_MODE'] = mode
            line = ['agenity', 'run']
            if not ENGINE: line += ['--listen', f'127.0.0.1:{WEB}', '--mcp-listen', f'127.0.0.1:{TOOLS}']; env['CHEPHERD_FORCE_BAREEXEC'] = '1'
            s.p = subprocess.Popen(line, env=env, cwd=HOME + '/repos', stdin=subprocess.DEVNULL, stdout=open(LOG, 'a'), stderr=subprocess.STDOUT, start_new_session=True)
        else: print(sh('scripts/start.sh', must=True, limit=300, env=os.environ | {'CHEPHERD_IMAGE': 'localhost/chepherd:this'})[-600:])
        if not wait(60, lambda: ask('GET', API + '/healthz')[0] == 200): raise RuntimeError('Agenity does not answer: ' + s.log()[-2500:])
        s.token = open(STATE + '/auth.printed').read().strip()
    def killed(s):
        if RUN: s.p.kill(); s.p.wait()
        else: print('podman kill:', sh('podman', 'kill', '-s', 'KILL', 'chepherd')); time.sleep(3)
    def ended(s):
        t = time.time()
        if RUN: s.p.send_signal(signal.SIGTERM); s.p.wait(60)
        else: print(sh('scripts/stop.sh', limit=120))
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
try: r = urllib.request.urlopen(q, timeout=30); status, text = r.status, r.read().decode()
except urllib.error.HTTPError as x: status, text = x.code, x.read().decode()
print(json.dumps({"status": status, "text": text, "url": url, "mine": mine}))
'''


def call(name, method='tools/list', shown='its own', params=None):
    """what the agent gets from the tool server"""
    code = CALL.replace('WHERE', repr('' if ENGINE else HOME))
    at = boxes(name)
    if ENGINE and not at: return {'status': -1, 'text': 'its container is not there yet'}
    said = sh(*([ENGINE, 'exec', at[0]] if ENGINE else []), 'python3', '-c', code, name, method, shown, json.dumps(params or {}))
    try: return json.loads(said.split('\n')[-1])
    except ValueError: return {'status': -1, 'text': said[-400:]}
def number(r):
    try: return len(json.loads(re.sub(r'^(event: .*\n)?data: ', '', r['text'].strip()))['result']['tools'])
    except (ValueError, KeyError): return 0


def door(origin, host='', token=None):
    """opens the terminal of ann as a page of that origin does; the status of the answer"""
    t = D.token if token is None else token
    with socket.create_connection(('127.0.0.1', WEB), 20) as c:
        c.sendall((f'GET /api/v1/sessions/ann/attach{"?token=" + t if t else ""} HTTP/1.1\r\nHost: {host or f"127.0.0.1:{WEB}"}\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Version: 13\r\n'
                   f'Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\n' + (f'Origin: {origin}\r\n' if origin else '') + '\r\n').encode())
        c.settimeout(20); return int((c.recv(4096).split() or [0, 0])[1])


def pages(when, none=False):
    """what another website can do through the browser of the person, also with his sign-in token"""
    out(f"{when}: Agenity's own page opens a terminal", door(OWN) == 101, door(OWN))
    out(f'{when}: a program without a browser opens one', door('') == 101, door(''))
    for what, origin in ('another website', FOREIGN), ('a page on another port', OTHER_PORT):
        out(f'{when}: {what} opens no terminal', door(origin) == 403, door(origin))
        n = len(agents()); c = D.api('POST', '/api/v1/sessions', {'name': 'foreign', 'agent': 'sovereign-shell', 'cwd': cwd}, Origin=origin, Sec_Fetch_Site='cross-site', Sec_Fetch_Mode='no-cors')[0]
        out(f'{when}: {what} starts no agent', c == 403 and len(agents()) == n and 'foreign' not in agents(), c)
    if none:
        for what, headers in ('a name that leads to this machine', {}), ('the same with the header of the dashboard', {'X-Agenity-Page': '1'}):
            c = ask('POST', API + '/api/v1/sessions', '', {'name': 'foreign', 'agent': 'sovereign-shell', 'cwd': cwd}, Host=f'elsewhere.example:{WEB}', Origin=f'http://elsewhere.example:{WEB}', Sec_Fetch_Site='same-origin', **headers)[0]
            out(f'{when}: {what} starts no agent over plain http', c == 403 and 'foreign' not in agents(), c)
        c = door(f'http://elsewhere.example:{WEB}', f'elsewhere.example:{WEB}'); out(f'{when}: a name that leads to this machine opens no terminal over plain http', c == 403, c)
    else: out(f'{when}: without the token nobody opens a terminal', door(OWN, token='') == 401, door(OWN, token=''))


def work(when, names):
    """each agent reaches the tools with a credential of its own; gives the credentials"""
    if not wait(120, lambda: live(*names)): out(f'{when}: all run', False, {n: (agents().get(n) or {}).get('live') for n in names}); return {}
    if ENGINE: out(f'{when}: each has one container', all(wait(30, lambda n=n: len(boxes(n)) == 1) for n in names) and len(boxes()) == len(names), boxes())
    got = {n: wait(60, lambda n=n: (r := call(n))['status'] == 200 and r) or call(n) for n in names}
    for n, r in got.items(): out(f'{when}: {n} reaches the tools', r['status'] == 200 and number(r) > 20, f'{r["status"]}, {number(r)} tools at {r.get("url")}' + ('' if r['status'] == 200 else ' ' + r['text'][:300]))
    own = {n: r.get('mine', '') for n, r in got.items()}
    out(f'{when}: each has a credential of its own, and none the token of the person', len(set(own.values())) == len(names) and not {D.token, EARLIER, ''} & set(own.values()))
    out(f'{when}: a wrong credential is refused where the agents ask', [call('ann', shown=x)['status'] for x in ('wrong', EARLIER, '')] == [401] * 3, [call('ann', shown=x)['status'] for x in ('wrong', EARLIER, '')])
    return own


def refused(when, own):
    """credentials that agents had before"""
    got = {n: (call('ann', shown=c)['status'], ask('POST', MCP, c, {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'})[0]) for n, c in own.items() if c}
    out(f'{when}: the credentials from before are refused, in the container and on the port', bool(got) and set(got.values()) == {(401, 401)}, got)


def trial():
    global cwd
    cwd = WORK if RUN else '/home/chepherd/repos/proof'
    write(WORK + '/main.go', 'package main\n\nfunc main() {}\n'); sh('git', 'init', '-q', WORK)
    write(HOME + '/.claude/.credentials.json', {'claudeAiOauth': {'accessToken': 'made-up', 'expiresAt': 4102444800000, 'scopes': ['user:inference'], 'subscriptionType': 'max'}})
    write(STATE + '/auth.printed', EARLIER); write(STATE + '/auth.secret', 'x' * 32)  # as an earlier version left them
    write(STATE + '/sessions/old/.mcp.json', {'mcpServers': {'agenity': {'type': 'http', 'url': MCP, 'headers': {'Authorization': 'Bearer ' + EARLIER}}}})
    if ENGINE: out('the engine', None, sh(ENGINE, '--version')); out('no agent is there', not boxes(), boxes())
    D.up(); out('the token of an earlier version is replaced and opens nothing', D.token != EARLIER and ask('GET', API + '/api/v1/sessions', EARLIER)[0] == 401 and D.api('GET', '/api/v1/sessions')[0] == 200)
    for name, team, role, kind in ('ann', 'crew', 'lead', {'agent': 'claude-code'}), ('bob', 'crew', 'worker', {'agent': 'claude-code'}), ('cid', 'ops', 'worker', {'agent': 'sovereign-shell'}):
        t = time.time(); c, r = D.api('POST', '/api/v1/sessions', {'name': name, 'cwd': cwd, 'team': team, 'role': role, **kind}); out(f'{name} is started', c == 201, f'{c}, {time.time() - t:.0f} s' + ('' if c == 201 else ' ' + r[:400]))
    c, r = D.api('POST', '/api/v1/memberships', {'agent': 'bob', 'team': 'ops', 'role': 'reviewer'}); out('bob joins a second team', c == 201, f'{c} {"" if c == 201 else r[:300]}')
    names = 'ann', 'bob', 'cid'; own = work('first start', names); in_teams = teams(); out('the teams', len(in_teams) == 4, in_teams)
    if ENGINE and RUN:
        about = json.loads(sh(ENGINE, 'inspect', boxes('ann')[0]))[0]; net = about['HostConfig']['NetworkMode']; at = [m for m in about.get('Mounts') or [] if 'tools' in (m.get('Source') or '')]
        out('ann has a network of its own, and the socket of the tools is mounted', net != 'host' and not net.startswith('container') and bool(at), f'{net}, {[m["Destination"] for m in at]}')
    word = f'word{int(time.time())}'; r = call('ann', 'tools/call', params={'name': 'agenity.send_to_session', 'arguments': {'name': 'cid', 'body': word}}); out('ann sends cid a message', r['status'] == 200 and '"error"' not in r['text'][:200], r['text'][:200])
    pages('with the token')
    c, _ = D.api('POST', '/api/v1/sessions/ann/restart'); wait(60, lambda: live('ann') and call('ann').get('mine') not in ('', None, own['ann'])); now = call('ann')
    out('ann is restarted: a new credential', c < 300 and now['status'] == 200 and now['mine'] != own['ann'], c); refused('ann is restarted', {'ann': own['ann']})
    own = work('ann is restarted', names)
    if ENGINE:  # an agent with arguments of its own, which Agenity does not store
        c, r = D.api('POST', '/api/v1/sessions', {'name': 'dan', 'cwd': cwd, 'agent': 'lean-coder', 'agent_args': ['--base-url', 'http://127.0.0.1:9/v1', '--model', 'x']})
        out('dan is started with arguments of his own', c == 201, f'{c} {"" if c == 201 else r[:300]}')
    D.killed(); D.up()
    if ENGINE:
        says = lambda: 'arguments that Agenity does not keep' in json.dumps(agents().get('dan') or {})
        wait(120, says); out('after kill -9: dan is listed with the reason, and not started', says() and not live('dan') and not boxes('dan'), json.dumps((agents().get('dan') or {}).get('coming_back') or agents().get('dan'))[:300])
        c, _ = D.api('DELETE', '/api/v1/sessions/dan'); out('dan can be removed', c < 300 and 'dan' not in agents(), c)
    again = work('after kill -9', names); out('after kill -9: all are in their teams', teams() == in_teams, teams()); refused('after kill -9', own)
    if RUN:
        t = D.ended(); out('Agenity ends in time', t < 30, f'{t:.1f} s'); time.sleep(5); out('and no agent is left', not boxes(), boxes())
        D.up('none'); wait(120, lambda: live(*names)); out('in the mode none: all are in their teams', teams() == in_teams, teams()); pages('in the mode none', True); refused('in the mode none', again)
        r = call('ann'); out('in the mode none: ann reaches the tools, and nobody without a credential', r['status'] == 200 and number(r) > 20 and call('ann', shown='')['status'] == ask('POST', MCP, '', {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'})[0] == 401, r['status'])
    t = D.ended(); time.sleep(5); out('at the end no agent is left', not boxes(), f'{t:.1f} s, {boxes()}')


try: trial()
except Exception as e: bad.append(f'the trial broke off: {type(e).__name__}: {str(e)[:1500]}')
if bad:
    try: print('the last lines of Agenity:\n' + '\n'.join(re.sub(r'eyJ[\w.-]+', '(token)', D.log()).split('\n')[-60:]))
    except Exception as e: print(e)
print('BAD:', bad or 'nothing'); sys.exit(bool(bad))
