"""The program of the archive, as somebody has it who installed it: an empty folder, no web part, no option."""
import os, re, signal, subprocess, sys, tarfile, tempfile, time, urllib.error, urllib.request
archive = sys.argv[1]; bad = []
def say(ok, what): print('RESULT', sys.platform, os.uname().machine, 'ok ' if ok else 'BAD', what); ok or bad.append(what)
home = tempfile.mkdtemp(); os.chdir(home); tarfile.open(archive).extractall('p')
print('RESULT in the archive:', sorted(os.listdir('p')), os.path.getsize('p/chepherd') // 1000, 'KB')
env = {**os.environ, 'HOME': home, 'CHEPHERD_FORCE_BAREEXEC': '1'}
print('RESULT', subprocess.run(['p/chepherd', 'version'], capture_output=True, text=True, env=env).stdout.strip().replace('\n', ' | '))
out = open('out.txt', 'w+'); p = subprocess.Popen(['p/chepherd', 'run', '--no-shepherd'], stdout=out, stderr=subprocess.STDOUT, env=env)
def text(): return open('out.txt').read()
end = time.time() + 40
while time.time() < end and not re.search(r'http://127\.0\.0\.1:\d+/app/', text()): time.sleep(.5)
m = re.search(r'(http://127\.0\.0\.1:\d+)/app/', text()); print('RESULT addresses in the text:', re.findall(r'\w+://127\.0\.0\.1:\d+[/\w]*', text())); say(bool(m), 'the start names the address of the dashboard')
if not m: print(re.sub(r'[A-Za-z0-9_-]{30,}', '***', text())[-1500:]); sys.exit(1)
def get(path, **h):
    try: r = urllib.request.urlopen(urllib.request.Request(m[1] + path, headers=h), timeout=10); return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e: return e.code, dict(e.headers), e.read()
for path in ('/', '/app/'):
    c, h, b = get(path); say(c == 200 and b'<html' in b.lower(), f'{path}: {c}, {len(b)} bytes, {h.get("Content-Type")}, {h.get("Cache-Control")}, ETag {bool(h.get("Etag") or h.get("ETag"))}')
c, h, b = get('/app/'); files = sorted(set(re.findall(rb'/_astro/[\w.\-]+\.(?:js|css)', b)))
codes = [(f.decode(), *get(f.decode())[:2]) for f in files]; say(files and all(x[1] == 200 for x in codes), f'{len(files)} files of the page, types {sorted({x[2].get("Content-Type") for x in codes})}')
c, h, _ = get('/api/v1/sessions'); say(c == 401, f'the API without a sign-in: {c}')
c, h, b = get('/app/%2e%2e/%2e%2e/etc/passwd'); say(b'root:' not in b, f'a way out of the folder: {c}')
t = time.time(); p.send_signal(signal.SIGINT)
try: code = p.wait(20)
except subprocess.TimeoutExpired: p.kill(); code = 'it did not end'
say(code == 0, f'Ctrl-C: {code} after {time.time() - t:.1f} s'); print('BAD:', bad); sys.exit(bool(bad))
