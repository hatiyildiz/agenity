"""Do agents in the OpenOva image reach Agenity's tools? The image runs as in the chart: one container, a host name like a Pod's, no podman."""
import json, os, subprocess, sys, time, urllib.error, urllib.request
which = sys.argv[1]; vol = os.path.abspath('vol'); home = vol + '/claude-home'; bad = []
def sh(*c, **k): return subprocess.run(c, capture_output=True, text=True, **k)
def say(ok, what): print(f'RESULT {which:4} {"ok " if ok else "BAD"} {what}'); ok or bad.append(what)
os.makedirs(home + '/.claude'); os.makedirs('lookup'); os.makedirs(vol + '/workspaces/proof')
json.dump({'hasCompletedOnboarding': True, 'bypassPermissionsModeAccepted': True, 'autoPermissionsNotificationCount': 99}, open(home + '/.claude.json', 'w'))
for p in (home + '/.claude/.credentials.json', 'lookup/credentials.json'):
    json.dump({'claudeAiOauth': {'accessToken': 'made-up', 'expiresAt': 4102444800000, 'scopes': ['user:inference'], 'subscriptionType': 'max'}}, open(p, 'w'))
sh('sudo', 'chown', '-R', '1000:1000', vol, 'lookup')
r = sh('docker', 'run', '-d', '--name', 'daemon', '--hostname', 'agenity-0', '--user', '1000:1000', '--cpus', '1', '--memory', '2g', '-p', '8080:8080', '-v', vol + ':/var/chepherd/state',
       '-v', home + '/.claude:/home/chepherd/.claude', '-v', os.path.abspath('lookup') + ':/var/chepherd/daemon-lookup:ro', '-e', 'CHEPHERD_AUTH_MODE=none', '-e', 'KUBERNETES_SERVICE_HOST=', '-e', 'ANTHROPIC_BASE_URL=http://127.0.0.1:9',
       '-e', 'CHEPHERD_CLAUDE_CREDS_PATH=/var/chepherd/daemon-lookup/credentials.json', '--entrypoint', 'sh', 'img', '-c',
       'ln -sfn /var/chepherd/state/claude-home/.claude.json /home/chepherd/.claude.json && exec /usr/local/bin/chepherd-entrypoint "$@"', 'workspace',
       'run', '--headless', '--listen', '0.0.0.0:8080', '--state-dir', '/var/chepherd/state', '--no-shepherd', '--agent', 'claude-code')
if r.returncode: sys.exit(r.stderr)
def api(m, p, b=None):
    q = urllib.request.Request('http://127.0.0.1:8080' + p, data=json.dumps(b).encode() if b else None, method=m, headers={'Content-Type': 'application/json'})
    try: return json.load(urllib.request.urlopen(q, timeout=60))
    except urllib.error.HTTPError as e: raise RuntimeError(f'{m} {p}: {e.code} {e.read().decode()[:300]}')
for _ in range(60):
    try: api('GET', '/api/v1/sessions'); break
    except OSError: time.sleep(1)
for n in ('ann', 'bob'): api('POST', '/api/v1/sessions', {'name': n, 'agent': 'claude-code', 'cwd': '/var/chepherd/state/workspaces/proof', 'team': 'crew', 'role': 'worker'})
time.sleep(12)
print('RESULT', which, 'runs:', {s['name']: s.get('live') for s in api('GET', '/api/v1/sessions')['sessions']})
files = sh('sudo', 'find', vol + '/sessions', '-name', '.mcp.json').stdout.split(); print('RESULT', which, 'settings:', [f[len(vol):] for f in files])
for f in files:
    entry = json.loads(sh('sudo', 'cat', f).stdout)['mcpServers']['agenity']; me = entry['env']['CHEPHERD_AGENT_NAME']
    print('RESULT', which, me, 'has the tool server', entry['command'], entry['args'])
    # exactly what claude-code starts, with the same first lines
    ask = [{'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'trial', 'version': '1'}}},
           {'jsonrpc': '2.0', 'method': 'notifications/initialized'}, {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'}]
    def talk(*lines, wait=8):
        p = subprocess.Popen(['docker', 'exec', '-i', *[x for k in entry['env'] for x in ('-e', k)], 'daemon', entry['command'], *entry['args']], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**os.environ, **entry['env']})
        for l in lines: p.stdin.write(json.dumps(l) + '\n'); p.stdin.flush(); time.sleep(.5)
        time.sleep(wait); p.stdin.close()
        try: out, err = p.stdout.read(), p.stderr.read(); p.wait(20)
        except subprocess.TimeoutExpired: p.kill(); out = err = ''
        got = {}
        for l in out.splitlines():
            try: m = json.loads(l); got[m.get('id')] = m
            except ValueError: pass
        return got, err
    got, err = talk(*ask); names = [t['name'] for t in got.get(2, {}).get('result', {}).get('tools', [])]
    say(names, f'{me}: {len(names)} tools {names[:40]} {err[-300:] if not names else ""}')
    lists = [n for n in names if n in ('agenity.list', 'agenity.list_peers')]
    for n in lists[:2]:
        got, err = talk(*ask, {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': n, 'arguments': {}}}, wait=3)
        a = json.dumps(got.get(3, {}).get('result', got.get(3))); say('ann' in a and 'bob' in a or n == 'agenity.list_peers' and {'ann': 'bob', 'bob': 'ann'}[me] in a, f'{me} calls {n}: {a[:260]}')
r = sh('docker', 'exec', '-w', '/var/chepherd/state/workspaces/proof', 'daemon', 'sh', '-c', 'timeout 60 claude mcp list 2>&1 | sed "s/Bearer .*//"'); print('RESULT', which, 'claude mcp list in the folder of the agents:', r.stdout[-400:])
print('RESULT', which, 'the file in the shared folder is', sh('docker', 'exec', 'daemon', 'readlink', '/var/chepherd/state/workspaces/proof/.mcp.json').stdout.strip())
print('RESULT', which, 'does the name exist:', sh('docker', 'exec', 'daemon', 'getent', 'hosts', 'host.containers.internal').returncode == 0)
print('BAD:', bad); sys.exit(bool(bad))
