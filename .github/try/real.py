"""Does Agenity's container image do on a real machine what people use it for? Made-up data, a stand-in for the model.

  real.py host          scripts/start.sh with the podman of this machine: old image, new image, old image again, one data folder
  real.py nested        the image with podman INSIDE it, in docker --privileged: old, new, old again, one storage folder
  real.py compose       compose.yaml as it stands; the pod file; the chart's restrictions

chepherd:old, chepherd:new and chepherd-agent:latest are built before. OLD, NEW: the two source trees.
A line RESULT for each fact. BAD only where the old image could and the new one cannot, or the new one fails at what must work."""
import json, os, re, subprocess, sys, time, urllib.error, urllib.request

HOME = os.environ['HOME']; TREE = {'old': os.environ['OLD'], 'new': os.environ['NEW']}
API = 'http://127.0.0.1:8083'; AT = '/home/chepherd/repos/proof'; SOCK = 'unix:///run/host-podman/podman.sock'
facts, bad = {}, []

MODEL = '''import http.server, json, time
class M(http.server.BaseHTTPRequestHandler):
    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers.get("content-length", 0))) or "{}")
        open("/tmp/asked", "a").write(json.dumps(b.get("messages", [])) + "\\n")
        o = json.dumps({"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "the answer"}}]}).encode()
        s.send_response(200); s.send_header("content-type", "application/json"); s.send_header("content-length", str(len(o))); s.end_headers(); s.wfile.write(o)
    def log_message(s, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", 9991), M).serve_forever()
'''
# Runs inside the agent's container, with what the agent has: its address of the tool port and its own credential.
CALL = '''import json, os, sys, urllib.request
u = os.environ.get("CHEPHERD_AGENT_MCP_URL") or os.environ["CHEPHERD_MCP_URL"].replace("ws://", "http://").removesuffix("/ws")
b = {"jsonrpc": "2.0", "id": 1, "method": sys.argv[1], **({"params": json.loads(sys.argv[2])} if len(sys.argv) > 2 else {})}
q = urllib.request.Request(u, data=json.dumps(b).encode(), headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "Authorization": "Bearer " + os.environ["CHEPHERD_TOKEN"], "X-Chepherd-Agent": os.environ["CHEPHERD_AGENT_NAME"]})
r = json.load(urllib.request.urlopen(q, timeout=20))
print(len(r["result"]["tools"]) if sys.argv[1] == "tools/list" else json.dumps(r)[:600])
'''


def sh(*c, must=False, limit=900, **k):
    try: r = subprocess.run(c, capture_output=True, text=True, timeout=limit, **k)
    except subprocess.TimeoutExpired: return 124, f'(no end within {limit} s)'
    if must and r.returncode: raise RuntimeError(f'{" ".join(c)[:300]}: exit {r.returncode}: {(r.stdout + r.stderr)[-1500:]}')
    return r.returncode, (r.stdout + r.stderr).strip()


def fact(when, what, ok, v=''):
    """ok None: only told. BAD: false with the new image; with the old one it is a fact about today."""
    v = ' '.join(str(v).split())[:420]
    if ok is False and when.startswith('new'): bad.append(f'{when}: {what}')
    print(f'RESULT {when:22} {"    " if ok is None else "ok  " if ok else "BAD " if when.startswith("new") else "no  "} {what}: {v}', flush=True)
    facts[when, what] = ok
    return ok


def wait(limit, f, every=1):
    end = time.time() + limit
    while time.time() < end:
        try:
            if v := f(): return v
        except (OSError, RuntimeError, ValueError): pass
        time.sleep(every)


def get(path, token=''):
    q = urllib.request.Request(API + path, headers={'Authorization': 'Bearer ' + token} if token else {})
    try:
        with urllib.request.urlopen(q, timeout=10) as r: return r.status, r.read().decode(errors='replace')
    except urllib.error.HTTPError as e: return e.code, e.read().decode(errors='replace')


class Box:
    """chepherd in a container of `outer`; its agents are listed by `eng`, a command prefix"""
    def __init__(s, when, outer, eng): s.when, s.outer, s.eng = when, outer, eng
    def out(s, *c, **k): return sh(s.outer, *c, **k)
    def inside(s, *c, **k): return sh(s.outer, 'exec', 'chepherd', *c, **k)
    def agents_box(s, *c, **k): return sh(*s.eng, *c, **k)
    def api(s, m, p, b=None):
        q = urllib.request.Request(API + p, data=json.dumps(b).encode() if b else None, method=m, headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + s.token})
        try:
            with urllib.request.urlopen(q, timeout=120) as r: return r.status, json.loads(r.read() or b'{}')
        except urllib.error.HTTPError as e: return e.code, e.read().decode()[:400]
        except OSError as e: return 0, str(e)
    def answers(s, limit=60):
        ok = wait(limit, lambda: get('/healthz')[0] == 200)
        if not fact(s.when, 'the daemon answers', bool(ok), '' if ok else s.out('logs', '--tail', '40', 'chepherd')[1][-1500:] or s.out('ps', '-a')[1]): return False
        c, page = get('/app/'); fact(s.when, 'the dashboard answers on /app/', c == 200 and '<html' in page.lower(), f'{c}, {len(page)} characters')
        s.token = s.inside('cat', '/home/chepherd/.local/state/chepherd/auth.printed', must=True)[1]
        time.sleep(2); log = (['', ''] + s.out('logs', 'chepherd')[1].split('Agenity is up.'))[-2]  # what this start said before it was up
        why = [l for l in log.split('\n') if 'runtime-detect' in l]
        s.runtime = 'bare' if any('FALLBACK' in l for l in why) else 'container'
        fact(s.when, 'agents run in containers', s.runtime == 'container', why[:1])
        return True
    def names(s): return s.agents_box('ps', '-a', '--format', '{{.Names}} {{.Status}}')[1].split('\n')
    def box(s, name): return next((l.split()[0] for l in s.names() if l.split() and l.split()[0].endswith('-' + name)), '')
    def start(s, name, kind='lean-coder'):
        c, r = s.api('POST', '/api/v1/sessions', {'name': name, 'agent': kind, 'cwd': AT, 'team': 'crew', 'role': 'worker', **({'agent_args': ['--base-url', 'http://127.0.0.1:9991/v1', '--model', 'x']} if kind == 'lean-coder' else {})})
        return c == 201 or r
    def call(s, name, *a): return s.agents_box('exec', s.box(name), 'python3', '-c', CALL, *a)
    def works(s, name, when=''):
        b = wait(60, lambda: s.box(name)) or ''
        time.sleep(4); up = next((l for l in s.names() if l.startswith(b)), '') if b else ''
        if not fact(s.when, f'{when}{name} runs in a container of its own', ' Up' in up, up or s.out('logs', '--tail', '30', 'chepherd')[1][-900:]): return False
        c, n = s.call(name, 'tools/list'); return fact(s.when, f'{when}{name} reaches the tool port, with its own credential', c == 0 and int((n.split() or ['0'])[0]) > 20, f'{n} tools')
    def down(s, which):
        """README: scripts/stop.sh && scripts/start.sh. When agents run, their containers keep that of the daemon."""
        agents = [l.split()[0] for l in s.names() if l.startswith('chepherd-agent')]
        r = sh('bash', 'scripts/stop.sh', cwd=TREE[which])[1]; left = any(l.split()[:1] == ['chepherd'] for l in s.names())
        fact(s.when, f'scripts/stop.sh while {len(agents)} agents run', None, f'{r[-200:]}; the daemon is {"STILL THERE" if left else "gone"}')
        if left and sh('podman', 'rm', '-f', '--depend', 'chepherd')[0]: sh('podman', 'rm', '-f', *agents); sh('podman', 'rm', '-f', 'chepherd')
    def model(s): sh(s.outer, 'exec', '-d', 'chepherd', 'python3', AT + '/model.py')
    def ends(s, name):
        t = time.time(); b = s.box(name); c, r = s.api('DELETE', f'/api/v1/sessions/{name}')
        gone = wait(20, lambda: not s.box(name)); fact(s.when, f'{name} is stopped and its container is gone', bool(b) and c < 300 and bool(gone), f'{c}, {time.time() - t:.1f} s')
    def talk(s):
        """ann sends bob a message as an agent does; bob, a real lean-coder, reads it at the tool port, asks the model and answers"""
        word = f'word{int(time.time())}'
        c, r = s.call('ann', 'tools/call', json.dumps({'name': 'agenity.send_to_session', 'arguments': {'name': 'bob', 'body': word}}))
        heard = wait(45, lambda: word in s.inside('cat', '/tmp/asked')[1])
        back = wait(30, lambda: s.inside('cat', '/tmp/asked')[1].count('the answer') > 0)
        fact(s.when, 'bob reads a message of ann, asks the model and answers her', bool(heard) and bool(back), f'sent {c == 0}, heard {bool(heard)}, answered {bool(back)}' + ('' if heard else ' ' + r[-300:]))
    def whole(s, restart):
        s.model()
        for n in ('ann', 'bob'):
            r = s.start(n)
            if r is not True: fact(s.when, f'{n} can be started', False, r); return
        if not all([s.works(n) for n in ('ann', 'bob')]): return
        s.talk()
        c, r = s.agents_box('exec', s.box('ann'), 'chepherd', 'doctor', '--mcp'); fact(s.when, 'agenity doctor --mcp inside ann', 'ALL CHECKS PASS' in r, r[-120:])
        log = s.out('logs', 'chepherd')[1]; wait(30, lambda: '[graphify] ann' in s.out('logs', 'chepherd')[1]); g = re.findall(r'\[graphify\] ann.*', s.out('logs', 'chepherd')[1])
        fact(s.when, 'the code graph is made', any('code graph at' in x for x in g), g[:1])
        c, r = s.call('ann', 'tools/call', json.dumps({'name': 'agenity.graph_explain', 'arguments': {'node': 'main'}})); fact(s.when, 'an answer from the graph', None, r[:300])
        c, r = s.api('POST', '/api/v1/sessions/ann/restart'); time.sleep(3); fact(s.when, 'ann can be restarted', c in (200, 201, 202), c); s.works('ann', 'after its restart ')
        time.sleep(2); left = s.inside('sh', '-c', 'cd $HOME/.local/state/chepherd && find . -name "spawn-*" -path "*ann*" | wc -l; find . -name "spawn-*" -path "*ann*" -exec ls -ldn {} +')[1]
        fact(s.when, 'after two starts one folder of secrets of ann is left', left.split()[:1] == ['1'], left)
        fact(s.when, 'the log names no clone that could not be cleaned', 'a password in the address' not in s.out('logs', 'chepherd')[1])
        c, r = s.inside('podman', 'exec', s.box('ann'), 'cat', '/etc/hostname'); fact(s.when, 'podman exec without --remote, as the sign-in of the dashboard does it', c == 0, r[-200:])
        r = s.start('carl', 'claude-code'); fact(s.when, 'claude-code with a made-up sign-in is accepted', None, r)
        if r is True:
            s.works('carl', 'claude-code ')
            fact(s.when, 'claude-code in its container', None, s.agents_box('exec', s.box('carl'), 'claude', '--version')[1])
            c, r = s.agents_box('exec', '--workdir', AT, s.box('carl'), 'claude', 'mcp', 'list'); fact(s.when, 'claude mcp list in its container', None, r[-200:]); s.ends('carl')
        new = s.when.startswith('new')
        if new and s.start('dora', 'claude-code') is True: s.works('dora', 'claude-code '); time.sleep(5)
        restart(); s.answers(); s.model(); time.sleep(5)
        if new:
            back = wait(120, lambda: (s.agents_now().get('dora') or {}).get('live'))
            fact(s.when, 'claude-code comes back by itself after a restart', bool(back), '' if back else str(s.agents_now().get('dora'))[:300])
            if back: s.works('dora', 'come back, '); s.ends('dora')
        for n in ('ann', 'bob'):
            if not (s.agents_now().get(n) or {}).get('live'): fact(s.when, f'after a restart {n} is started by itself', None, 'no'); gone = s.api('DELETE', f'/api/v1/sessions/{n}')[0] if new else '-'; fact(s.when, f'{n} is removed and started anew', None, f'{gone}, {s.start(n)}')
            s.works(n, 'after a restart of the container ')
        s.talk(); s.ends('ann'); s.ends('bob')
        fact(s.when, 'how the stop of ann went', None, ' // '.join(re.sub(r'^\S+T([0-9:.]{12})\S* ', r'\1 ', l).replace('[chepherd-stop] ann: ', '') for l in s.out('logs', '-t', 'chepherd')[1].split('\n') if 'chepherd-stop] ann' in l)[-420:])
        noise = sorted({re.sub(r'[0-9a-f-]{8,}|\d{4,}', 'N', l)[:170] for l in s.out('logs', 'chepherd')[1].split('\n') if re.search(r'(?i)podman|unshare|level=(warn|error)|FAILED|panic', l) and 'stop ok' not in l and 'rm -f ok' not in l})
        fact(s.when, 'what the log says of podman', None, ' // '.join(noise[:6]))
    def agents_now(s): c, r = s.api('GET', '/api/v1/sessions'); return {x['name']: x for x in (r.get('sessions') or [])} if c == 200 else {}
    def calls(s, remote):
        """each way in which the program calls podman, with its exit code"""
        base = ['podman'] + (['--remote', '--url', SOCK] if remote else [])
        s.inside('sh', '-c', 'echo x > /tmp/x')
        for what, c in [('version', ['podman', 'version', '--format', '{{.Client.Version}}']), ('image exists', [*base, 'image', 'exists', 'chepherd-agent:latest']),
                        ('volume', [*base, 'volume', 'create', f'v{int(time.time())}']), ('ps', [*base, 'ps', '-a', '--filter', 'name=chepherd', '--format', '{{.Names}}']),
                        ('ps without --remote', ['podman', 'ps', '-a', '--format', '{{.Names}}']), ('unshare', ['podman', 'unshare', 'true'])]:
            r, o = s.inside(*c); fact(s.when, f'podman {what}', None, f'exit {r}: {o[-230:]}')


def folder():
    os.makedirs(f'{HOME}/repos/proof', exist_ok=True)
    for n, v in {'model.py': MODEL, 'main.go': 'package main\n\nfunc main() { two() }\n\nfunc two() int { return 2 }\n'}.items(): open(f'{HOME}/repos/proof/{n}', 'w').write(v)
    os.makedirs(f'{HOME}/.claude', exist_ok=True)
    json.dump({'claudeAiOauth': {'accessToken': 'made-up', 'expiresAt': 4102444800000, 'scopes': ['user:inference'], 'subscriptionType': 'max'}}, open(f'{HOME}/.claude/.credentials.json', 'w'))
    if not os.path.isdir(f'{HOME}/repos/proof/.git'): sh('git', 'init', '-q', f'{HOME}/repos/proof', must=True)
    sh('chmod', '-R', 'a+rwX', f'{HOME}/repos')


OLD_PODMAN = sh('podman', '--version')[1].split()[-1].startswith('3.')


def host():
    fact('machine', 'podman', None, sh('podman', '--version')[1] + ', backend ' + sh('podman', 'info', '--format', '{{.Host.NetworkBackend}}')[1][:60])
    def up(which):
        c, r = sh('bash', 'scripts/start.sh', cwd=TREE['new' if OLD_PODMAN else which], env=os.environ | {'CHEPHERD_IMAGE': f'localhost/chepherd:{which}'}, limit=180)
        return c, r
    for n, which in enumerate(('old', 'new', 'old')):
        if which == 'new' and OLD_PODMAN: b.down('old'); continue
        when = f'{which} image' + (' again' if n == 2 else ''); b = Box(when, 'podman', ['podman'])
        c, r = up(which); fact(when, 'scripts/start.sh', c == 0, f'exit {c}: {r[-400:]}')
        if c == 0 and b.answers():
            b.calls(True)
            b.whole(lambda: (b.down(which), up(which)))
            if n < 2 and b.runtime == 'container': b.start('stay'); b.works('stay')  # it lives when the next image comes
            if n == 0 and OLD_PODMAN:
                was = b.names(); c, r = up('new'); fact('new image', 'scripts/start.sh refuses, says why and leaves the running one alone', c == 1 and 'needs podman 4.0' in r and len(b.names()) == len(was) and get('/healthz')[0] == 200, f'exit {c}: {r[-420:]}')
        b.down(which)


def nested(outer='docker'):
    """podman inside the image, in a container with every right. The agents share the network of the daemon."""
    E = ['-e', 'CHEPHERD_CONTAINER_NETWORK=host', '-e', 'CHEPHERD_MCP_LISTEN=0.0.0.0:9090', '-e', 'CHEPHERD_MCP_URL=ws://127.0.0.1:9090/mcp/ws', '-e', 'CHEPHERD_AGENT_MCP_URL=http://127.0.0.1:9090/mcp']
    vol = {'state': '/home/chepherd/.local/state/chepherd', 'inner': '/var/lib/containers'}
    def up(which, more=()):
        sh(outer, 'rm', '-f', 'chepherd')
        return sh(outer, 'run', '-d', '--name', 'chepherd', '--privileged', *E, '-p', '127.0.0.1:8083:8080', '-v', f'{HOME}/repos:/home/chepherd/repos', '-v', f'{HOME}/.claude:/home/chepherd/.claude:ro', *more, f'chepherd:{which}', '--cwd', '/home/chepherd/repos')
    with_volumes = [x for k, v in vol.items() for x in ('-v', f'{k}:{v}')]
    def one(when, which, more, load):
        b = Box(when, outer, [outer, 'exec', 'chepherd', 'podman']); c, r = up(which, more); fact(when, 'the container starts', c == 0, '' if c == 0 else r)
        if not wait(60, lambda: get('/healthz')[0] == 200): b.answers(1); return b
        fact(when, 'podman inside: storage', None, b.inside('podman', 'info', '--format', '{{.Store.GraphDriverName}} {{.Store.GraphRoot}} {{.Store.GraphOptions}} | runtime {{.Host.OCIRuntime.Name}}')[1])
        fact(when, 'podman inside: images and containers found', None, b.inside('podman', 'images', '--format', '{{.Repository}}')[1] + ' | ' + b.inside('podman', 'ps', '-a', '--format', '{{.Names}} {{.Status}}')[1] + ' | volumes ' + str(len(b.inside('podman', 'volume', 'ls', '-q')[1].split())))
        if load or b.inside('podman', 'image', 'exists', 'chepherd-agent:latest')[0]:
            t = time.time(); r = subprocess.run(f'{outer} save chepherd-agent:latest | {outer} exec -i chepherd podman load', shell=True, capture_output=True, text=True)
            fact(when, 'the agent image can be loaded into podman inside', r.returncode == 0, f'{time.time() - t:.0f} s: {(r.stdout + r.stderr)[-300:]}')
            if r.returncode: return b
            i = re.findall(r'sha256:([0-9a-f]{64})\s*$|Loaded image.*?([0-9a-f]{64})', b.inside('podman', 'images', '--no-trunc', '--format', '{{.ID}}')[1])
            if b.inside('podman', 'image', 'exists', 'chepherd-agent:latest')[0] and i: fact(when, 'the name of the loaded image is set by hand', None, b.inside('podman', 'tag', i[0][0] or i[0][1], 'localhost/chepherd-agent:latest')[1])
            sh(outer, 'restart', 'chepherd')
        if b.answers():
            b.calls(False); b.whole(lambda: sh(outer, 'restart', 'chepherd'))
            c, r = b.inside('podman', 'run', '--rm', '--entrypoint', 'sh', 'chepherd-agent:latest', '-c', 'curl -s -o /dev/null -w %{http_code} https://github.com'); fact(when, 'a container inside with a network of its own gets out', None, f'exit {c}: {r[-250:]}')
        return b
    one('old, new folder', 'old', with_volumes, True)
    b = Box('old, new folder', outer, [outer, 'exec', 'chepherd', 'podman']); b.inside('podman', 'volume', 'create', 'kept'); b.inside('podman', 'run', '-d', '--name', 'kept', '-v', 'kept:/k', '--network', 'host', '--user', '0', '--entrypoint', 'sh', 'chepherd-agent:latest', '-c', 'echo saved > /k/x; sleep 9999')
    def data(when): r = b.inside('podman', 'run', '--rm', '-v', 'kept:/k', '--network', 'host', '--user', '0', '--entrypoint', 'cat', 'chepherd-agent:latest', '/k/x')[1]; fact(when, 'what the old image wrote into a volume is there', 'saved' in r, r[-200:])
    data('old, new folder')
    fact('old, new folder', 'a container that is left', None, b.inside('podman', 'ps', '-a', '--format', '{{.Names}} {{.Status}}')[1])
    b = one('new, the old folder', 'new', with_volumes, False)
    data('new, the old folder'); c, r = b.inside('podman', 'start', 'kept'); fact('new, the old folder', 'the container that the old image left starts', c == 0, r[-300:])
    b = one('old again, that folder', 'old', with_volumes, False); data('old again, that folder')
    sh(outer, 'rm', '-f', 'chepherd'); sh(outer, 'volume', 'rm', 'state', 'inner')
    one('new, new folder', 'new', with_volumes, True)
    sh(outer, 'rm', '-f', 'chepherd'); sh(outer, 'volume', 'rm', 'state', 'inner')


def compose():
    for which in ('old', 'new'):
        sh('docker', 'tag', f'chepherd:{which}', 'chepherd:latest', must=True); when = f'{which}, compose'
        c, r = sh('docker', 'compose', '-f', TREE[which] + '/compose.yaml', 'up', '-d', '--no-build', cwd=TREE[which]); fact(when, 'docker compose up', c == 0, r[-300:])
        b = Box(when, 'docker', ['docker', 'exec', 'chepherd', 'podman'])
        if b.answers() is not None: fact(when, 'podman inside, in compose.yaml as it stands', None, b.inside('podman', 'run', '--rm', 'docker.io/library/alpine', 'true')[1][-300:])
        sh('docker', 'compose', '-f', TREE[which] + '/compose.yaml', 'down', cwd=TREE[which])
    for which in ('old', 'new'):  # what the chart demands: no root, no rights, no way to get any
        when = f'{which}, as the chart'; sh('docker', 'rm', '-f', 'chepherd')
        c, r = sh('docker', 'run', '-d', '--name', 'chepherd', '--user', '1000:1000', '--group-add', '1000', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '-p', '127.0.0.1:8083:8080', f'chepherd:{which}', 'run', '--listen=0.0.0.0:8080', '--mcp-listen=0.0.0.0:9090', '--headless')
        b = Box(when, 'docker', []); b.answers(); fact(when, 'who runs it', None, b.inside('id')[1]); fact(when, 'the data folder can be written', b.inside('sh', '-c', 'touch $HOME/.local/state/chepherd/x && git config --global user.name x')[0] == 0)
    sh('docker', 'rm', '-f', 'chepherd')
    for which in ('old', 'new'):  # podman play kube deploy/chepherd-pod.yaml
        when = f'{which}, pod file'; sh('podman', 'tag', f'localhost/chepherd:{which}', 'localhost/chepherd:v0.8-test', must=True)
        c, r = sh('podman', 'play', 'kube', TREE[which] + '/deploy/chepherd-pod.yaml'); fact(when, 'podman play kube', c == 0, r[-200:])
        name = sh('podman', 'ps', '--format', '{{.Names}}')[1].split(); fact(when, 'containers', None, name)
        fact(when, 'the dashboard answers on /app/', bool(wait(60, lambda: get('/app/')[0] == 200)), sh('podman', 'logs', '--tail', '5', 'chepherd-chepherd')[1][-300:])
        sh('podman', 'play', 'kube', '--down', TREE[which] + '/deploy/chepherd-pod.yaml'); sh('podman', 'pod', 'rm', '-f', 'chepherd'); sh('podman', 'volume', 'rm', '-f', 'chepherd-state')


folder()
try: {'host': host, 'nested': nested, 'nested-podman': lambda: nested('podman'), 'compose': compose}[sys.argv[1]]()
except Exception as e: bad.append(f'the trial broke off: {type(e).__name__}: {str(e)[:900]}')
same = [b for b in bad if facts.get(('old' + b[3:].split(': ')[0], b.split(': ', 1)[-1])) is False]
for b in same: bad.remove(b); print('RESULT as with the old image:', b)
print('BAD:', bad or 'nothing'); sys.exit(bool(bad))
