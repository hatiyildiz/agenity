"""The sign-in at a real Gitea, with the real program `agenity run`, a browser of our own (cookies, forms) and real git.
All people, words and keys are made up, and everything lies in one folder that goes away.   Here the agents run in real containers.   signin.py <podman|docker>"""
import hashlib, html, http.cookiejar, json, os, pathlib, random, re, shutil, signal, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request

ENGINE = sys.argv[1]; VERSION, SUM, KIND = '1.21.11', '238056fa4616633a9ec5a358aac75275bd3f271d5e5238af3dd5f22c713fe97e', 'secret'
D = pathlib.Path(tempfile.mkdtemp(prefix='gitea-', dir=os.environ['HOME']))
ADDRESS = next(i for i in subprocess.run(['hostname', '-I'], capture_output=True, text=True).stdout.split() if ':' not in i)
P = random.randrange(20000, 50000, 10)
GIT, HERE = f'http://{ADDRESS}:{P}', 'http://127.0.0.1:8080'
WORD, bad, running, began = 'made-up-word-1', [], [], time.time()
BACK = HERE + '/api/v1/git-accounts/callback'


def out(ok, name, more=''):
    if not ok: bad.append(name)
    print(f'{"ok " if ok else "BAD"} {name}: {" ".join(str(more).split())[:330]} ({time.time() - began:.0f} s)', flush=True)


def until(what, ok, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if r := ok(): return r
        except OSError: pass
        time.sleep(.2)
    raise SystemExit(f'BAD never happened: {what}')


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


class Browser:
    """Keeps cookies, and follows nothing by itself."""
    def __init__(self): self.o = urllib.request.build_opener(Stay, urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), urllib.request.ProxyHandler({}))

    def ask(self, method, url, form=None, body=None, **head):
        u = urllib.parse.urlsplit(url)
        head = {'Origin': f'{u.scheme}://{u.netloc}', 'Sec-Fetch-Site': 'same-origin'} | {k.replace('_', '-'): v for k, v in head.items()}
        data = urllib.parse.urlencode(form).encode() if form is not None else json.dumps(body).encode() if body is not None else None
        if body is not None: head['Content-Type'] = 'application/json'
        try: r = self.o.open(urllib.request.Request(url, data, head, method=method), timeout=30)
        except urllib.error.HTTPError as e: r = e
        return r.status, r.headers.get('Location') or '', r.read().decode(errors='replace')


def hidden(page): return {n: html.unescape(v) for n, v in re.findall(r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', page)}


def gitea_person(name):
    b = Browser()
    page = b.ask('GET', GIT + '/user/login')[2]
    status, to, text = b.ask('POST', GIT + '/user/login', form={'user_name': name, 'password': WORD} | {k: v for k, v in hidden(page).items() if k == '_csrf'})
    if status // 100 != 3: raise SystemExit(f'BAD {name} cannot sign in at Gitea: {status} {text[:300]}')
    return b


def agrees(b, address, yes=True):
    """opens the page of the Git server and says yes or no; returns (where the browser is sent, whether it was asked)"""
    status, to, page = b.ask('GET', address)
    if status // 100 == 3: return urllib.parse.urljoin(GIT, to), False
    if 'login/oauth/grant' not in page: raise SystemExit(f'BAD Gitea shows no page to agree: {status} {re.sub("<[^>]+>|\\s+", " ", page)[:600]}')
    if not yes and (link := re.search(r'<a href="([^"]+)"[^>]*>\s*Cancel', page)): return html.unescape(link[1]), True
    form = hidden(page[page.index('login/oauth/grant'):] if '_csrf' not in page[:page.index('login/oauth/grant')] else page)
    status, to, text = b.ask('POST', GIT + '/login/oauth/grant', form=form | {'granted': 'true' if yes else 'false'})
    if status // 100 != 3: raise SystemExit(f'BAD Gitea takes no answer: {status} {text[:300]}')
    return urllib.parse.urljoin(GIT, to), True


def main():
    # Gitea
    subprocess.run(['curl', '-fsSL', '--retry', '3', '-o', D / 'gitea', f'https://dl.gitea.com/gitea/{VERSION}/gitea-{VERSION}-linux-amd64'], check=True)
    out(hashlib.sha256((D / 'gitea').read_bytes()).hexdigest() == SUM, 'it is the Gitea with that checksum', VERSION)
    if bad: return
    (D / 'gitea').chmod(0o755)
    (D / 'app.ini').write_text(f'RUN_MODE = prod\n[server]\nHTTP_ADDR = 0.0.0.0\nHTTP_PORT = {P}\nROOT_URL = {GIT}/\nDISABLE_SSH = true\nOFFLINE_MODE = true\n[database]\nDB_TYPE = sqlite3\nPATH = {D}/gitea.db\n'
                               '[security]\nINSTALL_LOCK = true\n[oauth2]\nACCESS_TOKEN_EXPIRATION_TIME = 20\n[log]\nLEVEL = Error\n')
    (D / 'work').mkdir(); its = os.environ | {'GITEA_WORK_DIR': str(D / 'work'), 'HOME': str(D / 'work')}
    gitea = lambda *a: subprocess.run([D / 'gitea', '--config', D / 'app.ini', *a], env=its, check=True, capture_output=True, text=True)
    gitea('migrate')
    for name in ('ada', 'ben', 'cid'): gitea('admin', 'user', 'create', '--username', name, '--email', name + '@example.org', '--password', WORD, '--must-change-password=false')
    running.append(subprocess.Popen([D / 'gitea', '--config', D / 'app.ini', 'web'], env=its, stdout=open(D / 'gitea.log', 'w'), stderr=subprocess.STDOUT))
    plain = Browser(); until('Gitea answers', lambda: plain.ask('GET', GIT + '/api/healthz')[0] == 200)
    import base64
    admin = {'Authorization': 'Basic ' + base64.b64encode(f'ada:{WORD}'.encode()).decode()}
    status, _, text = plain.ask('POST', GIT + '/api/v1/user/applications/oauth2', body={'name': 'Agenity', 'redirect_uris': [BACK], 'confidential_client': KIND == 'secret'}, **admin)
    client = json.loads(text); out(status == 201, f'a client is registered through its API ({KIND})', client.get('redirect_uris'))
    plain.ask('POST', GIT + '/api/v1/user/repos', body={'name': 'demo', 'private': True, 'auto_init': True, 'default_branch': 'main'}, **admin)
    branch = lambda name: plain.ask('GET', f'{GIT}/api/v1/repos/ada/demo/branches/{name}', **admin)[0] == 200

    # Agenity
    for n in ('register', 'state', 'repos'): (D / n).mkdir()
    entry = f'version: agenity.org/v1\nkind: git\nid: company\nname: Our Gitea\nserver: gitea\naddress: {GIT}\nclient_id_file: {D}/id\n'
    if KIND == 'secret': (D / 'client').write_text(client['client_secret'] + '\n'); entry += f'client_secret_file: {D}/client\n'
    (D / 'register/git.yaml').write_text(entry)
    env = {k: v for k, v in os.environ.items() if not k.startswith(('CHEPHERD_', 'AGENITY_', 'GIT_'))} | {'AGENITY_REGISTER_DIR': str(D / 'register'), 'AGENITY_PUBLIC_URL': HERE}

    def agenity():
        running.append(subprocess.Popen(['agenity', 'run', '--headless', '--no-shepherd', '--state-dir', D / 'state', '--cwd', D / 'repos'], env=env, stdout=open(D / 'agenity.log', 'a'), stderr=subprocess.STDOUT))
        until('Agenity answers', lambda: plain.ask('GET', HERE + '/healthz')[0] == 200)
        return running[-1]

    daemon = agenity()
    token = {'Authorization': 'Bearer ' + (D / 'state/auth.printed').read_text().strip()}
    ada = gitea_person('ada')
    can = lambda: api('GET', '/api/v1/setup')[1]['git']['servers'][0].get('sign_in', False)

    def api(method, path, body=None, b=ada):
        status, _, text = b.ask(method, HERE + path, body=body, **token)
        try: return status, json.loads(text)
        except ValueError: return status, text
    begins = lambda b=ada, begun='setup': api('POST', '/api/v1/git-accounts/sign-in', {'server': 'company', 'from': begun}, b)[1]['address']
    comes_back = lambda to, b=ada: b.ask('GET', to, Sec_Fetch_Site='cross-site', Sec_Fetch_Mode='navigate')[1]
    before = can(); (D / 'id').write_text(client['client_id'] + '\n'); out(not before and can(), 'the ID of the client comes later, in a file')
    accounts = lambda: api('GET', '/api/v1/setup')[1]['git']['accounts']

    # What this Gitea itself does with a code that somebody else has: a wrong verifier
    # (their first consent is another way in some versions than the next one), and a code without the secret
    def stolen(b, **more):
        code = urllib.parse.parse_qs(urllib.parse.urlsplit(agrees(b, begins(b))[0]).query)['code'][0]
        status, _, text = plain.ask('POST', GIT + '/login/oauth/access_token', form={'grant_type': 'authorization_code', 'client_id': client['client_id'], 'redirect_uri': BACK, 'code': code, 'code_verifier': 'x' * 43} | more)
        return status, text
    ben, cid = gitea_person('ben'), gitea_person('cid')
    for when in ('at the first consent', 'when they agreed before'):
        if KIND == 'secret': status, text = stolen(cid); out(status == 400, f'Gitea refuses a code without the secret, {when}', f'{status} {text}')
        status, _ = stolen(ben, **({'client_secret': client['client_secret']} if KIND == 'secret' else {}))
        print(f'NOTE Gitea {VERSION}, {KIND} client, {when}: a code with a wrong verifier gets {status}, {"REFUSED" if status == 400 else "TOKENS, so PKCE is not checked"}')

    # No, and yes
    out(True, 'the page of Gitea is at', begins().replace(client['client_id'], '<id>'))
    to, asked = agrees(ada, begins(), yes=False); to = comes_back(to); out(asked and to == '/app/?setup=git&git=refused' and not accounts(), 'a person who does not agree', to)
    to, asked = agrees(ada, begins()); out(asked and to.startswith(BACK + '?code='), 'Gitea asks, and sends the browser back', re.sub('=[^&]+', '=…', to))
    out(comes_back(to, Browser()).endswith('git=again') and not accounts(), 'another browser with that address connects nothing')
    first = comes_back(to); out(first == '/app/?setup=git&git=connected', 'the person is back', first)
    out(comes_back(to).endswith('git=again'), 'the same address does not work twice')
    out([(a['login'], a['sign_in']) for a in accounts()] == [('ada', True)], 'the account is in the list', accounts())

    # An agent, whose git asks this program
    repo = GIT + '/ada/demo.git'
    work = ('n=1; if test -e /.dockerenv || test -e /run/.containerenv; then echo container; else echo machine; fi > .git/where; env > .git/env; while :; do until test -e .git/go-$n; do sleep 0.2; done; git fetch -q origin; git commit -q --allow-empty -m "$n"; '
            'git push -q origin HEAD:refs/heads/w$n > .git/said-$n 2>&1; echo $? > .git/end-$n; n=$((n+1)); done')
    status, agent = api('POST', '/api/v1/sessions', {'name': 'a', 'agent': 'sovereign-shell', 'provider_id': accounts()[0]['id'], 'clone_url': repo, 'agent_args': ['-c', work]})
    out(status // 100 == 2, 'a private repository is cloned for an agent', agent if status // 100 != 2 else '')
    if status // 100 != 2: return
    W = next(p for p in (D / 'state/workspaces').iterdir() if (p / '.git').exists()) / '.git'
    until('the agent says where it is', lambda: (W / 'where').exists() and (W / 'where').read_text().strip())
    where = (W / 'where').read_text().strip(); out(where == 'container', 'the agent runs in a container', where)

    def pushes(n):
        (W / f'go-{n}').touch(); until(f'push {n}', lambda: (W / f'end-{n}').exists() and (W / f'end-{n}').read_text().strip(), 90)
        return (W / f'end-{n}').read_text().strip(), (W / f'said-{n}').read_text()
    end, said = pushes(1); out(end == '0' and branch('w1'), 'the agent pushes', said)
    stored = json.loads((D / 'state/git-providers.json').read_text())
    seen = (W / 'env').read_text()
    out('AGENITY_GIT_ASK_' in seen and 'eyJ' not in seen and 'GITEA_TOKEN' not in seen, 'the agent has no token of Gitea in its environment', [l for l in seen.split('\n') if 'GIT' in l])
    out('eyJ' not in json.dumps(stored), 'the list on the disk is encrypted', list((stored if isinstance(stored, list) else stored.get('providers', [stored]))[0]))
    log = (D / 'agenity.log').read_text().replace(token['Authorization'][7:], '<the sign-in token of Agenity itself, which its first start shows>')
    out('eyJ' not in log, 'the log of Agenity has no token', [re.sub(r'eyJ[\w.-]+', lambda m: f'<{len(m[0])} characters, {len(m[0].split("."))} parts>', l) for l in log.split('\n') if 'eyJ' in l])
    time.sleep(25)
    end, said = pushes(2); out(end == '0' and branch('w2'), 'the first token has run out, and the agent pushes again', said)
    q = urllib.parse.quote(repo, safe='')
    status, said = api('GET', f'/api/v1/kanban?repo={q}&state=open'); out(status == 200, 'the Board', said)
    status, said = api('POST', '/api/v1/repositories', {'account': accounts()[0]['id'], 'name': 'new-one', 'private': True}); out(status // 100 == 2, 'a new project on the account', said)

    # A restart: the sign-in lives on
    daemon.send_signal(signal.SIGTERM); daemon.wait(30); time.sleep(22); agenity()
    status, said = api('GET', f'/api/v1/kanban?repo={q}&state=open'); out(status == 200, 'after a restart and with a token that ran out meanwhile: the Board', said)
    for f in [f for k in ('go', 'said', 'end') for f in W.glob(k + '-[0-9]')]: f.unlink()
    name = 'b'; status, said = api('POST', '/api/v1/sessions', {'name': 'b', 'agent': 'sovereign-shell', 'provider_id': accounts()[0]['id'], 'clone_url': repo, 'agent_args': ['-c', work.replace('/w$n', '/b$n')]}); out(status // 100 == 2, 'another agent starts', said if status // 100 != 2 else '')
    end, said = pushes(1); out(end == '0' and branch(name + '1'), 'and an agent pushes', said)

    # The person takes it back at Gitea, and signs in once more
    page = ada.ask('GET', GIT + '/user/settings/applications')[2]
    gone = re.search(r'data-url="([^"]*/revoke/[^"]*)"[^>]*(?:data-id="(\d+)")?', page)
    status, _, _ = ada.ask('POST', urllib.parse.urljoin(GIT, html.unescape(gone[1])), form={'_csrf': (re.search(r"csrfToken: '([^']+)'", page) or ['', ''])[1], 'id': gone[2] or '1'}); print('NOTE taking it back at Gitea answers', status)
    time.sleep(21)
    end, said = pushes(2); out(end != '0' and 'has ended. Sign in there again' in said and 'Username' not in said, 'it was taken back at Gitea: git tells the agent', said)
    out(accounts()[0].get('ended') is True, 'the list says so'); status, said = api('GET', f'/api/v1/kanban?repo={q}&state=open'); out(status != 200 and 'Sign in there again' in str(said), 'the Board says so', said)
    to = comes_back(agrees(ada, begins(begun='settings'))[0]); out(to == '/app/?settings=accounts&git=connected' and len(accounts()) == 1 and not accounts()[0].get('ended'), 'the person signs in again', accounts())
    end, said = pushes(3); out(end == '0' and branch(name + '3'), 'and the agent that waited pushes again, without a restart', said)
    status, _ = api('DELETE', '/api/v1/git-providers/?id=' + urllib.parse.quote(accounts()[0]['id'], safe='')); end, said = pushes(4); out(status // 100 == 2 and not accounts() and end != '0' and 'has no login' in said, 'the person removes the account', said)


try:
    main()
except (SystemExit, Exception) as e:
    bad.append('the walk'); print(repr(e)[:900])
finally:
    for p in running: p.terminate()
    time.sleep(8)
    for p in running: p.kill()
    if bad:
        for f in ('agenity.log', 'gitea.log'): print('---', f); print((D / f).read_text()[-1800:] if (D / f).exists() else '')
    subprocess.run(['pkill', '-f', str(D)]); shutil.rmtree(D, ignore_errors=True)
print('BAD: ' + ', '.join(bad) if bad else f'ALL OK, Gitea {VERSION}, {KIND} client'); sys.exit(bool(bad))
