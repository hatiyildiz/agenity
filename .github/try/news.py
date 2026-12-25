"""What is new after version 0.12.1, with real containers and the real Claude Code. All data is made up; the model is a stand-in in this script.

  news.py podman|docker  the program agenity-0.12.1 runs with a team first, then `agenity run` of this branch takes over
  news.py bare           without containers

The first part runs on 0.12.1 and shows there what is wrong. A line RESULT for each fact; exit 1 when one is not as it must be."""
import http.server
from join import *
from join import D  # the same daemon

SIGN_IN = {'claudeAiOauth': {'accessToken': 'made-up', 'expiresAt': 4102444800000, 'scopes': ['user:inference'], 'subscriptionType': 'max'}}
heard, answers = [], []  # each text of a person or another agent that the model got, and what its question got
QUESTION = {'questions': [{'question': 'Which colour?', 'header': 'Colour', 'multiSelect': False, 'options': [{'label': 'Red', 'description': 'red'}, {'label': 'Green', 'description': 'green'}]}]}


class Model(http.server.BaseHTTPRequestHandler):
    """says "I see." to everything, and asks a question when the last words are "ask me" """
    protocol_version = 'HTTP/1.0'
    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers.get('Content-Length') or 0)) or '{}'); told = b.get('messages') or []
        if not told or 'count_tokens' in s.path: return s.reply('application/json', b'{"input_tokens":9}')
        last = ''
        if b.get('tools'):
            for i, m in enumerate(told):
                c = m['content'] if isinstance(m['content'], list) else [{'type': 'text', 'text': m['content']}]
                for x in c if m['role'] == 'user' else []:
                    if x['type'] == 'tool_result': answers.append(json.dumps(x))
                    elif x['type'] == 'text':
                        if x['text'].strip() not in heard: heard.append(x['text'].strip())
                        if i >= len(told) - 2: last += x['text']
                    if x['type'] == 'tool_result' and i >= len(told) - 2: last += ' answered'
        msg = {'id': 'msg_1', 'type': 'message', 'role': 'assistant', 'model': b.get('model'), 'content': [], 'stop_reason': None, 'stop_sequence': None, 'usage': {'input_tokens': 9, 'output_tokens': 5}}
        if not b.get('stream'): return s.reply('application/json', json.dumps(msg | {'content': [{'type': 'text', 'text': 'done'}], 'stop_reason': 'end_turn'}).encode())
        asks = 'ask me' in last and 'answered' not in last
        block = {'type': 'tool_use', 'id': f'toolu_{time.time_ns()}', 'name': 'AskUserQuestion', 'input': {}} if asks else {'type': 'text', 'text': ''}
        delta = {'type': 'input_json_delta', 'partial_json': json.dumps(QUESTION)} if asks else {'type': 'text_delta', 'text': 'I see.'}
        says = [{'type': 'message_start', 'message': msg}, {'type': 'content_block_start', 'index': 0, 'content_block': block}, {'type': 'content_block_delta', 'index': 0, 'delta': delta},
                {'type': 'content_block_stop', 'index': 0}, {'type': 'message_delta', 'delta': {'stop_reason': 'tool_use' if asks else 'end_turn', 'stop_sequence': None}, 'usage': {'output_tokens': 5}}, {'type': 'message_stop'}]
        s.reply('text/event-stream', ''.join(f'event: {x["type"]}\ndata: {json.dumps(x)}\n\n' for x in says).encode())
    def reply(s, kind, body): s.send_response(200); s.send_header('Content-Type', kind); s.end_headers(); s.wfile.write(body)
    def do_GET(s): s.reply('application/json', b'{}')
    do_HEAD = do_GET
    def log_message(*_): pass


SERVER = http.server.ThreadingHTTPServer(('' if ENGINE else '127.0.0.1', 0), Model); threading.Thread(target=SERVER.serve_forever, daemon=True).start()
MODEL = f'http://{next(i for i in sh("hostname", "-I").split() if ":" not in i) if ENGINE else "127.0.0.1"}:{SERVER.server_port}'


def fact(what, ok, v=''): out(what, bool(ok), v)  # never only a remark
def events(kind): return [e['body'] for e in json.loads(D.api('GET', '/api/v1/events?limit=500')[1])['events'] if e['kind'] == kind]
def person(name, *keys, wait=1):
    """types into the terminal of an agent, each part by itself"""
    t = Terminal(name, 0)
    for k in keys: t.type(k); time.sleep(wait)
    t.close()
def got(words, limit=60):
    """the model got just that as one text"""
    return wait(limit, lambda: words in heard) is True
def knocks(): return [h for h in heard if 'agenity-knock taskID=' in h and '<system-reminder>' not in h]
def works(name, words):
    try: person(name, words, '\r')
    except (OSError, KeyError): return False  # it has no terminal any more
    return got(words)
def begin(name, kind='claude-code'):
    c, r = D.api('POST', '/api/v1/sessions', {'name': name, 'cwd': cwd, 'team': 'crew', 'role': 'worker', 'role_id': 'full-stack-developer', 'agent': kind}); return c == 201 or f'{c} {r[:300]}'
def rename(old, new): c, r = D.api('POST', f'/api/v1/sessions/{old}/rename', {'new_name': new}); return c == 200 or f'{c} {r[:300]}'
def shows(): return [(n, a.get('live'), a.get('reason') or a.get('state')) for n, a in sorted(agents().items())]
def runs(box): return sh(ENGINE, 'inspect', '--format', '{{.State.Running}} {{.State.StartedAt}}', box) if ENGINE else ''
def signed_in(box): return not ENGINE or 'accessToken' in sh(ENGINE, 'exec', box, 'grep', '-o', 'accessToken', '/home/agent/.claude/.credentials.json')
def homes(): return sorted(d for d in os.listdir(STATE + '/agents') if os.path.isdir(f'{STATE}/agents/{d}/home')) if ENGINE else []


def before():
    """0.12.1: an agent is renamed, and a new one gets its old name"""
    D.program, D.more = 'agenity-0.12.1', {'ANTHROPIC_BASE_URL': MODEL}; D.up()
    fact('0.12.1: dev and web are started', (begin('dev', 'sovereign-shell'), begin('web')) == (True, True) and wait(120, lambda: live('dev', 'web')) and wait(60, lambda: call('dev')['status'] == 200), shows()); time.sleep(15)
    fact('0.12.1: web works', works('web', 'one for web'), heard[-2:])
    first = boxes('web'); was = runs(first[0]) if first else ''
    fact('0.12.1: it is renamed, and a new one with its old name is started', rename('web', 'front') is True, shows()); new = begin('web'); time.sleep(15); now = runs(first[0]) if first else ''
    if ENGINE == 'podman': fact('0.12.1: podman ends the renamed one for the new one', was != now, (was, now, new, shows()))
    elif ENGINE == 'docker':
        ended, answers = [b for b in events('exit') if '"web"' in b], works('web', 'is anybody there')
        fact('0.12.1: with Docker the new one ends at once, and the renamed one works on', ended and not answers and works('front', 'two for front') and was == now, (ended, answers, was, now, new, boxes()))
    else: out('0.12.1: without containers', None, (new, shows()))
    took = D.ended(); fact('0.12.1 ends, with all agents', took < 30 and not boxes(), f'{took:.1f} s, {boxes()}')


def update():
    D.program = 'agenity'; D.up(); names = sorted(agents()); back = wait(150, lambda: live(*names) and 'front' in agents())
    fact('the update: all come back', back, (names, shows())); time.sleep(20)
    if ENGINE: fact('each has a container of its own', len(boxes()) == len(names), boxes())
    for n in names:
        if n != 'dev': fact(f'the update: {n} works', works(n, f'after the update for {n}'), heard[-2:])


def rename_and_start():
    fact('api is started', begin('api') is True and wait(120, lambda: live('api')), shows()); time.sleep(15); fact('api works', works('api', 'one for api'), heard[-2:])
    first = boxes('api'); was = runs(first[0]) if first else ''; had = set(homes())
    for turn, new_name in enumerate(('back', 'last')):
        fact(f'api is now {new_name}, and a new api is started', rename('api', new_name) is True and begin('api') is True and wait(120, lambda: live('api', new_name)), shows()); time.sleep(20)
        fact(f'{new_name} works on', works(new_name, f'words for {new_name}'), heard[-2:]); fact('the new api works', works('api', f'words for the new api {turn}'), heard[-2:])
    if ENGINE:
        fact('the container of the first is the same, and runs', first and runs(first[0]) == was and was.startswith('true'), (was, runs(first[0]), boxes()))
        fact('it still has its sign-in, and so have the others', all(signed_in(b) for b in boxes() if '-api' in b), boxes())
        fact('each of the three has a home of its own', len(set(homes()) - had) == 2, homes())
    c, r = D.api('DELETE', '/api/v1/sessions/back'); fact('the first is stopped, and its container is gone', c < 300 and wait(30, lambda: 'back' not in agents() and not (first and first[0] in boxes())), (c, boxes()))
    fact('the other two work on', works('last', 'more for last') and works('api', 'more for api'), heard[-2:])
    had = homes(); c, _ = D.api('DELETE', '/api/v1/sessions/api'); wait(30, lambda: 'api' not in agents()); fact('api is stopped and started again under its name', c < 300 and begin('api') is True and wait(120, lambda: live('api')), shows()); time.sleep(20)
    fact('it works, in the home that it had', works('api', 'once more for api') and homes() == had, (had, homes()))


def waits():
    """whoever sends a message hears that it waits"""
    begin('late'); r = call('dev', 'tools/call', params={'name': 'agenity.send_to_session', 'arguments': {'name': 'late', 'body': 'early'}}); had = len(knocks())
    fact('the sender hears that a message for a starting agent waits', 'accepted and waits' in r['text'], r['text'][-400:]); fact('and it gets there', wait(120, lambda: any('from=dev' in k for k in knocks()[max(0, had - 1):])), knocks()[-1:])
    time.sleep(10); person('late', 'x'); t = time.time(); r = call('dev', 'tools/call', params={'name': 'agenity.send_to_session', 'arguments': {'name': 'late', 'body': 'late'}}); took = time.time() - t
    fact('a person has just typed: the sender does not stand', took < 8 and '"isError":true' not in r['text'].replace(' ', ''), f'{took:.1f} s, {r["text"][-300:]}'); person('late', '\x7f')


def again():
    names = sorted(agents()); took = D.ended(); fact('this version ends, with all agents', took < 30 and not boxes(), f'{took:.1f} s, {boxes()}')
    D.up(); fact('and all come back', wait(150, lambda: live(*names)), (names, shows())); time.sleep(20); fact('api and last work', works('api', 'again for api') and works('last', 'again for last'), heard[-2:])
    if ENGINE: fact('each in a container of its own', len(boxes()) == len(names), boxes())


def news():
    if os.path.isdir(STATE): os.rename(STATE, f'{STATE}-{int(time.time())}')
    write(WORK + '/main.go', 'package main\n\nfunc main() {}\n'); sh('git', 'init', '-q', WORK); write(HOME + '/.claude/.credentials.json', SIGN_IN)
    before(); update(); rename_and_start(); waits(); again(); took = D.ended(); fact('at the end no agent is left', not boxes(), f'{took:.1f} s, {boxes()}'); D.more = {}


if __name__ == '__main__': whole(news)
