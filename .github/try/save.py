"""An agent has 5 seconds from its first SIGTERM on, in every way in which it ends. save.py <engine>
saver.py (the agent), Program and noted are those of the second reading, unchanged. BAD: it needs 2 or 4 seconds to save and could not."""
import os, re, signal, sys, time
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'second.py')).read().rsplit("{'save'", 1)[0]
exec(src)
E = sys.argv[1]; a = Program(); a.engine = E; bad = []


def work(name, need):
    os.makedirs(f'{H}/repos/{name}', exist_ok=True); open(f'{H}/repos/{name}/need', 'w').write(str(need)); p = f'{H}/repos/{name}/noted'
    a.api('DELETE', f'/api/v1/sessions/{name}')
    if os.path.exists(p): os.unlink(p)
    c, r = a.api('POST', '/api/v1/sessions', {'name': name, 'agent': 'lean-coder', 'cwd': f'{H}/repos/{name}', 'team': 'crew', 'role': 'worker'})
    if not wait(120, lambda: os.path.exists(p) and 'starts' in open(p).read(), .3): bad.append(f'{name} did not start'); say(f'BAD {name} did not start', f'{c} {r[:300]} {END(open(a.log).read())}')
    time.sleep(2)


def verdict(what, name, need, since, took=None):
    """need 2 or 4: it has to save. 60: it never ends by itself, has its 5 seconds, and nobody waits for it much longer"""
    n = noted(name, since); had = float((re.findall(r'it had ([\d.]+) s', n) or ['0'])[0])
    ok = n.startswith('SAVED') if need < 5 else 4.8 <= had <= 7 and (took is None or took < 7.5)
    if not ok: bad.append(f'{what}, needs {need} s')
    say(f'{"ok  " if ok else "BAD "} {E}: {what}, the agent needs {need} s', n + (f' | it took {took:.1f} s' if took else ''))


def one(what, need, act):
    n = f'n{need}'; work(n, need); t = time.time(); act(n); took = time.time() - t; time.sleep(1); verdict(what, n, need, t, took)


def remove(n): return a.api('DELETE', f'/api/v1/sessions/{n}')


def client_gone(n):
    """docker's client is killed, the container lives on; then a person removes the agent"""
    c = sh('pkill', '-KILL', '-f', rf'^(\S*/)?{E} run .*-{n} ')[0]; time.sleep(3)
    say(f'{E}: its client was killed ({c}); 3 s later', f'{noted(n)} | {next((l for l in sh(E, "ps", "-a", "--format", "{{.Names}} {{.Status}}")[1].split(chr(10)) if l.split()[0].endswith("-" + n)), "no container")}'); remove(n)


say('engine', sh(E, 'version', '--format', '{{.Client.Version}} {{.Server.Version}}')[1]); say(f'{E}: agenity run answers', a.begin())
for need in (2, 4, 60): one('removed', need, remove)
one('restarted', 4, lambda n: a.api('POST', f'/api/v1/sessions/{n}/restart')); remove('n4')
if E == 'docker': t = time.time(); one('removed after its client was killed', 4, client_gone)
for sig in ('SIGINT', 'SIGTERM'):
    for n in (2, 4, 60): work(f'n{n}', n)
    t = time.time(); a.p.send_signal(getattr(signal, sig)); a.p.wait(60); took = time.time() - t; time.sleep(1)
    for n in (2, 4, 60): verdict(f'the daemon gets {sig}, three agents', f'n{n}', n, t, took)
    say(f'{E}: left', sh(E, 'ps', '-a', '--format', '{{.Names}} {{.Status}}')[1] or 'nothing'); a.begin()
for n in (2, 4): work(f'n{n}', n)
remove('n60'); t = time.time(); a.p.kill(); a.p.wait(); time.sleep(8); say(f'{E}: the daemon is killed: 8 s later', sh(E, 'ps', '-a', '--format', '{{.Names}} {{.Status}}')[1])
t = time.time(); a.begin(); time.sleep(20)
for n in (2, 4): verdict('the daemon was killed and is started again', f'n{n}', n, t)
print('BAD:', bad or 'nothing'); sys.exit(bool(bad))
