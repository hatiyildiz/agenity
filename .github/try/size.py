"""What a workspace uses: the image run as the chart runs it, with 0, 1 and 4 Claude Code agents, idle."""
import json,subprocess,sys,time,urllib.request
def sh(c): return subprocess.run(c,shell=True,capture_output=True,text=True)
sh('sudo rm -rf /tmp/vol2; mkdir -p /tmp/vol2; sudo chown 1000:1000 /tmp/vol2')
r=sh("docker run -d --name size --user 1000:1000 --cpus 1 --memory 2g --add-host host.containers.internal:127.0.0.1 -p 8081:8080 -v /tmp/vol2:/var/chepherd/state "
 "-e CHEPHERD_AUTH_MODE=none -e CHEPHERD_DEFAULT_MODEL=claude-opus-4-7 -e KUBERNETES_SERVICE_HOST= -e CHEPHERD_CLAUDE_CREDS_PATH=/tmp/lookup.json -e ANTHROPIC_BASE_URL=http://gateway.example -e ANTHROPIC_AUTH_TOKEN=stub "
 "img run --headless --listen 0.0.0.0:8080 --state-dir /var/chepherd/state --no-shepherd --agent claude-code")
if r.returncode: sys.exit(r.stderr)
for _ in range(100):
    try: urllib.request.urlopen('http://127.0.0.1:8081/healthz',timeout=1); break
    except Exception: time.sleep(.3)
sh("""docker exec size sh -c 'echo "{\\"claudeAiOauth\\":{\\"accessToken\\":\\"x\\",\\"expiresAt\\":4102444800000}}" > /tmp/lookup.json; echo "{\\"hasCompletedOnboarding\\":true,\\"bypassPermissionsModeAccepted\\":true,\\"projects\\":{\\"/home/chepherd\\":{\\"hasTrustDialogAccepted\\":true}}}" > /home/chepherd/.claude.json'""")
def use(tag):
    time.sleep(25)
    s=sh("docker stats --no-stream --format '{{.CPUPerc}} {{.MemUsage}} pids {{.PIDs}}' size").stdout.strip()
    a=sh("docker exec size cat /sys/fs/cgroup/memory.stat").stdout
    anon=[int(l.split()[1])//2**20 for l in a.splitlines() if l.startswith('anon ')]
    print(f'RESULT size {tag}: {s}, of it processes {anon} MiB',flush=True)
def start(n):
    b=json.dumps({'Name':n,'Agent':'claude-code','Team':'t','Role':'worker'}).encode()
    urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8081/api/v1/sessions',data=b,method='POST',headers={'Content-Type':'application/json'}),timeout=20).read()
use('no agent'); start('a1'); use('1 agent')
e=sh("docker exec size sh -c 'for p in /proc/[0-9]*; do tr \"\\0\" \"\\n\" < $p/cmdline 2>/dev/null | grep -q mcp-config && tr \"\\0\" \"\\n\" < $p/environ | grep -cE \"^ANTHROPIC_(BASE_URL|AUTH_TOKEN)=\"; done'").stdout.split()
print('RESULT size gateway settings that reach the agent from the daemon (of 2):',e,flush=True)
for n in ('a2','a3','a4'): start(n)
use('4 agents'); print('RESULT size disk',sh('sudo du -sm /tmp/vol2').stdout.split()[0],'MiB on the volume; image',sh("docker image inspect img --format '{{.Size}}'").stdout.strip(),'bytes')
