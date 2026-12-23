"""Runs the image as the bp-agenity chart does (uid 1000, volume, arguments, environment) and uses it."""
import json,os,re,subprocess,sys,time,urllib.request
name=sys.argv[1]
def sh(c,**k): return subprocess.run(c,shell=True,capture_output=True,text=True,**k)
def out(k,v): print(f'RESULT {name:6} {k}: {v}',flush=True)
sh('sudo rm -rf /tmp/vol; mkdir -p /tmp/vol; sudo chown 1000:1000 /tmp/vol')
RUN=('docker run -d --name work --user 1000:1000 --add-host host.containers.internal:127.0.0.1 -p 8080:8080 -v /tmp/vol:/var/chepherd/state '
 '-e CHEPHERD_AUTH_MODE=none -e CHEPHERD_DEFAULT_MODEL=claude-opus-4-7 -e KUBERNETES_SERVICE_HOST= -e CHEPHERD_CLAUDE_CREDS_PATH=/tmp/lookup.json '
 """-e CHEPHERD_EXTRA_MCP_JSON='{"mcpServers":{"openova":{"command":"/usr/local/bin/openova-mcp","args":[],"env":{}}}}' """
 'img run --headless --listen 0.0.0.0:8080 --state-dir /var/chepherd/state --no-shepherd --agent claude-code')
def start():
    r=sh(RUN)
    if r.returncode: print(r.stderr); sys.exit(1)
    for _ in range(100):
        try: urllib.request.urlopen('http://127.0.0.1:8080/healthz',timeout=1); break
        except Exception: time.sleep(.3)
    else: print(sh('docker logs work').stdout[-3000:]); sys.exit('did not start')
    sh("""docker exec work sh -c 'echo "{\\"claudeAiOauth\\":{\\"accessToken\\":\\"x\\",\\"expiresAt\\":4102444800000}}" > /tmp/lookup.json'""")
def api(m,p,b=None):
    r=urllib.request.Request('http://127.0.0.1:8080'+p,data=json.dumps(b).encode() if b else None,method=m,headers={'Content-Type':'application/json'})
    return json.load(urllib.request.urlopen(r,timeout=10))
stub=r'''
import http.server,json
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(s):
        b=json.loads(s.rfile.read(int(s.headers.get('content-length',0))) or '{}')
        if b.get('tools'): open('/tmp/tools','w').write(json.dumps([t['name'] for t in b['tools']]))
        s.send_response(400); s.end_headers(); s.wfile.write(b'{"type":"error","error":{"type":"invalid_request_error","message":"stub"}}')
    do_GET=do_POST
    def log_message(s,*a): pass
http.server.HTTPServer(('127.0.0.1',9999),H).serve_forever()'''
cfg='{}'
def version():
    global cfg
    out('version',sh('docker exec work chepherd version').stdout.split('\n')[0])
def page():
    global cfg
    page=sh('docker exec work cat /app/web/dist/app/index.html').stdout
    out('dashboard',('workspaces' if re.search(r'_astro/Dashboardws\.',page) else 'OLD')+', title '+re.search('<title>(.*?)</title>',page).group(1))
def answers():
    global cfg
    out('dashboard answers',urllib.request.urlopen('http://127.0.0.1:8080/app/',timeout=5).status)
def agent():
    global cfg
    api('POST','/api/v1/vault',{'provider':'groq-api','label':'proof','env_var':'X','value':'not-a-real-key'})
    api('POST','/api/v1/sessions',{'Name':'w1','Agent':'claude-code','Team':'t1','Role':'worker'}); time.sleep(4)
    cfg=sh('docker exec work cat /var/chepherd/state/sessions/w1/.mcp.json').stdout or sh("docker exec work sh -c 'find /var/chepherd/state/sessions -name .mcp.json | head -1 | xargs cat'").stdout
    out('tool servers in the agent\'s file',sorted(json.loads(cfg)['mcpServers']))
    s=[x for x in (api('GET','/api/v1/sessions') or []) if isinstance(x,dict)]
    out('claude agent running after 4 s',[{k:x.get(k) for k in ('name','exited','live','agent_slug') if k in x} for x in s])
def claude_code():
    global cfg
    # the real Claude Code of the image with the file the daemon wrote for its agent; a stub answers as the model and records the tools offered
    open('/tmp/stub.py','w').write(stub); open('/tmp/m.json','w').write(cfg); sh('docker cp /tmp/stub.py work:/tmp/stub.py; docker cp /tmp/m.json work:/tmp/m.json; docker exec -d work python3 /tmp/stub.py'); time.sleep(1)
    r=sh("docker exec -e ANTHROPIC_BASE_URL=http://127.0.0.1:9999 -e ANTHROPIC_API_KEY=stub -e ENABLE_TOOL_SEARCH=false -e HOME=/tmp -w /tmp work timeout 60 claude -p hello --mcp-config /tmp/m.json --output-format stream-json --verbose --dangerously-skip-permissions --debug-file /tmp/dbg")
    init=next((json.loads(l) for l in r.stdout.splitlines() if '"subtype":"init"' in l),{})
    out('Claude Code sees the servers as',{x['name']:x['status'] for x in init.get('mcp_servers',[])} or r.stderr[-300:])
    t=sh('docker exec work cat /tmp/tools').stdout; t=json.loads(t) if t else []
    out('runtime tools offered to the model',sum('chepherd' in x for x in t))
    print(sh("docker exec work sh -c 'grep -iE \"chepherd|openova\" /tmp/dbg | grep -iE \"drop|error|fail|connect|closed|invalid\" | cut -c1-260 | head -12'").stdout)
def restart():
    global cfg
    sh('docker rm -f work'); start()
    out('key after the container is replaced','kept' if 'proof' in json.dumps(api('GET','/api/v1/vault')) else 'LOST')
start(); bad=0
for f in (version,page,answers,agent,claude_code,restart):
    try: f()
    except Exception as e: bad=1; print(f'RESULT {name:6} {f.__name__} could not be checked: {type(e).__name__}: {str(e)[:300]}',flush=True)
sys.exit(bad)
