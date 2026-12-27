// model.mjs <port>: a made-up model behind OpenAI's chat interface. "lead" leads as its briefing says, "worker" writes a file.
// One line for each request. Port 0 = any free one; the first line says which.
import { createServer } from 'node:http';

// MODELS: the source of the models there; with one the agents run in Pods, each with a copy of the repository.
const KEY = process.env.STANDIN_KEY, FROM = process.env.MODELS, IN = FROM ?? 'lab'; let n = 0;
const LEAD = [
  [/The word done has to stand/, (sh) => [['choices', {}], ['spawn', { name: 'too-early', agent: 'opencode', model: IN + '/worker' }], ['propose_plan', { how: 'One helper writes the file. I look at it.', agents: [{ program: 'opencode', model: IN + '/worker', does: 'writes the file', skills: ['tdd', 'debugging'] }], together: 1, usd: 1.5 }]]],
  [/I agree to the plan/, (sh) => [['spawn', { name: 'helper-1', agent: 'opencode', model: IN + '/worker', skills: ['tdd', 'debugging'] }], ['spawn', { name: 'helper-2', agent: 'opencode', model: IN + '/worker' }], ['send_to_session', { name: 'helper-1', body: 'Write the word done into made.txt' }]]],
  [/is written/, (sh) => [[sh, { command: FROM ? 'git fetch -q && git show origin/agenity/helper-1:made.txt' : 'cat made.txt', description: 'looks at it' }], ['stop_session', { name: 'helper-1' }], ['send_to_session', { name: 'operator', body: 'Finished: made.txt is there.' }]]],
];
const WORKER = (sh, from) => [[sh, { command: 'echo done > made.txt' + (FROM ? ' && git add made.txt && git commit -qm "The word done" && git push -q' : ''), description: 'writes the file' }], ['send_to_session', { name: from, body: 'made.txt is written' }]];

/** What the model says next to what it was told last. */
function next(r) {
  const at = r.messages.findLastIndex((m) => m.role === 'user' && /agenity-knock/.test(JSON.stringify(m.content))), since = r.messages.slice(at + 1).filter((m) => m.role === 'tool');
  const knock = [...JSON.stringify(r.messages[at]?.content ?? '').matchAll(/agenity-knock taskID=([\w-]+) from=([\w-]+)/g)].at(-1);
  const names = (r.tools ?? []).map((t) => t.function.name), tool = (end) => names.find((t) => t === end || t.endsWith('_' + end)), sh = tool('bash') ?? tool('shell');
  if (!knock || !names.length) return { text: 'I wait.' };
  if (!since.length) return { calls: [[tool('get_task'), { taskID: knock[1] }]] };
  const told = JSON.stringify(since[0].content);
  const way = r.model === 'worker' ? (/made\.txt/.test(told) ? WORKER(sh, knock[2]) : []) : LEAD.find(([words]) => words.test(told))?.[1](sh) ?? [];
  const step = way[since.length - 1];
  return step ? { calls: [[tool(step[0]) ?? step[0], step[1]]] } : { text: 'I end my turn.' };
}

createServer((q, a) => {
  if (q.method === 'GET') { a.writeHead(200, { 'content-type': 'application/json' }); return a.end(JSON.stringify({ object: 'list', data: [{ id: 'lead' }, { id: 'worker' }] })); }
  let b = ''; q.setEncoding('utf8'); q.on('data', (d) => b += d); q.on('end', () => {
    const r = JSON.parse(b || '{}'), key = q.headers.authorization === `Bearer ${KEY}`;
    console.log(JSON.stringify({ n: ++n, key, model: r.model, bytes: b.length, tools: (r.tools ?? []).length, tdd: b.includes('smallest failing test'), debugging: b.includes('name: debugging') }));
    if (!key || !r.messages) { a.writeHead(401, { 'content-type': 'application/json' }); return a.end('{"error":{"message":"wrong key"}}'); }
    const does = next(r), id = 'x' + n, calls = does.calls?.map(([name, v], i) => ({ index: i, id: `call_${n}_${i}`, type: 'function', function: { name, arguments: JSON.stringify(v) } })), reason = calls ? 'tool_calls' : 'stop';
    const usage = { prompt_tokens: Math.ceil(b.length / 4), completion_tokens: 20 }; usage.total_tokens = usage.prompt_tokens + 20;
    if (!r.stream) { a.writeHead(200, { 'content-type': 'application/json' }); return a.end(JSON.stringify({ id, object: 'chat.completion', created: 1, model: r.model, choices: [{ index: 0, message: { role: 'assistant', content: does.text ?? null, ...(calls ? { tool_calls: calls } : {}) }, finish_reason: reason }], usage })); }
    a.writeHead(200, { 'content-type': 'text/event-stream' });
    const send = (c) => a.write(`data: ${JSON.stringify({ id, object: 'chat.completion.chunk', created: 1, model: r.model, ...c })}\n\n`), piece = (delta, finish_reason = null) => send({ choices: [{ index: 0, delta, finish_reason }] });
    piece({ role: 'assistant', content: does.text ?? '' }); if (calls) piece({ tool_calls: calls }); piece({}, reason);
    if (r.stream_options?.include_usage) send({ choices: [], usage });
    return a.end('data: [DONE]\n\n');
  });
}).listen(+process.argv[2], process.argv[3] ?? '127.0.0.1', function said() { console.log(JSON.stringify({ port: this.address().port })); });
