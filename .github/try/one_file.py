"""Several claude-code share one ~/.claude.json, as in a workspace. How often is the file broken, and how often does one of them stop at it?
one_file.py <mount>   mount = file | link | folder: how the file reaches the container"""
import json, os, random, subprocess, sys, time
way, version = sys.argv[1:3]; ROUNDS, AGENTS = 40, 6; random.seed(7)
sh = lambda *c: subprocess.run(c, capture_output=True, text=True)
top = os.path.abspath('vol-' + way); h = top + '/claude-home'
os.makedirs(h + '/.claude', exist_ok=True); os.makedirs(top + '/work', exist_ok=True)
trust = {'hasTrustDialogAccepted': True, 'hasCompletedProjectOnboarding': True}
first = {'hasCompletedOnboarding': True, 'bypassPermissionsModeAccepted': True, 'projects': {'/work': trust}}
json.dump(first, open(h + '/.claude.json', 'w'))
json.dump({'claudeAiOauth': {'accessToken': 'made-up', 'expiresAt': 4102444800000, 'scopes': ['user:inference'], 'subscriptionType': 'max'}}, open(h + '/.claude/.credentials.json', 'w'))
sh('sudo', 'chown', '-R', '1000:1000', top)
mounts = {'file': ['-v', h + '/.claude:/home/node/.claude', '-v', h + '/.claude.json:/home/node/.claude.json'],
          'link': ['-v', h + ':/vol', '-v', h + '/.claude:/home/node/.claude'],
          'folder': ['-v', h + ':/home/node']}[way]
r = sh('docker', 'run', '-d', '--name', 'c-' + way, '--init', '-u', '1000:1000', '-e', 'HOME=/home/node', '-e', 'ANTHROPIC_BASE_URL=http://127.0.0.1:9', '-e', 'DISABLE_AUTOUPDATER=1', *mounts, '-v', top + '/work:/work', '-w', '/work', 'one', 'sleep', 'infinity')
if r.returncode: sys.exit(r.stderr)
if way == 'link': print(sh('docker', 'exec', 'c-link', 'ln', '-s', '/vol/.claude.json', '/home/node/.claude.json').stderr)
WATCH = """
import json, os, time
n = bad = inodes = 0; last = None; seen = {}
while not os.path.exists('/tmp/stop'):
    try:
        with open('/home/node/.claude.json') as f: raw = f.read(); i = os.fstat(f.fileno()).st_ino
    except FileNotFoundError: raw, i = None, None
    n += 1
    if i != last: inodes += 1; last = i
    try: json.loads(raw)
    except Exception: bad += 1; k = 'missing' if raw is None else f'{len(raw)} characters'; seen[k] = seen.get(k, 0) + 1
print(f'{bad} of {n} reads saw no whole file {seen}; it was replaced {inodes - 1} times')
"""
watch = subprocess.Popen(['docker', 'exec', '-i', 'c-' + way, 'python3', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
watch.stdin.write(WATCH); watch.stdin.close(); watch.stdin = None; time.sleep(1)
broken = stopped = ready = 0; why = ''
for n in range(ROUNDS):
    end = round(random.uniform(.4, 5), 2)  # all are killed together, as when the container is
    ps = [subprocess.Popen(['docker', 'exec', 'c-' + way, 'sh', '-c', f'sleep {end + 1} | script -qec "timeout --foreground -s KILL {end} claude --dangerously-skip-permissions" /dev/null'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for _ in range(AGENTS)]
    said = [p.communicate()[0].decode(errors='replace') for p in ps]
    stopped += sum('onfiguration' in s and 'invalid' in s for s in said)
    ready += sum('permissions' in s and 'nfiguration' not in s for s in said)
    raw = sh('sudo', 'cat', h + '/.claude.json').stdout
    try: json.loads(raw)
    except ValueError as e:
        broken += 1; why = why or f'round {n + 1}, killed after {end} s: {e}; {len(raw)} characters, ends {raw[-60:]!r}'
        json.dump(first, open('/tmp/again.json', 'w')); sh('sudo', 'cp', '/tmp/again.json', h + '/.claude.json'); sh('sudo', 'chown', '1000:1000', h + '/.claude.json')
print(f'RESULT {version} {way:6}: after {ROUNDS} rounds of {AGENTS} at the same time, killed at a random moment, the file was broken {broken} times, {stopped} of {ROUNDS * AGENTS} starts stopped at it, {ready} came to the prompt; the file now has {len(raw)} characters. {why}')
sh('docker', 'exec', 'c-' + way, 'touch', '/tmp/stop'); print(f'RESULT {version} {way:6} watcher:', watch.communicate(timeout=30)[0].strip()[-600:])
print('one screen:', repr(said[0][-300:]))
print('RESULT', way, 'is it a link still:', sh('docker', 'exec', 'c-' + way, 'ls', '-la', '/home/node/.claude.json').stdout.strip())
