"""Agenity in a real cluster (kind), from the Helm chart: a lead and a helper in Pods of their own, the small voice in one too.
The models are made up (model.mjs), the Git server is a real Gitea. A line RESULT for each fact; exit 1 when one is not as it must be."""
import json, os, subprocess, sys, time, urllib.error, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); NS = 'work'; KEY = 'made-up-model-key-7731'; API = 'http://127.0.0.1:8080'
bad, token = [], ''


def fact(what, ok, v=''):
    if ok is False: bad.append(what)
    print(f'RESULT kube     {"    " if ok is None else "ok  " if ok else "BAD "} {what}: {" ".join(str(v).split())[:700]}', flush=True)


def sh(*c, must=False, limit=300, stdin=None):
    r = subprocess.run(c, capture_output=True, text=True, timeout=limit, input=stdin)
    if must and r.returncode: raise RuntimeError(f'{" ".join(c)[:200]}: exit {r.returncode}: {(r.stdout + r.stderr)[-2500:]}')
    return (r.stdout + r.stderr).strip()


def k(*c, **o): return sh('kubectl', '-n', NS, *c, **o)
def pods(label): return [p for p in json.loads(sh('kubectl', '-n', NS, 'get', 'pods', '-l', label, '-o', 'json', must=True))['items'] if not p['metadata'].get('deletionTimestamp')]
def agent_pod(name): return next((p for p in pods('app.kubernetes.io/component=agent-pod') if name in p['metadata'].get('annotations', {}).get('agenity.org/name', '')), None)


def wait(limit, f):
    end = time.time() + limit
    while time.time() < end:
        try:
            if v := f(): return v
        except (OSError, RuntimeError, ValueError, KeyError): pass
        time.sleep(1)


def api(method, path, body=None, raw=False):
    q = urllib.request.Request(API + path, data=body and json.dumps(body).encode(), method=method, headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if token else {})})
    try:
        with urllib.request.urlopen(q, timeout=120) as r: return r.status, r.read() if raw else r.read().decode(errors='replace')
    except urllib.error.HTTPError as e: return e.code, e.read().decode(errors='replace')


def agents(): return {a['name']: a for a in json.loads(api('GET', '/api/v1/sessions')[1])['sessions'] or []}
def messages(): return [(m.get('author'), m.get('body') or '') for m in json.loads(api('GET', '/api/v1/teams/crew/messages')[1])['messages'] or []]
def plan(): return (agents().get('ada') or {}).get('plan') or {}


class Way:
    """from here to the page, as kubectl port-forward gives it; again after the Pod has changed"""
    p = None

    def open(s):
        if s.p: s.p.kill()
        s.p = subprocess.Popen(['kubectl', '-n', NS, 'port-forward', 'svc/agenity-chepherd', '8080:80'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return wait(60, lambda: api('GET', '/healthz')[0] == 200)


BESIDE = """
apiVersion: v1
kind: Pod
metadata: {name: git, labels: {is: git}}
spec:
  containers:
    - name: git
      image: gitea/gitea:1.21.11-rootless
      env:
        - {name: GITEA__security__INSTALL_LOCK, value: "true"}
        - {name: GITEA__server__ROOT_URL, value: "http://git.work.svc:3000/"}
        - {name: GITEA__server__OFFLINE_MODE, value: "true"}
        - {name: GITEA__database__DB_TYPE, value: sqlite3}
---
apiVersion: v1
kind: Service
metadata: {name: git}
spec: {selector: {is: git}, ports: [{port: 3000}]}
---
apiVersion: v1
kind: Pod
metadata: {name: lab, labels: {is: lab}}
spec:
  containers:
    - name: lab
      image: agenity.test/agent:try
      command: [node, /try/model.mjs, "9000", "0.0.0.0"]
      env: [{name: STANDIN_KEY, value: KEY}, {name: MODELS, value: own-lab}]
      volumeMounts: [{name: try, mountPath: /try}]
  volumes: [{name: try, configMap: {name: try}}]
---
apiVersion: v1
kind: Service
metadata: {name: lab}
spec: {selector: {is: lab}, ports: [{port: 9000}]}
""".replace('value: KEY', 'value: ' + KEY)


def trial():
    global token
    sh('kubectl', 'create', 'namespace', NS, must=True)
    k('create', 'configmap', 'try', '--from-file=' + HERE + '/model.mjs', must=True); k('apply', '-f', '-', stdin=BESIDE, must=True)
    house = {'house.yaml': 'version: agenity.org/v1\nkind: git\nid: house\nname: Our Gitea\nserver: gitea\naddress: http://git.work.svc:3000\n'}; open('zz-values.json', 'w').write(json.dumps({'register': {'files': house}}))
    t = time.time()
    r = sh('helm', 'install', 'agenity', 'deploy/chart', '-n', NS, '-f', 'zz-values.json', '--set', 'image.repository=agenity.test/agenity', '--set', 'image.tag=try', '--set', 'elsewhere.kubernetes.enabled=true',
           '--set', 'elsewhere.kubernetes.image.repository=agenity.test/agent', '--set', 'elsewhere.kubernetes.image.tag=try', '--set', 'elsewhere.kubernetes.network.internet=false',
           '--set', 'elsewhere.kubernetes.most.memoryMiB=4096', '--set', 'voice.small.enabled=true', '--set', 'voice.small.resources.requests.memory=1Gi', '--wait', '--timeout', '6m', limit=400)
    up = wait(60, lambda: 'STATUS: deployed' in sh('helm', 'status', 'agenity', '-n', NS)); fact('the chart installs, and everything is ready', bool(up), f'{time.time() - t:.0f} s; {k("get", "pods")}' + ('' if up else ' ' + r[-900:] + k('describe', 'pods')[-3000:]))
    way = Way(); fact('the page answers', way.open())
    token = wait(60, lambda: (v := k('exec', '-q', 'agenity-chepherd-0', '-c', 'chepherd', '--', 'cat', '/home/chepherd/.local/state/chepherd-v05/auth.printed')) and len(v) > 20 and ' ' not in v and v) or ''
    fact('the person has the token of the page', bool(token), '' if token else k('exec', 'agenity-chepherd-0', '-c', 'chepherd', '--', 'ls', '-la', '/home/chepherd/.local/state/chepherd-v05'))
    if not token: raise RuntimeError('no token')
    rights = lambda who, *w: sh('kubectl', 'auth', 'can-i', *w, '-n', NS, f'--as=system:serviceaccount:{NS}:{who}').split('\n')[-1]
    fact('Agenity may do nothing in the cluster', (v := [rights('agenity-chepherd', *w) for w in (('create', 'pods'), ('get', 'secrets'), ('list', 'pods'))]) == ['no'] * 3, v)
    fact('the program that creates Pods may do that and no more', (v := [rights('agenity-chepherd-pods', *w) for w in (('create', 'pods'), ('delete', 'pods'), ('get', 'secrets'), ('get', 'pods', '--subresource=log'), ('create', 'pods', '--subresource=exec'), ('patch', 'pods'))]) == ['yes', 'yes', 'no', 'no', 'no', 'no'], v)

    # ---- the four steps
    v = json.loads(api('GET', '/api/v1/setup')[1]); fact('the setup names the Git server of the installation', 'Our Gitea' in json.dumps(v['git']['servers']), v['git'])
    git = lambda *w: k('exec', 'git', '--', 'gitea', *w)
    wait(120, lambda: 'success' in git('admin', 'user', 'create', '--username', 'ada', '--email', 'ada@example.org', '--password', 'made-up-word-1', '--must-change-password=false').lower())
    git_token = git('admin', 'user', 'generate-access-token', '--username', 'ada', '--token-name', 'agenity', '--scopes', 'read:user,read:organization,write:repository,write:issue,write:user', '--raw').split('\n')[-1]
    models = lambda **m: api('POST', '/api/v1/setup/models', {'name': 'Lab', 'address': 'http://lab.work.svc:9000/v1', 'key': KEY, **m})
    c, r = wait(60, lambda: (v := models(model='lead'))[0] < 500 and v) or (0, ''); fact('models at an address of her own', c == 201, (c, r[:300]))
    c, r = api('POST', '/api/v1/git-providers', {'kind': 'gitea', 'repo_url': 'http://git.work.svc:3000', 'token': git_token}); fact('the Git account', c == 200, (c, r[:300]))
    account = json.loads(r).get('id') if c == 200 else ''
    c, r = api('PUT', '/api/v1/setup', {'places': ['kubernetes'], 'finished': True}); v = json.loads(r) if c == 200 else {}
    fact('Kubernetes is a place that she can choose, and the setup is done', c == 200 and v.get('done') is True, (c, r[:900]))
    c, r = api('PUT', '/api/v1/voice', {'listen': {'voice': 'small', 'place': 'kubernetes'}, 'speak': {'voice': 'small', 'place': 'kubernetes'}}); fact('the small voice of the cluster is chosen', c == 200, (c, r[:300]))
    c, r = api('POST', '/api/v1/repositories', {'account': account, 'name': 'proof', 'private': True}); fact('a new project', c == 201, (c, r[:300]))

    # ---- a lead in a Pod
    t = time.time(); c, r = api('POST', '/api/v1/sessions', {'name': 'ada', 'agent': 'opencode', 'team': 'crew', 'goal': 'The word done has to stand in made.txt', 'provider_id': account, 'clone_url': 'http://git.work.svc:3000/ada/proof.git', 'stat_sheet': {'model_tier': 'own-lab/lead'}})
    fact('a lead is started with a goal', c == 201, (c, r[:400]))
    p = wait(60, lambda: agent_pod('ada')); fact('it has a Pod of its own', bool(p), p and p['metadata']['name'] or k('logs', 'deploy/agenity-chepherd-pods')[-900:])
    wait(180, lambda: plan().get('state') == 'waits'); v = plan(); fact('it calls home, looks around and proposes a plan', v.get('state') == 'waits', f'{time.time() - t:.0f} s after its start: {v or agents().get("ada")}')
    if not v: raise RuntimeError('no plan: ' + k('describe', 'pods', '-l', 'app.kubernetes.io/component=agent-pod')[-3000:])
    spec = p['spec']; fact('its Pod has no token, no Secret and no right', spec['automountServiceAccountToken'] is False and 'secret' not in json.dumps(spec).lower() and all('emptyDir' in x for x in spec['volumes']), [list(x) for x in spec['volumes']])
    fact('the key of the models is not in it', KEY not in json.dumps(p) and KEY not in k('exec', p['metadata']['name'], '--', 'bash', '-c', 'cat /proc/[0-9]*/environ ~/.config/opencode/* ~/.git* 2>/dev/null | tr "\\0" " "'))
    reach = lambda url: k('exec', p['metadata']['name'], '--', 'curl', '-ksS', '-m', '6', '-o', '/dev/null', '-w', '%{http_code}', url).split('\n')[-1]
    fact('it reaches nobody but Agenity', (v := {u: reach(u) for u in ('https://example.com', 'http://git.work.svc:3000', 'http://lab.work.svc:9000/v1/models', 'https://kubernetes.default.svc', 'http://agenity-chepherd-voice.work.svc:8080', 'http://agenity-chepherd.work.svc/healthz')}) and all('exit code 28' in x for x in v.values()), v)

    # ---- the helper
    v = plan(); c, r = api('POST', '/api/v1/sessions/ada/plan', {'at': v['at'], 'yes': True, 'together': 1, 'usd': 2}); t = time.time(); fact('the person says yes', c == 200, (c, r[:200]))
    h = wait(120, lambda: agent_pod('helper-1')); fact('a helper comes, in a Pod of its own', bool(h), (h and h['metadata']['name'], agents().keys()))
    done = wait(240, lambda: any(a == 'ada' and 'Finished' in b for a, b in messages())); fact('the lead reports the end', bool(done), f'{time.time() - t:.0f} s after the yes; {messages()}')
    fact('what the helper made stands on its branch', (v := k('exec', 'git', '--', 'git', '--git-dir', '/var/lib/gitea/git/repositories/ada/proof.git', 'show', 'agenity/helper-1:made.txt')) == 'done', v)
    fact('its Pod is gone', bool(wait(60, lambda: not agent_pod('helper-1'))), [p['metadata']['name'] for p in pods('app.kubernetes.io/component=agent-pod')])

    # ---- Agenity ends and comes again; the agent stays where it is
    was, line = agent_pod('ada')['metadata']['uid'], agents()['ada']['far']['state']; fact('its line before the restart', None, line); calls = lambda: k('logs', 'lab').count('"model":"lead"')
    k('delete', 'pod', 'agenity-chepherd-0', '--wait=true', must=True); k('wait', '--for=condition=Ready', 'pod/agenity-chepherd-0', '--timeout=180s'); way.open()
    fact('after a restart of Agenity the lead is there again, in the same Pod', bool(wait(120, lambda: (agents().get('ada') or {}).get('live') and agents()['ada']['far']['state'] == line)) and (agent_pod('ada') or {}).get('metadata', {}).get('uid') == was, (agents().get('ada') or {}).get('far'))
    had = calls(); fact('the setup, the accounts and the project are still there', json.loads(api('GET', '/api/v1/setup')[1]).get('done') is True)
    api('POST', '/api/v1/teams/crew/messages', {'body': '@ada are you there'}); fact('and it hears her', bool(wait(90, lambda: calls() > had)), (had, calls(), messages()[:2]))

    # ---- the voice
    ready = wait(420, lambda: (v := json.loads(api('GET', '/api/v1/speech')[1])) and v['listen'].get('state') == v['speak'].get('state') == 'ready' and v); fact('the small voice is ready', bool(ready), api('GET', '/api/v1/speech')[1][:600])
    if ready: c, sound = api('POST', '/api/v1/speech/say', {'text': 'The first helper is ready.'}, raw=True); fact('it speaks', c == 200 and len(sound) > 40000, (c, len(sound)))
    stranger = k('run', 'stranger', '--image=agenity.test/agent:try', '--image-pull-policy=Never', '--restart=Never', '--rm', '-i', '--command', '--', 'curl', '-sS', '-m', '6', 'http://agenity-chepherd-voice.work.svc:8080/v1/models')
    fact('another Pod does not get to the voice', 'timed out' in stranger, stranger[-200:])

    # ---- Claude Code in a Pod asks for a sign-in there
    c, r = api('POST', '/api/v1/sessions', {'name': 'cleo', 'agent': 'claude-code', 'team': 'crew', 'place': 'kubernetes', 'provider_id': account, 'clone_url': 'http://git.work.svc:3000/ada/proof.git'}); fact('an agent with Claude Code is started', c == 201, (c, r[:300]))
    waits = wait(120, lambda: ((agents().get('cleo') or {}).get('far') or {}).get('state') == 'sign_in'); fact('it waits for a sign-in, made there', bool(waits), (agents().get('cleo') or {}).get('far'))
    if waits and (q := agent_pod('cleo')): fact('nothing of the project is there before it', 'No such file' in (v := k('exec', q['metadata']['name'], '--', 'ls', '-a', '/home/agent/work')), v)

    for name in ('cleo', 'ada'): c, r = api('DELETE', '/api/v1/sessions/' + name); fact(f'{name} is stopped', c == 200, (c, r[:200]))
    fact('no Pod of an agent is left', bool(wait(90, lambda: not pods('app.kubernetes.io/component=agent-pod'))), k('get', 'pods'))
    r = sh('helm', 'uninstall', 'agenity', '-n', NS, '--wait'); fact('the chart goes away again', 'uninstalled' in r, r)


try: trial()
except Exception as e: fact(f'the trial broke off: {type(e).__name__} in line {e.__traceback__.tb_next and e.__traceback__.tb_next.tb_lineno}: {str(e)[-2500:]}', False)
if bad:
    for w in (('get', 'pods', '-o', 'wide'), ('get', 'events', '--sort-by=.lastTimestamp'), ('logs', 'agenity-chepherd-0', '--tail=80'), ('logs', 'deploy/agenity-chepherd-pods', '--tail=60'), ('logs', 'deploy/agenity-chepherd-voice', '--tail=30'), ('logs', 'lab', '--tail=20')): print('----', *w); print(k(*w)[-6000:].replace(token or '\0', '[the token]'))
print('BAD:', bad); sys.exit(bool(bad))
