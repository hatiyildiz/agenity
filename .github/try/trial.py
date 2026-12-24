"""What changed after the first reading, used as a person uses it. Made-up data, no real sign-in.

  trial.py machine       podman of this machine: 0.9.9 with agents, the steps of the CHANGELOG to the letter, start.sh in cases that it has to refuse,
                         `agenity run`, 0.9.9 again. With podman 3.4.4: the refusal, and then the way that it names, to the letter
  trial.py docker        `agenity run` where only docker is
  trial.py nested        podman inside the image, an older storage folder"""
import os, pty, re, select, signal, socket, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib
from lib import HOME, TREE, Box, bad, fact, facts, folder, get, sh, wait

NEW = TREE['new']; STATE = f'{HOME}/.local/state/chepherd'
QUICK = 7  # seconds: Close and StopContainer one after another took 10


def main_box(): return sh('podman', 'ps', '-q', '--no-trunc', '--filter', 'name=^chepherd$')[1]


class Run(Box):
    """Agenity as a program on this machine, its agents in containers of `engine`"""
    def __init__(s, when, engine): super().__init__(when, engine, [engine]); s.at = f'{HOME}/repos/proof'; s.log = f'{HOME}/run-{len(when)}.log'
    def up(s, line):
        s.p = subprocess.Popen('exec nohup ' + line, shell=True, stdin=subprocess.DEVNULL, stdout=open(s.log, 'a'), stderr=subprocess.STDOUT, cwd=f'{HOME}/repos', start_new_session=True)
        ok = wait(90, lambda: get('/healthz')[0] == 200); c, page = get('/app/') if ok else (0, '')
        fact(s.when, 'it answers, with the dashboard', bool(ok) and c == 200 and '<html' in page.lower(), f'{c}, {len(page)} characters' if ok else open(s.log).read()[-1500:])
        s.token = open(f'{STATE}/auth.printed').read().strip(); return ok
    def out(s, *c, **k): return (0, open(s.log).read()) if c[0] == 'logs' else super().out(*c, **k)
    def told(s, n):
        """the daemon gets SIGTERM while n agents run"""
        t = time.time(); s.p.send_signal(signal.SIGTERM); wait(40, lambda: s.p.poll() is not None, .1); took = time.time() - t
        time.sleep(15); left = [l for l in s.names() if 'chepherd-agent' in l]
        fact(s.when, f'told to end with {n} agents that ignore SIGTERM, it ends in time and leaves nothing', took < QUICK and not left and 'not every agent ended' not in open(s.log).read(), f'{took:.1f} s, left 15 s later: {left or "nothing"}')


def quick(b, name):
    t = time.time(); c, r = b.api('DELETE', f'/api/v1/sessions/{name}'); gone = wait(20, lambda: not b.box(name), .2); took = time.time() - t
    fact(b.when, f'{name}, who ignores SIGTERM, is stopped in time', c < 300 and bool(gone) and took < QUICK, f'{c}, {took:.1f} s')


def program(engine, when, line):
    b = Run(when, engine)
    if not b.up(line): return b
    for n in ('ann', 'bob', 'cid', 'dan'): b.api('DELETE', f'/api/v1/sessions/{n}'); t = time.time(); r = b.start(n); fact(when, f'{n} was started in', None, f'{time.time() - t:.0f} s'); r is True or fact(when, f'{n} is accepted', False, r); b.works(n)
    fact(when, 'what the engine says of them', None, ' | '.join(b.names()))
    quick(b, 'ann'); b.told(3); return b


def steps():
    """the block of the CHANGELOG for whoever uses start.sh, without `git pull`"""
    text = open(NEW + '/CHANGELOG.md').read(); a = text.index('**You start Agenity with `scripts/start.sh`.**'); block = text[text.index('```bash', a) + 7:]
    return [l.strip() for l in block[:block.index('```')].strip().split('\n') if l.strip() != 'git pull &&']


def refused(what, words, env=None):
    """start.sh of the new version while Agenity runs: exit 1, the reason, and the same Agenity goes on"""
    was, t = main_box(), time.time(); c, r = sh('bash', 'scripts/start.sh', cwd=NEW, env=os.environ | (env or {}), limit=300); took = time.time() - t
    ok = c == 1 and bool(was) and main_box() == was and get('/healthz')[0] == 200 and all(w in r for w in [*words, 'An Agenity that is running was not touched'])
    fact('new, start.sh asks', f'{what}: refused, and the one that runs goes on', ok, f'exit {c}, {took:.1f} s: {" / ".join(r.split(chr(10)))[-600:]}')
    left = [l for l in sh('podman', 'ps', '-a', '--format', '{{.Names}} {{.Image}} {{.Command}}')[1].split('\n') if l and not l.startswith('chepherd')]
    fact('new, start.sh asks', f'{what}: no container of the question is left', not left, left); return r


def runs(which='chepherd:old', tree='old'): return sh('bash', 'scripts/start.sh', cwd=TREE[tree], env=os.environ | {'CHEPHERD_IMAGE': which})


def files(b, agent, when):
    """E: a file that ann of 0.9.9 made, and the command of the CHANGELOG"""
    add = lambda: b.agents_box('exec', b.box(agent), 'sh', '-c', f'cd {b.at} && echo more >> by-ann.txt')
    p = f'{HOME}/repos/proof/by-ann.txt'; own = lambda: f'{os.stat(p).st_uid}:{os.stat(p).st_gid}, the person is {os.getuid()}:{os.getgid()}'
    c, r = add(); fact(when, 'a file of an agent of 0.9.9 in ~/repos: the new agent can change it', None, f'exit {c} {r[-120:]} | it belongs to {own()}'); before = c
    line = re.findall(r'`(podman unshare chown [^`]*)`', open(NEW + '/CHANGELOG.md').read())[0].replace('<repository>', 'proof')
    c, r = sh('bash', '-c', line); c2, r2 = add(); fact(when, f'after the command of the CHANGELOG it can: {line}', before != 0 and c == 0 and c2 == 0 and os.stat(p).st_uid == os.getuid(), f'exit {c} {r[-200:]}, then exit {c2} {r2[-120:]} | it belongs to {own()}')
    c, r = sh('git', '-C', f'{HOME}/repos/proof', 'status', '--short'); fact(when, 'git works there for the person', c == 0, r[-200:])


def ctrl_c(what):
    """start.sh in a terminal of its own; Ctrl-C 4 seconds after it began"""
    was = main_box(); before = set(os.listdir('/tmp')); kid, fd = pty.fork()
    if kid == 0: os.chdir(NEW); os.execvp('bash', ['bash', 'scripts/start.sh'])
    time.sleep(4); asks = [l for l in sh('podman', 'ps', '--format', '{{.Names}} {{.Command}}')[1].split('\n') if l and not l.startswith('chepherd')]; os.write(fd, b'\x03'); t = time.time(); code = None
    while code is None and time.time() - t < 90:
        if select.select([fd], [], [], .02)[0]:
            try: os.read(fd, 65536)
            except OSError: pass
        p, st = os.waitpid(kid, os.WNOHANG)
        if p: code = os.waitstatus_to_exitcode(st)
    took = time.time() - t; time.sleep(8); left = [l for l in sh('podman', 'ps', '-a', '--format', '{{.Names}} {{.Command}}')[1].split('\n') if l and not l.startswith('chepherd')]
    files = [f for f in set(os.listdir('/tmp')) - before if f.startswith('tmp.')]
    fact('new, start.sh asks', f'{what}, and Ctrl-C: it ends at once and leaves nothing, and the one that runs goes on', bool(asks) and code == 130 and took < 2 and main_box() == was and not left and not files, f'the question ran: {bool(asks)}; exit {code} after {took:.1f} s; containers left {left}, files left {files}')


def machine():
    old_podman = sh('podman', '--version')[1].split()[-1].startswith('3.'); W = 'new, start.sh asks'
    fact('machine', 'podman', None, sh('podman', '--version')[1])
    c, r = runs(); b = Box('old image', 'podman', ['podman']); fact('old image', 'scripts/start.sh', c == 0, r[-200:]); b.answers(); b.start('ann'); b.works('ann'); token = b.token
    fact('old image', 'ann makes a file', b.agents_box('exec', b.box('ann'), 'sh', '-c', f'cd {b.at} && echo of ann > by-ann.txt')[0] == 0)
    if old_podman:
        sh('podman', 'tag', 'chepherd:new', 'chepherd:latest'); r = refused('podman 3.4.4', ['needs podman 4.0 or newer', 'podman version 3.4.4', 'with a version after 0.9.9'])
        line = re.findall(r'agenity run .*', r)[0]; c, r = sh('bash', 'scripts/stop.sh', cwd=NEW); fact('new, without its image', 'scripts/stop.sh', c == 0 and not main_box(), r)
    else:
        # the steps of the CHANGELOG as they stand, once with a build of the dashboard that fails: nothing after it, the old one goes on
        was = main_box(); lines = steps(); fact('new image', 'the steps of the CHANGELOG', None, ' '.join(lines)); open(f'{HOME}/steps.sh', 'w').write('\n'.join(lines) + '\n')
        c, r = sh('bash', f'{HOME}/steps.sh', cwd=NEW, env=os.environ | {'PATH': f'{HOME}/no-npm:' + os.environ['PATH']}); fact('new image', 'the steps with an npm that fails end there, and the one that runs goes on', c != 0 and main_box() == was and 'STEP' not in r, f'exit {c}: {r[-200:]}')
        t = time.time(); c, r = sh('bash', f'{HOME}/steps.sh', cwd=NEW, limit=3600); b = Box('new image', 'podman', ['podman']); fact(b.when, 'the steps of the CHANGELOG, over a running 0.9.9 with an agent', c == 0, f'exit {c}, {time.time() - t:.0f} s: {r[-300:]}'); b.answers()
        fact(b.when, 'the sign-in token is the one of 0.9.9', b.token == token); b.whole(lambda: sh('bash', 'scripts/start.sh', cwd=NEW)); b.start('bob'); b.works('bob')
        fact(W, 'the ports that podman names', None, sh('podman', 'port', 'chepherd')[1])
        # C: each while Agenity runs with an agent
        os.rename(f'{NEW}/web/dist', f'{NEW}/web/away'); refused('the dashboard is not built', ['the dashboard is not built', 'npm run build']); os.rename(f'{NEW}/web/away', f'{NEW}/web/dist')
        other = socket.socket(); other.bind(('127.0.0.1', 8090)); other.listen(9); refused('another program has the port', ['another program has port 8090'], {'CHEPHERD_PORT': '8090'}); other.close()
        for p in ('x', '80830', '9090', '08083', '-1', '22 23'): refused(f'the port {p!r}', [f'CHEPHERD_PORT is {p}.'], {'CHEPHERD_PORT': p})
        refused('an image that is nowhere', ['there is no image'], {'CHEPHERD_IMAGE': 'localhost/nowhere:1'})
        refused('an image that is not here yet and is not Agenity', ['does not work on this machine'], {'CHEPHERD_IMAGE': 'docker.io/library/alpine:3.20'})
        refused('an image whose programs do not run on this processor (played)', ['does not work on this machine (exit 127)', 'x86-64-v2'], {'CHEPHERD_IMAGE': 'localhost/played:1'})
        refused('no agent image, and an image that does not work: nothing is built', ['does not work on this machine (exit 127)'], {'CHEPHERD_IMAGE': 'localhost/played:1', 'CHEPHERD_AGENT_IMAGE': 'localhost/no-agent:1'})
        fact('new, start.sh asks', 'no agent image was built', sh('podman', 'image', 'exists', 'localhost/no-agent:1')[0] != 0)
        # a podman that takes the call and never answers
        path = f'/run/user/{os.getuid()}/podman/podman.sock'; sh('systemctl', '--user', 'stop', 'podman.socket', 'podman.service')
        if os.path.exists(path): os.unlink(path)
        quiet = socket.socket(socket.AF_UNIX); quiet.bind(path); quiet.listen(16); kept = []
        threading.Thread(target=lambda: [kept.append(quiet.accept()) for _ in range(99)], daemon=True).start()
        ctrl_c('a podman that never answers'); refused('a podman that never answers', ['no answer within 60 seconds']); quiet.close(); os.unlink(path)
        refused('no socket, and systemd cannot make one', ['does not work on this machine'], {'PATH': f'{HOME}/no-systemd:' + os.environ['PATH']})
        sh('systemctl', '--user', 'start', 'podman.socket')
        for where, call in ((HOME, f'{NEW}/scripts/start.sh'), (f'{NEW}/scripts', './start.sh'), (f'{NEW}/web/src', '../../scripts/start.sh')):
            was = main_box(); c, r = sh('bash', call, cwd=where); b.when = 'new, called elsewhere'; fact(b.when, f'{call.replace(NEW, "<clone>")} replaces the one that has both ports', c == 0 and main_box() not in ('', was), f'exit {c}: {r[-200:]}'); b.answers()
        c, r = sh('bash', 'scripts/start.sh', cwd=NEW, env=os.environ | {'CHEPHERD_PORT': '8084'}); fact(b.when, 'to another port, while the one that is replaced has 9090', c == 0 and '127.0.0.1:8084' in sh('podman', 'port', 'chepherd')[1], r[-200:])
        c, r = sh('bash', 'scripts/start.sh', cwd=NEW, env=os.environ | {'CHEPHERD_IMAGE': 'chepherd:old'}); o = Box('new start.sh, old image', 'podman', ['podman'])
        fact(o.when, 'it starts an older image that somebody names', c == 0, r[-300:]); o.answers(); o.start('eve'); o.works('eve'); o.ends('eve')
        # a port that podman may not take: nobody can ask that before; the words at the end
        c, r = sh('bash', 'scripts/start.sh', cwd=NEW, env=os.environ | {'CHEPHERD_PORT': '80'}); fact(b.when, 'port 80, which podman may not take: it says what is so now', c not in (0, 1) and 'could not start Agenity' in r and 'start this again' in r and not main_box(), f'exit {c}: {r[-500:]}')
        fact(b.when, 'and what is left', None, sh('podman', 'ps', '-a', '--format', '{{.Names}} {{.Status}}')[1] or 'nothing'); line = f'agenity run --listen 127.0.0.1:8083 --state-dir {STATE} --cwd {HOME}/repos'
    p = Run('new, without its image', 'podman'); p.up(line); fact(p.when, 'the sign-in token is the one of 0.9.9', p.token == token); p.start('cid'); p.works('cid'); files(p, 'cid', p.when)
    if not old_podman:
        # `agenity run` has 8083 and 9090, and start.sh is called: it is another program
        c, r = sh('bash', 'scripts/start.sh', cwd=NEW); fact(W, '`agenity run` is running: refused, and it goes on', c == 1 and 'another program has port 9090' in r and 'end it first' in r and p.p.poll() is None and get('/healthz')[0] == 200, f'exit {c}: {r[-300:]}')
        c, r = sh('bash', 'scripts/start.sh', cwd=NEW, env=os.environ | {'CHEPHERD_PORT': '8084'}); fact(W, '... also with another port for the dashboard', c == 1 and 'another program has port 9090' in r and p.p.poll() is None, f'exit {c}: {r[-300:]}')
    quick(p, 'cid')
    for n in ('eve', 'gus', 'hal'): p.api('DELETE', f'/api/v1/sessions/{n}'); p.start(n); p.works(n)
    p.told(3)
    c, r = runs(); b = Box('old image again', 'podman', ['podman']); fact(b.when, 'scripts/start.sh', c == 0, r[-200:]); b.answers(); b.start('fay'); b.works('fay'); b.ends('fay'); fact(b.when, 'the sign-in token is still the same', b.token == token)


def docker():
    fact('machine', 'docker', None, sh('docker', 'version', '--format', '{{.Client.Version}} {{.Server.Version}}')[1]); fact('machine', 'no podman', sh('bash', '-c', 'command -v podman')[0] != 0)
    b = program('docker', 'new, docker, agenity run', f'agenity run --listen 127.0.0.1:8083 --state-dir {STATE} --cwd {HOME}/repos')
    # does the client hand SIGTERM on? a program that counts what it gets
    for flags in ([], ['--sig-proxy=false']):
        sh('docker', 'rm', '-f', 'counts'); p = subprocess.Popen(['script', '-qec', 'docker run -it --name counts ' + ' '.join(flags) + ' --entrypoint bash chepherd-agent:latest -c "trap \'echo got >> /tmp/x\' TERM; while :; do sleep .2; done"', '/dev/null'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        wait(30, lambda: 'Up' in sh('docker', 'ps', '--filter', 'name=^counts$', '--format', '{{.Status}}')[1]); time.sleep(2)
        sh('pkill', '-TERM', '-x', '-f', 'docker run -it --name counts .*'); time.sleep(2)
        fact('docker', f'SIGTERM to `docker run {" ".join(flags)}` reaches the program in the container', None, sh('docker', 'exec', 'counts', 'cat', '/tmp/x')[1]); sh('docker', 'rm', '-f', 'counts'); p.terminate()


folder()
try: {'machine': machine, 'docker': docker, 'nested': lambda: lib.nested('podman')}[sys.argv[1]]()
except Exception as e: bad.append(f'the trial broke off: {type(e).__name__}: {str(e)[:900]}')
print('BAD:', bad or 'nothing'); sys.exit(bool(bad))
