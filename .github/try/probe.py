"""What podman says of the health of a container, with and without --no-healthcheck, on the machine and over its socket"""
import os, subprocess, sys, time


def sh(*c): r = subprocess.run(c, capture_output=True, text=True); return r.returncode, ' '.join((r.stdout + r.stderr).split())


SOCK = f'/run/user/{os.getuid()}/podman/podman.sock'; ALPINE = 'docker.io/library/alpine:3.20'
print('RESULT podman', sh('podman', '--version')[1], '| pull', sh('podman', 'pull', '-q', ALPINE)[0], '| socket', sh('systemctl', '--user', 'start', 'podman.socket')[0], flush=True)
ways = {'on the machine': ['podman']}
if len(sys.argv) > 1: ways['the client of the new image over the socket'] = ['podman', 'run', '--rm', '--entrypoint', 'podman', '-v', f'{SOCK}:/s', sys.argv[1], '--remote', '--url', 'unix:///s']
for way, podman in ways.items():
    for flags in ([], ['--no-healthcheck']):
        sh('podman', 'rm', '-f', 'probe'); c, r = sh(*podman, 'run', '-d', *flags, '--name', 'probe', ALPINE, 'sleep', '300'); time.sleep(4)
        print(f'RESULT {way}, {flags or "no flag"}: exit {c}; ps says: {sh("podman", "ps", "--format", "{{.Status}}")[1]!r}; check: {sh("podman", "inspect", "probe", "--format", "{{json .Config.Healthcheck}}")[1]}{"" if c == 0 else " " + r[-300:]}', flush=True)
sh('podman', 'rm', '-f', 'probe')
