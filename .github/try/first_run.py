"""A machine where nobody used claude-code, an account in Agenity, agents in podman containers: what does claude-code ask, and does the model hear the agent?"""
import os, sys
sys.argv = ['first_run.py', 'podman']
src = open(os.path.dirname(os.path.abspath(__file__)) + '/come_back.py').read()
exec(src[:src.index('def they_come_back')])
os.makedirs(TOP, exist_ok=True)
srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), Model); srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start()
assert not os.path.exists(os.path.expanduser('~/.claude.json')), 'this machine has settings of claude-code'
D = Machine(); D.run(); up(); t = time.time(); start('ann'); start('bob'); seen = {}
while time.time() - t < 45:
    for n in ('ann', 'bob'):
        s = screen(n)[-330:]
        if seen.get(n) != s: seen[n] = s; print(f'{time.time() - t:5.1f} s {n} {show(agents().get(n))}: {s}', flush=True)
for n in ('ann', 'bob'):
    try: r = types(n, f'the word is walnut', 40)
    except Exception as e: r = None; print(n, type(e).__name__, e)
    out('the model hears ' + n, bool(r), show(agents().get(n)) if r else screen(n))
print('\n'.join(l[:300] for l in D.log().split('\n') if 'auto-dismiss' in l or 'come-back' in l or 'exit' in l or 'onboarding' in l or 'settings in' in l))
for n in ('ann', 'bob'): print(n, sh('sudo', 'cat', f'{D.vol}/state/agents/{n}/home/.claude.json', must=False)[:900])
D.remove(); print('BAD:', bad or 'nothing'); sys.exit(bool(bad))
