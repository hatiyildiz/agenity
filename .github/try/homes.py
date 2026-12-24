"""Whose files are those in the home of an agent, and what does it cost to make them the person's? Not committed."""
import os, pwd, statistics, subprocess, time
IMG, U, G = 'localhost/chepherd-agent:latest', os.getuid(), os.getgid(); TOP = os.path.expanduser('~/homes'); os.makedirs(TOP)
def sh(*c, t=900):
    a = time.time(); r = subprocess.run(c, capture_output=True, text=True, timeout=t); return r.returncode, (r.stdout + r.stderr).strip(), time.time() - a
def say(what, *v): print('RESULT', what + ':', *v, flush=True)
def used():
    s = os.statvfs(os.path.expanduser('~')); return (s.f_blocks - s.f_bfree) * s.f_frsize >> 20
ways = {'as today': [], 'keep-id, user of the person': ['--userns=keep-id', '--user', f'{U}:{G}'], 'keep-id:uid=1000': ['--userns=keep-id:uid=1000,gid=1000']}
say('podman', sh('podman', '--version')[1], 'person', U, pwd.getpwuid(U).pw_name)
say('store', sh('podman', 'info', '--format', '{{.Store.GraphDriverName}} {{.Store.GraphStatus}}')[1][:300])
say('image, MB', int(sh('podman', 'image', 'inspect', '--format', '{{.Size}}', IMG)[1]) >> 20, 'layers', sh('podman', 'image', 'inspect', '--format', '{{len .RootFS.Layers}}', IMG)[1])
def home(name):
    d = f'{TOP}/{name}'; os.makedirs(d + '/.claude/projects', exist_ok=True); return d
WRITES = 'mkdir -p $HOME/.claude/skills/a $HOME/.claude/projects/p; echo talk > $HOME/.claude/projects/p/t.jsonl; chmod 700 $HOME/.claude/projects/p; umask 077; echo secret-stand-in > $HOME/.claude/.credentials.json; id'
def owner(p):
    try: s = os.lstat(p); return f'{s.st_uid}:{s.st_gid} {oct(s.st_mode & 0o777)}'
    except OSError as e: return type(e).__name__
def can(d):
    r = []
    for what, f in (('writes a briefing', lambda: open(d + '/.claude/CLAUDE.md', 'w').write('x')), ('makes a folder', lambda: os.makedirs(d + '/.claude/skills/b')), ('reads the sign-in', lambda: open(d + '/.claude/.credentials.json').read()), ('reads the talk', lambda: open(d + '/.claude/projects/p/t.jsonl').read()), ('removes', lambda: os.remove(d + '/.claude/projects/p/t.jsonl'))):
        try: f(); r.append(what + ' yes')
        except OSError as e: r.append(f'{what} NO ({type(e).__name__})')
    return ', '.join(r)
for way, args in ways.items():
    before = used(); times = []
    for _ in range(4):
        e, o, t = sh('podman', 'run', '--rm', *args, '--entrypoint', 'id', IMG); times.append(f'{t:.1f}')
        if e: break
    say(way + ' | start, seconds each', times, '| disk, MB', used() - before, '|', o[-200:])
    if e: continue
    d = home(way.replace(' ', '-').replace(',', '').replace(':', '').replace('=', '')); work = d + '-work'; os.makedirs(work, exist_ok=True)
    run = lambda d, cmd: sh('podman', 'run', '--rm', *args, '-e', 'HOME=/home/agent', '-v', d + ':/home/agent:rw,U', '-v', work + ':' + work, '-w', work, '--entrypoint', 'sh', IMG, '-c', cmd)
    say(way + ' | in the container', run(d, WRITES)[:2])
    say(way + ' | home', owner(d), '| sign-in', owner(d + '/.claude/.credentials.json'))
    say(way + ' | the person', can(d))
    say(way + " | the agent in the person's folder", run(d, 'touch by-the-agent && echo writes; whoami; git -C ' + work + ' init -q . && echo git works')[1][-200:], owner(work + '/by-the-agent'))
    if args:  # a home that an earlier version left
        old = home('old-' + os.path.basename(d)); sh('podman', 'run', '--rm', '-e', 'HOME=/home/agent', '-v', old + ':/home/agent:rw,U', '--entrypoint', 'sh', IMG, '-c', WRITES)
        was = owner(old); e, o, t = run(old, 'cat $HOME/.claude/.credentials.json'); say(way + ' | a home of an earlier version', was, '->', owner(old), e, o[-120:], f'{t:.1f} s |', can(old))
ts = [sh('podman', 'unshare', 'true')[2] for _ in range(12)]; say('podman unshare true, seconds', f'{statistics.median(ts):.3f}', 'most', f'{max(ts):.3f}')
for n in (2000, 20000):
    d = home(f'many-{n}')
    for i in range(n): open(f'{d}/.claude/{i}', 'w').close()
    say(f':U with {n} files, seconds', [f"{sh('podman', 'run', '--rm', '--userns=keep-id', '--user', f'{U}:{G}', '-v', d + ':/home/agent:rw,U', '--entrypoint', 'true', IMG)[2]:.1f}" for _ in range(2)])
