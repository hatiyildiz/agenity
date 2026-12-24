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
        with lock: asked.append({'text': json.dumps(messages), 'system': json.dumps(b.get('system', '')), 'tools': [t.get('name') or t.get('function', {}).get('name') for t in b.get('tools') or []]})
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
    def __init__(s, program=PROGRAM, **more): s.program, s.more, s.p = program, more, None
    def run(s, *flags):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('CHEPHERD_', 'AGENITY_')) and k not in ('CI', 'GITHUB_ACTIONS')}
        if s.program == PROGRAM: env['PATH'] = f'{HOME}/person:{HOME}/.local/bin:' + env['PATH']
        s.p = subprocess.Popen([s.program, 'run', *flags], env=env | settings() | s.more, cwd=WORK, stdin=subprocess.DEVNULL, stdout=open(f'{TOP}/log', 'a'), stderr=subprocess.STDOUT, start_new_session=True, umask=int(os.environ.get('UMASK', '022'), 8))
        if not wait(60, up): raise RuntimeError('the daemon does not answer:\n' + s.log()[-3000:])
        s.token = open(s.state + '/auth.printed').read().strip()
    def end(s, sign=signal.SIGTERM):
        s.p.send_signal(sign)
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
        out(f'{when}: it can write in its folder', None if isinstance(D, Script) else 'WRITES' in sh(CLI, 'exec', box(name), 'sh', '-c', 'cd ' + D.cwd + ' && touch written-by-the-agent && echo WRITES; ls -ld . ; whoami; git -C . status 2>&1 | head -2', must=False), sh(CLI, 'exec', box(name), 'sh', '-c', 'cd ' + D.cwd + ' && touch written-by-the-agent && echo WRITES; ls -ld . ; whoami', must=False))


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
    if starts('agenity run', 'shell', 'sovereign-shell'): pass
    since = time.time(); D.end(signal.SIGINT); left = [l for l in ps() if 'chepherd-agent' in l]
    out('Ctrl-C ends the agents, also a shell, before Agenity ends', not left, f'after {time.time() - since:.1f} s; left: {left}')
    D.run(); api('DELETE', '/api/v1/sessions/shell') if 'shell' in agents() else None
    back = wait(90, lambda: (agents().get('ann') or {}).get('live') and re.search(r' Up|running', ' '.join(l for l in ps() if l.startswith(box('ann') or '-')))); time.sleep(12)
    out('agenity run, started again: ann comes back', bool(back), agents().get('ann') if not back else '')
    if back: tools('agenity run, started again')


def lines(log): return re.findall(r'(?m)^\[(chepherd-spawn-briefing|chepherd-mcp-flavor)\] (\S+): wrote (\d+) of (\d+) files$', log)
def briefing(name): return sh(CLI, 'exec', box(name), 'cat', '/home/agent/.claude/CLAUDE.md', must=False)
def hears(name, word, key='text'):
    r = types(name, 'what do you know ' + uuid.uuid4().hex[:6]); return bool(r) and word in r[key]


def crew(when):
    """ann runs, bob joins: does ann's briefing name him?"""
    at = len(D.log())
    if not starts(when, 'bob'): return
    named = wait(12, lambda: '`bob`' in briefing('ann')); log = D.log()[at:]
    return bool(named), [' '.join(x) for x in lines(log)], [l[-160:] for l in log.split('\n') if 'ermission denied' in l][:3]


def renewal(when):
    """The sign-in in ann's home ends soon, the one of the account does not: the daemon brings her that one. It looks every five minutes."""
    inside = lambda command, **k: subprocess.run([CLI, 'exec', '-i', box('ann'), 'sh', '-c', command], capture_output=True, text=True, timeout=60, **k).stdout
    soon = json.dumps({'claudeAiOauth': {**SIGN_IN['claudeAiOauth'], 'expiresAt': int((time.time() + 600) * 1000)}})
    inside('cat > ~/.claude/.credentials.json', input=soon); there = inside('id -u; stat -c "%u %a" ~/.claude/.credentials.json', input='')
    renewed = wait(330, lambda: str(SIGN_IN['claudeAiOauth']['expiresAt']) in inside('cat ~/.claude/.credentials.json', input=''), 5)
    out(f'{when}: a sign-in that ends soon is renewed in the running agent', bool(renewed), str([l[-160:] for l in D.log().split('\n') if 'cred-refresh' in l][-2:]))
    now = inside('id -u; stat -c "%u %a" ~/.claude/.credentials.json', input='').split()
    out(f'{when}: and it belongs to the agent alone', len(now) == 3 and now[0] == now[1] and now[2] == '600', f'before {there.split()}, now {now}')


def homes():
    """what the daemon writes and reads in the homes after the first start, and what the version before (OLD) left there"""
    global D
    me, old, word = os.getuid(), os.environ.get('OLD'), 'word-' + uuid.uuid4().hex[:8]
    owner = lambda p: f'{os.lstat(p).st_uid}:{os.lstat(p).st_mode & 0o777:o}'
    if old:
        D = Plain(os.path.abspath(old)); D.run()
        if not starts('the version before', 'ann'): return
        time.sleep(8); types('ann', 'keep in mind ' + word); time.sleep(3)
        out('the version before: bob joins, does the briefing of ann name him, what was written, what was refused', None, crew('the version before'))
        if ENGINE == 'podman':
            for p in 'key', 'folder/key': write(f'{HOME}/outside/{p}', 'x', 0o644)
            sh('podman', 'unshare', 'chown', '-R', '7:7', HOME + '/outside')
            links = sh(CLI, 'exec', box('ann'), 'sh', '-c', f'ln -s {HOME}/outside ~/all && ln -s {HOME}/outside/key ~/.claude/key && ln -s {HOME}/outside/folder ~/.claude/folder && echo LINKED', must=False)
            outside = {p: owner(p) for p in glob.glob(HOME + '/outside/**', recursive=True)}; print(links, outside, flush=True)
        D.end(); print(sh('ls', '-ln', D.state + '/agents/ann', must=False), flush=True); before_lines = len(lines(D.log()))
    since = time.time(); D = Plain(); D.run(); print(f'the daemon answers after {time.time() - since:.1f} s', flush=True)
    if old:
        back = wait(180, lambda: all((agents().get(n) or {}).get('live') for n in ('ann', 'bob'))); time.sleep(12); a = agents().get('ann') or {}
        out('after the update: both come back, and ann with her conversation', bool(back) and a.get('resumed') and hears('ann', word), {k: a.get(k) for k in ('came_back', 'resumed', 'note', 'coming_back')})
        api('DELETE', '/api/v1/sessions/bob')
    else:
        if not starts('the homes', 'ann'): return
        time.sleep(8); types('ann', 'keep in mind ' + word); time.sleep(3)
    if old and ENGINE == 'podman':
        now = {p: owner(p) for p in outside}; home = f'{D.state}/agents/ann/home'
        strange = sh('sh', '-c', f'find {D.state}/agents {D.state}/workspaces ! -user {me} 2>/dev/null | head -5', must=False)
        out('all that the version before left is the person\'s', not strange, strange)
        out('what the links of an agent lead to keeps its owner', 'LINKED' in links and len(outside) > 3 and now == outside and all(int(o.split(':')[0]) != me for o in now.values()), now)
        out('and the links are there', all(os.path.islink(f'{home}/{x}') for x in ('all', '.claude/key', '.claude/folder')))
    out('a home belongs to the person', os.lstat(f'{D.state}/agents/ann/home').st_uid == me, owner(f'{D.state}/agents/ann/home') + f', the person is {me}')
    got = crew('the homes') or (False, [], [])
    out('bob joins, and the briefing of ann, who runs, names him', got[0], got[1:])
    seen = sh(CLI, 'exec', box('ann'), 'sh', '-c', 'cat ~/.claude/CLAUDE.md; touch ~/.claude/mine && echo WRITES', must=False)
    out('ann sees that in her container and can write beside it', '`bob`' in seen and 'WRITES' in seen, seen[-100:])
    a = agents()['ann']; out('the dashboard knows the model and the length of her conversation', bool(a.get('model')) and a.get('context_tokens', 0) > 0, {k: a.get(k) for k in ('model', 'context_size', 'context_tokens')})
    api('POST', '/api/v1/memberships', {'Agent': 'ann', 'Team': 'crew', 'Role': 'reviewer'})
    api('POST', '/api/v1/sessions/ann/poke-prompt', {'Prompt': 'the-new-briefing-' + word}); time.sleep(4)
    api('POST', '/api/v1/sessions/ann/restart', limit=120); time.sleep(12)
    out('the role in the briefing is the one of the start, on every engine', None, re.findall(r'\*\*Role\*\*.*', briefing('ann')))
    out('and she knows the new instructions', hears('ann', 'the-new-briefing-' + word, 'system'))
    out('only the secrets of the running container are left', len(os.listdir(f'{D.state}/agents/ann/secrets')) == 1, os.listdir(f'{D.state}/agents/ann/secrets'))
    for kind in 'opencode', 'qwen-code':
        try: start(kind, kind); time.sleep(6); api('POST', f'/api/v1/sessions/{kind}/restart', limit=120); time.sleep(4)
        except RuntimeError as e: print(kind, e)
        out(f'{kind}: its settings and its briefing are written at the first start and at a restart', [x[2:] for x in lines(D.log()) if x[1] == kind][:4] and all(x[2] == x[3] for x in lines(D.log()) if x[1] == kind) and len([x for x in lines(D.log()) if x[1] == kind]) >= 4, [' '.join(x) for x in lines(D.log()) if x[1] == kind])
        try: api('DELETE', '/api/v1/sessions/' + kind)
        except RuntimeError as e: print(kind, e)
    renewal('the homes'); signed = f'{D.state}/agents/ann/home/.claude/.credentials.json'
    out('the renewed sign-in is the person\'s and closed for others', owner(signed) == f'{me}:600', owner(signed))
    word2 = 'word-' + uuid.uuid4().hex[:8]; types('ann', 'and this ' + word2); time.sleep(3)
    try: api('POST', '/api/v1/sessions/ann/handoff', {'Target': 'bob'}, 150); time.sleep(12); said = ''
    except RuntimeError as e: said = str(e)
    out('bob goes on with the conversation of ann after a handoff', not said and hears('bob', word2), said)
    D.end(); D.run(); back = wait(120, lambda: (agents().get('bob') or {}).get('live')); time.sleep(12)
    out('started again: bob comes back with it', bool(back) and hears('bob', word2), agents().get('bob', {}).get('note'))
    log = D.log(); mine = lines(log)
    if old: mine = mine[before_lines:]
    out('every briefing and every settings file was written as a whole', bool(mine) and all(x[2] == x[3] for x in mine), f'{len(mine)} times; not: {[" ".join(x) for x in mine if x[2] != x[3]][:5]}')
    refused = [l[:200] for l in log.split('\n') if 'ermission denied' in l]; print('refused in the whole log:', len(refused), refused[-3:], flush=True)


class Root(Plain):
    """somebody who runs Agenity as root"""
    state = '/root/.local/state/chepherd-v05'
    def run(s, *flags):
        env = settings() | s.more
        s.p = subprocess.Popen(['sudo', 'env', 'HOME=/root', *(f'{k}={v}' for k, v in env.items()), s.program, 'run', *flags], cwd=WORK, stdin=subprocess.DEVNULL, stdout=open(f'{TOP}/log', 'a'), stderr=subprocess.STDOUT, start_new_session=True)
        if not wait(60, up): raise RuntimeError('the daemon does not answer:\n' + s.log()[-3000:])
        s.token = sh('sudo', 'cat', s.state + '/auth.printed')
    def end(s): sh('sudo', 'pkill', '-TERM', '-f', '[' + s.program[0] + ']' + s.program[1:] + ' run', must=False); s.p.wait(60)


def as_root():
    """docker, and Agenity as root: what did the version before do, and what does this one say"""
    global D
    want = 'start Agenity as another user, one who may use docker'
    for f in '.claude/.credentials.json', '.claude.json': sh('sudo', 'install', '-D', '-m', '600', f'{HOME}/{f}', f'/root/{f}')
    if os.environ.get('OLD'):
        D = Root(os.path.abspath(os.environ['OLD'])); D.run()
        try: start('ann'); time.sleep(12); a = agents().get('ann') or {}; said = {k: a.get(k) for k in ('live', 'exited', 'exit_code', 'last_output', 'note', 'coming_back')}
        except RuntimeError as e: said = str(e)
        try: have = bool(isinstance(said, dict) and said['live']) and types('ann', 'which tools are there', 40)
        except Exception as e: have = None; print('ann has ended:', type(e).__name__)
        out('the version before, as root: does ann work', None, (len([x for x in have['tools'] if 'agenity' in x]) if have else 'no', said))
        out('and what is refused in her container', None, sh('sudo', 'docker', 'logs', '--tail', '8', box('ann'), must=False)[-500:] if box('ann') else '')
        for a in agents(): api('DELETE', '/api/v1/sessions/' + a)
        D.end()
    D = Root(); D.run()
    try: start('ann'); time.sleep(5); said = json.dumps(agents().get('ann'))
    except RuntimeError as e: said = str(e)
    out('as root the start says what to do', want in said, said); out('and so does the terminal', want in D.log()); D.end()
    sh('sudo', 'mkdir', '-p', '-m', '755', '/root/a-home')
    said = sh('sudo', 'docker', 'run', '--rm', '-v', '/root/a-home:/home/agent:rw', '--entrypoint', 'touch', 'chepherd-agent:latest', '/home/agent/x', must=False)
    out('an agent cannot write into a home of root', 'denied' in said, said)
    said = sh('sudo', PROGRAM, 'doctor', must=False, t=180); out('agenity doctor as root says what to do', want in said, said[-500:])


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
    try:
        api('POST', '/api/v1/sessions', {'name': 'sam', 'agent': 'claude-code', 'cwd': '/home/chepherd/repos/chepherd-admin/my-sandbox', 'provider_id': 'embedded', 'team': 'crew', 'role': 'worker'}); time.sleep(12)
        out('CHEPHERD_CONTAINER_NETWORK=host: the built-in sandbox', bool((agents().get('sam') or {}).get('live')) and tools('CHEPHERD_CONTAINER_NETWORK=host, the sandbox', 'sam'))
    except RuntimeError as e: out('CHEPHERD_CONTAINER_NETWORK=host: the built-in sandbox', False, e)
    out('and no Git server is started for it', not any('gitea' in l for l in ps()), ps())
    env = {**os.environ, 'CHEPHERD_CONTAINER_NETWORK': 'host'}
    said = sh(PROGRAM, 'doctor', must=False, t=180, env=env); out('agenity doctor in the network of the machine', 'reaches them' in said, said[-300:])


def events(kind): return [e.get('body') for e in (api('GET', '/api/v1/events').get('events') or []) if e.get('kind') == kind]


def copy():
    """the first start with an image: what does the person see while podman copies it?"""
    global D
    D = Plain(); D.run(); at = len(D.log()); since = time.time(); seen = {}
    def watch():
        while 'end' not in seen:
            if 'line' not in seen and 'podman makes the image of the agents ready' in D.log()[at:]: seen['line'] = time.time() - since
            if 'event' not in seen and events('agent-image'): seen['event'] = time.time() - since
            time.sleep(.2)
    w = threading.Thread(target=watch, daemon=True); w.start()
    try: start('ann')
    except RuntimeError as e: out('the first start', False, e)
    seen['answer'] = time.time() - since; runs = starts('the first start', 'bob'); time.sleep(20); seen['end'] = 0; w.join(); print(seen, flush=True)
    out('the terminal says it before the wait', seen.get('line', 99) < 2, f'the line after {seen.get("line", -1):.1f} s, the agent after {seen["answer"]:.1f} s')
    out('the dashboard says it when it takes more than 3 s', ('event' in seen) == (seen['answer'] > 3.5), f'after {seen.get("event", -1):.1f} s: {events("agent-image")}')
    a = agents().get('ann') or {}; false = [l[:200] for l in D.log()[at:].split('\n') if 'failed to start' in l or '[failure]' in l]
    out('nobody says meanwhile that the agent failed', bool(a.get('live')) and not false, false or a.get('note'))
    api('DELETE', '/api/v1/sessions/bob'); n = len(events('agent-image')); since = time.time(); runs = starts('the second start', 'bob')
    out('a later start says nothing of it', len(events('agent-image')) == n, f'{time.time() - since:.1f} s')


def full():
    """the disk has no room for the copy"""
    global D
    size = int(sh('podman', 'image', 'inspect', '--format', '{{.Size}}', 'chepherd-agent:latest')); small = HOME + '/small'; conf = HOME + '/.config/containers/storage.conf'
    sh('podman', 'save', '-o', HOME + '/image.tar', 'chepherd-agent:latest', t=600)
    os.makedirs(small, exist_ok=True); sh('truncate', '-s', str(int(size * 1.35)), HOME + '/small.img'); sh('mkfs.ext4', '-q', '-m', '0', HOME + '/small.img'); sh('sudo', 'mount', '-o', 'loop', HOME + '/small.img', small); sh('sudo', 'chown', f'{os.getuid()}', small)
    was = open(conf).read() if os.path.exists(conf) else None
    write(conf, f'[storage]\ndriver = "overlay"\ngraphroot = "{small}/root"\nrunroot = "/run/user/{os.getuid()}/small"\n', 0o644)
    try:
        print(sh('podman', 'load', '-q', '-i', HOME + '/image.tar', t=900), sh('df', '-h', small), sh('podman', 'images'), sep='\n', flush=True)
        D = Plain(); D.run(); said, since = '', time.time()
        try: start('ann'); time.sleep(5); said = json.dumps(agents().get('ann'))
        except RuntimeError as e: said = str(e)
        out('the disk is full: the start says it in a sentence', 'podman cannot copy the image of the agents for your user. That needs as much free room on the disk as the image has' in said, f'after {time.time() - since:.1f} s: {said}')
        print(sh('df', '-h', small), flush=True); D.end()
    finally:
        if was is None: os.remove(conf)
        else: write(conf, was, 0o644)


def ssh():
    """git over ssh to a server of the person: the key in the home of the agent is found, and the number has a name"""
    global D
    keys = HOME + '/keys'; os.makedirs(keys, exist_ok=True); me = sh('id', '-un')
    for k in 'server', 'agent': os.path.exists(f'{keys}/{k}') or sh('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', f'{keys}/{k}')
    sh('sudo', 'mkdir', '-p', '/run/sshd'); sh('git', 'init', '-q', '--bare', HOME + '/proof.git', must=False)
    sh('git', '-C', HOME + '/proof.git', 'update-ref', 'refs/heads/main', sh('git', '-C', HOME + '/proof.git', '-c', 'user.name=t', '-c', 'user.email=t@example.org', 'commit-tree', '-m', 'one', sh('git', '-C', HOME + '/proof.git', 'hash-object', '-t', 'tree', '-w', '/dev/null')))
    server = subprocess.Popen(['sudo', sh('sh', '-c', 'command -v sshd || echo /usr/sbin/sshd'), '-D', '-e', '-p', '2223', '-h', keys + '/server', '-o', f'AuthorizedKeysFile={keys}/agent.pub', '-o', 'StrictModes=no', '-o', 'PidFile=none'], stdin=subprocess.DEVNULL)
    ask = f'whoami; ssh -G {HOST} | grep -E "^(user|identityfile .*ed25519|userknownhostsfile) "; GIT_SSH_COMMAND="ssh -p 2223 -o StrictHostKeyChecking=accept-new" git ls-remote ssh://{me}@{HOST}/{HOME}/proof.git; ls ~/.ssh'
    try:
        for program in ([os.environ['OLD']] if os.environ.get('OLD') else []) + [PROGRAM]:
            old = program != PROGRAM; when = 'the version before' if old else 'git over ssh'
            D = Plain(os.path.abspath(program)); D.run()
            if starts(when, 'ann'):
                sh(CLI, 'exec', '-i', box('ann'), 'sh', '-c', 'umask 077; mkdir -p ~/.ssh; cat > ~/.ssh/id_ed25519', input=open(keys + '/agent').read())
                said = sh(CLI, 'exec', box('ann'), 'sh', '-c', ask, must=False)
                out(f'{when}: the agent reads a repository of the person over ssh', None if old else 'refs/heads/main' in said and 'No user' not in said and 'known_hosts' in said.split('refs/heads/main')[-1], said)
                out(f'{when}: names in the container', None, sh(CLI, 'exec', box('ann'), 'sh', '-c', 'id; getent passwd "$(id -u)"; node -e "console.log(os.userInfo())"', must=False))
            for a in agents(): api('DELETE', '/api/v1/sessions/' + a)
            D.end()
    finally: sh('sudo', 'pkill', '-f', 'sshd -D -e -p 2223', must=False); server.wait(20)


def tools_gone():
    """the small process in the container dies, the agent goes on; and another program has its port"""
    global D
    D = Plain(); D.run()
    if not starts('the small process', 'ann'): return
    time.sleep(8); tools('the small process', 'ann'); what = 'It has no tools of Agenity any more'
    out('nobody is told while it lives', not events('tools-gone'))
    print(sh(CLI, 'exec', box('ann'), 'sh', '-c', 'pgrep -af "[w]ith-tools-port"; pkill -9 -f "[w]ith-tools-port"; sleep 1; pgrep -af "[w]ith-tools-port" || echo gone', must=False), flush=True)
    said = wait(20, lambda: what in str((agents().get('ann') or {}).get('note')))
    out('when it dies, it stands at the agent', bool(said), (agents().get('ann') or {}).get('note')); out('and in the events, once', len(events('tools-gone')) == 1, events('tools-gone'))
    api('POST', '/api/v1/sessions/ann/restart', limit=120); time.sleep(15)
    out('after a restart nothing stands there', what not in str((agents().get('ann') or {}).get('note')) and tools('after the restart', 'ann'), (agents().get('ann') or {}).get('note'))
    api('DELETE', '/api/v1/sessions/ann'); time.sleep(8); D.end()
    out('an agent that is stopped is not told of', len(re.findall(what, D.log())) == 1, re.findall('.*' + what + '.*', D.log())[-3:])
    sh(CLI, 'run', '-d', '--name', 'of-the-person', '--entrypoint', 'python3', 'chepherd-agent:latest', '-m', 'http.server', '--bind', '127.0.0.1', '9090'); time.sleep(3)
    D = Plain(CHEPHERD_CONTAINER_NETWORK='container:of-the-person'); D.run()
    try: start('ann'); time.sleep(10); a = json.dumps(agents().get('ann'))
    except RuntimeError as e: a = str(e)
    out('another program has the port: the agent ends and says it', 'another program has port 9090' in a, a)


def root_podman():
    """podman, and Agenity as root: it has an image of its own"""
    global D, CLI
    sh('sh', '-c', 'podman save chepherd-agent:latest | sudo podman load -q', t=900); write(TOP + '/rootpodman', '#!/bin/sh\nexec sudo podman "$@"\n', 0o755); CLI = TOP + '/rootpodman'
    for f in '.claude/.credentials.json', '.claude.json': sh('sudo', 'install', '-D', '-m', '600', f'{HOME}/{f}', f'/root/{f}')
    mine = '/usr/local/lib/agenity-try/chepherd'; sh('sudo', 'install', '-D', '-m', '700', PROGRAM, mine)
    try:
        D = Root(mine); D.run()
        try: start('ann'); time.sleep(5); said = json.dumps(agents().get('ann'))
        except RuntimeError as e: said = str(e)
        out('podman as root, a program that only root can run: the start says what to do', f'chmod 755 {mine}' in said, said); out('and so does the terminal', f'chmod 755 {mine}' in D.log())
        D.end(); sh('sudo', 'chmod', '755', mine); D = Root(mine); D.run(); want = 'cannot reach /root/.local/state/chepherd-v05: start Agenity as another user, or keep'
        try: start('ann'); time.sleep(5); said = json.dumps(agents().get('ann'))
        except RuntimeError as e: said = str(e)
        out('podman as root, the state folder in /root: the start says what to do', want in said, said); out('and so does the terminal', want in D.log())
        D.end(); D = Root(mine); D.state = '/srv/agenity-try'; D.run('--state-dir', D.state)
        starts('podman as root', 'ann'); time.sleep(15); a = agents().get('ann') or {}
        why = re.sub(r'\x1b\[[0-9;?<>=]*[a-zA-Z]|\x1b\][^\x07]*\x07', ' ', str(a.get('last_output')))
        out('podman as root: ann still runs', bool(a.get('live')), '' if a.get('live') else f'code {a.get("exit_code")}: {why[-700:]}')
        if a.get('live'): tools('podman as root')
        else:
            print('the log:\n' + '\n'.join(l[:700] for l in D.log().replace(D.token, '(token)').split('\n') if 'ann' in l)[-6000:], flush=True)
            state = D.state + '/agents/ann'
            print(sh('sudo', 'sh', '-c', f'ls -lna {state} {state}/home {state}/home/.claude {state}/secrets/*; ls -ldn /home/runner /home/runner/proof', must=False), flush=True)
            print(sh('sudo', 'podman', 'run', '--rm', '--security-opt', 'label=disable', '-v', f'{state}/home:/home/agent:rw,U', '--entrypoint', 'sh', 'chepherd-agent:latest', '-c', 'id; ls -lna /home/agent /home/agent/.claude; claude --version', must=False), flush=True)
        for a in agents(): api('DELETE', '/api/v1/sessions/' + a)
        D.end()
    finally: CLI = 'podman'


def script():
    """start.sh with a running agent, stop.sh, start.sh, and start.sh again as an update does it"""
    global D
    D = Script(); D.run(); print(D.said, flush=True)
    sh('podman', 'run', '-d', '--name', 'of-the-person', '--entrypoint', 'sleep', 'chepherd-agent:latest', '900')
    if not starts('scripts/start.sh', 'ann'): return
    time.sleep(8); look('scripts/start.sh'); tools('scripts/start.sh'); first = D.id()
    sh('git', 'init', '-q', HOME + '/repos/proof'); sh('chmod', '-R', 'o+rwX', HOME + '/repos/proof')
    said = sh('podman', 'exec', box('ann'), 'sh', '-c', f'cd {D.cwd} && touch open && echo x >> README && echo WRITES; git status 2>&1 | head -3', must=False)
    out('scripts/start.sh: with `chmod -R o+rwX` it can write in a repository of the person', 'WRITES' in said, said)
    got = crew('scripts/start.sh') or (False, [], []); out('scripts/start.sh: bob joins, and the briefing of ann names him', got[0] and all(x.split()[2] == x.split()[3] for x in got[1]), got[1:])
    renewal('scripts/start.sh')
    sh('podman', 'run', '-d', '--name', 'in-the-network', '--network', 'container:chepherd', '--entrypoint', 'sleep', 'chepherd-agent:latest', '900')
    said = D.end(); print(said, flush=True); left = ps()
    out('scripts/stop.sh names a container of the person that it had to remove', 'used the network of chepherd: in-the-network' in said and not any('in-the-network' in l for l in left), said[-300:])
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


write(HOME + '/person/claude', '#!/bin/sh\necho not this one; exit 3\n', 0o755)
os.makedirs(TOP, exist_ok=True); write(WORK + '/README', 'x', 0o644); write(HOME + '/repos/proof/README', 'x', 0o644)
write(HOME + '/.claude/.credentials.json', SIGN_IN); write(HOME + '/.claude.json', {'hasCompletedOnboarding': True, 'bypassPermissionsModeAccepted': True, 'autoPermissionsNotificationCount': 99})
for host, port, h in (('0.0.0.0', MODEL, Model),): threading.Thread(target=http.server.ThreadingHTTPServer((host, port), h).serve_forever, daemon=True).start()
class Late(Exception): pass
def late(*a): raise Late('it takes too long')
signal.signal(signal.SIGALRM, late)
for part in PARTS:
    print('==', part, time.strftime('%H:%M:%S'), flush=True); signal.alarm(2400)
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
