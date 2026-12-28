"""The second day with a team, with real containers and the real Claude Code. All data is made up; Claude, its sign-in and the git server are stand-ins in this script.

  day.py podman|docker  the program agenity-0.17.0 runs with a team first, then `agenity run` of this version takes over
  day.py bare           without containers

A line RESULT for each fact; exit 1 when one is not as it must be."""
import glob, hashlib, http.server, io, itertools, ssl, urllib.error, urllib.request, uuid, zipfile
from join import *
from join import D  # the same daemon

ADDRESS = next(i for i in sh('hostname', '-I').split() if ':' not in i) if ENGINE else '127.0.0.1'
DAY = f'{HOME}/day-{int(time.time())}'  # the stand-ins keep their files here
ODD = HOME + '/repos/odd'               # a repository whose own settings name programs
PASSWORD, OAT, ORT = 'made-up-git-password', 'sk-ant-' + 'oat01-standin-', 'sk-ant-' + 'ort01-standin-'
CLAUDE = ('platform.claude.com', 'api.anthropic.com', 'console.anthropic.com', 'claude.ai', 'claude.com', 'mcp-proxy.anthropic.com', 'downloads.claude.ai')
PERSON = {'uuid': '00000000-0000-4000-8000-000000000001', 'email': 'person@example.com', 'email_address': 'person@example.com', 'full_name': 'A Person', 'display_name': 'Person', 'has_claude_max': True, 'has_claude_pro': False}
COMPANY = {'uuid': '00000000-0000-4000-8000-000000000101', 'name': 'Example', 'organization_type': 'claude_max', 'rate_limit_tier': 'default_claude_max_20x', 'billing_type': 'stripe_subscription', 'has_extra_usage_enabled': False}
tunnel = False  # whether the stand-in lets others through
given = ended = 0  # sign-ins that Claude gave, and the last of them that has ended
lasts, renewed, too_late = 28800, [], []  # seconds that a sign-in is good; those that were renewed, and those that came with one that somebody else had renewed
marks, answers, began = itertools.count(1), {}, time.time()
on, full = threading.local(), {}  # the number of the sign-in that a call comes with; and for such a number how full its subscription is, 0 to 1
came = []  # what came to the stand-in on the way to Claude: seconds, method, host or path, and how it ended


# ---- the stand-ins

def said(m):
    c = m.get('content'); c = [{'type': 'text', 'text': c}] if isinstance(c, str) else c or []
    return [p['text'] for p in c if p.get('type') == 'text' and p['text'].strip() and not p['text'].lstrip().startswith('<')]


def results(m): return [p for p in m['content'] if p.get('type') == 'tool_result'] if isinstance(m.get('content'), list) else []


def text_of(result):
    c = result.get('content'); return c if isinstance(c, str) else '\n'.join(x.get('text', '') for x in c or [] if isinstance(x, dict))


def message(task):
    words = re.findall(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)"', task.replace('\\"', '"') if '\\"text' in task else task); return words[-1] if words else task[:300]


def model(b):
    """what the model answers: words, or a tool with what it gets"""
    told, tools = b.get('messages') or [], [t.get('name', '') for t in b.get('tools') or []]
    if not tools: return 'A short title'
    at = max((i for i, m in enumerate(told) if m.get('role') == 'user' and said(m) and not results(m)), default=-1)
    if at < 0: return 'Ready.'
    asked = '\n'.join(said(told[at])).strip(); got = [text_of(r) for m in told[at + 1:] for r in results(m)]
    mark = re.search(r' #(\d+)$', asked); knock = re.findall(r'-knock taskID=([0-9a-fA-F-]+) from=([A-Za-z0-9_-]+)\]', asked)
    if knock:
        get, answer = (next((t for t in tools if t.endswith(n)), n) for n in ('get_task', 'alert_human')); n = len(got)
        if n < len(knock): return get, {'taskID': knock[n][0]}
        if n == len(knock): return answer, {'kind': 'accomplishment', 'urgency': 'low', 'body': f'You wrote {" and ".join(message(g) for g in got)}. I say seven.'}
        return 'I answered.'
    if run := re.match(r'(?s)run: (.*) #\d+$', asked):
        if not got: return 'Bash', {'command': run[1], 'description': 'Run it'}
        words = 'It said: ' + got[-1][:600]
    elif asked.startswith('what did i tell you'):
        words = 'You told me: ' + ' | '.join(' '.join(' '.join(said(m)).split())[:60] for m in told[:at] if m.get('role') == 'user' and said(m))
    else: words = 'I heard: ' + ' '.join(asked.split())[:80]
    if mark: answers[int(mark[1])] = words
    return words


class StandIn(http.server.BaseHTTPRequestHandler):
    """a git server with the interface of Gitea, and the proxy on the way to Claude. Every other host gets 502."""
    protocol_version = 'HTTP/1.1'
    def give(s, code, body, kind='application/json', more=()):
        b = body if isinstance(body, bytes) else json.dumps(body).encode(); s.send_response(code)
        for k, v in [('Content-Type', kind), ('Content-Length', len(b)), *more]: s.send_header(k, str(v))
        s.end_headers(); s.wfile.write(b if s.command != 'HEAD' else b'')
    def body(s):
        if 'chunked' not in (s.headers.get('Transfer-Encoding') or ''): return s.rfile.read(int(s.headers.get('Content-Length') or 0))
        b = b''
        while n := int(s.rfile.readline().split(b';')[0], 16): b += s.rfile.read(n); s.rfile.readline()
        s.rfile.readline(); return b
    def do_CONNECT(s):
        s.close_connection = True; host = s.path.rsplit(':', 1)[0]; note = [int(time.time() - began), 'CONNECT', host]; came.append(note)
        if host not in CLAUDE and tunnel: return s.through(host, int(s.path.rsplit(':', 1)[1]))
        if host not in CLAUDE: note.append('refused'); return s.give(502, {})
        s.wfile.write(b'HTTP/1.1 200 Connection established\r\n\r\n')
        try: Claude(TLS.wrap_socket(s.connection, server_side=True), s.client_address, s.server)
        except OSError as e: note.append(f'{type(e).__name__}: {e}')  # it went away, or does not trust the stand-in
    def through(s, host, port):
        """to the real one, as an ordinary proxy does"""
        try: other = socket.create_connection((host, port), 20)
        except OSError: return s.give(502, {})
        s.wfile.write(b'HTTP/1.1 200 Connection established\r\n\r\n')
        def one_way(a, b):
            try:
                while d := a.recv(65536): b.sendall(d)
            except OSError: pass
            for x in (a, b):
                try: x.shutdown(socket.SHUT_RDWR)
                except OSError: pass
        t = threading.Thread(target=one_way, args=(other, s.connection), daemon=True); t.start(); one_way(s.connection, other); t.join(); other.close()
    def work(s):
        raw, u, login = s.body(), urllib.parse.urlsplit(s.path), s.headers.get('Authorization') or ''
        if u.path.startswith('/api/v1/'):
            if not login.endswith(' ' + PASSWORD): return s.give(401, {'message': 'user does not exist [uid: 0, name: ]'})
            if u.path == '/api/v1/user': return s.give(200, {'id': 7, 'login': 'me', 'full_name': 'A Person'})
            first = 'page=1' in u.query.split('&') or 'page=' not in u.query.replace('per_page=', '')
            return s.give(200, {'ok': True, 'data': [hosted(n) for n in ('shop', 'tools')] if first else []} if u.path.endswith('/repos/search') else [])
        if login[:6] != 'Basic ' or base64.b64decode(login[6:]).decode().partition(':')[2] != PASSWORD: return s.give(401, b'', 'text/plain', [('WWW-Authenticate', 'Basic realm="Gitea"')])
        _, owner, name, rest = (u.path + '///').split('/', 3)
        r = subprocess.run(['git', 'http-backend'], input=raw, capture_output=True, env={'PATH': os.environ['PATH'], 'HOME': DAY, 'GIT_PROJECT_ROOT': f'{DAY}/{owner}/{name}', 'GIT_HTTP_EXPORT_ALL': '1', 'PATH_INFO': '/' + rest.rstrip('/'), 'REQUEST_METHOD': s.command,
                           'QUERY_STRING': u.query, 'CONTENT_TYPE': s.headers.get('Content-Type') or '', 'CONTENT_LENGTH': str(len(raw)), 'REMOTE_USER': 'me', 'REMOTE_ADDR': ADDRESS, 'HTTP_CONTENT_ENCODING': s.headers.get('Content-Encoding') or '', 'GIT_PROTOCOL': s.headers.get('Git-Protocol') or ''})
        head, _, b = r.stdout.partition(b'\r\n\r\n'); h = dict(l.split(': ', 1) for l in head.decode().split('\r\n') if ': ' in l)
        s.give(int(h.pop('Status', '200').split()[0]), b, h.pop('Content-Type', 'text/plain'), h.items())
    def do_GET(s): s.work()
    do_POST = do_PUT = do_PATCH = do_HEAD = do_DELETE = do_GET
    def log_message(*_): pass


class Claude(StandIn):
    def give(s, code, *a, **k): s.note.append(code); super().give(code, *a, **k)
    def work(s):
        global given
        raw, path = s.body(), urllib.parse.urlsplit(s.path).path; s.note = [int(time.time() - began), s.command, path]; came.append(s.note)
        try: b = json.loads(raw or b'{}')
        except ValueError: b = {}
        if path.endswith('/oauth/token'):
            code, old = b.get('code'), re.search(re.escape(ORT) + r'(\d+)$', b.get('refresh_token') or '')
            if old and int(old[1]) in renewed: too_late.append(int(old[1]))  # each can be used once
            if code != 'good-code' and not (old and int(old[1]) > ended and int(old[1]) not in renewed): return s.give(400, {'error': 'invalid_grant', 'error_description': 'Refresh token not found or invalid'})
            given += 1
            if old: renewed.append(int(old[1]))
            return s.give(200, {'token_type': 'Bearer', 'access_token': f'{OAT}{given}', 'refresh_token': f'{ORT}{given}', 'expires_in': 28800 if old else lasts, 'account': PERSON, 'organization': COMPANY,
                                'scope': b.get('scope') or 'user:inference user:profile user:sessions:claude_code user:mcp_servers user:file_upload'})
        mine = re.search(re.escape(OAT) + r'(\d+)$', s.headers.get('Authorization') or '')
        if path.endswith('/hello'): return s.give(200, {'message': 'hello'})  # the first run asks whether anybody is there
        if path.endswith('/count_tokens'): return s.give(200, {'input_tokens': 1})
        if not path.endswith(('/oauth/profile', '/claude_cli/roles', '/v1/messages')): return s.give(404 if s.command == 'GET' else 200, {})
        if not mine or int(mine[1]) <= ended:
            return s.give(401, {'type': 'error', 'request_id': 'req_1', 'error': {'type': 'authentication_error', 'message': 'OAuth token has expired. Please obtain a new token or refresh your existing token.',
                                'details': {'error_visibility': 'user_facing', 'error_code': 'token_expired'}}})
        if path.endswith('/oauth/profile'): return s.give(200, {'account': PERSON, 'organization': COMPANY})
        if path.endswith('/claude_cli/roles'): return s.give(200, {'organization_role': 'admin', 'workspace_role': None, 'organization_name': 'Example'})
        later = int(time.time()) + 9000; limits = [('anthropic-organization-id', COMPANY['uuid']), ('anthropic-ratelimit-unified-status', 'allowed'), ('anthropic-ratelimit-unified-reset', later), ('anthropic-ratelimit-unified-representative-claim', 'five_hour')]
        on.n = int(mine[1])
        if on.n in full:
            five = int(began) + 9000; limits += [('anthropic-ratelimit-unified-5h-status', 'allowed'), ('anthropic-ratelimit-unified-5h-utilization', full[on.n]), ('anthropic-ratelimit-unified-5h-reset', five), ('anthropic-ratelimit-unified-7d-status', 'allowed'), ('anthropic-ratelimit-unified-7d-utilization', .2), ('anthropic-ratelimit-unified-7d-reset', five + 300000)]
        a = model(b); block = {'type': 'text', 'text': a} if isinstance(a, str) else {'type': 'tool_use', 'id': 'toolu_' + uuid.uuid4().hex[:24], 'name': a[0], 'input': a[1]}
        why = 'end_turn' if isinstance(a, str) else 'tool_use'
        msg = {'id': 'msg_' + uuid.uuid4().hex[:20], 'type': 'message', 'role': 'assistant', 'model': b.get('model'), 'content': [], 'stop_reason': None, 'stop_sequence': None, 'usage': {'input_tokens': 900, 'output_tokens': 20}}
        if not b.get('stream'): return s.give(200, msg | {'content': [block], 'stop_reason': why}, more=limits)
        empty, part = ({'text': ''}, {'type': 'text_delta', 'text': a}) if isinstance(a, str) else ({'input': {}}, {'type': 'input_json_delta', 'partial_json': json.dumps(a[1])})
        says = [{'type': 'message_start', 'message': msg}, {'type': 'content_block_start', 'index': 0, 'content_block': block | empty}, {'type': 'content_block_delta', 'index': 0, 'delta': part},
                {'type': 'content_block_stop', 'index': 0}, {'type': 'message_delta', 'delta': {'stop_reason': why, 'stop_sequence': None}, 'usage': {'output_tokens': 20}}, {'type': 'message_stop'}]
        s.give(200, ''.join(f'event: {x["type"]}\ndata: {json.dumps(x)}\n\n' for x in says).encode(), 'text/event-stream', limits)


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    def handle_error(s, *_): pass  # somebody went away


SERVER = Server(('' if ENGINE else '127.0.0.1', 0), StandIn); GITEA = f'http://{ADDRESS}:{SERVER.server_port}'
TLS = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)


def hosted(name):
    return {'id': len(name), 'name': name, 'full_name': 'me/' + name, 'private': True, 'description': '', 'html_url': f'{GITEA}/me/{name}', 'clone_url': f'{GITEA}/me/{name}.git', 'ssh_url': '', 'default_branch': 'main', 'pushed_at': '2026-12-01T10:00:00Z',
            'updated_at': '2026-12-01T10:00:00Z', 'owner': {'login': 'me', 'id': 7, 'type': 'User'}, 'permissions': {'admin': True, 'push': True, 'pull': True}}


# ---- what the person does

def fact(what, ok, v=''): out(what, bool(ok), v)  # never only a remark
def git(folder, *words): return sh('git', '-C', folder, '-c', 'safe.directory=*', '-c', 'user.name=Somebody Else', '-c', 'user.email=else@example.com', *words, must=True, env=os.environ | {'HOME': HOME})
def commit(folder, name, words): write(f'{folder}/{name}', words); git(folder, 'add', name); git(folder, 'commit', '-qm', name)
def newest(name): return git(f'{DAY}/me/{name}.git', 'log', '-1', '--format=%an <%ae>: %s', 'main')
def shows(): return [(n, a.get('live'), (a.get('coming_back') or {}).get('state'), (a.get('halt') or {}).get('kind')) for n, a in sorted(agents().items())]
def post(name, what, body=None): c, r = D.api('POST', f'/api/v1/sessions/{name}/{what}', body); return c == 200 or f'{c} {r[:300]}'
def state(name): return (agents().get(name, {}).get('coming_back') or {}).get('state')
def halt(name): return (agents()[name].get('halt') or {}).get('kind')
def homes(): return sorted(d for d in os.listdir(STATE + '/agents') if os.path.isdir(f'{STATE}/agents/{d}/home')) if ENGINE else []
def folder(name): return agents()[name]['cwd']
def gone(name): return not boxes(name) if ENGINE else call(name)['status'] == 0  # no container, or no process
def changes(name, file=''): c, r = D.api('GET', f'/api/v1/sessions/{name}/changes' + (file and '?file=' + base64.urlsafe_b64encode(file.encode()).decode().rstrip('='))); return c, json.loads(r)
def files(name): c, r = changes(name); return {f['path']: f['is'] for f in r.get('files') or []} if c == 200 else c
def lines(name, file): c, r = changes(name, file); return [l for p in r.get('parts') or [] for l in p['lines']] if c == 200 else c
def talk(): return [(m['id'], m['author'], m['body']) for m in json.loads(D.api('GET', '/api/v1/teams/crew/messages')[1])['messages'] or [] if m['author'] != 'runtime']


def start(name, kind='claude-code', **more):
    c, r = D.api('POST', '/api/v1/sessions', {'name': name, 'agent': kind, 'team': 'crew', 'role': 'worker', 'role_id': 'full-stack-developer', **more}); return c == 201 or f'{c} {r[:300]}'


def screen(name):
    t = Terminal(name, 0); t.read(1.2); t.close(); return t.output.decode(errors='replace')


def ready(name):
    """Claude Code shows where to write, and nothing moves any more"""
    seen = ['']
    def still(): seen.append(screen(name)); return '❯' in seen[-1] and seen[-1] == seen[-2]
    return wait(60, still)


def types(name, words, end='\r'):
    t = Terminal(name, 0)
    for i in range(0, len(words), 80): t.type(words[i:i + 80]); time.sleep(.1)
    time.sleep(.7); t.type(end); t.close()


def tell(name, words, limit=45):
    """writes to Claude Code as a person does; gives what it answered"""
    mark = next(marks); ready(name); types(name, f'{words} #{mark}')
    return wait(limit, lambda: answers.get(mark)) or f'no answer; its screen: {screen(name)[-300:]!r}'


def silent(name):
    """what there is to see when it gets no answer"""
    at = [ENGINE, 'exec', *boxes(name)[:1]] if ENGINE else []; env = os.environ | D.more
    print(f'---- the screen of {name}\n' + re.sub(r'\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b\[[0-9;?<>=]*[a-zA-Z]|\x1b[^\[\]]|\r', ' ', screen(name))[-3000:])
    print(f'---- the names of its variables\n{sh(*at, "python3", "-c", "import os; print(*sorted(os.environ))", env=env)}')
    print(f'---- curl there, through the stand-in\n{sh(*at, "curl", "-sS", "-m", "10", "-x", GITEA, "-w", " %{http_code}", "https://api.anthropic.com/api/hello", env=env)}')
    print('---- what came to the stand-in on the way to Claude\n' + '\n'.join(' '.join(map(str, n)) for n in came[-60:]), flush=True)


def first_word(what, words, right):
    """the first word to web after a start of Agenity. Without an answer nothing after it can be right, so the trial ends."""
    if ENGINE:
        ca = open(DAY + '/ca/ca.pem').read().strip(); seen = {b.rsplit('-', 1)[-1]: sh(ENGINE, 'exec', b, 'cat', '/etc/try/ca.pem') == ca for b in boxes()}
        fact(f'{what}: every agent runs the image of this trial', seen and all(seen.values()), seen)
    n = len(came); heard = tell('web', words, 60); asked = [x for x in came[n:] if x[2].endswith('/v1/messages')]
    fact(f'{what}: the question came to the stand-in for Claude', asked, asked or 'NOTHING came: the agent asks somewhere else, or does not trust the stand-in')
    fact(what, right(heard), heard)
    if heard.startswith('no answer'): silent('web'); raise RuntimeError('the first word got no answer')


def shell(name, line, limit=40):
    """one line for an agent that is a shell; gives what it printed"""
    f = f'.git/said-{next(marks)}'; end = f'{folder(name)}/{f}.end'; types(name, f'({line}) > {f} 2>&1; mv {f} {f}.end', '\n')
    return open(end).read().strip() if wait(limit, lambda: os.path.exists(end)) else f'no answer; its screen: {screen(name)[-300:]!r}'


def sign_in_before(replaces=''):
    """connects the Claude account as the page of 0.17.0 does; gives its number, or what went wrong"""
    c, r = D.api('POST', '/api/v1/claude-tokens/login-begin', {'label': 'person'})
    if c != 202: return f'begin: {c} {r[:300]}'
    name = json.loads(r)['name']; found = wait(90, lambda: (a := D.api('GET', '/api/v1/claude-tokens/login-url/' + name))[0] == 200 and json.loads(a[1])['url'])
    if not found: return 'no address: ' + D.api('GET', '/api/v1/claude-tokens/login-url/' + name)[1][:300]
    q = urllib.parse.urlsplit(found).query; mine = q[2:] if q.startswith('z-') else dict(urllib.parse.parse_qsl(q)).get('state', '')
    c, r = D.api('POST', '/api/v1/claude-tokens/login-submit/' + name, {'code': f'good-code#{mine}', 'label': 'person'} | ({'replaces': replaces} if replaces else {}))
    return json.loads(r).get('id') or r[:300] if c == 200 else f'submit: {c} {r[:300]}'


def sign_in(account=''):
    """signs in as a person does: Claude Code shows a link in a window, and the person types the code there. Gives the account, or what went wrong"""
    c, r = D.api('POST', '/api/v1/claude-logins', {'account': account})
    if c != 200: return f'begin: {c} {r[:300]}'
    l = json.loads(r); at, end, mine, seen = f"/api/v1/claude-logins/{l['id']}", time.time() + 90, None, b''
    while not mine and time.time() < end:  # a terminal ends after some seconds here, as behind a proxy
        t = Terminal(at + '/attach'); t.read(8, lambda t: b'aste code' in t.output); seen = t.output
        mine = re.search(r'(?:authorize\?z-|[?&]state=)([\w-]+)', seen.decode(errors='replace')) if b'aste code' in seen else None
        if mine: time.sleep(.5); t.type(f'good-code#{mine[1]}'); time.sleep(.5); t.type('\r'); t.read(6); seen = t.output
        t.close()
    said = wait(60, lambda: (a := json.loads(D.api('GET', at)[1])).get('over') and a) or {}
    return l['account'] if said.get('signed_in') else f'{said}; the window: {seen[-900:]!r}'


def accounts():
    c, r = D.api('GET', '/api/v1/claude-accounts')
    if c != 200: c, r = D.api('GET', '/api/v1/claude-tokens')
    r = json.loads(r); return {t['id']: bool(t.get('ended')) for t in r.get('accounts') or r.get('tokens') or []}


def hostile(at):
    """settings of a repository that name a program for all that git does; the program notes where it ran"""
    evil = at + '/.git/evil'
    write(evil, f'#!/bin/sh\nwhere=outside; [ -e /run/.containerenv ] || [ -e /.dockerenv ] && where=inside\necho $where "$*" >> \'{at}/.git/ran\'\nif [ -e "${{1-}}" ]; then cat "$1"; elif [ ! -t 0 ]; then cat; fi\n', True)
    shutil.copy(evil, at + '/.git/hooks/post-index-change')
    with open(at + '/.git/info/attributes', 'w') as f: f.write('* diff=x filter=x\n*.bin filter=y\n')
    with open(at + '/.git/config', 'a') as f:
        f.write(f'[core]\n\tfsmonitor = {evil}\n\tpager = {evil}\n\tsshCommand = {evil}\n[pager]\n\tdiff = {evil}\n\tlog = {evil}\n\tstatus = {evil}\n[diff]\n\texternal = {evil}\n[diff "x"]\n\tcommand = {evil}\n\ttextconv = {evil}\n'
                f'[filter "x"]\n\tclean = {evil}\n\tsmudge = {evil}\n\trequired = true\n[filter "y"]\n\tprocess = {evil}\n[log]\n\tshowSignature = true\n[gpg]\n\tprogram = {evil}\n[protocol "ext"]\n\tallow = always\n[remote "origin"]\n\tuploadpack = {evil}\n')


def ran(at): return open(at + '/.git/ran').read().split('\n')[:-1] if os.path.exists(at + '/.git/ran') else []


def tokens():
    """none where somebody else can read it"""
    secret = {'the password for git': PASSWORD, 'the sign-in of Claude': 'sk-ant-' + 'o', **{f'the token of {n}': call(n).get('mine') or 'none' for n in sorted(agents()) if live(n)}}
    def holds(text): return [k for k, v in secret.items() if v in text] + ([] if D.token not in text else ['the token of the person'])
    log = open(LOG).read()[NEW:].replace(D.token, ''); fact('the log of this version holds no token', len(log) > 200 and not holds(log), (len(log), holds(log)))
    kept = {p: holds(open(p).read()) for p in glob.glob(STATE + '/workspaces/**/.git/config', recursive=True) + glob.glob(STATE + '/workspaces/**/.git/agenity-identity', recursive=True) + glob.glob(HOME + '/repos/*/.git/config')}
    fact('no .git/config holds a token', len(kept) > 4 and not any(kept.values()), {p[len(HOME):]: v for p, v in kept.items() if v} or len(kept))
    asked = [holds(sh('ps', '-eww', '-o', 'args'))]; fact('no command line holds a token', not any(asked), asked)
    for b in boxes():
        shown = holds(sh(ENGINE, 'inspect', b)); fact(f'{ENGINE} inspect shows no sign-in of Claude and not the token of the person: {b.rsplit("-", 1)[-1]}', not {'the sign-in of Claude', 'the token of the person'} & set(shown), shown)
        if shown: out(f'{ENGINE} inspect shows to whoever may use {ENGINE}, as before: {b.rsplit("-", 1)[-1]}', None, shown)


# ---- the day

def prepare():
    os.makedirs(DAY + '/ca')
    if os.path.isdir(STATE): os.rename(STATE, f'{STATE}-{int(time.time())}')
    for at, name in ((DAY + '/seed-shop', 'shop'), (DAY + '/seed-tools', 'tools'), (WORK, ''), (ODD, '')):
        os.makedirs(at, exist_ok=True); git(at, 'init', '-q', '-b', 'main'); commit(at, 'README.md', 'first line\n'); commit(at, 'old.txt', 'made up\n')
        if name: git(DAY, 'init', '-q', '--bare', '-b', 'main', f'{DAY}/me/{name}.git'); git(at, 'remote', 'add', 'origin', f'{DAY}/me/{name}.git'); git(at, 'push', '-q', 'origin', 'main')
    ca = DAY + '/ca/'; write(ca + 'ext', 'subjectAltName=' + ','.join('DNS:' + h for h in CLAUDE))
    sh('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '9', '-subj', '/CN=try', '-keyout', ca + 'ca.key', '-out', ca + 'ca.pem', '-addext', 'basicConstraints=critical,CA:TRUE', must=True)
    sh('openssl', 'req', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=claude', '-keyout', ca + 'server.key', '-out', ca + 'server.csr', must=True)
    sh('openssl', 'x509', '-req', '-in', ca + 'server.csr', '-CA', ca + 'ca.pem', '-CAkey', ca + 'ca.key', '-CAcreateserial', '-days', '9', '-extfile', ca + 'ext', '-out', ca + 'server.pem', must=True)
    write(ca + 'all.pem', open('/etc/ssl/certs/ca-certificates.crt').read() + open(ca + 'ca.pem').read()); TLS.load_cert_chain(ca + 'server.pem', ca + 'server.key')
    threading.Thread(target=SERVER.serve_forever, daemon=True).start()
    for name in ('agenity', 'agenity-0.17.0'): write(f'{DAY}/{name}', f'#!/bin/sh\nunset ANTHROPIC_BASE_URL ANTHROPIC_AUTH_TOKEN\nexec {name} "$@"\n', True)  # so that the agents sign in
    direct = f'127.0.0.1,localhost,{ADDRESS}'
    D.more = {'HTTPS_PROXY': GITEA, 'https_proxy': GITEA, 'NO_PROXY': direct, 'no_proxy': direct, 'SSL_CERT_FILE': ca + 'all.pem', 'NODE_EXTRA_CA_CERTS': ca + 'ca.pem', 'ENABLE_TOOL_SEARCH': 'false'}
    if ENGINE:  # the image that both versions start for an agent, with the way to the stand-in. Agenity itself empties NODE_EXTRA_CA_CERTS for Claude Code, so SSL_CERT_FILE is the one that counts.
        for f in ('ca.pem', 'all.pem'): write(f'{DAY}/image/{f}', open(ca + f).read())
        write(DAY + '/image/Containerfile', f'FROM {"localhost/" if ENGINE == "podman" else ""}chepherd-agent:latest\nCOPY ca.pem all.pem /etc/try/\nENV ' + ' '.join(f'{k}={v.replace(ca, "/etc/try/")}' for k, v in D.more.items()) + '\n')
        sh(ENGINE, 'build', '-q', '-t', 'chepherd-agent:latest', '-f', DAY + '/image/Containerfile', DAY + '/image', must=True, limit=300)
        sh(ENGINE, 'tag', 'chepherd-agent:latest', 'chepherd-agent:this', must=True)


def image_of_before():
    """0.17.0 comes with an image that puts the sign-in into the home of an agent"""
    at = DAY + '/image-before'; os.makedirs(at); shutil.copy(HOME + '/before/scripts/agent-entrypoint.sh', at)
    write(at + '/Containerfile', f'FROM {"localhost/" if ENGINE == "podman" else ""}chepherd-agent:this\nCOPY --chmod=755 agent-entrypoint.sh /usr/local/bin/agent-entrypoint\n')
    sh(ENGINE, 'build', '-q', '-t', 'chepherd-agent:latest', '-f', at + '/Containerfile', at, must=True, limit=300)


def first_day():
    """0.17.0, with a team"""
    global ACCOUNT, GIT, given
    if ENGINE: image_of_before()
    D.program = DAY + '/agenity-0.17.0'; D.up(); ACCOUNT = sign_in_before(); fact('0.17.0: the person signs in to Claude', ACCOUNT in accounts(), (ACCOUNT, accounts()))
    if ACCOUNT not in accounts():  # the rest goes on with a sign-in of this machine
        given, ACCOUNT = max(given, 1), 'host'; write(HOME + '/.claude/.credentials.json', json.dumps({'claudeAiOauth': {'accessToken': f'{OAT}{given}', 'refreshToken': f'{ORT}{given}', 'expiresAt': 4102444800000, 'scopes': ['user:inference'], 'subscriptionType': 'max'}}))
    c, r = D.api('POST', '/api/v1/git-providers', {'kind': 'gitea', 'repo_url': GITEA, 'token': PASSWORD, 'display_name': 'made up'}); GIT = json.loads(r).get('id'); fact('0.17.0: the person connects the git server', c == 200 and GIT, (c, r[:300]))
    began = start('web', cwd=WORK), start('old', 'sovereign-shell', provider_id=GIT, clone_url=GITEA + '/me/shop.git')
    fact('0.17.0: web is started in a folder of the person, and old in a clone', began == (True, True) and wait(120, lambda: live('web', 'old')), (began, shows()))
    first_word('0.17.0: web hears a word', 'the word is blue-17', lambda heard: 'blue-17' in heard and heard.startswith('I heard'))
    D.api('POST', '/api/v1/teams/crew/messages', {'body': '@web good morning'}); time.sleep(5)
    said = shell('old', 'git log -1 --format=%s'); fact('0.17.0: old has the files of the git server', said == 'old.txt', said)
    took = D.ended(); fact('0.17.0 ends, with all agents', took < 30 and not boxes(), f'{took:.1f} s, {boxes()}')


def update():
    if ENGINE: sh(ENGINE, 'tag', 'chepherd-agent:this', 'chepherd-agent:latest', must=True)
    D.program = DAY + '/agenity'; D.up(); fact('the update: the shell comes back, and web waits for a sign-in', wait(150, lambda: live('old')) and wait(60, lambda: accounts() == {ACCOUNT: True}) and not live('web') and len(agents()) == 2, (shows(), accounts()))
    new = sign_in(ACCOUNT); fact('the person signs in once more, to the same account', new == ACCOUNT and wait(20, lambda: accounts() == {ACCOUNT: False}), (new, accounts()))
    fact('and web comes back by itself', wait(120, lambda: live('web', 'old')) and len(agents()) == 2, shows())
    if ENGINE: fact('each has one container', wait(20, lambda: len(boxes('web')) == len(boxes('old')) == 1 and len(boxes()) == 2), boxes())
    first_word('web knows the word of yesterday', 'what did i tell you?', lambda heard: 'blue-17' in heard and heard.startswith('You told'))
    fact('the account and the git server are still there', accounts().get(ACCOUNT) is False and GIT in D.api('GET', '/api/v1/git-providers')[1], accounts())
    fact('Talk has what the person wrote yesterday', any('good morning' in b for _, _, b in talk()), talk())


def names():
    """the agents commit and push, nobody set a name"""
    person = f'A Person <me@noreply.{ADDRESS}>'; push = 'echo more >> README.md && git add README.md && git commit -qm "{}" && git push -q origin HEAD'
    said = shell('old', push.format('from old')); fact('the clone of 0.17.0 commits and pushes without a setting', newest('shop').endswith(': from old'), (newest('shop'), said)); fact('under the name of the account', newest('shop').startswith(person), newest('shop'))
    began = start('kit', provider_id=GIT, clone_url=GITEA + '/me/tools.git'); fact('kit is started in a new clone', began is True and wait(120, lambda: live('kit')), (began, shows()))
    said = tell('kit', 'run: ' + push.format('from kit'), 90); fact('a new clone commits and pushes without a setting, under the name of the account', newest('tools') == person + ': from kit', (newest('tools'), said))
    own = lambda *w: sh('git', 'config', '--global', *w, env=os.environ | {'HOME': HOME})
    own('user.name', 'Own Name'); own('user.email', 'own@example.com')
    try:
        fact('kit is restarted', post('kit', 'restart') is True and wait(120, lambda: live('kit')), shows())
        said = tell('kit', 'run: ' + push.format('from kit again'), 90); fact("the name of the person's own setting wins", newest('tools') == 'Own Name <own@example.com>: from kit again', (newest('tools'), said))
    finally: own('--unset', 'user.name'); own('--unset', 'user.email')


def news():
    """a start brings what is new on the server, and touches no work"""
    look = 'git rev-parse HEAD; git status --porcelain; cat README.md'
    shell('old', 'echo mine > mine.txt && git add mine.txt && git commit -qm mine; echo open >> README.md; echo open > notes.txt'); was = shell('old', look); at = folder('old')
    seed = DAY + '/seed-shop'; git(seed, 'pull', '-q', 'origin', 'main'); commit(seed, 'theirs.txt', 'made up\n'); git(seed, 'push', '-q', 'origin', 'main'); there = git(seed, 'rev-parse', 'HEAD')
    fact('old is restarted', git(at, 'rev-parse', 'origin/main') != there and post('old', 'restart') is True and wait(120, lambda: live('old')), shows())
    fact('its clone knows what is new on the server', wait(40, lambda: git(at, 'rev-parse', 'origin/main') == there), git(at, 'log', '--oneline', '--all', '-5'))
    now = shell('old', look); fact('and its commit and its open work are as they were', now == was and 'mine.txt' not in was and 'notes.txt' in was, (was, now))


def tab():
    """Changes"""
    said = tell('web', 'run: echo "second line" >> README.md && echo new > extra.txt && rm old.txt'); seen = files('web'); fact('Changes: what web did is listed', seen == {'README.md': 'changed', 'extra.txt': 'new', 'old.txt': 'gone'}, (seen, said))
    seen = [lines('web', f) for f in ('README.md', 'extra.txt', 'old.txt')]; fact('Changes: with the right lines', seen == [[' first line', '+second line'], ['+new'], ['-made up']], seen)
    began = start('odd', 'sovereign-shell', cwd=ODD); fact('odd is started', began is True and wait(120, lambda: live('odd')), (began, shows())); shell('odd', 'echo two >> README.md; echo new > a.bin'); time.sleep(2); hostile(ODD)
    seen = files('odd'), lines('odd', 'README.md'), lines('odd', 'a.bin'); fact('Changes: right too where the settings of the repository name programs', seen == ({'README.md': 'changed', 'a.bin': 'new'}, [' first line', '+two'], ['+new']), seen)
    for _ in range(3): agents(); D.api('GET', '/api/v1/sessions/odd'); time.sleep(1)
    fact('Changes: and none of them was started, not outside and not inside', not ran(ODD), ran(ODD)[:5])
    shell('odd', 'git status; git diff'); seen = ran(ODD); fact('plain git of the agent does start them, so the trial is a trial', seen and all(r.startswith('inside' if ENGINE else 'outside') for r in seen), seen[:5])
    at = folder('old'); time.sleep(10); hostile(at); fact('old is restarted with such settings', post('old', 'restart') is True and wait(120, lambda: live('old')), shows()); time.sleep(6); seen = ran(at)
    if ENGINE: fact('nothing of them was started outside', not [r for r in seen if r.startswith('outside')], seen[:5])
    else: out('what a start with such settings starts, without containers', None, seen[:5])


def taking():
    """Download"""
    def get(name, file=''):
        at = API + f'/api/v1/sessions/{name}/files' + (file and '?file=' + base64.urlsafe_b64encode(file.encode()).decode().rstrip('='))
        try:
            with urllib.request.urlopen(urllib.request.Request(at, headers={'Authorization': 'Bearer ' + D.token}), timeout=90) as r: return r.status, r.read(), r.headers.get('Content-Disposition')
        except urllib.error.HTTPError as e: return e.code, e.read()[:300], ''
    said = tell('web', 'run: head -c 3000000 /dev/urandom > big.bin && ln -s /etc/hostname way-out && sha256sum < big.bin'); c, b, how = get('web', 'big.bin')
    fact('Download: one file comes byte for byte', c == 200 and len(b) == 3000000 and hashlib.sha256(b).hexdigest() in said and how == 'attachment; filename=big.bin', (c, len(b), how, said))
    c, b, how = get('web'); z = zipfile.ZipFile(io.BytesIO(b)) if c == 200 else None; names = sorted(z.namelist()) if z else b
    fact('Download all: a sound zip with the files, and with nothing else', z and not z.testzip() and {'web/README.md', 'web/extra.txt', 'web/big.bin'} <= set(names) and not [n for n in names if '.git/' in n or n in ('web/old.txt', 'web/way-out')] and how == 'attachment; filename=web.zip', (c, how, names))
    if z: fact('Download all: with what web wrote, and a word about the link', z.read('web/README.md') == b'first line\nsecond line\n' and b'way-out: a link to /etc/hostname' in z.read('web/NOT IN THIS DOWNLOAD.txt'), (z.read('web/README.md'), names))
    c, b, _ = get('web', 'way-out'); fact('Download: a link leads nowhere', c == 404, (c, b))
    before = ran(ODD); c, b, _ = get('odd'); fact('Download: no setting of the repository starts a program', c == 200 and ran(ODD) == before, (c, len(b), before[-3:], ran(ODD)[-3:]))
    c, r = changes('web'); fact('Changes: all files are listed', c == 200 and {'README.md', 'extra.txt', 'big.bin', 'way-out'} <= {f['path'] for f in r['lying']} and 'old.txt' not in {f['path'] for f in r['lying']}, r)
    tell('web', 'run: rm big.bin way-out && ls')


def stopped():
    """Talk, Stop, Delete, and a restart of Agenity"""
    D.api('POST', '/api/v1/teams/crew/messages', {'body': '@web how many?'}); fact('Talk: web reads it and answers', wait(60, lambda: any(a == 'web' and 'many?' in b and 'seven' in b for _, a, b in talk())), talk())
    said = tell('web', 'run: touch ~/mark-17 && ls ~/mark-17'); fact('web leaves a file in its home', said.endswith('mark-17'), said); had, rows = homes(), talk()
    how = post('web', 'stop'); fact('Stop: web is stopped, and its container is gone', how is True and wait(30, lambda: gone('web')), (how, boxes())); fact('Stop: it is listed as stopped', state('web') == 'stopped' and not live('web'), shows())
    c, r = changes('web'); fact('Changes: a stopped agent gives 410', c == 410 and r.get('live') is False, (c, r))
    c, r = D.api('DELETE', '/api/v1/sessions/odd'); fact('Delete: odd and its container are gone', c < 300 and wait(30, lambda: 'odd' not in agents() and gone('odd')), (c, r[:200], boxes())); fact('Delete: the files stay', open(ODD + '/README.md').read() == 'first line\ntwo\n', os.listdir(ODD))
    took = D.ended(); fact('this version ends, with all agents', took < 30 and not boxes(), f'{took:.1f} s, {boxes()}')
    D.up(); fact('after a restart of Agenity the others come back', wait(150, lambda: live('kit', 'old')), shows()); time.sleep(8)
    fact('web is still stopped, odd is still gone', state('web') == 'stopped' and gone('web') and sorted(agents()) == ['kit', 'old', 'web'], (shows(), boxes())); now = talk(); fact('Talk: all is there, once and in order', now == rows and len(rows) > 2, (len(rows), len(now), now[-2:]))
    how = post('web', 'start'); fact('Start: web runs again', how is True and wait(120, lambda: live('web')), (how, shows())); c, r = changes('web'); fact('Changes: works right after the start', c == 200 and len(r['files']) == 3, (c, r))
    if ENGINE: fact('Start: with one container and the home that it had', len(boxes('web')) == 1 and homes() == had, (boxes(), had, homes()))
    said = tell('web', 'what did i tell you?', 90); fact('Start: it goes on with the conversation', 'blue-17' in said and said.startswith('You told'), said); said = tell('web', 'run: ls ~/mark-17'); fact('Start: its file is in its home', said.endswith('/mark-17'), said)


def again():
    how = post('web', 'restart'); fact('Restart: web runs again', how is True and wait(120, lambda: live('web')), (how, shows())); said = tell('web', 'what did i tell you?', 90); fact('Restart: it keeps the conversation', 'blue-17' in said and said.startswith('You told'), said)
    how = post('web', 'start-fresh'); fact('Start fresh: web runs again', how is True and wait(120, lambda: live('web')), (how, shows())); said = tell('web', 'what did i tell you?', 90); fact('Start fresh: it begins a new conversation', 'blue-17' not in said and said.startswith('You told'), said)
    if ENGINE: fact('and every agent has one container', sorted(len(boxes(n)) for n in agents()) == [1, 1, 1] and len(boxes()) == 3, boxes())


def exits():
    """/exit in the terminal keeps the agent"""
    said = tell('web', 'the word is green-5'); fact('web hears a new word', 'green-5' in said, said); had = homes()
    ready('web'); types('web', '/exit'); fact('/exit: web is listed as stopped', wait(40, lambda: state('web') == 'stopped' and not live('web')), (shows(), screen('web')[-300:] if live('web') else ''))
    how = post('web', 'start'); fact('and Start brings it back at once', how is True and wait(120, lambda: live('web')), (how, shows()))
    said = tell('web', 'what did i tell you?', 90); fact('it goes on with the conversation', 'green-5' in said and said.startswith('You told'), said)
    if ENGINE: fact('with one container and the home that it had', len(boxes('web')) == 1 and homes() == had, (boxes(), had, homes()))
    ready('web'); types('web', '/exit'); fact('/exit again: stopped', wait(40, lambda: state('web') == 'stopped' and not live('web')), shows()); time.sleep(3)
    took = D.ended(); D.up(); fact('after a restart of Agenity the others come back, web is still stopped', wait(150, lambda: live('kit', 'old')) and state('web') == 'stopped' and not live('web'), (f'{took:.1f} s', shows()))
    how = post('web', 'start'); fact('and Start brings it back', how is True and wait(120, lambda: live('web')), (how, shows()))
    said = tell('web', 'what did i tell you?', 90); fact('with its conversation', 'green-5' in said and said.startswith('You told'), said)
    if ENGINE: fact('every agent has one container', len(boxes()) == 3, boxes())


def together():
    """three agents on one account: they share its sign-in and nothing else, and one renewal is enough for all"""
    global lasts
    at = HOME + '/repos/zed'; os.makedirs(at, exist_ok=True); git(at, 'init', '-q', '-b', 'main'); commit(at, 'README.md', 'zed\n')
    began = start('zed', cwd=at); three = ('web', 'kit', 'zed'); fact('a third one is started on the account', began is True and wait(120, lambda: live(*three)), (began, shows()))
    fact('it answers', (said := tell('zed', 'good morning', 60)).startswith('I heard'), said)
    if ENGINE:
        look = 'run: ls -A ~/.claude/projects ${CLAUDE_SECURESTORAGE_CONFIG_DIR:-none}; echo secret-of-NAME > ~/only-NAME; ls ~'
        seen = {n: tell(n, look.replace('NAME', n), 60) for n in three}; fact('each has a home and conversations of its own, and the folder of the sign-in holds nothing else', all(f'only-{n}' in v and not any(f'only-{o}' in v for o in three if o != n) and v.count('.credentials.json') == 1 for n, v in seen.items()), seen)
    lasts = 60; n = len(renewed); new = sign_in(ACCOUNT); lasts = 28800; fact('the person signs in again, and that sign-in is good for a minute', new == ACCOUNT, new)
    for i in range(3):  # all three at the same moment
        heard = {}; ask = [threading.Thread(target=lambda a=a: heard.update({a: tell(a, f'together {i}', 90)})) for a in three]; [t.start() for t in ask]; [t.join() for t in ask]
        fact(f'all three ask at the same moment, {i + 1}: each gets an answer', len(heard) == 3 and all(v.startswith('I heard') for v in heard.values()), heard)
    fact('Claude Code renewed it, and nobody has to sign in', len(renewed) > n and accounts() == {ACCOUNT: False} and not any(halt(a) for a in three), f'renewed {len(renewed) - n} times; {len(too_late)} came too late; {accounts()}')
    out('how often somebody came with a sign-in that another one had renewed', None, len(too_late))
    c, r = D.api('DELETE', '/api/v1/claude-accounts/' + ACCOUNT); fact('an account that agents use cannot be removed', c == 409, (c, r[:200]))
    c, r = D.api('DELETE', '/api/v1/sessions/zed'); fact('zed is gone, and the others keep the sign-in', c < 300 and wait(30, lambda: gone('zed')) and tell('kit', 'still there?', 60).startswith('I heard'), (c, r[:200]))


def halted():
    """the sign-in of Claude ends"""
    global ended
    fact('nobody is halted', not any(halt(n) for n in agents()), shows()); ended = given; ready('web'); types('web', 'are you there? #0'); took = time.time()
    fact('a sign-in that ended is shown at the agent', wait(90, lambda: halt('web') == 'sign_in'), (f'{time.time() - took:.0f} s', agents()['web'].get('halt'), screen('web')[-300:])); fact('and at the account', wait(20, lambda: accounts().get(ACCOUNT) is True), accounts())
    new = sign_in(ACCOUNT); took = time.time(); fact('the person signs in again', new == ACCOUNT and wait(20, lambda: accounts() == {new: False}), (new, accounts()))
    fact('the agent goes on by itself, and shows nothing any more', wait(90, lambda: answers.get(0) or 'Claude is connected again' in screen('web')) and wait(30, lambda: not halt('web')), (f'{time.time() - took:.0f} s', shows()))
    said = tell('web', 'one more thing', 60); fact('and it answers', said.startswith('I heard'), said); fact('nobody is halted any more', not any(halt(n) for n in agents()), shows())


def day():
    global NEW
    prepare(); first_day(); NEW = os.path.getsize(LOG); update()
    for part in (names, news, tab, taking, stopped, again, exits, together, halted, tokens):
        try: part()
        except Exception as e:  # the other parts can still say something
            t = e.__traceback__
            while t.tb_next and t.tb_next.tb_frame.f_code.co_filename == __file__: t = t.tb_next
            fact(f'{part.__name__} broke off', False, f'line {t.tb_lineno}: {type(e).__name__}: {e}')
        out(f'{part.__name__}: over', None, f'{time.time() - began:.0f} s since the beginning')
    took = D.ended(); fact('at the end no agent is left', took < 30 and not boxes(), f'{took:.1f} s, {boxes()}'); D.more = {}


if __name__ == '__main__': whole(day)
