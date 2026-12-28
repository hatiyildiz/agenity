"""A person who sees Agenity for the first time, in a real browser: the four steps, a goal that is spoken, the plan, a helper, the ticket, the end.
Real are the browser, the containers, Claude Code, the voice and the Git server (a Gitea). Claude itself and its sign-in are the stand-ins of day.py. All data is made up.

  walk.py podman|docker

walk.mjs is what the person does. A line RESULT for each fact; exit 1 when one is not as it must be."""
import sys
from day import *
from join import D  # the same daemon

stand_in = sys.modules['day']  # its own names; day itself is a function there
MODEL, VERSION, SUM = 'claude-sonnet-5-6', '1.21.11', '238056fa4616633a9ec5a358aac75275bd3f271d5e5238af3dd5f22c713fe97e'
HERE = os.path.dirname(os.path.abspath(__file__))
FILE = 'echo done > made.txt && git add made.txt && git commit -qm "The word done, #1" && git push -q origin HEAD && git log -1 --format=%h:%s'
SAYS = 'I made a plan. One helper writes the file, and I look at it. Do you agree?'
WAYS = [
    (r'(?i)word done into a new file', lambda _: [('choices', {}), ('write_ticket', dict(title='Write the word done', text='It has to stand in made.txt.')),
                               ('propose_plan', dict(how='One helper writes the file. I look at it.', agents=[dict(program='claude-code', model=MODEL, does='writes the file')], together=1, usd=1.5)),
                               ('send_to_session', dict(name='operator', body=SAYS))]),
    (r'I agree to the plan', lambda _: [('spawn', dict(name='helper-1', agent='claude-code', model=MODEL)), ('write_ticket', dict(number=1, agent='helper-1', column='in-progress')),
                                        ('send_to_session', dict(name='helper-1', body='Write the word done into made.txt. It is ticket #1.'))]),
    (r'It is ticket #1', lambda who: [('ticket', dict(number=1)), ('Bash', dict(command='sleep 25; ' + FILE, description='writes the file')), ('write_ticket', dict(number=1, comment='made.txt is written.', column='uat')),
                                      ('send_to_session', dict(name=who, body='made.txt is written, look at ticket #1'))]),
    (r'is written, look at', lambda _: [('Bash', dict(command='cat made.txt', description='looks at it')), ('write_ticket', dict(number=1, closed=True)), ('stop_session', dict(name='helper-1')),
                                        ('send_to_session', dict(name='operator', body='Finished. The word done stands in made.txt.'))]),
]
got_back = []  # what the tools answered


def leads(b):
    """what the model answers: it does what the last message asks, one tool after another"""
    told, tools = b.get('messages') or [], [t.get('name', '') for t in b.get('tools') or []]
    if not tools: return 'A short title'
    at = max((i for i, m in enumerate(told) if m.get('role') == 'user' and re.search(r'-knock taskID=', '\n'.join(said(m)))), default=-1)
    if at < 0: return 'Ready.'
    knock = re.findall(r'-knock taskID=([0-9a-fA-F-]+) from=([A-Za-z0-9_-]+)\]', '\n'.join(said(told[at]))); got = [text_of(r) for m in told[at + 1:] for r in results(m)]
    if not knock: return 'I wait.'
    name = lambda n: min((t for t in tools if t == n or t.endswith('_' + n)), key=len, default=n)
    if len(got) < len(knock): return name('get_task'), {'taskID': knock[len(got)][0]}
    way = next((w(knock[-1][1]) for words, w in WAYS if re.search(words, got[len(knock) - 1])), []); n = len(got) - len(knock)
    if n and n <= len(way): got_back.append((way[n - 1][0], got[-1][:400]))
    return (name(way[n][0]), way[n][1]) if n < len(way) else 'I end my turn.'


def gitea():
    """a real one, with a person and the token that the page tells her to make"""
    at = DAY + '/gitea'; os.makedirs(at + '/work'); program = at + '/gitea'; url = f'https://dl.gitea.com/gitea/{VERSION}/gitea-{VERSION}-linux-amd64'
    sh('curl', '-fsSL', '--retry', '3', '-o', program, url, must=True, limit=300)
    if hashlib.sha256(open(program, 'rb').read()).hexdigest() != SUM: raise RuntimeError('this is another Gitea')
    os.chmod(program, 0o755); home = f'http://{ADDRESS}:3400'
    write(at + '/app.ini', f'RUN_MODE = prod\n[server]\nHTTP_ADDR = 0.0.0.0\nHTTP_PORT = 3400\nROOT_URL = {home}/\nDISABLE_SSH = true\nOFFLINE_MODE = true\n[database]\nDB_TYPE = sqlite3\nPATH = {at}/gitea.db\n[security]\nINSTALL_LOCK = true\n[log]\nLEVEL = Error\n')
    env = os.environ | {'GITEA_WORK_DIR': at + '/work', 'HOME': at + '/work'}; run = lambda *w: sh(program, '--config', at + '/app.ini', *w, must=True, env=env)
    run('migrate'); run('admin', 'user', 'create', '--username', 'ada', '--email', 'ada@example.org', '--password', 'made-up-word-1', '--must-change-password=false')
    token = run('admin', 'user', 'generate-access-token', '--username', 'ada', '--token-name', 'agenity', '--scopes', 'read:user,read:organization,write:repository,write:issue,write:user', '--raw').split('\n')[-1]
    subprocess.Popen([program, 'web', '--config', at + '/app.ini'], env=env, stdout=open(at + '/log', 'w'), stderr=subprocess.STDOUT, start_new_session=True)
    if not wait(60, lambda: ask('GET', home + '/api/healthz')[0] == 200): raise RuntimeError('Gitea does not answer')
    return home, token


def trial():
    stand_in.model, stand_in.tunnel = leads, True; prepare(); home, token = gitea(); hub = lambda path: json.loads(ask('GET', home + '/api/v1' + path, token)[1])
    D.program = DAY + '/agenity'; D.up()
    shown = HOME + '/shown'; os.makedirs(shown, exist_ok=True)
    env = os.environ | {'WALK': json.dumps({'page': API, 'token': D.token, 'gitea': home, 'git_token': token, 'shown': shown})}
    p = subprocess.Popen(['node', 'walk.mjs'], cwd=HERE + '/../../web', env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in p.stdout:
        print(line, end='', flush=True)
        if line.startswith('RESULT') and ' BAD ' in line: bad.append('the browser: ' + line.split(' BAD ', 1)[1].strip()[:200])
    fact('the person got to the end', p.wait() == 0, p.returncode)
    print('---- what the tools answered\n' + '\n'.join(f'{a}: {b}' for a, b in got_back))
    repos = hub('/user/repos'); fact('the project is a repository on the Git server', len(repos) == 1, [r['full_name'] for r in repos])
    if repos:
        at = '/repos/' + repos[0]['full_name']; issue = hub(at + '/issues/1'); notes = hub(at + '/issues/1/comments')
        fact('the ticket is there, and closed', issue.get('state') == 'closed' and issue.get('title') == 'Write the word done', (issue.get('state'), issue.get('title'), issue.get('body')))
        fact('with the word of the helper, and who said it', len(notes) == 1 and 'made.txt is written.' in notes[0]['body'] and 'helper-1' in notes[0]['body'], [n['body'] for n in notes])
        c, r = ask('GET', home + '/api/v1' + at + '/commits?limit=3', token); fact('what the helper made is on the Git server', '"The word done, #1' in r, r[:300] if c != 200 else [x['commit']['message'] for x in json.loads(r)])
    fact('the helper is gone, the lead is there', wait(30, lambda: sorted(agents()) == ['lead'] and not boxes('helper-1')), (sorted(agents()), boxes()))
    if bad:
        for n in sorted(agents()): silent(n)
    took = D.ended(); fact('the end: nothing is left running', took < 30 and not boxes() and not [n for n in sh(ENGINE, 'ps', '--format', '{{.Names}}').split() if 'voice' in n or 'agenity' in n], (f'{took:.1f} s', sh(ENGINE, 'ps', '--format', '{{.Names}}')))


if __name__ == '__main__': whole(trial)
