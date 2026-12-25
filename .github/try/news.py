"""What is new after version 0.12.0, with real containers and the real Claude Code. All data is made up; the model is a stand-in in this script.

  news.py podman|docker  the program agenity-0.12.0 runs with a team first, then `agenity run` of this branch takes over
  news.py bare           without containers

The first part runs on 0.12.0 and shows there what is wrong. A line RESULT for each fact; exit 1 when one is not as it must be."""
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
def person(*keys, wait=1):
    """types into the terminal of lea, each part by itself"""
    t = Terminal('lea', 0)
    for k in keys: t.type(k); time.sleep(wait)
    t.close()
def got(words, limit=40):
    """the model got just that as one text"""
    return wait(limit, lambda: words in heard) is True
def knocks(): return [h for h in heard if 'agenity-knock taskID=' in h and '<system-reminder>' not in h]
def write_to_lea(body): return tool('dev', 'send_to_session', name='lea', body=body)
def one_more(had, limit): return (wait(limit, lambda: len(knocks()) > had) and knocks()[had:]) or []
def alone(texts): return len(texts) == 1 and texts[0].startswith('[agenity-knock') and '\n' not in texts[0]


def before():
    """0.12.0 with a lead that runs Claude Code, and a shell"""
    D.program, D.more = 'agenity-0.12.0', {'ANTHROPIC_BASE_URL': MODEL}; D.up()
    for name, role, kind in ('lea', 'tech-lead', 'claude-code'), ('dev', 'full-stack-developer', 'sovereign-shell'):
        c, r = D.api('POST', '/api/v1/sessions', {'name': name, 'cwd': cwd, 'team': 'crew', 'role': 'worker', 'role_id': role, 'agent': kind}); fact(f'0.12.0: {name} is started', c == 201, c if c == 201 else r)
    if not wait(120, lambda: live('lea', 'dev')) or not wait(60, lambda: call('dev')['status'] == 200): raise RuntimeError('not all run')
    s = write_to_lea('good morning'); first = one_more(0, 90); fact('0.12.0: a message reaches Claude Code, and the model hears of it', s == 'yes' and alone(first), (s, first))
    had = len(knocks()); person('please look at '); s = write_to_lea('now'); mixed = one_more(had, 40)
    fact('0.12.0: a message goes with half a line of a person', s == 'yes' and any('please look at' in m for m in mixed), (s, mixed))
    took = D.ended(); fact('0.12.0 ends, with all agents', took < 30 and not boxes(), f'{took:.1f} s, {boxes()}')


def update():
    """this version takes over"""
    D.program = 'agenity'; D.up(); back = wait(150, lambda: live('lea', 'dev')) and wait(60, lambda: call('dev')['status'] == 200)
    fact('the update: both agents come back', back, [(n, a.get('live'), a.get('reason') or a.get('state')) for n, a in agents().items()]); wait(30, lambda: False)
    had = len(knocks()); s = write_to_lea('after the update'); n = one_more(had, 60); fact('the update: a message reaches Claude Code', s == 'yes' and alone(n), (s, n))


def half_a_line():
    for what, half, rest, whole in ('half a line', 'please read ', 'it', 'please read it'), ('two lines', 'one\x1b\rtwo', ' three', 'one\ntwo three'), ('a line for a shell', '!echo made', '-up', ''):
        had = len(knocks()); person(half); s = write_to_lea('beside ' + what); n = one_more(had, 60)
        fact(f'a message beside {what}: the model gets it alone', s == 'yes' and alone(n), (s, n)); time.sleep(3)
        person(rest, '\r')
        if whole: fact(f'and {what} stands there again, and goes on', got(whole), heard[-3:])
        else: fact('and what is for the shell runs there, with its end', wait(40, lambda: any('<bash-input>echo made-up</bash-input>' in h or 'echo made-up' in h for h in heard)) or shell_ran(), heard[-3:])
        time.sleep(3)


def shell_ran():
    """the model hears of a command with the next words of the person"""
    person('and now', '\r'); return wait(40, lambda: any('echo made-up' in h for h in heard))


def question():
    had = len(knocks()); person('ask me', '\r', wait=2); time.sleep(5); n = len(answers); s = write_to_lea('beside a question'); time.sleep(70)
    fact('a message waits while Claude Code asks the person something, and is not the answer', s == 'yes' and len(knocks()) == had and len(answers) == n, (s, knocks()[had:], answers[n:]))
    fact('an event says that it waits', any('"lea" waits' in b for b in events('message_waits')), events('message_waits'))
    person('\r', wait=2); m = one_more(had, 60); fact('the person answers: the question gets that, and then comes the message', any('Red' in a for a in answers[n:]) and alone(m), (answers[n:][:1], m))
    # Agenity ends while one waits
    person('ask me', '\r', wait=2); time.sleep(5); s = write_to_lea('beside the last question'); time.sleep(5); took = D.ended()
    fact('Agenity ends in time while a message waits, with all agents', took < 14 and not boxes(), f'{took:.1f} s, {boxes()}')
    D.up(); fact('and they come back', wait(150, lambda: live('lea', 'dev')))


def news():
    if os.path.isdir(STATE): os.rename(STATE, f'{STATE}-{int(time.time())}')
    write(WORK + '/main.go', 'package main\n\nfunc main() {}\n'); sh('git', 'init', '-q', WORK); write(HOME + '/.claude/.credentials.json', SIGN_IN)
    before(); update(); half_a_line(); question(); took = D.ended(); fact('at the end no agent is left', not boxes(), f'{took:.1f} s, {boxes()}'); D.more = {}


if __name__ == '__main__': whole(news)
