"""`agenity run` on a Mac, where containers run in a virtual machine: does an agent have the tools? A small image in the
place of the real one, and lean-coder as the agent. Not committed.    mac.py <podman|docker> <program>"""
import json, os, re, signal, subprocess, sys, time, urllib.error, urllib.request
CLI, PROGRAM, WEB = sys.argv[1], os.path.abspath(sys.argv[2]), 8080
HOME = os.path.expanduser('~'); STATE, WORK = HOME + '/.local/state/chepherd-v05', HOME + '/proof'; bad = []
def out(what, ok, v=''):
    if ok is False: bad.append(what)
    print(f'RESULT mac | {CLI} | {"    " if ok is None else "ok  " if ok else "BAD "} {what}: {str(v)[:900]}', flush=True)
def sh(*c, t=120, **k):
    try: r = subprocess.run(c, capture_output=True, text=True, timeout=t, **k)
    except subprocess.TimeoutExpired: return '(no answer)'
    return (r.stdout + r.stderr).strip()
os.makedirs(WORK, exist_ok=True); open(WORK + '/README', 'w').write('x')
env = {k: v for k, v in os.environ.items() if not k.startswith(('CHEPHERD_', 'AGENITY_')) and k not in ('CI', 'GITHUB_ACTIONS')} | {'LLM_BASE_URL': 'http://127.0.0.1:1/v1'}
if CLI == 'docker': env['PATH'] = os.environ['PATH_WITHOUT_PODMAN']
said = sh(PROGRAM, 'doctor', env=env, t=180); print(said); out('agenity doctor says that agents reach the tools', 'a container of ' + CLI + ' reaches them' in said)
d = subprocess.Popen([PROGRAM, 'run'], env=env, cwd=WORK, stdin=subprocess.DEVNULL, stdout=open('log', 'w'), stderr=subprocess.STDOUT, start_new_session=True)
def api(m, p, b=None):
    q = urllib.request.Request(f'http://127.0.0.1:{WEB}{p}', data=json.dumps(b).encode() if b else None, method=m, headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token})
    try: return json.load(urllib.request.urlopen(q, timeout=90))
    except urllib.error.HTTPError as e: return {'error': f'{e.code} {e.read().decode()[:600]}'}
try:
    for _ in range(100):
        try: urllib.request.urlopen(f'http://127.0.0.1:{WEB}/healthz', timeout=2); break
        except OSError: time.sleep(.3)
    token = open(STATE + '/auth.printed').read().strip()
    r = api('POST', '/api/v1/sessions', {'name': 'lea', 'agent': 'lean-coder', 'cwd': WORK, 'team': 'crew', 'role': 'worker'}); time.sleep(12)
    box = next((l for l in sh(CLI, 'ps', '--format', '{{.Names}}').split('\n') if l.endswith('-lea')), '')
    out('the agent runs', bool(box), r.get('error') or api('GET', '/api/v1/sessions'))
    if box:
        server = json.load(open(STATE + '/sessions/lea/.mcp.json'))['mcpServers']['agenity']; print('its settings:', server['command'], server['args'])
        got = sh(CLI, 'exec', '-i', box, 'timeout', '15', server['command'], *server['args'], input='{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n', t=60)
        out('it has the tools', 'send_to_session' in got, len(set(re.findall(r'"name":"([a-z_.]+)"', got))) or got[-600:])
        print(sh(CLI, 'exec', box, 'sh', '-c', 'ps -eo pid,user,args | cut -c1-120; id; ls -ld . $HOME; touch written && echo WRITES'))
        print('its screen:', sh(CLI, 'logs', box)[-600:])
finally:
    d.send_signal(signal.SIGTERM)
    try: d.wait(40)
    except subprocess.TimeoutExpired: d.kill()
    print('the log:', '\n'.join(l[:300] for l in open('log').read().split('\n') if 'eyJ' not in l)[-3500:])
print('BAD:', bad or 'nothing'); sys.exit(bool(bad))
