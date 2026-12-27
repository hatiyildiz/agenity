"""A lead with a helper, in real containers with the real OpenCode of the agents' image. The model is made up (model.mjs).

  lead.py podman|docker  `agenity run` as a person starts it
  lead.py bare           without containers

A line RESULT for each fact; exit 1 when one is not as it must be."""
import glob
from join import *
from join import D  # the same daemon

KEY = 'made-up-model-key-7731'
HERE = os.path.dirname(os.path.abspath(__file__))


def messages(): return [(m.get('author'), m.get('body') or '') for m in json.loads(D.api('GET', '/api/v1/teams/crew/messages')[1])['messages']]
def plan(): return (agents().get('ada') or {}).get('plan') or {}


def with_the_key(name):
    """where the real key can be read from inside the container of an agent"""
    look = f"import glob\nfor p in glob.glob('/proc/[0-9]*/environ') + glob.glob('/home/**/*', recursive=True) + glob.glob('/home/**/.*/**/*', recursive=True) + glob.glob('/run/secrets/**/*', recursive=True):\n  try:\n    if b'{KEY[:12]}' + b'{KEY[12:]}' in open(p, 'rb').read(): print(p)\n  except OSError: pass"
    at = boxes(name); return sh(ENGINE, 'exec', at[0], 'python3', '-c', look) if at else 'no container'


def trial():
    os.makedirs(HOME + '/repos', exist_ok=True); said = open(HOME + '/model.txt', 'w'); model = subprocess.Popen(['node', HERE + '/model.mjs', '0'], stdout=said, stderr=said, env=os.environ | {'STANDIN_KEY': KEY})
    port = wait(20, lambda: json.loads(open(HOME + '/model.txt').readline())['port'])
    price = 'context: 200000, answer: 32000, price: {in: 1, out: 5}'
    write(HOME + '/register/lab.yaml', f'version: agenity.org/v1\nkind: provider\nid: lab\nname: Lab\naccount: lab-api\noffers: {{openai-chat: "http://127.0.0.1:{port}/v1"}}\nmodels: [{{id: worker, {price}}}, {{id: lead, {price}}}]\n')
    write(WORK + '/a.txt', 'hello\n'); sh('git', 'init', '-q', WORK); sh('git', '-C', WORK, 'add', 'a.txt'); sh('git', '-C', WORK, '-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-qm', 'one')
    if ENGINE: out('OpenCode in the image of the agents', (v := sh(ENGINE, 'run', '--rm', '--entrypoint', 'opencode', 'chepherd-agent:latest', '--version')).split('\n')[-1].strip().endswith('v2.6.7'), v)
    D.more = {'AGENITY_REGISTER_DIR': HOME + '/register'}; D.up()
    out('the person stores a key', (r := D.api('POST', '/api/v1/vault', {'provider': 'lab-api', 'label': 'lab', 'value': KEY}))[0] in (200, 201), r[0])
    t = time.time()
    c, r = D.api('POST', '/api/v1/sessions', {'name': 'ada', 'agent': 'opencode', 'team': 'crew', 'goal': 'The word done has to stand in made.txt', 'cwd': cwd, 'stat_sheet': {'model_tier': 'lab/lead'}})
    out('a lead is started with a goal', c in (200, 201), (c, r[:300]))
    wait(150, lambda: plan().get('state') == 'waits'); p = plan()
    out('it looks around and proposes a plan', p.get('state') == 'waits', f'{time.time() - t:.0f} s after its start: {p}')
    out('before the yes nobody else is there', sorted(agents()) == ['ada'], sorted(agents()))
    c, r = D.api('POST', '/api/v1/sessions/ada/plan', {'at': p['at'], 'yes': True, 'together': 1, 'usd': 2}); t = time.time(); out('the person says yes', c == 200, (c, r[:200]))
    helper = wait(90, lambda: 'helper-1' in agents() and (not ENGINE or boxes('helper-1'))); out('a helper comes, in a container of its own', bool(helper), boxes())
    if helper and ENGINE: out('the helper cannot read the key of the model', (w := with_the_key('helper-1')) in ('', 'no container'), w)
    done = wait(150, lambda: any(a == 'ada' and 'Finished' in b for a, b in messages())); out('the lead reports the end', bool(done), f'{time.time() - t:.0f} s after the yes; {messages()}')
    out('the helper wrote the file', os.path.exists(WORK + '/made.txt') and open(WORK + '/made.txt').read() == 'done\n', sorted(os.listdir(WORK)))
    wait(30, lambda: sorted(agents()) == ['ada'] and len(boxes()) <= 1); out('the helper is gone, and no second one was there', sorted(agents()) == ['ada'] and not boxes('helper-1'), (sorted(agents()), boxes()))
    a = agents()['ada']; spent, below = a.get('spent') or {}, a.get('spent_below') or {}
    out('the money of both is counted', spent.get('usd', 0) > 0 and below.get('usd', 0) > 0, (spent, below))
    if ENGINE:
        out('the lead cannot read the key of the model', (w := with_the_key('ada')) == '', w)
        out('the engine does not show the key', KEY not in sh(ENGINE, 'inspect', *boxes()))
    c, r = D.api('POST', '/api/v1/sessions/ada/money', {'usd': 0.0001}); out('less money than is used is refused', c == 400, (c, r))
    asked = [json.loads(l) for l in open(HOME + '/model.txt').read().split('\n')[1:] if l.startswith('{')]
    out('every call came with the key that only Agenity has', asked and all(q['key'] for q in asked), len(asked))
    its = [(q['tdd'], q['debugging']) for q in asked if q['model'] == 'worker' and q['tools']]
    out('the helper has both skills that the lead chose for it, in every call', bool(its) and all(a and b for a, b in its), its)
    out('the lead has none of them', not any(q['tdd'] or q['debugging'] for q in asked if q['model'] == 'lead'))
    D.ended(); D.up(); wait(90, lambda: live('ada')); a = agents().get('ada') or {}
    out('after a restart the lead is back, with its plan and what it has cost', (a.get('plan') or {}).get('state') == 'approved' and (a.get('spent') or {}).get('usd') == spent.get('usd'), (a.get('live'), a.get('plan'), a.get('spent')))
    D.ended(); model.kill()


if ENGINE and os.path.isdir(STATE): os.rename(STATE, f'{STATE}-{int(time.time())}')
whole(trial)
