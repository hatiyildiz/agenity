"""Does Claude Code resolve ${NAME} in a file given with --mcp-config, in headers and in env, and for which names?"""
import http.server, json, os, subprocess, sys, threading, uuid
ROOT = os.path.abspath('m'); KEY = 'stub-key-0123456789abcdefghij'; seen = {}
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers.get('content-length', 0))) or '{}')
        if s.path.startswith('/mcp/'):
            seen.setdefault(s.path[5:], s.headers.get('Authorization'))
            if 'id' not in b: s.send_response(202); s.send_header('content-length', '0'); s.end_headers(); return
            r = {'protocolVersion': b.get('params', {}).get('protocolVersion', '2025-03-26'), 'capabilities': {'tools': {}}, 'serverInfo': {'name': 'x', 'version': '1'}} if b.get('method') == 'initialize' else {'tools': []}
            o, t = json.dumps({'jsonrpc': '2.0', 'id': b['id'], 'result': r}).encode(), 'application/json'
        else:
            ev = [('message_start', {'type': 'message_start', 'message': {'id': 'msg_' + uuid.uuid4().hex, 'type': 'message', 'role': 'assistant', 'model': b.get('model'), 'content': [], 'stop_reason': None, 'stop_sequence': None, 'usage': {'input_tokens': 1, 'output_tokens': 1}}}),
                  ('content_block_start', {'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}}), ('content_block_delta', {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': 'done'}}),
                  ('content_block_stop', {'type': 'content_block_stop', 'index': 0}), ('message_delta', {'type': 'message_delta', 'delta': {'stop_reason': 'end_turn', 'stop_sequence': None}, 'usage': {'output_tokens': 1}}), ('message_stop', {'type': 'message_stop'})]
            o, t = ''.join(f'event: {a}\ndata: {json.dumps(d)}\n\n' for a, d in ev).encode(), 'text/event-stream'
        s.send_response(200); s.send_header('content-type', t); s.send_header('content-length', str(len(o))); s.end_headers(); s.wfile.write(o)
    def do_GET(s): s.send_response(405); s.send_header('content-length', '0'); s.end_headers()
    def log_message(s, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 9992), H); srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start()
os.makedirs(ROOT + '/w')
names = ['CHEPHERD_TOKEN', 'AGENITY_AGENT_KEY', 'AGENITY_AGENT_ID']
servers = {f'h{i}': {'type': 'http', 'url': f'http://127.0.0.1:9992/mcp/{n}', 'headers': {'Authorization': 'Bearer ${%s}' % n}} for i, n in enumerate(names)}
probe = "import os,sys; open(sys.argv[1],'w').write(repr({k: os.environ.get(k) for k in ('A','B')}))"
servers['stdio'] = {'command': 'python3', 'args': ['-c', probe, ROOT + '/stdio'], 'env': {'A': '${CHEPHERD_TOKEN}', 'B': '${AGENITY_AGENT_ID}'}}
json.dump({'mcpServers': servers}, open(ROOT + '/m.json', 'w'))
json.dump({'hasCompletedOnboarding': True, 'bypassPermissionsModeAccepted': True, 'customApiKeyResponses': {'approved': [KEY[-20:]], 'rejected': []}, 'projects': {ROOT + '/w': {'hasTrustDialogAccepted': True}}}, open(ROOT + '/.claude.json', 'w'))
e = {**os.environ, 'HOME': ROOT, 'ANTHROPIC_API_KEY': KEY, 'ANTHROPIC_BASE_URL': 'http://127.0.0.1:9992', 'DISABLE_AUTOUPDATER': '1', **{n: 'value-of-' + n for n in names}}
r = subprocess.run(['claude', '-p', 'hello', '--mcp-config', ROOT + '/m.json', '--dangerously-skip-permissions'], cwd=ROOT + '/w', env=e, capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL)
print(f'RESULT {sys.argv[1]:8} mcpref exit {r.returncode}, answer {r.stdout.strip()[:80]!r} {r.stderr.strip()[:300]}')
def verdict(n):
    v = seen.get(n)
    if v is None: return 'no call or no header'
    v = v.replace('Bearer', '').strip()
    return 'resolved' if v == 'value-of-' + n else 'sent as written' if n in v and '$' in v else 'empty' if not v else 'something else, %d characters' % len(v)
for n in names: print(f'RESULT {sys.argv[1]:8} mcpref name {n} in a header: {verdict(n)}')
print(f'RESULT {sys.argv[1]:8} mcpref stdio env: {open(ROOT + "/stdio").read() if os.path.exists(ROOT + "/stdio") else "not started"}')
