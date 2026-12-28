"""Two subscriptions in shifts, with the real Claude Code in real containers. All data is made up; Claude and its sign-in are the stand-ins of day.py.

  claude_shift.py podman|docker  `agenity run` as a person starts it
  claude_shift.py bare           without containers

A line RESULT for each fact; exit 1 when one is not as it must be."""
import sys
from day import *
from join import D  # the same daemon

stand_in = sys.modules['day']; MODEL = 'claude-sonnet-5-6'
PIECE = 'Write the two words into made'
NOTES = {'lead': 'The person wants two words in made.txt, and has agreed to the plan. helper-1 writes them. When it says so, look at the file and tell the person.',
         'helper': 'The first word stands in made.txt. The second one, two, is missing: put it into the next line and tell ada.'}
ON = {}      # the number of a sign-in -> the account
sizes = []   # (account, who, characters that came with a call)


def tools(b): return [t.get('name', '') for t in b.get('tools') or []]


def ways(words, who):
    """what a model does about a message: one tool after another"""
    on = ON.get(stand_in.on.n, '?')
    if 'two words have to stand' in words: return [('choices', {}), ('propose_plan', dict(how='One helper writes them. I look at it.', agents=[dict(program='claude-code', model=MODEL, does='writes the file')], together=1, usd=0))]
    if 'I agree to the plan' in words: return [('spawn', dict(name='helper-1', agent='claude-code', model=MODEL)), ('send_to_session', dict(name='helper-1', body=PIECE + '.txt'))]
    if PIECE in words: return [('Bash', dict(command='echo one > made.txt', description='writes the first word'))]
    if 'is written' in words: return [('Bash', dict(command='cat made.txt', description='looks at it')), ('send_to_session', dict(name='operator', body=f'Finished on {on}.'))]
    if m := re.search(r'QUESTION (\w+)', words): return [('send_to_session', dict(name='operator', body=f'ANSWER {m[1]} on {on}'))]
    return []


def plays(b):
    """what the model answers"""
    if not tools(b): return 'A short title'
    told = b.get('messages') or []; begins = r'-knock taskID=|nearly used up|You take over the lead of this work|Your briefing says what you go on with'
    at = max((i for i, m in enumerate(told) if m.get('role') == 'user' and re.search(begins, '\n'.join(said(m)))), default=-1)
    if at < 0: return 'Ready.'
    asked = '\n'.join(said(told[at])); got = [text_of(r) for m in told[at + 1:] for r in results(m)]
    name = lambda n: next((t for t in tools(b) if t == n or t.endswith('_' + n)), n); step = lambda way: (name(way[len(got)][0]), way[len(got)][1]) if len(got) < len(way) else 'I end my turn.'
    if 'nearly used up' in asked: return step([('hand_over', {'note': NOTES['lead' if 'becomes the lead' in asked else 'helper']})])
    if 'You take over the lead' in asked:
        if not got: sizes.append((ON.get(stand_in.on.n), 'the next lead', len(json.dumps(b))))
        if len(got) < 1: return step([('take_over', {})])
        came = re.findall(r'([0-9a-f-]{36}) \(from operator\)', got[0]); n = len(got) - 1
        if n < len(came): return name('get_task'), {'taskID': came[n]}
        way = [w for text in got[1:1 + len(came)] for w in ways(text, 'ada')]; n -= len(came)
        return (name(way[n][0]), way[n][1]) if n < len(way) else 'I lead now.'
    if 'Your briefing says what you go on with' in asked:
        return step([('Bash', dict(command='cat made.txt && echo two >> made.txt', description='writes the second word')), ('send_to_session', dict(name='ada', body='made.txt is written'))])
    knock = re.findall(r'-knock taskID=([0-9a-fA-F-]+) from=([A-Za-z0-9_-]+)\]', asked)
    if not knock: return 'I wait.'
    if len(got) < len(knock): return name('get_task'), {'taskID': knock[len(got)][0]}
    way = ways(got[len(knock) - 1], knock[-1][1]); n = len(got) - len(knock)
    return (name(way[n][0]), way[n][1]) if n < len(way) else 'I end my turn.'


def full(account): return next(((a.get('five_hours') or {}).get('used') for a in json.loads(D.api('GET', '/api/v1/claude-accounts')[1])['accounts'] if a['id'] == account), None)
def words(): return [(m['author'], m['body']) for m in json.loads(D.api('GET', '/api/v1/teams/crew/messages')[1])['messages'] or []]
def works_on(name): return (agents().get(name) or {}).get('claude_account')
def ask(mark):
    D.api('POST', '/api/v1/teams/crew/messages', {'body': f'@ada QUESTION {mark}'}); t = time.time()
    a = wait(120, lambda: next((b for _, b in words() if b.startswith(f'ANSWER {mark} ')), '')) or ''; return a.replace(f'ANSWER {mark} on ', ''), f'{time.time() - t:.0f} s'


def trial():
    stand_in.model = plays; prepare(); D.program = DAY + '/agenity'; D.up()
    if ENGINE: fact('Claude Code knows these words about the limits', True, sh(ENGINE, 'run', '--rm', '--entrypoint', 'sh', 'chepherd-agent:latest', '-c', 'claude --version; grep -aohE "anthropic-ratelimit-unified-[a-z0-9-]*" "$(readlink -f "$(command -v claude)")" | sort -u | tr "\\n" " "'))
    first = sign_in(); ON[stand_in.given] = first; second = sign_in(); ON[stand_in.given] = second
    fact('the person signs in to two subscriptions', first in accounts() and second in accounts() and first != second, (accounts(), ON))
    a_n, b_n = list(ON); stand_in.full = {a_n: .42, b_n: .03}
    c, r = D.api('POST', '/api/v1/sessions', {'name': 'ada', 'agent': 'claude-code', 'team': 'crew', 'goal': 'The two words have to stand in made.txt', 'cwd': WORK, 'claude_token_id': first, 'stat_sheet': {'model_tier': MODEL}}); fact('a lead is started on the first one', c == 201, (c, r[:300]))
    plan = lambda: (agents().get('ada') or {}).get('plan') or {}
    wait(150, lambda: plan().get('state') == 'waits'); p = plan(); fact('it proposes a plan', p.get('state') == 'waits', p)
    if p.get('state') != 'waits': silent('ada'); raise RuntimeError('no plan')
    D.api('POST', '/api/v1/sessions/ada/plan', {'at': p['at'], 'yes': True, 'together': 1, 'usd': 0})
    made = lambda: open(WORK + '/made.txt').read() if os.path.exists(WORK + '/made.txt') else ''
    fact('the helper writes the first word', wait(150, lambda: made() == 'one\n'), (made(), sorted(agents())))
    fact('Claude Code itself says how full the subscription is', wait(60, lambda: full(first) == 42), (full(first), full(second)))
    fact('at 42 per cent the lead answers on the first one', (v := ask('one'))[0] == first, v); time.sleep(12)
    fact('and nobody hands over', sorted(agents()) == ['ada', 'helper-1'] and works_on('ada') == works_on('helper-1') == first, shows())
    stand_in.full[a_n] = .96; t = time.time(); had = len(json.dumps(words())); v = ask('two'); fact('the next answer says 96 per cent', v[0] and wait(60, lambda: full(first) == 96), (v, full(first)))
    fact('the helper goes on as a new agent on the second one', wait(240, lambda: works_on('helper-1') == second), (f'{time.time() - t:.0f} s', shows(), works_on('helper-1')))
    fact('and does the rest of the piece, not all of it again', wait(120, lambda: made() == 'one\ntwo\n'), made())
    fact('then the lead changes, and keeps its name', wait(240, lambda: works_on('ada') == second), (f'{time.time() - t:.0f} s', shows(), works_on('ada')))
    fact('the person hears it once', wait(20, lambda: sum('A new lead goes on with this' in b for _, b in words()) == 1), [b for _, b in words() if 'goes on with this' in b])
    fact('the plan that the person approved holds on', plan().get('state') == 'approved', plan())
    v = ask('three'); fact('the next message is answered by the second one', v[0] == second, v)
    fact('the end of the work is told once', wait(120, lambda: sum(b.startswith('Finished on') for _, b in words()) == 1), [b for _, b in words() if b.startswith('Finished')])
    fact('what the next lead read at its start', bool(sizes), sizes)
    before = [n for n in agents() if n not in ('ada', 'helper-1')]; fact('the one before stays a while to answer it', None if len(before) != 1 else True, before) if len(before) == 1 else out('the one before', None, before)
    D.ended(); D.up(); fact('after a restart both are back on the second one', wait(150, lambda: live('ada', 'helper-1')) and works_on('ada') == works_on('helper-1') == second, (shows(), works_on('ada'), works_on('helper-1')))
    v = ask('four'); fact('and the lead answers', v[0] == second, v); D.ended()


if __name__ == '__main__': whole(trial)
