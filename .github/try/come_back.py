"""Which agents are there again after a restart, does the conversation go on, and what does it cost (#769)?
Real programs, a stand-in for the model, a made-up sign-in.

  come_back.py image  [old image]   the image `img` as the OpenOva chart runs it; its agents run beside the daemon
  come_back.py podman               the daemon on this machine (./agenity), its agents in podman containers
  come_back.py bare                 the daemon on this machine, its agents beside it

A line RESULT for each fact; exit 1 when one is not as it must be."""
import http.server, json, os, re, shutil, signal, subprocess, sys, threading, time, urllib.error, urllib.request, uuid
from websockets.sync.client import connect

WAY, OLD = sys.argv[1], (sys.argv[2:] or [''])[0]
TOP = os.path.abspath(os.environ.get('TRY_DIR', 'come-back-try'))
WEB, TOOLS, PORT = map(int, os.environ.get('TRY_PORTS', '8080 9090 9991').split())  # of the daemon, of its tools, of the stand-in
API = f'http://127.0.0.1:{WEB}'
bad, asked, lock = [], [], threading.Lock()
SUDO = [] if WAY == 'bare' else ['sudo']  # the files of agents in containers belong to others


def out(what, ok, v):
    if ok is False: bad.append(what)
    print(f'RESULT {WAY:6} {"    " if ok is None else "ok  " if ok else "BAD "} {what}: {v}', flush=True)


def sh(*c, must=True):
    r = subprocess.run(c, capture_output=True, text=True)
    if must and r.returncode: raise RuntimeError(f'{" ".join(c)[:200]}: {r.stderr[-600:]}')
    return r.stdout + r.stderr


class Model(http.server.BaseHTTPRequestHandler):
    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers.get('content-length', 0))) or '{}')
        with lock: asked.append({'path': s.path.split('?')[0], 'text': json.dumps(b.get('messages', [])), 'max': b.get('max_tokens'), 'model': b.get('model'), 'system': json.dumps(b.get('system', ''))})
        m = {'id': 'msg_' + uuid.uuid4().hex, 'type': 'message', 'role': 'assistant', 'model': b.get('model'), 'content': [], 'stop_reason': None, 'stop_sequence': None, 'usage': {'input_tokens': 10, 'output_tokens': 1}}
        if 'count_tokens' in s.path: o, kind = json.dumps({'input_tokens': 10}).encode(), 'application/json'
        elif not b.get('stream'): o, kind = json.dumps({**m, 'content': [{'type': 'text', 'text': 'done'}], 'stop_reason': 'end_turn'}).encode(), 'application/json'
        else:
            ev = [('message_start', {'message': m}), ('content_block_start', {'index': 0, 'content_block': {'type': 'text', 'text': ''}}), ('content_block_delta', {'index': 0, 'delta': {'type': 'text_delta', 'text': 'done'}}),
                  ('content_block_stop', {'index': 0}), ('message_delta', {'delta': {'stop_reason': 'end_turn', 'stop_sequence': None}, 'usage': {'output_tokens': 1}}), ('message_stop', {})]
            o, kind = ''.join(f'event: {a}\ndata: {json.dumps({"type": a, **d})}\n\n' for a, d in ev).encode(), 'text/event-stream'
        try: s.send_response(200); s.send_header('content-type', kind); s.send_header('content-length', str(len(o))); s.end_headers(); s.wfile.write(o)
        except OSError: pass
    def do_GET(s): s.send_response(200); s.send_header('content-length', '2'); s.end_headers(); s.wfile.write(b'{}')
    do_HEAD = do_GET
    def log_message(s, *a): pass


# No refresh token: with one, claude-code asks the real sign-in server when it can reach it, hears no, and throws the sign-in away.
SIGN_IN = {'claudeAiOauth': {'accessToken': 'made-up', 'expiresAt': 4102444800000, 'scopes': ['user:inference'], 'subscriptionType': 'max'}}
# Types of our own, with the working folder as the place for their files.
TYPES = [{'slug': 'shaky', 'binary': '/bin/sh', 'defaultArgs': ['-c', 'test -e gone && { echo no such model; exit 3; }; echo ready; exec cat']},
         {'slug': 'taker', 'binary': '/bin/sh', 'defaultArgs': ['-c', 'echo started >> taken; echo ready; exec cat']},
         {'slug': 'eater', 'binary': '/bin/sh', 'defaultArgs': ['-c', 'test -e gone && exec tail /dev/zero; echo ready; exec cat']}]
def write(path, v):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f: f.write(v if isinstance(v, str) else json.dumps(v))


class Image:
    """The image as the chart runs it: uid 1000, the volume, the sign-in on the volume. A new object is a new volume."""
    def __init__(s, img='img', limits=('--cpus', os.environ.get('CPUS', '1'), '--memory', '2g')):
        s.vol, s.img, s.limits = f'{TOP}/vol-{uuid.uuid4().hex[:6]}', img, limits
        h = s.vol + '/claude-home'; s.work, s.folder = s.vol + '/workspaces/proof', '/var/chepherd/state/workspaces/proof'
        write(h + '/.claude.json', {'hasCompletedOnboarding': True, 'bypassPermissionsModeAccepted': True, 'autoPermissionsNotificationCount': 99})
        write(h + '/.claude/.credentials.json', SIGN_IN); write(s.work + '/README', ''); write(s.vol + '/types.json', TYPES)
        if not os.path.exists(TOP + '/lookup'): write(TOP + '/lookup/credentials.json', {'claudeAiOauth': {'accessToken': 'x', 'expiresAt': 4102444800000}})
        sh('sudo', 'chown', '-R', '1000:1000', s.vol, TOP + '/lookup')
    def run(s, *more):
        h = s.vol + '/claude-home'
        sh('docker', 'run', '-d', '--name', 'daemon', '--user', '1000:1000', *s.limits, '-p', f'{WEB}:8080', '--add-host', 'model:host-gateway', '-v', s.vol + ':/var/chepherd/state', '-v', h + '/.claude:/home/chepherd/.claude',
           '-v', TOP + '/lookup:/var/chepherd/daemon-lookup:ro', '-e', 'CHEPHERD_AUTH_MODE=none', '-e', 'CHEPHERD_DEFAULT_MODEL=claude-opus-4-7', '-e', 'KUBERNETES_SERVICE_HOST=',
           '-e', 'CHEPHERD_CLAUDE_CREDS_PATH=/var/chepherd/daemon-lookup/credentials.json', '-e', f'ANTHROPIC_BASE_URL=http://model:{PORT}', '-e', 'CHEPHERD_AGENTS_PATH=/var/chepherd/state/types.json',
           # as in the chart: a link to the file on the volume, and not a mount of that one file
           '--entrypoint', 'sh', s.img, '-c', 'ln -sfn /var/chepherd/state/claude-home/.claude.json /home/chepherd/.claude.json && exec /usr/local/bin/chepherd-entrypoint "$@"', 'workspace',
           'run', '--headless', '--listen', '0.0.0.0:8080', '--state-dir', '/var/chepherd/state', '--no-shepherd', '--agent', 'claude-code', *more)
    def remove(s): s.saved = s.log(); sh('docker', 'rm', '-f', 'daemon', must=False)
    def killed(s): sh('docker', 'kill', 'daemon'); sh('docker', 'start', 'daemon')
    def restarted(s): sh('docker', 'restart', '-t', '30', 'daemon')
    def replaced(s): sh('docker', 'stop', '-t', '30', 'daemon'); s.remove(); s.run()
    ends = {'docker restart': restarted, 'docker kill and start': killed, 'docker stop and a new container on the volume': replaced}
    def log(s): return sh('docker', 'logs', 'daemon', must=False)
    def read(s, name): return sh('sudo', 'cat', f'{s.work}/{name}', must=False)
    def flag(s, name): sh('sudo', 'touch', f'{s.work}/{name}')
    def version(s): return sh('docker', 'exec', 'daemon', 'claude', '--version').strip()
    def second(s):
        r = subprocess.run(['timeout', '30', 'docker', 'run', '--rm', '--name', 'second', '--user', '1000:1000', '-v', s.vol + ':/var/chepherd/state', '-e', 'CHEPHERD_AUTH_MODE=none', '-e', 'KUBERNETES_SERVICE_HOST=',
                            s.img, 'run', '--headless', '--state-dir', '/var/chepherd/state', '--no-shepherd'], capture_output=True, text=True)
        sh('docker', 'rm', '-f', 'second', must=False); return r.returncode, r.stdout + r.stderr


class Machine:
    """./agenity on this machine."""
    def __init__(s):
        s.vol = f'{TOP}/m-{uuid.uuid4().hex[:6]}'; s.work = s.folder = s.vol + '/home/proof'; s.n = 0
        write(s.vol + '/home/.claude/.credentials.json', SIGN_IN); write(s.work + '/README', ''); write(s.vol + '/types.json', TYPES)
        write(s.vol + '/home/.claude.json', {'hasCompletedOnboarding': True, 'bypassPermissionsModeAccepted': True, 'autoPermissionsNotificationCount': 99})
    def version(s): return sh(*(['podman', 'run', '--rm', '--entrypoint', 'claude', 'chepherd-agent:latest'] if WAY == 'podman' else ['claude']), '--version').strip()
    def second(s):
        r = subprocess.run(['timeout', '30', './agenity', 'run', '--headless', '--listen', '', '--mcp-listen', '127.0.0.1:0', '--state-dir', s.vol + '/state', '--no-shepherd'], capture_output=True, text=True,
                           env={**os.environ, 'HOME': s.vol + '/home', 'CHEPHERD_AUTH_MODE': 'none', 'CHEPHERD_FORCE_BAREEXEC': '1'})
        return r.returncode, r.stdout + r.stderr
    def run(s, *more):
        # podman keeps its images under the real home. The daemon looks for the sign-in where the variable says.
        env = {k: v for k, v in os.environ.items() if not k.startswith(('CHEPHERD_', 'AGENITY_')) and k not in ('CI', 'GITHUB_ACTIONS')}
        env |= {'CHEPHERD_AUTH_MODE': 'none', 'ANTHROPIC_BASE_URL': f'http://127.0.0.1:{PORT}', 'CHEPHERD_AGENTS_PATH': s.vol + '/types.json', 'CHEPHERD_DEFAULT_MODEL': 'claude-opus-4-7',
                'CHEPHERD_CLAUDE_CREDS_PATH': s.vol + '/home/.claude/.credentials.json'}
        if WAY == 'podman': env |= {'CHEPHERD_CONTAINER_NETWORK': 'host'}
        else: env |= {'HOME': s.vol + '/home', 'CHEPHERD_FORCE_BAREEXEC': '1'}
        s.n += 1; s.p = subprocess.Popen(['./agenity', 'run', '--headless', '--listen', f'127.0.0.1:{WEB}', '--mcp-listen', f'127.0.0.1:{TOOLS}', '--state-dir', s.vol + '/state', '--no-shepherd', *more], env=env,
                                         stdin=subprocess.DEVNULL, stdout=open(f'{s.vol}/log', 'a'), stderr=subprocess.STDOUT, start_new_session=True)
    def end(s, sig):
        t = time.time(); s.p.send_signal(sig)
        try: s.p.wait(40)
        except subprocess.TimeoutExpired: s.p.kill(); s.p.wait()
        return round(time.time() - t, 1)
    def remove(s): s.saved = s.log(); s.end(signal.SIGTERM)
    def killed(s): s.end(signal.SIGKILL); s.run()
    def stopped(s): out('the daemon ends in time after SIGTERM', (t := s.end(signal.SIGTERM)) < 20, f'{t} s, exit {s.p.returncode}'); s.run()
    def hung_up(s): out('the daemon ends in time after SIGHUP, as when its terminal is closed', (t := s.end(signal.SIGHUP)) < 20, f'{t} s, exit {s.p.returncode}'); s.run()
    ends = {'kill -9 of the daemon': killed, 'SIGTERM to the daemon': stopped, 'SIGHUP to the daemon': hung_up}
    def log(s): return open(s.vol + '/log').read()
    def read(s, name): return open(f'{s.work}/{name}').read() if os.path.exists(f'{s.work}/{name}') else ''
    def flag(s, name): write(f'{s.work}/{name}', '')


def api(m, p, b=None, limit=60):
    q = urllib.request.Request(API + p, data=json.dumps(b).encode() if b else None, method=m, headers={'Content-Type': 'application/json'})
    try: return json.load(urllib.request.urlopen(q, timeout=limit))
    except urllib.error.HTTPError as e: raise RuntimeError(f'{m} {p}: {e.code} {e.read().decode()[:300]}')
def agents(): return {s['name']: s for s in api('GET', '/api/v1/sessions')['sessions'] or []}
def wait(limit, ok, every=.3):
    t = time.time()
    while time.time() - t < limit:
        try:
            if v := ok(): return v
        except OSError: pass
        time.sleep(every)
    return None
def up():
    if not wait(60, lambda: urllib.request.urlopen(API + '/healthz', timeout=2).status == 200): raise RuntimeError('the daemon does not answer:\n' + D.log()[-3000:])
def live(names, limit):
    """seconds until all of them run, or None"""
    t = time.time(); return wait(limit, lambda: all((agents().get(n) or {}).get('live') for n in names)) and max(.1, round(time.time() - t, 1))
def start(name, kind='claude-code', **more): return api('POST', '/api/v1/sessions', {'name': name, 'agent': kind, 'cwd': D.folder, 'team': 'crew', 'role': 'worker', **more})
def show(s):
    c = (s or {}).get('coming_back') or {}
    return 'not there' if not s else 'runs' if s.get('live') else f'{c.get("state")}, {c.get("attempts", 0)} attempts: {c.get("reason")}'


def types(name, line, limit=60):
    """types as a person does in the dashboard; gives the request in which the model reads the line"""
    n = len(asked)
    with connect(f'{API.replace("http", "ws")}/api/v1/sessions/{name}/attach', max_size=None) as ws:
        ws.send(line.encode()); time.sleep(1.5); ws.send(b'\r'); time.sleep(.5)
    return wait(limit, lambda: next((r for r in asked[n:] if line in r['text']), None))
def screen(name):
    text = b''
    try:
        with connect(f'{API.replace("http", "ws")}/api/v1/sessions/{name}/attach', max_size=None) as ws:
            while True: m = ws.recv(timeout=1.5); text += m if isinstance(m, bytes) else m.encode()
    except Exception: pass
    return ' '.join(re.sub(r'\x1b\[[0-9;?<>=]*[a-zA-Z]|\x1b\][^\x07]*\x07|\x1b.', ' ', text.decode(errors='replace')).split())[-400:]


def questions(since=0):
    """what the daemon wrote about the first questions of claude-code"""
    return [l.split('] ', 1)[-1][:300] for l in D.log()[since:].split('\n') if 'first-questions]' in l]
def told(): return [m['body'][:200] for m in api('GET', '/api/v1/inbox')['inbox'] or [] if 'failed to start' in m['body']]


def one_word(r):
    """claude-code itself asks this at every start"""
    return r['max'] == 1 and re.findall(r'quota|walnut|hazel|maple|word-', r['text']) == ['quota'] and len(r['text']) < 200


def they_come_back():
    """points 1 and 2: who is there again, with what, and what did the model get before somebody wrote"""
    D.run(); up(); out('claude-code', None, D.version())
    start('ann', systemPrompt='briefing-of-ann', stat_sheet={'model_tier': 'claude-opus-4-7'}); start('bob', stat_sheet={'model_tier': 'claude-sonnet-4-6'}); start('silent'); start('stopped'); start('left')
    api('POST', '/api/v1/memberships', {'agent': 'ann', 'team': 'crew', 'role': 'orchestrator'})
    time.sleep(25)
    before = {n: types(n, f'the word is {w}') for n, w in (('ann', 'walnut'), ('bob', 'hazel'))}
    for n, r in before.items():
        if not r: raise RuntimeError(f'the model never heard {n}; its screen: {screen(n)}')
    types('left', '/exit', 8); api('DELETE', '/api/v1/sessions/stopped')
    wait(20, lambda: not (agents().get('left') or {}).get('live'))
    out('at first', None, {n: show(s) for n, s in agents().items()}); out('its first questions', None, questions())
    code, text = D.second(); out('a second daemon on the same folder ends and says why', code not in (0, 124) and 'another Agenity works with the folder' in text, f'exit {code}: {text.strip()[-200:]}')
    said = {'ann': ['walnut'], 'bob': ['hazel']}
    for k, (way, end) in enumerate(D.ends.items()):
        time.sleep(3); n = len(asked); t = time.time(); end(D); up(); t1 = round(time.time() - t, 1)
        took = live(['ann', 'bob', 'silent'], 180); time.sleep(20)
        now, free = agents(), asked[n:]; print('  first questions:', questions()[-6:])
        out(f'{way}: who is back', took and set(k for k, s in now.items() if s.get('live')) == {'ann', 'bob', 'silent'}, f'{ {n: show(s) for n, s in now.items()} }, the page after {t1} s, all after {took} s more')
        roles = {m['agent_name']: m['role'] for m in api('GET', '/api/v1/memberships')['memberships']}
        out(f'{way}: the roles in the team', roles == {'ann': 'orchestrator', 'bob': 'worker', 'silent': 'worker'}, roles)
        out(f'{way}: before the first word the model gets one word from each of the three', len(free) == 3 and all(map(one_word, free)), [(r['path'], r['model'], r['max'], r['text'][:120]) for r in free][:6])
        for name in ('ann', 'bob'):
            word = f'word-{k}-for-{name}'; r = types(name, word); b = before[name]
            if not r: out(f'{way}: {name} answers', False, 'the model did not get it; screen: ' + screen(name)); continue
            missing = [w for w in said[name] if w not in r['text']]; other = [w for w in said['bob' if name == 'ann' else 'ann'] if w in r['text']]
            out(f'{way}: {name} goes on', not missing and not other and r['model'] == b['model'] and ('briefing-of-ann' in r['system']) == (name == 'ann'),
                f'missing of the conversation {missing}, of the other one {other}; model {r["model"]} (was {b["model"]}); briefing {"briefing-of-ann" in r["system"]}; resumed {now[name].get("resumed")}')
            said[name].append(word)
        r = types('silent', f'first-{k}') if k == len(D.ends) - 1 else True
        if r is not True: out('the one nobody had written to works', bool(r), show(agents().get('silent')))
    if WAY == 'podman':
        left = sh('podman', 'ps', '-a', '--format', '{{.Names}} {{.Status}}').split('\n')
        out('containers of the agents', len([x for x in left if 'chepherd-agent' in x]) == 3, [x for x in left if x])


def a_message_at_once():
    """a message for an agent that has just come back waits for its prompt; it is the first one, and goes into the conversation"""
    n = len(asked); D.ends[list(D.ends)[-1]](D); up()
    for name in ('bob', 'silent'):
        if not wait(120, lambda: (agents().get(name) or {}).get('live'), .1): raise RuntimeError(name + ' is not back')
        api('POST', f'/api/v1/sessions/{name}/poke-prompt', {'prompt': f'at-once-for-{name}'})
    for name in ('bob', 'silent'):
        find = lambda: next((r for r in asked[n:] if f'at-once-for-{name}' in r['text']), None)
        r = wait(60, find)
        out(f'a message for {name}, sent as soon as it was listed', bool(r) and (name != 'bob' or 'hazel' in r['text']), (f'the model has it, {"with" if "hazel" in r["text"] else "without"} the conversation of bob' if r else 'the model did not get it; screen: ' + screen(name)))


def a_lost_conversation():
    """claude-code does not go on with the conversation: the agent begins a new one, and the list says why it was tried again.
    An empty file is none for the daemon, and claude-code says that the ID is in use; one without a message it does not find."""
    stop, go = (lambda: sh('docker', 'stop', '-t', '30', 'daemon'), lambda: sh('docker', 'start', 'daemon')) if WAY == 'image' else (lambda: D.end(signal.SIGTERM), D.run)
    for k, holds in enumerate(('', '{}\n')):
        was = agents()['silent']['claude_uuid']; write(TOP + '/holds', holds); stop()
        files = sh(*SUDO, 'find', D.vol, '-name', was + '.jsonl').split()
        for path in files: sh(*SUDO, 'cp', TOP + '/holds', path)
        go(); up()
        why = wait(120, lambda: ((agents().get('silent') or {}).get('coming_back') or {}).get('reason'), .2) or ''; took = live(['silent'], 120)
        time.sleep(15); s = agents().get('silent') or {}; r = types('silent', f'after-the-loss-{k}')
        out(f'an agent whose conversation file holds {holds!r}', bool(files and took and r) and s.get('claude_uuid') != was and not s.get('resumed') and 'cannot go on with its conversation' in why and 'at-once-for-silent' not in r['text'],
            f'was {was}, now {s.get("claude_uuid")}; the person read: {why}; then: {s.get("note")}; {"the model hears it" if r else "the model did not get the word"}')
    time.sleep(125)  # else the starts of this trial add up, and the agent is given up at the next kill


def a_stop_at_once():
    """the daemon looks for the container two seconds after a start: not of an agent that was removed, and a slow start is none that failed"""
    for k in range(3):
        start(f'brief-{k}'); time.sleep(.7 * k); api('DELETE', f'/api/v1/sessions/brief-{k}')
    time.sleep(25); out('nobody is told that a container failed to start', not told() and 'container failed to start' not in D.log(), told())


def handoff():
    """point 4: nobody names a conversation"""
    n = len(asked); api('POST', '/api/v1/sessions/ann/handoff', {'target': 'bob'}, 120)
    took = live(['bob'], 60); time.sleep(15); r = types('bob', 'after-the-handoff')
    out('handoff', bool(r) and 'walnut' in r['text'] and 'hazel' not in r['text'] and 'ann' not in agents(), f'bob is there after {took} s, {"has" if r and "walnut" in r["text"] else "HAS NOT"} the conversation of ann; {list(agents())}; requests before the first word {len(asked[n:]) - 1 if r else len(asked[n:])}')


def not_again_and_again():
    """point 3: one that ends at once, and one that eats all memory"""
    kinds = ['shaky'] + (['eater'] if WAY == 'image' else [])
    for k in kinds: start(k, k)
    live(kinds, 20); D.flag('gone'); D.ends[next(iter(D.ends))](D); up(); t = time.time()
    done = wait(300, lambda: all(((agents().get(k) or {}).get('coming_back') or {}).get('state') == 'failed' for k in kinds), 1)
    now = agents()
    for k in kinds: out(f'{k} is given up', bool(done), f'{show(now.get(k))}; after {round(time.time() - t)} s')
    beside = live(['bob'], 60); now = agents(); out('the others run beside it, and nobody is there twice', bool(beside) and set(now) == {'bob', 'silent', *kinds}, {n: show(s) for n, s in now.items()})
    starts = len(re.findall(r'spawner\.Spawn ENTER', D.log())); time.sleep(60)
    out('no more starts after that', len(re.findall(r'spawner\.Spawn ENTER', D.log())) == starts, f'{starts} starts are in the log')
    for k in kinds: api('DELETE', f'/api/v1/sessions/{k}')


def one_takes_the_daemon():
    """point 3: whatever the agent does, the daemon dies with it three times at most, and nobody else is given up"""
    start('taker', 'taker'); wait(20, lambda: D.read('taken')); n = first = D.read('taken').count('started'); rounds = 0
    time.sleep(130); D.killed()
    while rounds < 6:
        up()
        if not wait(400, lambda: D.read('taken').count('started') > n or ((agents().get('taker') or {}).get('coming_back') or {}).get('state') == 'failed', .5) or D.read('taken').count('started') == n: break
        n = D.read('taken').count('started'); rounds += 1; D.killed()
    others = live(['bob'], 200)
    out('an agent that takes the daemon with it', n - first <= 3 and bool(others), f'{n - first} starts, then: {show(agents().get("taker"))}; the others: { {k: show(s) for k, s in agents().items() if k != "taker"} }')
    api('DELETE', '/api/v1/sessions/taker')


def twenty():
    """point 3: twenty agents in a container that has room for some of them"""
    global D
    D = Image(limits=('--memory', '12g')); D.run(); up()
    names = [f'w{i:02}' for i in range(20)]
    for n in names: start(n)
    out('twenty agents with 12 GiB', None, f'all run after {live(names, 240)} s'); time.sleep(20); D.remove()
    D.limits = ('--cpus', os.environ.get('CPUS', '1'), '--memory', '2g'); n = len(asked); slow = []; D.run(); up(); t = time.time(); most = 0
    while time.time() - t < 420:
        a = time.time()
        try: urllib.request.urlopen(API + '/healthz', timeout=20).read()
        except OSError as e: slow.append(99); print('healthz:', e)
        slow.append(time.time() - a); time.sleep(1)
    now = agents(); run = [k for k, s in now.items() if s.get('live')]
    state = sh('docker', 'inspect', '-f', '{{.State.Running}} OOM {{.State.OOMKilled}} since {{.State.StartedAt}}', 'daemon').strip(); use = sh('docker', 'stats', '--no-stream', '--format', '{{.MemUsage}}', 'daemon').strip()
    out('the same twenty with 1 CPU and 2 GiB', state.startswith('true OOM false') and len(run) >= 3 and len(now) == 20, f'{len(run)} run, {len(now) - len(run)} wait ({show(next((s for s in now.values() if not s.get("live")), None))}); container: {state}, {use}')
    out('/healthz meanwhile', max(slow) < 1, f'slowest {max(slow):.2f} s of {len(slow)}'); new = asked[n:]; starts = len(re.findall(r'spawner\.Spawn ENTER', D.log()))
    out('the model gets one word for each start', all(map(one_word, new)) and len(run) <= len(new) <= starts, f'{len(new)} requests, {starts} starts; others: {[r["text"][:120] for r in new if not one_word(r)][:4]}')
    if waits := next((k for k, s in now.items() if not s.get('live')), None):
        api('DELETE', f'/api/v1/sessions/{run[0]}'); out('one more comes when one is stopped', bool(live([waits], 90)) or len([1 for s in agents().values() if s.get('live')]) >= len(run), {k: show(s)[:40] for k, s in agents().items()})
    D.remove()


def the_version_before():
    """point 6: there and back again"""
    global D
    D = Image(OLD); D.run(); up(); start('old'); time.sleep(20); types('old', 'the word is maple'); D.remove()
    D.img = 'img'; D.run(); up(); out('a volume of the version before opens', True, {n: show(s) for n, s in agents().items()} or 'nobody comes back from it')
    if 'old' in agents(): api('DELETE', '/api/v1/sessions/old')
    start('new'); time.sleep(20); types('new', 'the word is maple'); D.remove()
    D.img = OLD; D.run(); up(); time.sleep(20); out('and the version before opens it again', not any(s.get('live') for s in agents().values()), {n: s.get('live') for n, s in agents().items()} or 'nobody runs'); D.remove()
    D.img = 'img'; D.run(); up(); live(['new'], 60); time.sleep(15); r = types('new', 'after-the-old-one'); out('then this one goes on', bool(r) and 'maple' in r['text'], show(agents().get('new'))); D.remove()


def switched_off():
    """point 7"""
    D.remove(); D.run('--agents-come-back=false'); up(); time.sleep(20); now = agents()
    out('switched off', not any(s.get('live') for s in now.values()) and 'bob' in now, {n: show(s) for n, s in now.items()})
    api('POST', '/api/v1/sessions/bob/start'); time.sleep(15); r = types('bob', 'started-by-hand'); out('started by hand', bool(r) and 'walnut' in r['text'], show(agents().get('bob')))


os.makedirs(TOP, exist_ok=True)
srv = http.server.ThreadingHTTPServer(('0.0.0.0' if WAY == 'image' else '127.0.0.1', PORT), Model); srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start()
D = Image() if WAY == 'image' else Machine()
parts = [they_come_back, a_message_at_once, handoff, a_lost_conversation, a_stop_at_once, not_again_and_again] + ([one_takes_the_daemon] if WAY == 'image' else []) + [switched_off] + ([lambda: D.remove()]) + ([twenty] if WAY == 'image' else []) + ([the_version_before] if WAY == 'image' and OLD else [])
only = os.environ.get('TRY_ONLY', '').split()
for f in parts:
    if only and f.__name__ not in only + ['<lambda>']: continue
    try: f()
    except Exception as e: out(f.__name__, False, f'could not be checked: {type(e).__name__}: {str(e)[:900]}')
log = getattr(D, 'saved', '')
for path in sh(*SUDO, 'find', TOP, '-name', '.credentials.json', must=False).split():
    v = sh(*SUDO, 'cat', path, must=False)
    out('the sign-in is still there', None, f'{path.replace(TOP, "")}: {"accessToken" in v}, {len(v)} characters')
print(re.sub(r'(?m)^(?!.*(come-back|warn|error|fail)).*\n', '', log)[-5000:])
print('BAD:', bad or 'nothing'); sys.exit(bool(bad))
