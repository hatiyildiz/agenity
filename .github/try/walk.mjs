// What the person of walk.py does, in a real Chrome with a microphone that hears a sound file.
import { writeFileSync } from 'node:fs';
import { chromium, expect } from '@playwright/test';

const { page: at, token, gitea, git_token, shown } = JSON.parse(process.env.WALK);
const SPOKEN = 'Please write the word done into a new file.';
const MIC = shown + '/microphone.wav';
let bad = 0, n = 0;
const began = Date.now();
const fact = (what, ok, v = '') => { if (!ok) bad++; console.log(`RESULT browser  ${ok ? 'ok  ' : 'BAD '} ${what}: ${String(v).replace(/\s+/g, ' ').slice(0, 400)} (${Math.round((Date.now() - began) / 1000)} s)`); };
const api = async (path, body, method = body ? 'POST' : 'GET') => fetch(at + '/api/v1' + path, { method, headers: { authorization: 'Bearer ' + token, 'content-type': 'application/json' }, body: body && JSON.stringify(body) });
const soon = { timeout: 90_000 };

async function browser() {
  const b = await chromium.launch({ channel: 'chrome', args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required', `--use-file-for-fake-audio-capture=${MIC}%noloop`] });
  const page = await b.newPage({ viewport: { width: 1280, height: 860 }, locale: 'en-GB' });
  page.on('pageerror', (e) => fact('an error on the page', false, e.message));
  await page.goto(at + '/app/');
  await page.getByPlaceholder('eyJhbGc').fill(token);
  await page.getByRole('button', { name: 'Enter' }).click();
  return { b, page };
}
const look = (page, what) => page.screenshot({ path: `${shown}/${String(++n).padStart(2, '0')}-${what}.png` });
const silence = (seconds) => Buffer.alloc(seconds * 48000); // 24000 samples of two bytes
writeFileSync(MIC, Buffer.alloc(44));

let { b, page } = await browser();
try {
  // ---- the four steps
  const setup = page.getByTestId('setup');
  const part = (name) => setup.getByRole('region', { name: new RegExp('^' + name) });
  const step = (name) => setup.getByRole('button', { name: new RegExp('^' + name) });
  const next = (name = 'Next') => setup.getByRole('button', { name, exact: true }).click();
  await expect(setup).toContainText('Set up Agenity', soon);
  await look(page, 'first');
  await part('Subscriptions').getByRole('button', { name: 'Claude' }).click();
  const rows = page.getByRole('dialog', { name: /^Sign in to Claude/ }).locator('.xterm-rows');
  await expect(rows).toContainText('Paste code here if prompted >', soon);
  await look(page, 'claude-signs-in');
  const text = (await rows.locator('> div').allTextContents()).join('');
  const state = text.match(/(?:authorize\?z-|[?&]state=)([\w-]+)/)?.[1];
  fact('Claude Code itself shows its link in a window', !!state, text.slice(0, 200));
  await page.keyboard.type(`good-code#${state}`);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog', { name: /^Sign in to Claude/ })).toHaveCount(0, soon);
  await expect(step('Subscriptions')).toContainText('Claude', soon);
  fact('the window closes by itself, and the subscription is there', true, await step('Subscriptions').textContent());
  await look(page, 'subscription');
  await next();
  await part('Git accounts').getByRole('button', { name: 'Gitea' }).click();
  await part('Git accounts').getByLabel('Address of your server').fill(gitea);
  await part('Git accounts').getByLabel('Token', { exact: true }).fill(git_token);
  await look(page, 'git');
  await part('Git accounts').getByRole('button', { name: 'Save + Connect' }).click();
  await expect(step('Git accounts')).toContainText('ada', soon);
  fact('the Git account is there', true, await step('Git accounts').textContent());
  await next();
  await look(page, 'places');
  fact('the place is chosen already', await part('Where agents run').getByRole('checkbox', { name: 'This installation' }).isChecked(), await part('Where agents run').innerText());
  await next();
  fact('the voice of the browser is chosen already', await part('Voice').getByRole('radio', { name: /^Your browser's voice/ }).isChecked(), await part('Voice').first().innerText());
  await part('Voice').getByText('More voices').click();
  await part('Voice').getByRole('radio', { name: /^Private voice/ }).check();
  await look(page, 'voice-picked');
  await part('Voice').getByRole('button', { name: 'Switch it on' }).click();
  await expect(part('Voice').getByRole('button', { name: 'Switch it on' })).toHaveCount(0, soon);
  await look(page, 'voice');
  await next('Go to your lead');
  await expect(page.getByTestId('ws-start')).toBeVisible(soon);
  await look(page, 'lead');

  // ---- the voice comes, and says what the person will say
  let v;
  for (const until = Date.now() + 240_000; Date.now() < until; await new Promise((r) => setTimeout(r, 1000))) {
    v = await (await api('/speech')).json();
    if (v.speak.state !== 'starting') break;
  }
  fact('the small voice is ready', v.listen.state === 'ready' && v.speak.state === 'ready', JSON.stringify(v));
  const said = await api('/speech/say', { text: SPOKEN });
  const wav = Buffer.from(await said.arrayBuffer());
  const data = wav.indexOf('data') + 8, sound = wav.subarray(data), rate = wav.readUInt32LE(24), head = Buffer.from(wav.subarray(0, 44));
  const all = Buffer.concat([silence(2), sound, silence(240)]);
  head.write('data', 36); head.writeUInt32LE(all.length, 40); head.writeUInt32LE(all.length + 36, 4); head.writeUInt32LE(16, 16);
  writeFileSync(MIC, Buffer.concat([head, all]));
  fact('it speaks', said.status === 200 && sound.length > 40000 && rate === 24000 && wav.readUInt16LE(22) === 1 && wav.readUInt16LE(34) === 16, `${said.status}, ${sound.length} bytes, ${rate}`);

  // ---- she comes back, and speaks to the lead
  await b.close();
  ({ b, page } = await browser());
  const heard = [], read = [];
  page.on('response', async (r) => {
    if (r.url().includes('/speech/listen')) heard.push(`${r.status()} ${(await r.text().catch(() => '')).slice(0, 120)}`);
    if (r.url().includes('/speech/say')) read.push(`${r.status()} ${(r.request().postData() || '').slice(0, 120)}`);
  });
  const lead = page.getByTestId('ws-start');
  await expect(lead).toBeVisible(soon);
  fact('the four steps are not asked again', await page.getByTestId('setup').count() === 0);
  await lead.getByRole('button', { name: 'Speak instead of typing' }).click();
  const words = lead.getByRole('textbox').first();
  await expect(words).toHaveValue(/\w{3}/, { timeout: 40_000 }).catch(() => {});
  const wrote = await words.inputValue();
  fact('what she says stands in the field', /word done into a new file/i.test(wrote), `${wrote} | ${heard}`);
  await look(page, 'spoken');
  writeFileSync(MIC, Buffer.concat([head, silence(240)])); // Chrome begins the file again each time the page listens
  if (!/word done into a new file/i.test(wrote)) await words.fill(SPOKEN);
  await expect(lead.getByRole('button', { name: 'Send' })).toBeEnabled(soon);
  fact('the page says which project it will be', true, await lead.locator('.project').innerText());
  await lead.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByTestId('ws-start')).toHaveCount(0, soon).catch(async (e) => { fact('the lead starts', false, await lead.innerText()); throw e; });
  await look(page, 'started');

  // ---- the plan
  await expect(page.getByTestId('plan-line')).toBeVisible({ timeout: 180_000 });
  await look(page, 'plan-line');
  await page.getByRole('button', { name: 'Read the plan' }).click();
  const plan = page.getByRole('dialog', { name: /^The plan of/ });
  await look(page, 'plan');
  fact('the plan says who helps', /writes the file/.test(await plan.innerText()), await plan.innerText());
  await expect.poll(() => read.some((r) => r.startsWith('200') && /I made a plan/.test(r)), { timeout: 40_000 }).toBe(true).catch(() => {});
  fact('what the lead writes is read out by the small voice', read.some((r) => r.startsWith('200') && /I made a plan/.test(r)), read);
  await plan.getByRole('button', { name: 'Approve' }).click();

  // ---- the Board while the helper works
  await page.getByRole('tab', { name: 'Board' }).click();
  const card = page.getByTestId('kanban-card').filter({ hasText: 'Write the word done' });
  let where = '';
  for (const until = Date.now() + 120_000; Date.now() < until && !/progress/i.test(where); await page.waitForTimeout(1500)) {
    const again = page.getByRole('button', { name: /Reload issues|↻/ }).first();
    if (await again.isEnabled().catch(() => false)) await again.click().catch(() => {});
    where = await card.first().evaluate((e) => e.closest('.col, [class*=col]')?.parentElement?.closest('[class*=col]')?.innerText ?? e.parentElement?.parentElement?.innerText ?? '').catch(() => '');
  }
  fact('the Board has the ticket, in progress', /progress/i.test(where), where || await page.locator('main, body').first().innerText().then((t) => t.slice(0, 300)));
  await look(page, 'board');

  // ---- the end
  await page.getByRole('tab', { name: 'Talk' }).click();
  await expect(page.getByTestId('transcript-row').filter({ hasText: 'Finished. The word done stands in made.txt.' }).first()).toBeVisible({ timeout: 240_000 });
  await look(page, 'finished');
  fact('the lead says that it is finished', true);
  await expect.poll(() => read.some((r) => /Finished/.test(r)), { timeout: 40_000 }).toBe(true).catch(() => {});
  fact('and that is read out too', read.some((r) => r.startsWith('200') && /Finished/.test(r)), read);
  await page.getByRole('tab', { name: 'Changes' }).click();
  await page.waitForTimeout(3000);
  await look(page, 'changes');
} catch (e) {
  await look(page, 'failed').catch(() => {});
  fact('she cannot go on', false, `${e.message} | the page says: ${(await page.locator('body').innerText().catch(() => '')).slice(0, 900)}`);
  console.log((await page.locator('body').innerText().catch(() => '')).slice(0, 4000));
}
await b.close();
process.exit(bad ? 1 : 0);
