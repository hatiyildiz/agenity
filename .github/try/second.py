"""Second look: what a person meets. Made-up data, no real sign-in.

  second.py save <engine>   agents that save at SIGTERM: a stop, a restart, a handoff, Ctrl-C, SIGTERM, a killed daemon
  second.py words           podman 3.4.4, a clone of 0.9.9 with agents: README and CHANGELOG word for word
  second.py ends            start.sh with a running Agenity: every end that is not a refusal, Ctrl-C, two at once"""
import os, pty, re, select, signal, subprocess, sys, threading, time, termios
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'read.py')).read().rsplit("{'machine22'", 1)[0]; exec(src)
H = HOME; S = f'{H}/.local/state/chepherd'
END = lambda r, n=600: ' / '.join(l for l in r.strip().split('\n') if l.strip())[-n:]


class Program(Agenity):
    """agenity run on this machine; its agents in containers of `engine`"""
    def begin(s, state=S, port=8083, program='agenity'):
        s.port, s.engine, s.log = port, getattr(s, 'engine', 'podman'), f'{H}/run.log'
        s.p = subprocess.Popen([program, 'run', '--listen', f'127.0.0.1:{port}', '--state-dir', state, '--cwd', f'{H}/repos'], stdout=open(s.log, 'a'), stderr=subprocess.STDOUT, cwd=f'{H}/repos', stdin=subprocess.DEVNULL, start_new_session=True)
        ok = s.up(90); s.token = open(f'{state}/auth.printed').read().strip() if ok else ''; return ok


def noted(name, since=0):
    """what the agent noted: the signals with their time after the first, and whether it could save"""
    try: L = [l.split(' ', 1) for l in open(f'{H}/repos/{name}/noted').read().strip().split('\n')]
    except OSError: return 'it noted nothing'
    L = [(float(t), w) for t, w in L if float(t) >= since]; sig = [(t, w) for t, w in L if w.startswith('signal')]
    if not sig: return 'no signal'
    a = next((t for t, w in sig if 'HUP' not in w), sig[0][0]); last = max(t for t, w in L if t >= a and not w.startswith('starts'))
    done = any(w == 'SAVED' for t, w in L)
    return f'{"SAVED" if done else "NOT SAVED"} | signals {[(w[7:], round(t - a, 1)) for t, w in sig]} | it had {last - a:.1f} s'


def save(engine):
    a = Program(); a.engine = engine
    def work(name, need):
        os.makedirs(f'{H}/repos/{name}', exist_ok=True); open(f'{H}/repos/{name}/need', 'w').write(str(need)); p = f'{H}/repos/{name}/noted'
        if os.path.exists(p): os.unlink(p)
        for _ in range(2):
            c, r = a.api('POST', '/api/v1/sessions', {'name': name, 'agent': 'lean-coder', 'cwd': f'{H}/repos/{name}', 'team': 'crew', 'role': 'worker'})
            if c == 201: break
            a.api('DELETE', f'/api/v1/sessions/{name}')
        if not wait(60, lambda: os.path.exists(p) and 'starts' in open(p).read(), .3): say(f'{engine}: {name} DID NOT START', f'{c} {r[:300]} {END(open(a.log).read())}')
        time.sleep(2)
    say('engine', sh(engine, 'version', '--format', '{{.Client.Version}} {{.Server.Version}}')[1]); say(f'{engine}: agenity run answers', a.begin())
    def one(what, need, act):
        n = f'n{str(need).replace(".", "")}'; work(n, need); t = time.time(); act(n); took = time.time() - t; time.sleep(1.5); say(f'{engine}: {what}, the agent needs {need} s', f'{noted(n, t)} | the call took {took:.1f} s')
    for need in (2, 4, 5.5): one('stop', need, lambda n: a.api('DELETE', f'/api/v1/sessions/{n}'))
    one('restart', 4, lambda n: a.api('POST', f'/api/v1/sessions/{n}/restart')); a.api('DELETE', '/api/v1/sessions/n4')
    work('to', 1); one('handoff', 4, lambda n: say('handoff', a.api('POST', f'/api/v1/sessions/{n}/handoff', {'target': 'to'})[1][:200])); a.api('DELETE', '/api/v1/sessions/n4'); a.api('DELETE', '/api/v1/sessions/to')
    for sig in ('SIGINT', 'SIGTERM'):
        work('n2', 2); work('n4', 4); t = time.time(); a.p.send_signal(getattr(signal, sig)); a.p.wait(40); took = time.time() - t; time.sleep(2)
        say(f'{engine}: the daemon gets {sig}, two agents', f'n2: {noted("n2", t)} || n4: {noted("n4", t)} | the daemon ended after {took:.1f} s'); a.begin()
        for n in ('n2', 'n4'): a.api('DELETE', f'/api/v1/sessions/{n}')
    work('n4', 4); work('n2', 2); t = time.time(); a.p.kill(); a.p.wait(); time.sleep(8); say(f'{engine}: the daemon is killed: 8 s later', f'{noted("n4", t)} || {sh(engine, "ps", "-a", "--format", "{{.Names}} {{.Status}}")[1]}')
    t = time.time(); a.begin(); time.sleep(12); say(f'{engine}: ... and started again: n4, n2', f'{noted("n4", t)} || {noted("n2", t)}'); say('and then', sh(engine, 'ps', '-a', '--format', '{{.Names}} {{.Status}}')[1])


def who(p):
    st = os.stat(p); return f'{st.st_uid}:{st.st_gid} {oct(st.st_mode)[-3:]}'


def words():
    folder(H); sh('chmod', '-R', 'go-w', f'{H}/repos'); a = Agenity(); NEWBIN = f'{H}/new-agenity'; box = lambda: sh('podman', 'ps', '-a', '--format', '{{.Names}} {{.Status}}')[1] or 'nothing'
    say('machine', sh('podman', '--version')[1]); say('0.9.9 starts', END(sh('bash', 'scripts/start.sh', cwd=OLD)[1], 200)); a.up(); a.sign_in(); first = a.token
    a.agent('0.9.9', 'ann', '/home/chepherd/repos/proof'); a.agent('0.9.9', 'dora', '/home/chepherd/repos/proof', 'claude-code')
    c, r = sh('podman', 'exec', a.box('ann').split()[0], 'sh', '-c', 'id; echo from-ann > by-ann.txt; echo more >> main.go; git -c user.name=a -c user.email=a@a add -A; git -c user.name=a -c user.email=a@a commit -qm x; ls -ln'); say('0.9.9: ann works in the folder', f'exit {c}: {r}')
    say('on the machine', {f: who(f'{H}/repos/proof/{f}') for f in os.listdir(f'{H}/repos/proof')})
    # today's installer, word for word
    c, r = sh('sh', f'{NEW}/web/public/install.sh', env=os.environ | {'HOME': f'{H}/today'}); say('the installer of today', f'exit {c}: {END(r, 300)}')
    today = next((p for p in (f'{H}/today/.local/bin/agenity', f'{H}/today/bin/agenity', '/usr/local/bin/agenity') if os.path.exists(p)), ''); say('it installs', f'{today} {END(sh(today, "version")[1]) if today else ""}')
    # README: "install Agenity like this, and then: scripts/stop.sh / agenity run ...": the clone is still the one of 0.9.9
    c, r = sh('bash', 'scripts/stop.sh', cwd=OLD); say('scripts/stop.sh in the clone as it is (0.9.9)', f'exit {c}: {r}'); say('what is there after it', box())
    if today:
        t = Program(); say('today: agenity run --state-dir, answers', t.begin(program=today)); t.agent('today', 'tim', f'{H}/repos/proof'); t.p.terminate(); t.p.wait(40); say('today: what is there', box())
    n = Program(); say('new program: answers', n.begin(program=NEWBIN)); say('same token', n.token == first); say('what is there', box()); say('it knows', n.api('GET', '/api/v1/sessions')[1][:300])
    for name, kind in (('eve', 'lean-coder'), ('cleo', 'claude-code')): n.agent('new program', name, f'{H}/repos/proof', kind)
    b = n.box('eve').split()
    if b: c, r = sh('podman', 'exec', b[0], 'sh', '-c', 'id; echo x >> by-ann.txt; echo x >> main.go; touch mine; git -c user.name=a -c user.email=a@a add -A; git -c user.name=a -c user.email=a@a commit -qm y; git log --oneline | cat; ls -ln'); say('new program: eve works on in the folder where ann worked', f'exit {c}: {r}')
    time.sleep(35); say('35 s later', box()); say('its log', END('\n'.join(l for l in open(n.log).read().split('\n') if re.search('(?i)error|fail|warn|denied|reaper', l)), 1200))
    dead = sh('podman', 'top', next((x.split()[0] for x in box().split('\n') if '42102551-dora' in x), 'none'))[1]; say('the agent dora of 0.9.9 is still at work', dead)
    n.p.terminate(); n.p.wait(40); say('after SIGTERM', box())
    c, r = sh('bash', 'scripts/stop.sh', cwd=NEW); say('scripts/stop.sh of the new version now', f'{r} | {box()}')


def ends():
    folder(H); a = Agenity(); run = lambda **k: sh('bash', f'{NEW}/scripts/start.sh', cwd=k.pop('cwd', NEW), env=os.environ | {x: y for x, y in k.items()}, limit=400); ident = lambda: sh('podman', 'ps', '-q', '--filter', 'name=^chepherd$')[1]
    say('machine', sh('podman', '--version')[1]); c, r = run(); say('start.sh', f'{c} {END(r, 200)}'); a.up(); a.sign_in()
    t = []
    for _ in range(5): s = time.time(); c, r = sh('podman', 'exec', 'chepherd', 'podman', '--remote', '--url', 'unix:///run/host-podman/podman.sock', 'version', '--format', '{{.Server.Version}}'); t.append(round(time.time() - s, 2))
    say('the question for the version, five times, with podman exec around it', f'{t} {r}'); s = time.time(); sh('podman', 'exec', 'chepherd', 'true'); say('podman exec alone', f'{time.time() - s:.2f}')
    s = time.time(); a.start('ann', '/home/chepherd/repos/proof'); say('the start of an agent takes', f'{time.time() - s:.2f} s')
    # the engine is slow: its service is stopped as with SIGSTOP, for 25 s and then for as long as it takes
    for hold in (25, 100):
        sh('podman', '--remote', 'version'); pid = sh('pgrep', '-f', 'podman.*system service')[1].split(); [os.kill(int(p), signal.SIGSTOP) for p in pid]
        threading.Timer(hold, lambda: [os.kill(int(p), signal.SIGCONT) for p in pid]).start(); s = time.time(); r = a.start(f'slow{hold}', '/home/chepherd/repos/proof'); took = time.time() - s; h = a.api('GET', '/healthz')[0]; wait(60, lambda: ' Up' in a.box(f'slow{hold}')); time.sleep(3)
        say(f'the service of podman ({pid}) stands still for {hold} s, an agent is started', f'{r} after {took:.1f} s; healthz {h}; then: {a.box(f"slow{hold}")}')
    say('the log of it', END('\n'.join(l for l in sh('podman', 'logs', 'chepherd')[1].split('\n') if 'slow' in l), 1500))
    def case(what, **k):
        a.up(); was = ident(); c, r = run(**k); time.sleep(2); now = ident(); say(what, f'exit {c} | before {was[:6]} after {now[:6] or "NOTHING RUNS"} | healthz {a.api("GET", "/healthz")[0]} | {END(r, 420)}')
        if not now: run(); a.up()
    case('start.sh from another folder (there is no web/dist)', cwd=H)
    os.rename(f'{NEW}/web/dist', f'{NEW}/web/away'); case('the build of the dashboard failed: no web/dist'); os.rename(f'{NEW}/web/away', f'{NEW}/web/dist')
    case('a port that is taken', CHEPHERD_PORT='22'); case('a port that is no port', CHEPHERD_PORT='x')
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('127.0.0.1', 8090)); s.listen(1); case('another program has the port that is asked for', CHEPHERD_PORT='8090'); s.close()
    os.rename(f'{NEW}/Dockerfile.agent', f'{NEW}/d'); case('no agent image and no Dockerfile.agent', CHEPHERD_AGENT_IMAGE='localhost/none:1'); open(f'{NEW}/Dockerfile.agent', 'w').write('FROM localhost/chepherd:latest\nRUN false\n'); case('the build of the agent image fails', CHEPHERD_AGENT_IMAGE='localhost/none:1'); os.rename(f'{NEW}/d', f'{NEW}/Dockerfile.agent')
    # Ctrl-C while it asks: the machine's podman is slow for a moment and then answers
    for after, hold in ((1.0, 6), (0.2, 0), (0.5, 0)):
        a.up(); was = ident(); sh('podman', '--remote', 'version'); pid = sh('pgrep', '-f', 'podman.*system service')[1].split() if hold else []; [os.kill(int(p), signal.SIGSTOP) for p in pid]
        kid, fd = pty.fork()
        if kid == 0: os.chdir(NEW); os.execvp('bash', ['bash', 'scripts/start.sh'])
        s, out = time.time(), b''; pressed = False; code = None
        while time.time() - s < 90:
            if not pressed and time.time() - s >= after: os.write(fd, b'\x03'); pressed = time.time()
            if pid and time.time() - s >= hold: [os.kill(int(p), signal.SIGCONT) for p in pid]; pid = []
            if select.select([fd], [], [], .05)[0]:
                try: out += os.read(fd, 65536)
                except OSError: pass
            p, st = os.waitpid(kid, os.WNOHANG)
            if p: code = os.waitstatus_to_exitcode(st); break
        took = time.time() - s; time.sleep(4); now = ident(); say(f'Ctrl-C {after} s after start.sh began' + (f', podman answers after {hold} s' if hold else ''), f'start.sh ended with {code} after {took:.1f} s | the Agenity before {was[:6]}, now {now[:6] or "NOTHING RUNS"} | {END(out.decode(errors="replace"), 400)} | containers {sh("podman", "ps", "-a", "--format", "{{.Names}} {{.Status}}")[1]}')
        if not now: run()
    for n in range(4):
        a.up(); res = []; T = [threading.Thread(target=lambda: res.append(run())) for _ in range(2)]; [x.start() or time.sleep(.3 * n) for x in T]; [x.join() for x in T]; time.sleep(4)
        say(f'two start.sh, {.3 * n:.1f} s apart', f'exits {[c for c, r in res]} | runs {ident()[:6] or "NOTHING"} healthz {a.api("GET", "/healthz")[0]} | {[END(r, 160) for c, r in res if c]}')


{'save': lambda: save(sys.argv[2]), 'words': words, 'ends': ends}[sys.argv[1]]()
