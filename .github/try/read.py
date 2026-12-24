"""Second reading of the change of the base image: what a person meets. Made-up data, no real sign-in.

  read.py machine22      podman 3.4.4: the CHANGELOG followed to the letter, then the message of start.sh, then Agenity without its image
  read.py engine <which> scripts/start.sh against another podman (debian:12, debian:13, a version of quay.io/podman/stable)
  read.py details        the client over the socket, start.sh in odd cases, what is in the image
  read.py arm            build and start as the README says

NEW, JOIN, OLD: source trees."""
import json, os, re, socket, subprocess, sys, threading, time, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from call import CALL

HOME = os.environ['HOME']; NEW, JOIN, OLD = (os.environ.get(k, '') for k in ('NEW', 'JOIN', 'OLD'))


def sh(*c, limit=900, **k):
    try: r = subprocess.run(c, capture_output=True, text=True, timeout=limit, errors='replace', **k)
    except subprocess.TimeoutExpired: return 124, f'(no end within {limit} s)'
    return r.returncode, (r.stdout + r.stderr).strip()


def say(what, v, cut=900): print(f'RESULT {what}: {" / ".join(str(v).split(chr(10)))[-cut:]}', flush=True)


def wait(limit, f, every=1):
    end = time.time() + limit
    while time.time() < end:
        try:
            if v := f(): return v
        except (OSError, ValueError, IndexError): pass
        time.sleep(every)


class Agenity:
    """at a machine: `pre` stands before each command there ([] is this one)"""
    def __init__(s, pre=(), port=8083): s.pre, s.port, s.token = list(pre), port, ''
    def do(s, *c, **k): return sh(*s.pre, *c, **k)
    def api(s, m, p, b=None):
        c, r = s.do('curl', '-s', '--max-time', '120', '-X', m, '-H', 'Authorization: Bearer ' + s.token, '-H', 'Content-Type: application/json', *(['-d', json.dumps(b)] if b else []), '-w', '\n%{http_code}', f'http://127.0.0.1:{s.port}{p}')
        body, _, code = r.rpartition('\n'); return int(code or 0), body
    def up(s, limit=60): return bool(wait(limit, lambda: s.api('GET', '/healthz')[0] == 200))
    def sign_in(s): s.token = s.do('podman', 'exec', 'chepherd', 'cat', '/home/chepherd/.local/state/chepherd/auth.printed')[1]
    def start(s, name, cwd, kind='lean-coder'):
        more = {'agent_args': ['--base-url', 'http://127.0.0.1:9991/v1', '--model', 'x']} if kind == 'lean-coder' else {}
        c, r = s.api('POST', '/api/v1/sessions', {'name': name, 'agent': kind, 'cwd': cwd, 'team': 'crew', 'role': 'worker', **more}); return c == 201 or f'{c} {r[:300]}'
    def box(s, name): return next((l for l in s.do('podman', 'ps', '-a', '--format', '{{.Names}} {{.Status}}')[1].split('\n') if l.split() and l.split()[0].endswith('-' + name)), '')
    def tools(s, name):
        c, r = s.do('podman', 'exec', s.box(name).split()[0], 'python3', '-c', CALL, 'tools/list') if s.box(name) else (1, 'no container'); return f'exit {c}: {r[-200:]} tools'
    def agent(s, when, name, cwd, kind='lean-coder'):
        r = s.start(name, cwd, kind); wait(40, lambda: ' Up' in s.box(name)); time.sleep(5)
        say(f'{when}: {kind} {name}: accepted, container, tools', f'{r} | {s.box(name) or "NO CONTAINER"} | {s.tools(name)}')
    def end(s, when, name):
        t = time.time(); c, r = s.api('DELETE', f'/api/v1/sessions/{name}'); left = wait(20, lambda: not s.box(name)); say(f'{when}: {name} removed', f'{c}, container gone {bool(left)}, {time.time() - t:.1f} s')


def folder(home):
    os.makedirs(f'{home}/repos/proof', exist_ok=True); os.makedirs(f'{home}/.claude', exist_ok=True)
    open(f'{home}/repos/proof/main.go', 'w').write('package main\n\nfunc main() { two() }\n\nfunc two() int { return 2 }\n')
    json.dump({'claudeAiOauth': {'accessToken': 'made-up', 'expiresAt': 4102444800000, 'scopes': ['user:inference'], 'subscriptionType': 'max'}}, open(f'{home}/.claude/.credentials.json', 'w'))
    sh('git', 'init', '-q', f'{home}/repos/proof'); sh('chmod', '-R', 'a+rwX', f'{home}/repos')


def machine22():
    folder(HOME); a = Agenity(); say('machine', sh('podman', '--version')[1])
    r = sh('bash', 'scripts/start.sh', cwd=OLD); say('0.9.9 is started', r[1][-200:]); a.up(); a.sign_in(); a.agent('0.9.9', 'ann', '/home/chepherd/repos/proof'); a.end('0.9.9', 'ann')
    # The CHANGELOG of the change, to the letter, without a look at the version of podman.
    t = time.time(); c, r = sh('podman', 'build', '-t', 'chepherd:latest', '-f', 'Containerfile', '.', cwd=NEW, limit=2400); say('CHANGELOG: podman build of the new image on podman 3.4.4', f'exit {c}, {time.time() - t:.0f} s: {r[-300:]}')
    c, r = sh('bash', '-c', 'scripts/stop.sh && scripts/start.sh', cwd=NEW); say('CHANGELOG: scripts/stop.sh && scripts/start.sh', f'exit {c}: {r}')
    say('CHANGELOG: what runs after it', sh('podman', 'ps', '--format', '{{.Names}} {{.Image}}')[1] or 'NOTHING'); say('and healthz', a.up(3)); say('images left', sh('podman', 'images', '--format', '{{.Repository}}:{{.Tag}}')[1])
    # What the message says.
    t = time.time(); c, r = sh('bash', '-c', 'git checkout -q v0.9.9 && git describe --tags && (cd web && npm ci --silent && npm run build) > /dev/null 2>&1; podman build -t chepherd:latest -f Containerfile . | tail -2; scripts/start.sh', cwd=NEW, limit=2400)
    say('the message: git checkout v0.9.9, the build of its README, scripts/start.sh', f'exit {c}, {time.time() - t:.0f} s: {r[-500:]}'); say('0.9.9 answers again', a.up()); a.sign_in(); a.agent('0.9.9 again', 'ben', '/home/chepherd/repos/proof'); a.end('0.9.9 again', 'ben'); sh('podman', 'rm', '-f', 'chepherd')
    # The program on the machine itself, without the image.
    for which, tree in (('this change alone', os.environ['NEW_PROGRAM']), ('joined with fix/plain-run-with-containers', os.environ['JOIN_PROGRAM'])):
        state = f'{HOME}/state-{which.split()[0]}'; log = open(f'{state}.log', 'w'); p = subprocess.Popen([tree, 'run', '--headless', '--listen', '127.0.0.1:8099', '--state-dir', state, '--cwd', f'{HOME}/repos'], stdout=log, stderr=log, cwd=f'{HOME}/repos', stdin=subprocess.DEVNULL)
        b = Agenity(port=8099); ok = b.up(); b.token = open(f'{state}/auth.printed').read().strip() if os.path.exists(f'{state}/auth.printed') else ''
        say(f'agenity run on the machine, {which}', f'answers {ok}, dashboard {b.api("GET", "/app/")[0]}'); b.agent(which, 'cat', f'{HOME}/repos/proof'); b.agent(which, 'dan', f'{HOME}/repos/proof', 'claude-code')
        say(f'{which}: its log', '\n'.join(l for l in open(f'{state}.log').read().split('\n') if re.search('(?i)error|fail|warning|cannot', l))[:1200], 1200)
        b.end(which, 'cat'); p.terminate(); say(f'{which}: SIGTERM ends it', wait(30, lambda: p.poll() is not None)); sh('podman', 'rm', '-af')


def engine(which):
    """podman of `which` as the podman of the machine, root there, no systemd"""
    folder(HOME + '/eng'); image = which if which.startswith('debian') else 'quay.io/podman/stable:' + which
    conf = f'{HOME}/eng.conf'; open(conf, 'w').write('[containers]\nlog_driver = "k8s-file"\n[engine]\ncgroup_manager = "cgroupfs"\nevents_logger = "file"\n')
    c, r = sh('docker', 'run', '-d', '--name', 'eng', '--privileged', '--cgroupns=host', '--user', '0', '-e', 'HOME=/root', '-w', '/src', '-v', 'eng:/var/lib/containers', '-v', f'{NEW}:/src', '-v', f'{HOME}/eng/repos:/root/repos', '-v', f'{HOME}/eng/.claude:/root/.claude', '-v', f'{HOME}/both.tar:/both.tar:ro', '--entrypoint', 'sleep', image, '9999'); say('machine', r[-200:])
    a = Agenity(['docker', 'exec', 'eng'])
    if which.startswith('debian'): c, r = a.do('bash', '-c', 'apt-get update -qq && apt-get install -y -qq podman curl iptables netavark aardvark-dns > /dev/null 2>&1; podman --version'); say('podman of ' + which, r[-300:])
    sh('docker', 'cp', conf, 'eng:/etc/containers/containers.conf'); a.do('mkdir', '-p', '/run/user/0/podman')
    sh('docker', 'exec', '-d', 'eng', 'podman', 'system', 'service', '--time', '0', 'unix:///run/user/0/podman/podman.sock'); time.sleep(3)
    say(which, a.do('podman', '--version')[1] + ' ' + a.do('podman', 'info', '--format', '{{.Host.NetworkBackend}} {{.Store.GraphDriverName}} {{.Host.OCIRuntime.Name}}')[1]); say(which + ' images', a.do('podman', 'load', '-q', '-i', '/both.tar')[1][-200:])
    for n in (1, 2):
        c, r = a.do('bash', 'scripts/start.sh', limit=300); say(f'{which}: scripts/start.sh, time {n}', f'exit {c}: {r[-600:]}')
        if not a.up(): say(which + ': NO ANSWER', a.do('podman', 'logs', '--tail', '20', 'chepherd')[1]); return
        a.sign_in()
        if n == 2:
            back = wait(90, lambda: ' Up' in a.box('dora')); say(f'{which}: claude-code comes back after a restart', f'{bool(back)} {a.box("dora")} {a.tools("dora") if back else ""}'); a.end(which, 'dora'); a.api('DELETE', '/api/v1/sessions/ann')
        a.agent(which, 'ann', '/home/chepherd/repos/proof'); a.agent(which, 'dora', '/home/chepherd/repos/proof', 'claude-code')
        if n == 1:
            c, r = a.api('POST', '/api/v1/sessions/ann/restart'); time.sleep(6); say(f'{which}: ann restarted', f'{c} {a.box("ann")} {a.tools("ann")}')
            say(f'{which}: size of the terminal in the agent', a.do('podman', 'exec', a.box('ann').split()[0], 'sh', '-c', 'cat /proc/1/cmdline | tr "\\0" " " | cut -c1-80; stty -F /proc/1/fd/0 size')[1])
        say(f'{which}: what podman ps says of health', a.do('podman', 'ps', '--format', '{{.Names}} {{.Status}}')[1])
        if n == 1: t = time.time(); c, r = a.do('podman', 'stop', '--time', '20', 'chepherd'); say(f'{which}: the daemon is told to stop', f'{time.time() - t:.1f} s; left: {a.do("podman", "ps", "-a", "--format", "{{.Names}} {{.Status}}")[1] or "nothing"}')
    a.end(which, 'ann'); a.end(which, 'dora')
    log = a.do('podman', 'logs', 'chepherd')[1]; say(f'{which}: the log', '\n'.join(sorted({re.sub(r'\d{4,}', 'N', l)[:250] for l in log.split('\n') if re.search(r'(?i)level=|\bfail|Error:|panic|unshare', l)})), 1500)


PTY = '''import fcntl, json, os, pty, select, struct, sys, termios, time, signal
steps = json.loads(sys.argv[1]); argv = sys.argv[2:]
pid, fd = pty.fork()
if pid == 0: os.execvp(argv[0], argv)
out = b""
def read(t):
    global out
    end = time.time() + t
    while time.time() < end:
        if select.select([fd], [], [], .2)[0]:
            try: b = os.read(fd, 65536)
            except OSError: return
            if not b: return
            out += b
fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0)); read(4)
for s in steps:
    if s[0] == "size": fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", s[1], s[2], 0, 0))
    if s[0] == "type": os.write(fd, s[1].encode())
    if s[0] == "signal": os.kill(pid, getattr(signal, s[1]))
    read(s[-1])
t = time.time(); code = None
while time.time() - t < 25:
    p, st = os.waitpid(pid, os.WNOHANG)
    if p: code = os.waitstatus_to_exitcode(st); break
    read(.3)
print(json.dumps({"code": code, "after": round(time.time() - t, 1), "out": out.decode(errors="replace")[-500:]}))
if code is None: os.kill(pid, 9)
'''


def details():
    folder(HOME); sock = f'/run/user/{os.getuid()}/podman/podman.sock'; sh('systemctl', '--user', 'enable', '--now', 'podman.socket'); open(f'{HOME}/pty.py', 'w').write(PTY)
    def client(which, steps, *run):
        c, r = sh('podman', 'run', '--rm', '-v', f'{sock}:/s', '-v', f'{HOME}/pty.py:/pty.py:ro', '--entrypoint', 'python3', f'localhost/chepherd:{which}', '/pty.py', json.dumps(steps), 'podman', '--remote', '--url', 'unix:///s', 'run', '-it', *run, limit=120); return r[-700:]
    # 1. what the client does with signals, sizes and keys
    ignore = ['localhost/chepherd-agent:latest']
    for which, flag in (('old', []), ('new', []), ('new', ['--sig-proxy=false'])):
        n = f'{which} client {" ".join(flag) or "as it is"}'; base = ['--replace', '--name', 'p1', *flag, '--entrypoint', 'bash', *ignore]
        say(f'{n}: the window becomes 50 x 132', client(which, [['size', 50, 132, 2], ['type', 'stty size\r', 2], ['type', 'exit 7\r', 2]], *base))
        say(f'{n}: Ctrl-C in the terminal', client(which, [['type', 'sleep 100; echo code $?\r', 2], ['type', '\x03', 2], ['type', 'exit 0\r', 2]], *base))
        say(f'{n}: SIGTERM, the agent ignores it', client(which, [['signal', 'SIGTERM', 1]], *base, '-c', "trap 'echo HEARD' TERM; while true; do sleep 1; done")); say('  and the container', sh('podman', 'ps', '-a', '--filter', 'name=p1', '--format', '{{.Names}} {{.Status}}')[1]); sh('podman', 'rm', '-f', '-t', '0', 'p1')
        for how in (['kill', 'p1'], ['rm', '-f', '-t', '0', 'p1'], ['stop', '-t', '2', 'p1']):
            threading.Timer(8, lambda: sh('podman', *how)).start(); say(f'{n}: podman {" ".join(how)} from outside', client(which, [['type', '', 8]], *base, '-c', 'sleep 60')); sh('podman', 'rm', '-f', '-t', '0', 'p1')
    # 2. the state "starting"
    for name, flag in (('h1', []), ('h2', ['--no-healthcheck'])):
        c, r = sh('podman', 'run', '--rm', '-v', f'{sock}:/s', '--entrypoint', 'podman', 'localhost/chepherd:new', '--remote', '--url', 'unix:///s', 'run', '-d', '--name', name, *flag, '--entrypoint', 'sleep', *ignore, '600')
    time.sleep(45); say('podman ps after 45 s, h2 with --no-healthcheck', sh('podman', 'ps', '--format', '{{.Names}} {{.Status}}')[1]); say('health of h1', sh('podman', 'inspect', 'h1', '--format', '{{json .Config.Healthcheck}} {{json .State.Health}}')[1]); say('podman healthcheck run h1', sh('podman', 'healthcheck', 'run', 'h1')); sh('podman', 'rm', '-f', '-t', '0', 'h1', 'h2')
    # 3. start.sh in odd cases
    e = lambda **k: os.environ | k; a = Agenity()
    sh('podman', 'tag', 'localhost/chepherd:new', 'localhost/chepherd:latest'); t = time.time(); c, r = sh('bash', 'scripts/start.sh', cwd=NEW); say('start.sh', f'exit {c}, {time.time() - t:.1f} s'); a.up()
    t = time.time(); sh('podman', 'run', '--rm', '--network', 'none', '--entrypoint', 'podman', '-v', f'{sock}:/s', 'localhost/chepherd:new', '--remote', '--url', 'unix:///s', 'version'); say('the question alone takes', f'{time.time() - t:.1f} s')
    c, r = sh('bash', 'scripts/start.sh', cwd=NEW, env=e(CHEPHERD_IMAGE='localhost/chepherd:not-built')); say('start.sh, an image that is not there, while Agenity runs', f'exit {c}: {r}'); say('  Agenity still answers', a.up(4))
    sh('bash', 'scripts/start.sh', cwd=NEW); a.up()
    open(f'{HOME}/Broken', 'w').write('FROM localhost/chepherd:new\nRUN rm /usr/bin/crun /usr/bin/podman && printf "#!/bin/sh\\necho Fatal glibc error: CPU does not support x86-64-v2 >&2; exit 127\\n" > /usr/bin/podman && chmod +x /usr/bin/podman && cp /usr/bin/podman /usr/local/bin/chepherd-entrypoint\n'); sh('podman', 'build', '-q', '-t', 'localhost/chepherd:broken', '-f', f'{HOME}/Broken', HOME)
    c, r = sh('bash', 'scripts/start.sh', cwd=NEW, env=e(CHEPHERD_IMAGE='localhost/chepherd:broken')); say('start.sh, an image whose programs do not run on this processor (played), while Agenity runs', f'exit {c}: {r}'); say('  Agenity still answers', a.up(6)); say('  containers', sh('podman', 'ps', '-a', '--format', '{{.Names}} {{.Status}}')[1] or 'NONE')
    c, r = sh('bash', 'scripts/start.sh', cwd=NEW, env=e(CHEPHERD_IMAGE='localhost/chepherd:old')); say('start.sh with the old image given', f'exit {c}, answers {a.up()}'); sh('podman', 'rm', '-f', 'chepherd')
    fake = f'{HOME}/fake.sock'; s = socket.socket(socket.AF_UNIX); s.bind(fake); s.listen(8)
    c, r = sh('timeout', '60', 'podman', 'run', '--rm', '--name', 'ask', '--network', 'none', '--entrypoint', 'podman', '-v', f'{fake}:/s', 'localhost/chepherd:new', '--remote', '--url', 'unix:///s', 'version'); say('the question to a podman that takes the call and never answers, cut after 60 s', f'exit {c}: {r}'); sh('podman', 'rm', '-f', '-t', '0', 'ask')
    # 4. what is in the image
    look = 'compgen -c | sort -u'; got = {w: set(sh('podman', 'run', '--rm', '--entrypoint', 'bash', f'localhost/chepherd:{w}', '-c', look)[1].split('\n')) for w in ('old', 'new')}
    say('programs only in the old image', ' '.join(sorted(got['old'] - got['new'])), 6000)
    for w in ('old', 'new'):
        for q in ('id; cat /etc/subuid; echo --; cat /etc/subgid', 'TZ=Asia/Muscat date +%Z%z; ls /usr/share/zoneinfo | wc -l; rpm -q tzdata', 'locale 2>&1 | head -3; echo $LANG; python3 -c "import sys;print(sys.stdout.encoding, sys.version)"', 'ls -l /etc/ssl/certs/ca-certificates.crt /etc/pki/tls/certs/ca-bundle.crt; curl -sS -o /dev/null -w "%{http_code}\\n" https://github.com; python3 -c "import urllib.request as u; print(u.urlopen(\'https://github.com\').status)"', 'git --version; ls -l /usr/bin/python3; which -a python3 graphify pip3 curl find xargs less ssh gzip which awk 2>&1', 'chmod 600 /etc/shadow; su chepherd -s /bin/bash -c "podman unshare cat /proc/self/uid_map" 2>&1 | head -5', 'ls -ld /home/chepherd /home/chepherd/.local /home/chepherd/.local/state /app; umask'):
            say(f'{w}: {q[:60]}', sh('podman', 'run', '--rm', '--entrypoint', 'bash', f'localhost/chepherd:{w}', '-c', q)[1])
    c, r = sh('podman', 'run', '--rm', '--entrypoint', 'bash', 'localhost/chepherd:new', '-c', 'microdnf -y install --setopt=install_weak_deps=0 python3-pyyaml > /dev/null 2>&1; python3 --version; ls -l /usr/bin/python3'); say('new: after microdnf install of a package that brings Python 3.9', r)
    # 5. a second build
    c, r = sh('podman', 'build', '-t', 'x', '-f', 'Containerfile', '.', cwd=NEW, limit=1500); i = r.find('microdnf -y upgrade'); say('a second podman build takes the upgrade from its store', r[i - 60:i + 420])


def arm():
    folder(HOME); a = Agenity(); say('machine', sh('uname', '-m')[1] + ' ' + sh('podman', '--version')[1]); c, r = sh('bash', 'scripts/start.sh', cwd=NEW); say('scripts/start.sh', f'exit {c}: {r[-300:]}')
    say('answers', a.up()); a.sign_in(); a.agent('arm64', 'ann', '/home/chepherd/repos/proof'); a.agent('arm64', 'dora', '/home/chepherd/repos/proof', 'claude-code'); time.sleep(10); say('code graph', re.findall(r'\[graphify\].*', sh('podman', 'logs', 'chepherd')[1])[:2]); a.end('arm64', 'ann')


{'machine22': machine22, 'engine': lambda: engine(sys.argv[2]), 'details': details, 'arm': arm}[sys.argv[1]]()
