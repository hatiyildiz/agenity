"""How long does it take to stop a container whose program ignores SIGTERM, in the order of Session.Close and StopContainer?"""
import os, pty, select, signal, subprocess, sys, time


def sh(*c): r = subprocess.run(c, capture_output=True, text=True); return r.returncode, (r.stdout + r.stderr).strip()


print('RESULT versions', sh('docker', 'version', '--format', '{{.Client.Version}} {{.Server.Version}}')[1], sh('podman', '--version')[1])
for e in ('docker', 'podman'): print('RESULT pull', e, sh(e, 'pull', '-q', 'docker.io/library/alpine'))
for engine in ('docker', 'podman'):
    for flags in ([], ['--sig-proxy=false']):
        sh(engine, 'rm', '-f', 'probe')
        pid, fd = pty.fork()
        if pid == 0: os.execvp(engine, [engine, 'run', '--interactive', '--tty', '--name', 'probe', *flags, 'docker.io/library/alpine', 'sh', '-c', 'trap "" TERM; echo ready; while :; do sleep 1; done'])
        seen, end = b'', time.time() + 90
        while b'ready' not in seen and time.time() < end:
            if select.select([fd], [], [], 1)[0]:
                try: seen += os.read(fd, 4096)
                except OSError: print('RESULT it ended early:', seen.decode(errors='replace')[-600:].split('\n')); break
        time.sleep(1); t = time.time(); os.killpg(pid, signal.SIGTERM); how = 'was killed after 5 s'
        while time.time() - t < 5:
            if os.waitpid(pid, os.WNOHANG)[0]: how = f'ended after {time.time() - t:.1f} s'; break
            time.sleep(.05)
        else: os.killpg(pid, signal.SIGKILL); os.waitpid(pid, 0)
        up = sh(engine, 'ps', '--filter', 'name=^probe$', '--format', '{{.Status}}')[1]
        sh(engine, 'stop', '--time', '5', 'probe'); sh(engine, 'rm', '-f', 'probe'); os.close(fd)
        print(f'RESULT {engine} {flags}: the client {how}, the container then: {up!r}; all gone after {time.time() - t:.1f} s', flush=True)
