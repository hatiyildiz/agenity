"""How Claude Code comes back after it was killed: each case has its own home, all run side by side against a stand-in model."""
import fcntl, glob, http.server, json, os, pty, re, select, signal, struct, subprocess, sys, termios, threading, time, uuid

ROOT = os.path.abspath('r'); KEY = 'stub-key-0123456789abcdefghij'; PORT = 9991
seen, lock = {}, threading.Lock()
out = lambda k, v: print(f'RESULT {sys.argv[1]:8} {k}: {v}', flush=True)


class Model(http.server.BaseHTTPRequestHandler):
    def do_POST(s):
        case = s.path.split('/')[1]
        b = json.loads(s.rfile.read(int(s.headers.get('content-length', 0))) or '{}')
        text = json.dumps(b.get('messages', []))
        if b.get('tools') and 'count_tokens' not in s.path:
            with lock: seen.setdefault(case, []).append({'text': text, 'model': b.get('model'), 'system': json.dumps(b.get('system', ''))})
            if 'slow-answer' in text and 'after-the-kill' not in text: time.sleep(40)
        size = 150000 if case.startswith('old') else 10
        ev = [('message_start', {'type': 'message_start', 'message': {'id': 'msg_' + uuid.uuid4().hex, 'type': 'message', 'role': 'assistant', 'model': b.get('model'), 'content': [], 'stop_reason': None, 'stop_sequence': None, 'usage': {'input_tokens': size, 'output_tokens': 1}}}),
              ('content_block_start', {'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}}),
              ('content_block_delta', {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': 'done'}}),
              ('content_block_stop', {'type': 'content_block_stop', 'index': 0}),
              ('message_delta', {'type': 'message_delta', 'delta': {'stop_reason': 'end_turn', 'stop_sequence': None}, 'usage': {'output_tokens': 1}}), ('message_stop', {'type': 'message_stop'})]
        o = ''.join(f'event: {a}\ndata: {json.dumps(d)}\n\n' for a, d in ev).encode()
        try: s.send_response(200); s.send_header('content-type', 'text/event-stream'); s.send_header('content-length', str(len(o))); s.end_headers(); s.wfile.write(o)
        except OSError: pass
    def do_GET(s): s.send_response(200); s.send_header('content-length', '2'); s.end_headers(); s.wfile.write(b'{}')
    def log_message(s, *a): pass


def claude(case, args, steps, last, folder='my-app', env=None, sig=signal.SIGKILL):
    """types the steps (second, bytes), ends it with sig after `last` seconds; gives (exit code or None, seconds, screen)"""
    home, cwd = f'{ROOT}/{case}', f'{ROOT}/{case}/{folder}'
    if not os.path.isdir(cwd):
        os.makedirs(cwd); subprocess.run(['git', 'init', '-q', cwd])
        json.dump({'hasCompletedOnboarding': True, 'bypassPermissionsModeAccepted': True, 'autoPermissionsNotificationCount': 99, 'theme': 'dark', 'customApiKeyResponses': {'approved': [KEY[-20:]], 'rejected': []},
                   'projects': {cwd: {'hasTrustDialogAccepted': True, 'hasCompletedProjectOnboarding': True}}}, open(home + '/.claude.json', 'w'))
    e = {**os.environ, 'HOME': home, 'TERM': 'xterm-256color', 'ANTHROPIC_API_KEY': KEY, 'ANTHROPIC_BASE_URL': f'http://127.0.0.1:{PORT}/{case}', 'DISABLE_AUTOUPDATER': '1', **(env or {})}
    for k in ('CI', 'GITHUB_ACTIONS'): e.pop(k, None)
    m, sl = pty.openpty(); fcntl.ioctl(sl, termios.TIOCSWINSZ, struct.pack('HHHH', 50, 160, 0, 0))
    p = subprocess.Popen(['claude', '--dangerously-skip-permissions', '--model', 'claude-opus-4-7', '--append-system-prompt', 'briefing-of-the-agent', *args], stdin=sl, stdout=sl, stderr=sl, cwd=cwd, env=e, start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
    os.close(sl); t, buf, steps, sent = time.time(), b'', list(steps), False
    while True:
        now = time.time() - t
        if steps and now > steps[0][0]:
            try: os.write(m, steps.pop(0)[1])
            except OSError: steps = []
        if select.select([m], [], [], .1)[0]:
            try: buf += os.read(m, 65536)
            except OSError: break
        if now > last and not sent: sent = True; os.killpg(p.pid, sig)
        if now > last + 15: os.killpg(p.pid, signal.SIGKILL); break
        if p.poll() is not None and now > .5 and not select.select([m], [], [], .3)[0]: break
    p.wait(); os.close(m)
    return p.returncode, round(time.time() - t, 1), ' '.join(re.sub(r'\x1b\[[0-9;?<>=]*[a-zA-Z]|\x1b\][^\x07]*\x07|\x1b.', ' ', buf.decode(errors='replace')).split())


say = lambda t, s: [(t, s.encode()), (t + 1, b'\r')]
files = lambda c: sorted(os.path.basename(f)[:8] + '.. ' + str(os.path.getsize(f)) for f in glob.glob(f'{ROOT}/{c}/.claude/projects/*/*.jsonl'))
def got(case, *words):
    s = seen.get(case) or [{'text': '', 'model': None, 'system': ''}]
    return ', '.join(f'{w}={"yes" if w in s[-1]["text"] else "NO"}' for w in words) + f'; model {s[-1]["model"]}; briefing {"yes" if "briefing-of-the-agent" in s[-1]["system"] else "NO"}; requests {len(s)}'
T = 9   # seconds until the terminal takes input


def killed():
    u = str(uuid.uuid4()); claude('killed', ['--session-id', u], say(T, 'the word is blue-lantern'), T + 7); a = files('killed')
    r = claude('killed', ['--resume', u], say(T, 'after-the-kill'), T + 7)
    out('1 killed, then --resume', got('killed', 'blue-lantern', 'after-the-kill') + f'; transcripts before {a} after {files("killed")}')
    if 'after-the-kill' not in (seen.get('killed') or [{'text': ''}])[-1]['text']: out('1 screen', r[2][-500:])
def terminated():
    u = str(uuid.uuid4()); r = claude('term', ['--session-id', u], say(T, 'the word is red-kite'), T + 7, sig=signal.SIGTERM)
    claude('term', ['--resume', u], say(T, 'after-the-kill'), T + 7); out('2 SIGTERM, then --resume', f'exit {r[0]} after {round(r[1] - T - 7, 1)} s; ' + got('term', 'red-kite', 'after-the-kill'))
def silent():
    u = str(uuid.uuid4()); claude('silent', ['--session-id', u], [], T + 2); a = files('silent')
    r = claude('silent', ['--resume', u], [], T + 2); s = claude('silent', ['--session-id', u], say(T, 'first-word'), T + 6)
    out('3 killed before any message', f'transcripts {a}; --resume: exit {r[0]} after {r[1]} s, "{r[2][-160:]}"; --session-id again: exit {s[0]}, ' + got('silent', 'first-word'))
def unknown():
    r = claude('unknown', ['--resume', str(uuid.uuid4())], [], T + 2); out('4 --resume of an unknown id', f'exit {r[0]} after {r[1]} s: {r[2][-200:]}')
def twice():
    u = str(uuid.uuid4()); claude('twice', ['--session-id', u], say(T, 'hello'), T + 6); r = claude('twice', ['--session-id', u], [], T + 2)
    out('5 --session-id of an existing conversation', f'exit {r[0]} after {r[1]} s: {r[2][-200:]}')
def shared():
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    claude('shared', ['--session-id', a], say(T, 'the word is green-apple'), T + 6); claude('shared', ['--session-id', b], say(T, 'the word is white-stone'), T + 6)
    claude('shared', ['--resume', a], say(T, 'after-the-kill'), T + 6); out('6 two conversations in one folder, the older one resumed', got('shared', 'green-apple', 'after-the-kill', 'white-stone') + ' (the last word must be NO)')
def middle():
    u = str(uuid.uuid4()); claude('middle', ['--session-id', u], say(T, 'please give a slow-answer'), T + 6); n = len(seen.get('middle', []))
    r = claude('middle', ['--resume', u], say(T, 'after-the-kill'), T + 7); out('7 killed in the middle of an answer', got('middle', 'slow-answer', 'after-the-kill') + f'; requests before the kill {n}, screen {r[2][-120:]!r}')
def old(name, env):
    u = str(uuid.uuid4()); claude(name, ['--session-id', u], say(T, 'the word is old-river'), T + 6, env=env)
    for f in glob.glob(f'{ROOT}/{name}/.claude/projects/*/{u}.jsonl'):
        s = open(f).read(); back = lambda m: time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(time.time() - 7200)) + m.group(1); s = re.sub(r'20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+Z)', back, s); open(f, 'w').write(s); os.utime(f, (time.time() - 7200,) * 2)
    r = claude(name, ['--resume', u], say(T, 'after-the-kill'), T + 7, env=env); out(f'8 two hours old and 150,000 tokens, {"limit raised" if env else "as it is"}', got(name, 'old-river', 'after-the-kill') + f'; menu {"YES" if re.search("from summary", r[2], re.I) else "no"}')
def leave():
    u = str(uuid.uuid4()); r = claude('leave', ['--session-id', u], say(T, 'hello') + say(T + 4, '/exit'), T + 14); out('9 /exit', f'exit {r[0]} after {r[1]} s')


srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), Model); srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start()
cases = [killed, terminated, silent, unknown, twice, shared, middle, lambda: old('old', None), lambda: old('oldraised', {'CLAUDE_CODE_RESUME_THRESHOLD_MINUTES': '5000000'}), leave]
def safe(f):
    try: f()
    except Exception as e: out('a case could not be checked', f'{type(e).__name__}: {e}')
def lane(fs): [safe(f) for f in fs]
ts = [threading.Thread(target=lane, args=(cases[i::4],)) for i in range(4)]; [t.start() for t in ts]; [t.join() for t in ts]
