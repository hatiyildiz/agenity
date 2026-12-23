"""The chart's image with less CPU: how long starts take, and whether /healthz answers within a second, as the kubelet asks it."""
import json,os,subprocess,sys,threading,time,urllib.request
C=os.environ['CPUS']; U='http://127.0.0.1:8081'
def sh(c): return subprocess.run(c,shell=True,capture_output=True,text=True,errors='replace')
sh('sudo rm -rf /tmp/vol2; mkdir -p /tmp/vol2; sudo chown 1000:1000 /tmp/vol2')
t0=time.time()
r=sh(f"docker run -d --name size --user 1000:1000 --cpus {C} --memory 2g --add-host host.containers.internal:127.0.0.1 -p 8081:8080 -v /tmp/vol2:/var/chepherd/state "
 "-e CHEPHERD_AUTH_MODE=none -e CHEPHERD_DEFAULT_MODEL=claude-opus-4-7 -e KUBERNETES_SERVICE_HOST= -e CHEPHERD_CLAUDE_CREDS_PATH=/tmp/lookup.json -e ANTHROPIC_BASE_URL=http://gateway.example -e ANTHROPIC_AUTH_TOKEN=stub "
 "img run --headless --listen 0.0.0.0:8080 --state-dir /var/chepherd/state --no-shepherd --agent claude-code")
if r.returncode: sys.exit(r.stderr)
def ask():
    t=time.time()
    try: urllib.request.urlopen(U+'/healthz',timeout=1).read(); return time.time()-t
    except Exception: return None
while ask() is None:
    if time.time()-t0>90: sys.exit('RESULT the daemon does not answer')
    time.sleep(.1)
print(f'RESULT cpus {C}: daemon answers after {time.time()-t0:.1f} s',flush=True)
sh("""docker exec size sh -c 'echo "{\\"claudeAiOauth\\":{\\"accessToken\\":\\"x\\",\\"expiresAt\\":4102444800000}}" > /tmp/lookup.json; echo "{\\"hasCompletedOnboarding\\":true,\\"bypassPermissionsModeAccepted\\":true,\\"projects\\":{\\"/home/chepherd\\":{\\"hasTrustDialogAccepted\\":true}}}" > /home/chepherd/.claude.json'""")
def usage():
    return int([l for l in sh('docker exec size cat /sys/fs/cgroup/cpu.stat').stdout.splitlines() if l.startswith('usage_usec')][0].split()[1])/1e6
def start(n):
    b=json.dumps({'Name':n,'Agent':'claude-code','Team':'t','Role':'worker'}).encode()
    urllib.request.urlopen(urllib.request.Request(U+'/api/v1/sessions',data=b,method='POST',headers={'Content-Type':'application/json'}),timeout=60).read()
def round_(tag,names):
    lat,miss,row,worst=[],0,0,0; t=time.time(); u0=usage()
    ths=[threading.Thread(target=start,args=(n,)) for n in names]; [x.start() for x in ths]
    last=(time.time(),usage()); calm=None
    while time.time()-t<150:
        d=ask()
        if d is None: miss+=1; row+=1; worst=max(worst,row)
        else: lat.append(d); row=0
        now=(time.time(),usage())
        if now[0]-last[0]>=3:
            share=(now[1]-last[1])/(now[0]-last[0]); last=now
            if share<.1 and not any(x.is_alive() for x in ths): calm=now[0]-t-3; break
        time.sleep(.5)
    lat.sort()
    print(f'RESULT cpus {C} {tag}: quiet after {calm and round(calm)} s, {usage()-u0:.1f} s of CPU, healthz slowest {max(lat):.2f} s, middle {lat[len(lat)//2]*1000:.0f} ms, {miss} of {miss+len(lat)} later than 1 s, {worst} in a row',flush=True)
PS=r"""for p in /proc/[0-9]*; do [ -r $p/stat ] && echo "$(cut -d')' -f2- $p/stat | awk '{print $12+$13}') ${p#/proc/} $(tr '\\0' ' ' < $p/cmdline | cut -c1-110)"; done"""
def procs():
    r=subprocess.run(['docker','exec','size','sh','-c',PS.replace('\\\\','\\')],capture_output=True,text=True,errors='replace').stdout
    return {l.split(' ',2)[1]:(int(l.split(' ',2)[0]),l.split(' ',2)[2]) for l in r.splitlines() if len(l.split(' ',2))==3 and l.split(' ',2)[0].isdigit()}
def spy():
    for at in (15,45,75,120):
        while time.time()-T<at: time.sleep(.5)
        a=procs(); time.sleep(5); b=procs()
        top=sorted(((v[0]-a.get(k,(0,))[0],k,v[1]) for k,v in b.items()),reverse=True)[:6]
        for d,k,c in top:
            if d>5: print(f'RESULT spy {at} s: {d/5:.0f}% pid {k} {c}',flush=True)
    print('RESULT spy files',repr(sh("docker exec size sh -c 'cd /var/chepherd/state; find sessions agents -type f | head -40; ls ~/.claude/projects 2>/dev/null'").stdout[-1500:]),flush=True)
    print('RESULT spy log',repr(sh('docker logs --tail 40 size 2>&1').stdout[-3500:]),flush=True)
round_('1 agent starts',['a1']); T=time.time(); spyer=threading.Thread(target=spy); spyer.start(); round_('3 more at once',['a2','a3','a4']); spyer.join()
live=json.loads(urllib.request.urlopen(U+'/api/v1/sessions').read()); live=live if isinstance(live,list) else live.get('sessions',[])
print('RESULT cpus',C,'agents that run:',sum(1 for a in live if a.get('live') is not False and not a.get('exited')),flush=True)
