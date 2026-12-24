"""Does an agent have Agenity's tools after `agenity run` with nothing set? Real programs and containers, a stand-in
for the model, a made-up sign-in. Not committed.

  plain_run.py <podman|docker|mac> <program> <name of the program> [part ...]

A line RESULT for each fact; exit 1 when one is not as it must be (never for the version before: STRICT is empty)."""
import glob, http.server, json, os, re, signal, subprocess, sys, threading, time, urllib.error, urllib.request, uuid
from websockets.sync.client import connect

ENGINE, PROGRAM, NAME, PARTS = sys.argv[1], os.path.abspath(sys.argv[2]), sys.argv[3], sys.argv[4:]
STRICT, CLI = os.environ.get('STRICT', ''), 'podman' if ENGINE == 'mac' else ENGINE
MODEL, WEB = 9991, 8080
HOST = os.environ.get('MODEL_HOST', '172.17.0.1')  # how a container reaches the stand-in: the docker bridge of the runner
HOME = os.path.expanduser('~'); WORK = HOME + '/proof'; TOP = os.path.abspath('plain-try')
bad, asked, lock, D = [], [], threading.Lock(), None


def out(what, ok, v=''):
    if ok is False: bad.append(what)
    print(f'RESULT {NAME} | {ENGINE} | {"    " if ok is None else "ok  " if ok else "BAD "} {what}: {str(v)[:900]}', flush=True)
def sh(*c, must=True, t=120, **k):
    try: r = subprocess.run(c, capture_output=True, text=True, timeout=t, **k)
    except subprocess.TimeoutExpired: return '(no answer)'
    if must and r.returncode: raise RuntimeError(f'{" ".join(c)[:200]}: {r.stdout[-300:]} {r.stderr[-900:]}')
    return (r.stdout + r.stderr).strip()


class Model(http.server.BaseHTTPRequestHandler):
    """Says "done"; for a line `USE <tool> <json> NOW` it calls that tool first and then says what came back."""
    def answer(s, o, kind):
        try: s.send_response(200); s.send_header('content-type', kind); s.send_header('content-length', str(len(o))); s.end_headers(); s.wfile.write(o)
        except OSError: pass
    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers.get('content-length', 0))) or '{}'); messages = b.get('messages', [])
        with lock: asked.append({'text': json.dumps(messages), 'tools': [t.get('name') or t.get('function', {}).get('name') for t in b.get('tools') or []]})
        if 'chat/completions' in s.path: return s.answer(json.dumps({'choices': [{'index': 0, 'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': 'the answer of the small one'}}]}).encode(), 'application/json')
        if 'count_tokens' in s.path: return s.answer(json.dumps({'input_tokens': 10}).encode(), 'application/json')
        last = messages[-1].get('content') if messages else ''
        parts = last if isinstance(last, list) else [{'type': 'text', 'text': last}]
        text, back = ' '.join(p.get('text', '') for p in parts if p.get('type') == 'text'), any(p.get('type') == 'tool_result' for p in parts)
        use = None if back else re.search(r'USE (\w+) (\{.*?\}) NOW', text)
        name = use and next((t for t in asked[-1]['tools'] if t.endswith(use[1])), None)
        block, stop = ({'type': 'tool_use', 'id': 'toolu_' + uuid.uuid4().hex[:20], 'name': name, 'input': json.loads(use[2])}, 'tool_use') if name else ({'type': 'text', 'text': 'done'}, 'end_turn')
        m = {'id': 'msg_' + uuid.uuid4().hex, 'type': 'message', 'role': 'assistant', 'model': b.get('model'), 'content': [], 'stop_reason': None, 'stop_sequence': None, 'usage': {'input_tokens': 10, 'output_tokens': 1}}
        if not b.get('stream'): return s.answer(json.dumps({**m, 'content': [block], 'stop_reason': stop}).encode(), 'application/json')
        first, delta = ({**block, 'input': {}}, {'type': 'input_json_delta', 'partial_json': use[2]}) if name else ({'type': 'text', 'text': ''}, {'type': 'text_delta', 'text': 'done'})
        ev = [('message_start', {'message': m}), ('content_block_start', {'index': 0, 'content_block': first}), ('content_block_delta', {'index': 0, 'delta': delta}),
              ('content_block_stop', {'index': 0}), ('message_delta', {'delta': {'stop_reason': stop, 'stop_sequence': None}, 'usage': {'output_tokens': 1}}), ('message_stop', {})]
        s.answer(''.join(f'event: {a}\ndata: {json.dumps({"type": a, **d})}\n\n' for a, d in ev).encode(), 'text/event-stream')
    def do_GET(s): s.answer(b'{}', 'application/json')
    do_HEAD = do_GET
    def log_message(s, *a): pass


SIGN_IN = {'claudeAiOauth': {'accessToken': 'made-up', 'expiresAt': 4102444800000, 'scopes': ['user:inference'], 'subscriptionType': 'max'}}
def write(path, v, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f: f.write(v if isinstance(v, str) else json.dumps(v))
    os.chmod(path, mode)
def settings(): return {'ANTHROPIC_BASE_URL': f'http://{HOST}:{MODEL}', 'LLM_BASE_URL': f'http://{HOST}:{MODEL}/v1', 'CHEPHERD_DEFAULT_MODEL': 'claude-opus-4-7', 'ENABLE_TOOL_SEARCH': 'false'}  # of the model, nothing else


class Plain:
    """`agenity run` as somebody types it who has just installed it"""
    state, cwd = HOME + '/.local/state/chepherd-v05', WORK
    def __init__(s, **more): s.more, s.p = more, None
    def run(s, *flags):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('CHEPHERD_', 'AGENITY_')) and k not in ('CI', 'GITHUB_ACTIONS')}
        s.p = subprocess.Popen([PROGRAM, 'run', *flags], env=env | settings() | s.more, cwd=WORK, stdin=subprocess.DEVNULL, stdout=open(f'{TOP}/log', 'a'), stderr=subprocess.STDOUT, start_new_session=True)
        if not wait(60, up): raise RuntimeError('the daemon does not answer:\n' + s.log()[-3000:])
        s.token = open(s.state + '/auth.printed').read().strip()
    def end(s):
        s.p.send_signal(signal.SIGTERM)
        try: s.p.wait(40)
        except subprocess.TimeoutExpired: s.p.kill(); s.p.wait()
    def alive(s): return s.p is not None and s.p.poll() is None
    def log(s): return open(TOP + '/log').read()


class Script:
    """the quick start of the README: scripts/start.sh"""
    state, cwd = HOME + '/.local/state/chepherd', '/home/chepherd/repos/proof'
    where = os.environ.get('SCRIPTS', 'scripts')
    def run(s, *flags):
        env = {**os.environ, 'CHEPHERD_IMAGE': os.environ['DAEMON_IMAGE'], 'CHEPHERD_PORT': str(WEB)}
        s.said = sh(s.where + '/start.sh', must=False, env=env, t=300)
        if not wait(60, up): raise RuntimeError('the daemon does not answer:\n' + s.said[-1500:] + s.log()[-3000:])
        s.token = open(s.state + '/auth.printed').read().strip()
    def end(s): s.said = sh(s.where + '/stop.sh', must=False, t=180); return s.said
    def alive(s): return any(l.split()[0] == 'chepherd' for l in ps())
    def id(s): return sh('podman', 'inspect', '--format', '{{.Id}}', 'chepherd', must=False)[:12]
    def log(s): return sh('podman', 'logs', 'chepherd', must=False)


def up():
    with urllib.request.urlopen(f'http://127.0.0.1:{WEB}/healthz', timeout=2) as r: return r.status == 200
def ps(): return [l for l in sh(CLI, 'ps', '-a', '--format', '{{.Names}} {{.Status}}', must=False).split('\n') if l]
def api(m, p, b=None, limit=90):
    q = urllib.request.Request(f'http://127.0.0.1:{WEB}{p}', data=json.dumps(b).encode() if b else None, method=m, headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + D.token})
    try: return json.load(urllib.request.urlopen(q, timeout=limit))
    except urllib.error.HTTPError as e: raise RuntimeError(f'{m} {p}: {e.code} {e.read().decode()[:900]}')
def agents(): return {s['name']: s for s in api('GET', '/api/v1/sessions')['sessions'] or []}
def wait(limit, ok, every=.3):
    t = time.time()
    while time.time() - t < limit:
        try:
            if v := ok(): return v
        except OSError: pass
        time.sleep(every)
    return None
def start(name, kind='claude-code'): return api('POST', '/api/v1/sessions', {'name': name, 'agent': kind, 'cwd': D.cwd, 'team': 'crew', 'role': 'worker'})
def attach(name): return connect(f'ws://127.0.0.1:{WEB}/api/v1/sessions/{name}/attach?token={D.token}', max_size=None)
def types(name, line, limit=90):
    n = len(asked)
    with attach(name) as ws: ws.send(line.encode()); time.sleep(1.5); ws.send(b'\r'); time.sleep(.5)
    return wait(limit, lambda: next((r for r in asked[n:] if r['tools'] and line in r['text'].replace('\\"', '"')), None))
def screen(name):
    text = b''
    try:
        with attach(name) as ws:
            while True: m = ws.recv(timeout=1.5); text += m if isinstance(m, bytes) else m.encode()
    except Exception: pass
    return ' '.join(re.sub(r'\x1b\[[0-9;?<>=]*[a-zA-Z]|\x1b\][^\x07]*\x07|\x1b.', ' ', text.decode(errors='replace')).split())[-500:]
def uses(name, tool, args, limit=60):
    n, once = len(asked), uuid.uuid4().hex[:8]
    if not types(name, f'USE {tool} {json.dumps(args)} NOW {once}'): return f'(the model did not hear {name}: {screen(name)})'
    got = wait(limit, lambda: next((r for r in asked[n:] if once in r['text'] and '"tool_result"' in r['text'].split(once)[-1]), None))
    return got['text'].split('"tool_result"')[-1][:1500] if got else f'(no answer of the tool: {screen(name)})'
def box(name): return next((x.split()[0] for x in ps() if x.split()[0].endswith('-' + name)), '')


PROBE = f'''import os, socket
def tcp(h, p):
    try: s = socket.create_connection((socket.gethostbyname(h), p), 4); s.sendall(b"GET / HTTP/1.0\\r\\n\\r\\n"); return "answers" if s.recv(99) else "closed"
    except Exception as e: return "no"
print("uid", os.getuid(), "| the model", tcp("{HOST}", {MODEL}), "| github.com", tcp("github.com", 80))
'''


def look(when, name='ann'):
    """the processes of the agent, its model and its folder"""
    if ENGINE != 'bare' and box(name):
        print(sh(CLI, 'inspect', '--format', '{{.HostConfig.NetworkMode}} user={{.Config.User}}', box(name), must=False), flush=True)
        print(sh(CLI, 'exec', box(name), 'sh', '-c', 'ps -eo pid,ppid,user,rss,args | cut -c1-150; id; ls -ld $HOME $HOME/.claude; git ls-remote -q https://github.com/agenity-org/agenity HEAD 2>&1 | head -2', must=False, t=60), flush=True)
        seen = sh(CLI, 'exec', box(name), 'python3', '-c', PROBE, must=False, t=90); print(seen, flush=True)
        out(f'{when}: the agent reaches its model and github.com', 'the model answers | github.com answers' in seen)
        out(f'{when}: it can write in its folder', None if CLI == 'podman' else 'WRITES' in sh(CLI, 'exec', box(name), 'sh', '-c', 'cd ' + D.cwd + ' && touch written-by-the-agent && echo WRITES; ls -ld . ; whoami; git -C . status 2>&1 | head -2', must=False), sh(CLI, 'exec', box(name), 'sh', '-c', 'cd ' + D.cwd + ' && touch written-by-the-agent && echo WRITES; ls -ld . ; whoami', must=False))


def tools(when, name='ann'):
    r = types(name, 'which tools are there ' + uuid.uuid4().hex[:6], 60); have = [t for t in r['tools'] if 'agenity' in t] if r else []
    out(f'{when}: {name} has the tools', len(have) > 20, len(have) if r else 'the model did not hear it: ' + screen(name)); return len(have) > 20


def starts(when, name, kind='claude-code'):
    """a person starts an agent; what does he read when it does not run?"""
    said = ''
    try: start(name, kind)
    except RuntimeError as e: said = 'the answer: ' + str(e)
    runs = wait(45, lambda: (agents().get(name) or {}).get('live') and any(l.startswith(box(name) or '-') and re.search(r' Up|running', l) for l in ps())) if not said else None
    time.sleep(5); a = agents().get(name) or {}
    runs = bool(runs and a.get('live'))
    out(f'{when}: {name} runs', runs, '' if runs else f'{said} | the list: ' + json.dumps({k: a.get(k) for k in ('live', 'exited', 'exit_code', 'last_output', 'note', 'state', 'reason', 'error') if a.get(k) not in (None, '')})[:700])
    if not runs:
        out(f'{when}: the inbox says', None, [m.get('body') for m in (api('GET', '/api/v1/inbox').get('messages') or [])][-2:])
        print('the log says:\n' + '\n'.join(l[:400] for l in D.log().split('\n') if name in l and ('rror' in l or 'fail' in l or 'FAIL' in l or 'probe' in l or 'agent' in l))[-2500:], flush=True)
    return runs


def talks(when):
    word = 'word-' + uuid.uuid4().hex[:8]; n = len(asked)
    sent = uses('ann', 'send_to_session', {'name': 'bob', 'body': word}); task = re.search(r'taskI[dD][^0-9a-f]*([0-9a-f-]{36})', sent)
    out(f'{when}: ann sends a message', bool(task), 'sent' if task else sent)
    if task:
        got = wait(60, lambda: next((r for r in asked[n:] if task[1] in r['text'] and 'agenity-knock' in r['text'].split(task[1])[0][-80:]), None))
        out(f'{when}: bob hears of it and reads it', bool(got) and word in uses('bob', 'get_task', {'taskID': task[1]}))


def plain():
    global D
    D = Plain(); D.run(); print(D.log()[-2500:].replace(D.token, '(token)'), flush=True)
    said = sh(PROGRAM, 'doctor', must=False, t=180); print(said, flush=True); out('agenity doctor says that agents reach the tools', 'reaches them' in said)
    if not starts('agenity run', 'ann'): return
    time.sleep(8); look('agenity run')
    if tools('agenity run') and starts('agenity run', 'bob'):
        time.sleep(8); talks('agenity run')
        for kind in 'lean-coder', 'gemini-cli', 'copilot':
            if kind == 'lean-coder' and starts('agenity run', kind, kind):
                time.sleep(3); n = len(asked); uses('ann', 'send_to_session', {'name': kind, 'body': 'a question for ' + kind})
                out(f'agenity run: {kind} reads its task', bool(wait(45, lambda: next((r for r in asked[n:] if f'a question for {kind}' in r['text'] and 'USE' not in r['text']), None))), screen(kind)[-250:])
                api('DELETE', f'/api/v1/sessions/{kind}')
    try:
        api('POST', '/api/v1/sessions', {'name': 'sam', 'agent': 'claude-code', 'cwd': '/home/chepherd/repos/chepherd-admin/my-sandbox', 'provider_id': 'embedded', 'team': 'crew', 'role': 'worker'}); time.sleep(12)
        out('agenity run: an agent in the built-in sandbox of the launch page', bool((agents().get('sam') or {}).get('live')) and tools('agenity run, the sandbox', 'sam'), sh(CLI, 'exec', box('sam'), 'sh', '-c', 'cd /proc/1/cwd && pwd && git log --oneline | head -1 && touch written && echo WRITES', must=False))
        api('DELETE', '/api/v1/sessions/sam')
    except RuntimeError as e: out('agenity run: an agent in the built-in sandbox of the launch page', False, e)
    D.end(); D.run()
    back = wait(90, lambda: (agents().get('ann') or {}).get('live') and re.search(r' Up|running', ' '.join(l for l in ps() if l.startswith(box('ann') or '-')))); time.sleep(12)
    out('agenity run, started again: ann comes back', bool(back), agents().get('ann') if not back else '')
    if back: tools('agenity run, started again')


def missing():
    """docker without the agent image"""
    global D
    sh(CLI, 'tag', 'chepherd-agent:latest', 'keep:1'); sh(CLI, 'rmi', 'chepherd-agent:latest')
    try:
        D = Plain(); D.run()
        try: start('ann'); time.sleep(8); said = json.dumps(agents().get('ann'))
        except RuntimeError as e: said = str(e)
        out('without the agent image the start says how to build it', 'docker build -t chepherd-agent:latest' in said, said)
        out('and so does the terminal', 'docker build -t chepherd-agent:latest' in D.log())
    finally: sh(CLI, 'tag', 'keep:1', 'chepherd-agent:latest')


def rootless():
    """docker without root: an agent cannot work there, so the start says what to do"""
    global D
    D = Plain(); D.run(); want = 'docker runs without root here'
    try: start('ann'); time.sleep(8); said = json.dumps(agents().get('ann'))
    except RuntimeError as e: said = str(e)
    out('docker without root: the start says what to do', want in said, said)
    out('and so does the terminal', want in D.log())
    out('and agenity doctor', want in sh(PROGRAM, 'doctor', must=False, t=180), sh(PROGRAM, 'doctor', must=False, t=180)[-500:])


def host_alone():
    global D
    D = Plain(CHEPHERD_CONTAINER_NETWORK='host'); D.run()
    if starts('CHEPHERD_CONTAINER_NETWORK=host alone', 'ann'): time.sleep(8); tools('CHEPHERD_CONTAINER_NETWORK=host alone')


def script():
    """start.sh with a running agent, stop.sh, start.sh, and start.sh again as an update does it"""
    global D
    D = Script(); D.run(); print(D.said, flush=True)
    sh('podman', 'run', '-d', '--name', 'of-the-person', '--entrypoint', 'sleep', 'chepherd-agent:latest', '900')
    if not starts('scripts/start.sh', 'ann'): return
    time.sleep(8); look('scripts/start.sh'); tools('scripts/start.sh'); first = D.id()
    said = D.end(); print(said, flush=True); left = ps()
    out('scripts/stop.sh ends a running Agenity and its agents', not any('chepherd' in l for l in left) and 'chepherd stopped' in said, f'it says: {said[-300:]}; left: {left}')
    out('scripts/stop.sh leaves another container of the person alone', any(l.startswith('of-the-person') for l in left))
    if any('chepherd' in l for l in left): print(sh('podman', 'rm', '-f', 'chepherd', must=False), flush=True); sh('podman', 'rm', '-f', *[l.split()[0] for l in left if 'chepherd-agent' in l], must=False); sh('podman', 'rm', '-f', 'chepherd', must=False)
    said = D.end(); out('scripts/stop.sh with nothing there says so', 'was not running' in said, said)
    D.run(); back = wait(90, lambda: (agents().get('ann') or {}).get('live') and box('ann')); time.sleep(12)
    out('scripts/start.sh again: ann comes back', bool(back), agents().get('ann') if not back else '')
    if not back: starts('scripts/start.sh again', 'ann')
    second = D.id(); tools('scripts/start.sh again')
    try: D.run()
    except RuntimeError as e: D.said = str(e)
    third = D.id(); time.sleep(3)
    out('scripts/start.sh over a running Agenity with an agent replaces it', third not in ('', second) and first != second, f'{second} -> {third}; it says: {D.said[-400:]}')
    back = wait(90, lambda: (agents().get('ann') or {}).get('live') and box('ann')); time.sleep(12)
    if tools('after the update'): out('after the update: ann comes back', bool(back))
    out('scripts/start.sh leaves another container of the person alone', any(l.startswith('of-the-person') for l in ps()))


def said_of(*c, t=60): return sh(*c, must=False, t=t)
def leftovers(): return [l for l in ps() if 'chepherd-agent-' in l]


class AsRoot(Plain):
    state = '/root/.local/state/chepherd-v05'
    def run(s, *flags):
        env = settings() | s.more | {'HOME': '/root', 'PATH': os.environ['PATH']}
        s.p = subprocess.Popen(['sudo', '-n', 'env', '-i', *[f'{k}={v}' for k, v in env.items()], PROGRAM, 'run', *flags], cwd=WORK, stdin=subprocess.DEVNULL, stdout=open(f'{TOP}/log', 'a'), stderr=subprocess.STDOUT, start_new_session=True)
        if not wait(60, up): raise RuntimeError('the daemon does not answer:\n' + s.log()[-3000:])
        s.token = said_of('sudo', 'cat', s.state + '/auth.printed')
    def end(s): said_of('sudo', 'pkill', '-TERM', '-f', PROGRAM + ' run'); s.p.wait(40)


def asroot():
    """the daemon run by root, as on many a server"""
    global D
    said_of('sudo', 'mkdir', '-p', '/root/.claude'); said_of('sudo', 'cp', HOME + '/.claude/.credentials.json', '/root/.claude/'); said_of('sudo', 'cp', HOME + '/.claude.json', '/root/')
    D = AsRoot(); D.run(); print(D.log()[-1500:].replace(D.token, '(token)'), flush=True)
    said = said_of('sudo', 'env', 'HOME=/root', PROGRAM, 'doctor', t=180); print(said, flush=True); out('root: doctor', None, 'reaches them' in said)
    if starts('run by root', 'ann'): tools('run by root')


def names():
    """what the programs of the image do under a number that has no name there"""
    test = '''whoami; id; ssh -o BatchMode=yes -o StrictHostKeyChecking=no -T git@github.com 2>&1 | tail -1
node -e 'try{console.log("node userInfo", require("os").userInfo().username)}catch(e){console.log("node userInfo:", e.message)}'
python3 -c 'import getpass; print("getuser", getpass.getuser())' 2>&1 | tail -1
cd "$HOME"; git init -q r 2>&1 | head -1; cd r; touch a; git add a; git commit -qm x 2>&1 | tail -2
for p in claude gemini qwen-code copilot opencode aider lean-coder; do printf '%s: ' $p; timeout 60 $p --version < /dev/null 2>&1 | tail -1 | cut -c1-200; done'''
    for who in (f'{os.getuid()}:{os.getgid()}', '1000:1000'):
        home = f'{TOP}/home-{who[:4]}'; os.makedirs(home, exist_ok=True); os.chmod(home, 0o777)
        print(f'RESULT names | {who}\n' + said_of(CLI, 'run', '--rm', '--user', who, '-e', 'HOME=/home/agent', '-v', home + ':/home/agent', '--entrypoint', 'sh', 'chepherd-agent:latest', '-c', test, t=600), flush=True)


def ctrlc():
    """the end of the daemon with agents of three kinds: what is left, and after how long"""
    global D
    D = Plain(); D.run()
    for n, k in ('ann', 'claude-code'), ('sue', 'sovereign-shell'), ('lea', 'lean-coder'): starts('the end', n, k)
    time.sleep(5); t = time.time(); D.end(); took = time.time() - t; now = leftovers()
    out('the end of the daemon', None, f'{took:.1f} seconds; containers left at that moment: {now}')
    time.sleep(15); out('no container is left 15 seconds later', not leftovers(), leftovers())
    print('\n'.join(l for l in D.log().split('\n') if 'chepherd-stop' in l)[-2500:], flush=True)
    D.run(); time.sleep(30); out('after the next start', None, {n: (a.get('live'), a.get('note')) for n, a in agents().items()}); print(leftovers(), flush=True)


def crash():
    """the daemon is killed; the containers go on; the next start"""
    global D
    D = Plain(); D.run(); starts('before the crash', 'ann'); time.sleep(8); tools('before the crash')
    D.p.kill(); D.p.wait(); time.sleep(3); left = leftovers(); b = box('ann')
    out('after kill -9 of the daemon', None, f'{left}; tools: {said_of(CLI, "exec", b, "curl", "-sS", "-m", "5", "http://127.0.0.1:9090/mcp/healthz")}')
    D.run(); back = wait(90, lambda: (agents().get('ann') or {}).get('live')); time.sleep(15)
    out('after the crash: ann comes back', bool(back), leftovers()); tools('after the crash')


def onenet():
    """two agents in the network of one container of the person (a tunnel, for example)"""
    global D
    said_of(CLI, 'run', '-d', '--name', 'of-the-person', '--entrypoint', 'sleep', 'chepherd-agent:latest', '3000')
    D = Plain(CHEPHERD_CONTAINER_NETWORK='container:of-the-person'); D.run()
    starts('one network', 'ann'); starts('one network', 'bob'); time.sleep(8)
    look = lambda n: said_of(CLI, 'exec', box(n), 'curl', '-sS', '-m', '5', 'http://127.0.0.1:9090/mcp/healthz')
    out('one network: ann', look('ann') == 'ok', look('ann')); out('one network: bob', look('bob') == 'ok', look('bob'))
    api('DELETE', '/api/v1/sessions/ann'); time.sleep(6)
    out('one network: bob, after ann was removed', look('bob') == 'ok', look('bob'))


def sandbox_net():
    """the built-in sandbox when the person has set a network"""
    global D
    D = Plain(CHEPHERD_CONTAINER_NETWORK='host'); D.run(); t = time.time()
    try:
        api('POST', '/api/v1/sessions', {'name': 'sam', 'agent': 'claude-code', 'cwd': '/home/chepherd/repos/chepherd-admin/my-sandbox', 'provider_id': 'embedded', 'team': 'crew', 'role': 'worker'}, 200); time.sleep(12)
        out('the sandbox with CHEPHERD_CONTAINER_NETWORK=host', bool((agents().get('sam') or {}).get('live')), f'{time.time() - t:.0f} s')
    except Exception as e: out('the sandbox with CHEPHERD_CONTAINER_NETWORK=host', False, f'{time.time() - t:.0f} s: {e}')
    print(said_of(CLI, 'ps', '-a'), said_of('podman', 'ps', '-a'), flush=True); said_of('podman', 'rm', '-f', 'chepherd-gitea')


def private():
    """the program with the mode of a machine where only the person may read it (umask 077)"""
    global D, PROGRAM
    was, PROGRAM = PROGRAM, HOME + '/.local/bin/only-mine'; sh('cp', was, PROGRAM); os.chmod(PROGRAM, 0o700)
    try:
        D = Plain(); D.run(); said = said_of(PROGRAM, 'doctor', t=180); print(said, flush=True)
        if starts('program with mode 700', 'ann'): time.sleep(8); tools('program with mode 700')
    finally: PROGRAM = was


def homes():
    """an agent of 0.9.9 with podman, then this version on the same folder"""
    global D, PROGRAM
    was, PROGRAM = PROGRAM, os.path.expanduser('~/.local/bin/chepherd-old')
    D = Plain(CHEPHERD_CONTAINER_NETWORK='host'); D.run(); starts('0.9.9', 'ann'); time.sleep(8); D.end(); time.sleep(6); print('0.9.9 leaves', leftovers(), said_of('ls', '-ln', D.state, D.state + '/agents/ann'), flush=True)
    PROGRAM = was; D = Plain(); D.run(); time.sleep(10); have = agents().get('ann'); out('the agent of 0.9.9 after the update', None, have and {k: have.get(k) for k in ('live', 'note', 'state')})
    if not (have or {}).get('live'):
        try: api('DELETE', '/api/v1/sessions/ann')
        except RuntimeError as e: print(e)
        starts('this version on the folder of 0.9.9', 'ann')
    time.sleep(8); tools('this version on the folder of 0.9.9')


def first():
    """the first program of a container alone"""
    dir = TOP + '/sock'; os.makedirs(dir, exist_ok=True); import socket
    if os.path.exists(dir + '/s'): os.remove(dir + '/s')
    l = socket.socket(socket.AF_UNIX); l.bind(dir + '/s'); os.chmod(dir + '/s', 0o666); l.listen(5)
    def serve():
        while True:
            c, _ = l.accept(); c.recv(999); c.sendall(b'HTTP/1.0 200 OK\r\n\r\nhere'); c.close()
    threading.Thread(target=serve, daemon=True).start()
    def go(*c, more=(), t=60): return subprocess.run([CLI, 'run', '--rm', '--security-opt', 'label=disable', '-v', PROGRAM + ':' + PROGRAM + ':ro', '-v', dir + ':/run/agenity:ro', *more, 'chepherd-agent:latest', *c], capture_output=True, text=True, timeout=t)
    w = [PROGRAM, 'with-tools-port', '9090', '/run/agenity/s']
    r = go(*w, 'bash', '-c', 'exit 7'); out('exit code of the agent', r.returncode == 7, r.returncode)
    r = go(*w, 'no-such-program'); out('no such program', None, f'{r.returncode} {r.stderr[-300:]}')
    r = go(*w, 'bash', '-c', 'curl -sS 127.0.0.1:9090; echo; ps -eo pid,ppid,sid,stat,rss,args; pkill -f "with-tools-port /run"; sleep .5; ps -eo pid,ppid,stat,args; curl -sS 127.0.0.1:9090; echo "curl $?"'); print('RESULT the small process ends:\n' + r.stdout + r.stderr, flush=True)
    r = go(*w, 'bash', '-c', 'grep -E "Sig(Blk|Ign|Cgt)|NoNewPrivs|CapEff" /proc/self/status; ulimit -n'); q = go('bash', '-c', 'grep -E "Sig(Blk|Ign|Cgt)|NoNewPrivs|CapEff" /proc/self/status; ulimit -n')
    out('signals and limits of the agent are the same with it and without', r.stdout == q.stdout, r.stdout + '|' + q.stdout)
    r = go(PROGRAM, 'with-tools-port', '9090', '/run/agenity/s', 'node', '-e', 'process.on("SIGTERM",()=>{console.log("heard");process.exit(3)});setTimeout(()=>process.kill(process.pid,"SIGTERM"),500);setInterval(()=>{},1000)'); out('a signal reaches the agent', r.returncode == 3 and 'heard' in r.stdout, r.stdout + str(r.returncode))
    r = go(*w, 'bash', '-c', 'sleep 1 & wait; echo waited'); out('`wait` of a shell ends', 'waited' in r.stdout, r.stdout + r.stderr)
    r = go(*w, 'python3', '-c', 'import os\nos.fork() or os._exit(0)\nprint(os.wait())\nimport signal; signal.alarm(3)\ntry: os.wait()\nexcept ChildProcessError as e: print("no more children", e)'); out('a program that waits for all its children', None, f'{r.returncode} {r.stdout}{r.stderr}')
    r = go(*w, 'python3', '-m', 'http.server', '9090', '--bind', '127.0.0.1', t=20); out('an agent that wants port 9090 itself', None, r.stderr[-200:])


def sharing():
    """stop.sh and a container of the person that shares the network of Agenity"""
    global D
    D = Script(); D.run(); starts('scripts/start.sh', 'ann'); time.sleep(4)
    print(said_of('podman', 'run', '-d', '--name', 'of-the-person', '--network', 'container:chepherd', '--entrypoint', 'sleep', 'chepherd-agent:latest', '900'), flush=True)
    r = subprocess.run([Script.where + '/stop.sh'], capture_output=True, text=True)
    out('stop.sh: the container of the person that shares the network', None, f'exit {r.returncode}, it says {r.stdout!r} {r.stderr!r}; left: {ps()}')


def many():
    """stop.sh and start.sh with ten agents that do not end by themselves"""
    global D
    D = Script(); D.run(); ns = [f'sue{i}' for i in range(10)]
    for n in ns: start(n, 'sovereign-shell')
    time.sleep(15); print(len(leftovers()), 'containers', flush=True); t = time.time()
    r = subprocess.run([Script.where + '/stop.sh'], capture_output=True, text=True); took = time.time() - t
    out('stop.sh with ten agents', r.returncode == 0 and not [l for l in ps() if 'chepherd' in l], f'{took:.0f} s, exit {r.returncode}, {r.stdout!r} {r.stderr!r}, left {ps()}')
    D.run(); time.sleep(60); out('they come back', None, {n: a.get('live') for n, a in agents().items()})


def own_claude():
    """a person who has Claude Code on the machine, where its own installer puts it: ~/.local/bin/claude"""
    global D
    mine = HOME + '/.local/bin/claude'; write(mine, '#!/bin/sh\necho 2.1.357 "(Claude Code)"\n', 0o755)
    try:
        D = Plain(PATH=HOME + '/.local/bin:' + os.environ['PATH']); D.run(); said = said_of(PROGRAM, 'doctor', t=180); print(said, flush=True)
        if starts('claude in ~/.local/bin', 'ann'): time.sleep(8); tools('claude in ~/.local/bin')
        else: print(said_of(CLI, 'logs', box('ann'))[-800:], said_of(CLI, 'inspect', '--format', '{{json .Config.Cmd}} {{.State.ExitCode}}', box('ann'))[:900], flush=True)
    finally: os.remove(mine)


def number():
    """what the programs of the image do under a number that has no name there"""
    test = '''whoami; id; ssh -o BatchMode=yes -o StrictHostKeyChecking=no -T git@github.com 2>&1 | tail -1
node -e 'try{console.log("node userInfo", require("os").userInfo().username)}catch(e){console.log("node userInfo:", e.message)}'
python3 -c 'import getpass; print("getuser", getpass.getuser())' 2>&1 | tail -1
cd "$HOME"; git init -q r 2>&1 | head -1; cd r; touch a; git add a; git commit -qm x 2>&1 | tail -2
for p in claude gemini qwen-code copilot opencode aider lean-coder; do printf '%s: ' $p; timeout 60 $p --version < /dev/null 2>&1 | tail -1 | cut -c1-200; done'''
    for who in (f'{os.getuid()}:{os.getgid()}', '1000:1000'):
        home = f'{TOP}/home-{who[:4]}'; os.makedirs(home, exist_ok=True); os.chmod(home, 0o777)
        r = subprocess.run([CLI, 'run', '--rm', '--user', who, '-e', 'HOME=/home/agent', '-v', home + ':/home/agent', '--entrypoint', 'sh', 'chepherd-agent:latest', '-c', test], capture_output=True, text=True, timeout=600)
        print(f'RESULT number | {who} exit {r.returncode}\n{r.stdout}{r.stderr}', flush=True)


def children():
    """an agent that waits until it has no child any more: with the small process and without"""
    wait_all = 'import os\nos.fork() or os._exit(0)\ntry:\n  while True: print("ended", os.wait()[0], flush=True)\nexcept ChildProcessError as e: print("no more children", flush=True)'
    s = f'{TOP}/sock3'; os.makedirs(s, exist_ok=True)
    for how, front in ('without', []), ('with', [PROGRAM, 'with-tools-port', '9090', '/run/agenity/s']):
        c = [CLI, 'run', '--rm', '--name', 'chepherd-children', '--security-opt', 'label=disable', '-v', f'{PROGRAM}:{PROGRAM}:ro', '-v', f'{s}:/run/agenity:ro', 'chepherd-agent:latest', *front, 'python3', '-c', wait_all]
        try: r = subprocess.run(c, capture_output=True, text=True, timeout=25); print('RESULT children', how, '| exit', r.returncode, (r.stdout + r.stderr).split('\n'), flush=True)
        except subprocess.TimeoutExpired as e: print('RESULT children', how, '| still waits after 25 s:', e.stdout, flush=True); subprocess.run([CLI, 'rm', '-f', 'chepherd-children'], capture_output=True)


def theend():
    """Ctrl-C with a shell and a program that ignore SIGTERM: is a container still at work a minute later?"""
    global D
    D = Plain(); D.run()
    for n, k in ('sue', 'sovereign-shell'), ('lea', 'lean-coder'): starts('the end', n, k)
    b = box('sue'); time.sleep(4)
    subprocess.run([CLI, 'exec', '-d', b, 'sh', '-c', 'while date +%s > /tmp/at-work; do sleep 1; done'])
    time.sleep(2); t = time.time(); D.end(); print(f'RESULT theend | the daemon ended after {time.time() - t:.1f} s', flush=True)
    for s in 5, 20, 60:
        time.sleep(max(0, t + 10 + s - time.time()))
        alive = subprocess.run(['pgrep', '-af', 'conmon.*sue|lean-coder|at-work'], capture_output=True, text=True).stdout
        print(f'RESULT theend | {s} s after its end: {[l for l in ps() if "agent" in l]}\nprocesses: {alive[:900]}', flush=True)
    # is it the pipe? the engine's `stop` with a reader that is gone, as after the end of the daemon, and with one that stays
    for how in 'gone', 'there':
        c = f'of-the-person-{how}'; subprocess.run([CLI, 'run', '-d', '--name', c, '--entrypoint', 'sleep', 'chepherd-agent:latest', '600'], capture_output=True)
        p = subprocess.Popen([CLI, 'stop', '--time', '3', c], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if how == 'gone': p.stdout.close()
        else: print(p.stdout.read())
        code = p.wait(60); time.sleep(5)
        print(f'RESULT theend | stop, the reader {how}: exit {code}; {[l for l in ps() if c in l]}', flush=True)


os.makedirs(TOP, exist_ok=True); write(WORK + '/README', 'x', 0o644); write(HOME + '/repos/proof/README', 'x', 0o644)
write(HOME + '/.claude/.credentials.json', SIGN_IN); write(HOME + '/.claude.json', {'hasCompletedOnboarding': True, 'bypassPermissionsModeAccepted': True, 'autoPermissionsNotificationCount': 99})
for host, port, h in (('0.0.0.0', MODEL, Model),): threading.Thread(target=http.server.ThreadingHTTPServer((host, port), h).serve_forever, daemon=True).start()
class Late(Exception): pass
def late(*a): raise Late('it takes too long')
signal.signal(signal.SIGALRM, late)
for part in PARTS:
    print('==', part, time.strftime('%H:%M:%S'), flush=True); signal.alarm(900)
    try: globals()[part]()
    except Exception as e: out(part, False, f'could not be checked: {type(e).__name__}: {str(e)[:1500]}')
    finally:
        signal.alarm(200)
        if D and part != 'script': print('the end of the log:', re.sub(r'(?m)^(?!.*(warn|rror|ail|REJECT|note|tool)).*\n', '', D.log())[-2500:].replace(getattr(D, 'token', '') or '\0', '(token)'), flush=True)
        if D and D.alive():
            try:
                for a in agents(): api('DELETE', '/api/v1/sessions/' + a)
            except Exception as e: print('the agents stay:', e)
            D.end()
        names = [l.split()[0] for l in ps() if 'chepherd' in l or 'of-the-person' in l]
        for _ in range(2): names and sh(CLI, 'rm', '-f', *names, must=False)
        signal.alarm(0)
print('BAD:', bad or 'nothing'); sys.exit(bool(bad and STRICT))
