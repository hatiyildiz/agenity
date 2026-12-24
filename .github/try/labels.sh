#!/usr/bin/env bash
# labels.sh: runs in a Fedora machine with SELinux enforcing. Which label lets a container run a mounted program,
# connect to the socket of a program outside, and write a mounted folder?
cd ~; mkdir -p t/sock t/work t/prog; cp .local/bin/chepherd t/prog/p
cat > srv.py <<'EOF'
import socket, os
p = os.path.expanduser('~/t/sock/s')
if os.path.exists(p): os.remove(p)
l = socket.socket(socket.AF_UNIX); l.bind(p); os.chmod(p, 0o666); l.listen(5)
while True:
    c, _ = l.accept(); c.recv(999); c.sendall(b'HTTP/1.0 200 OK\r\n\r\nhere\n'); c.close()
EOF
nohup python3 srv.py > /dev/null 2>&1 &
sleep 1
I=registry.fedoraproject.org/fedora:latest; podman pull -q $I
T='printf "program: "; /p version 2>&1 | head -1; printf "socket: "; curl -sS -m 5 --unix-socket /s/s http://x/ 2>&1 | head -1; printf "folder: "; touch /w/a && echo written'
try() { echo "RESULT == $1"; shift; podman run --rm "$@" $I sh -c "$T" 2>&1 | sed 's/^/RESULT /'; }
try 'as podman does it' -v ~/t/prog/p:/p:ro -v ~/t/sock:/s:ro -v ~/t/work:/w
try 'label=type:container_runtime_t' --security-opt label=type:container_runtime_t -v ~/t/prog/p:/p:ro -v ~/t/sock:/s:ro -v ~/t/work:/w
try 'label=type:spc_t' --security-opt label=type:spc_t -v ~/t/prog/p:/p:ro -v ~/t/sock:/s:ro -v ~/t/work:/w
try 'label=type:container_user_t' --security-opt label=type:container_user_t -v ~/t/prog/p:/p:ro -v ~/t/sock:/s:ro -v ~/t/work:/w
try 'label=disable' --security-opt label=disable -v ~/t/prog/p:/p:ro -v ~/t/sock:/s:ro -v ~/t/work:/w
try 'new labels on all three' -v ~/t/prog/p:/p:ro,z -v ~/t/sock:/s:ro,z -v ~/t/work:/w:z
sudo ausearch -m avc -ts recent 2>/dev/null | grep -oE 'denied +\{[^}]*\}.*' | grep -oE '\{[^}]*\}|scontext=[^ ]*|tcontext=[^ ]*|tclass=[^ ]*' | paste - - - - | sort | uniq -c | sed 's/^/RESULT /'
