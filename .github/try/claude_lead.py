"""A lead with a helper, both in the real Claude Code. All data is made up; Claude and its sign-in are the stand-ins of day.py.

  claude_lead.py podman|docker  `agenity run` as a person starts it
  claude_lead.py bare           without containers, as in one Pod

A line RESULT for each fact; exit 1 when one is not as it must be."""
import sys
from day import *
from join import D  # the same daemon

stand_in = sys.modules['day']  # its own names; day itself is a function there
MODEL = 'claude-sonnet-5-6'
WAYS = [
    (r'The word done has to stand', lambda _: [('choices', {}), ('spawn', dict(name='too-early', agent='claude-code', model=MODEL)),
                               ('propose_plan', dict(how='One helper writes the file. I look at it.', agents=[dict(program='claude-code', model=MODEL, does='writes the file', skills=['tdd'])], together=1, usd=1.5))]),
    (r'I agree to the plan', lambda _: [('spawn', dict(name='helper-1', agent='claude-code', model=MODEL, skills=['tdd'])), ('spawn', dict(name='helper-2', agent='claude-code', model=MODEL)),
                                        ('send_to_session', dict(name='helper-1', body='Write the word done into made.txt'))]),
    (r'Write the word done into made', lambda who: [('Bash', dict(command='echo done > made.txt', description='writes the file')), ('send_to_session', dict(name=who, body='made.txt is written'))]),
    (r'is written', lambda _: [('Bash', dict(command='cat made.txt', description='looks at it')), ('stop_session', dict(name='helper-1')), ('send_to_session', dict(name='operator', body='Finished: made.txt is there.'))]),
]
said_no = []  # what Agenity refused
skilled = []  # for each call of the helper: does it know the skill that the lead chose


def leads(b):
    """what the model answers: it does what the last message asks, one tool after another"""
    told, tools = b.get('messages') or [], [t.get('name', '') for t in b.get('tools') or []]
    if not tools: return 'A short title'
    at = max((i for i, m in enumerate(told) if m.get('role') == 'user' and re.search(r'-knock taskID=', '\n'.join(said(m)))), default=-1)
    if at < 0: return 'Ready.'
    knock = re.findall(r'-knock taskID=([0-9a-fA-F-]+) from=([A-Za-z0-9_-]+)\]', '\n'.join(said(told[at]))); got = [text_of(r) for m in told[at + 1:] for r in results(m)]
    said_no.extend(g for g in got if 'plan' in g and ('approve' in g or 'at the same time' in g) and g not in said_no)
    if not knock: return 'I wait.'
    name = lambda n: next((t for t in tools if t == n or t.endswith('_' + n)), n)
    if len(got) < len(knock): return name('get_task'), {'taskID': knock[len(got)][0]}
    if 'Write the word done into made' in got[len(knock) - 1]: skilled.append('Red-green-refactor' in json.dumps(b))
    way = next((w(knock[-1][1]) for words, w in WAYS if re.search(words, got[len(knock) - 1])), []); n = len(got) - len(knock)
    return (name(way[n][0]), way[n][1]) if n < len(way) else 'I end my turn.'


def plan(): return (agents().get('ada') or {}).get('plan') or {}
def words(): return [(a, b) for _, a, b in talk()]


def trial():
    stand_in.model = leads; prepare(); D.program = DAY + '/agenity'; D.up(); account = sign_in(); fact('the person signs in to Claude', account in accounts(), (account, accounts()))
    if account not in accounts():
        stand_in.given = max(stand_in.given, 1); write(HOME + '/.claude/.credentials.json', json.dumps({'claudeAiOauth': {'accessToken': f'{OAT}{stand_in.given}', 'refreshToken': f'{ORT}{stand_in.given}', 'expiresAt': 4102444800000, 'scopes': ['user:inference'], 'subscriptionType': 'max'}}))
    t = time.time(); c, r = D.api('POST', '/api/v1/sessions', {'name': 'ada', 'agent': 'claude-code', 'team': 'crew', 'goal': 'The word done has to stand in made.txt', 'cwd': WORK, 'stat_sheet': {'model_tier': MODEL}}); fact('a lead is started with a goal', c == 201, (c, r[:300]))
    wait(150, lambda: plan().get('state') == 'waits'); p = plan(); fact('it looks around and proposes a plan', p.get('state') == 'waits', f'{time.time() - t:.0f} s after its start: {p}')
    if p.get('state') != 'waits': silent('ada'); raise RuntimeError('no plan')
    fact('the plan says that nobody counts what Claude Code uses, and names no sum', p.get('uncounted') == ['Claude Code'] and 'usd' not in p, p)
    fact('before the yes nobody else is there', sorted(agents()) == ['ada'], (sorted(agents()), said_no[:1]))
    c, r = D.api('POST', '/api/v1/sessions/ada/plan', {'at': p['at'], 'yes': True, 'together': 1, 'usd': 0}); t = time.time(); fact('the person says yes', c == 200, (c, r[:200]))
    helper = wait(90, lambda: 'helper-1' in agents() and (not ENGINE or boxes('helper-1'))); fact('a helper comes', helper, (sorted(agents()), boxes()))
    done = wait(240, lambda: any(a == 'ada' and 'Finished' in b for a, b in words())); fact('the lead reports the end', done, f'{time.time() - t:.0f} s after the yes; {words()}')
    if not done: silent('ada'); 'helper-1' in agents() and silent('helper-1')
    fact('the helper wrote the file', os.path.exists(WORK + '/made.txt') and open(WORK + '/made.txt').read() == 'done\n', sorted(os.listdir(WORK)))
    fact('the helper knows the skill that the lead chose for it', bool(skilled) and all(skilled), skilled)
    fact('the helper is gone, and no second one was there', wait(30, lambda: sorted(agents()) == ['ada'] and not boxes('helper-1')), (sorted(agents()), boxes(), said_no))
    D.ended(); D.up(); back = wait(120, lambda: live('ada')); fact('after a restart the lead is back with its plan', back and plan().get('state') == 'approved', (shows(), plan())); D.ended()


if __name__ == '__main__': whole(trial)
