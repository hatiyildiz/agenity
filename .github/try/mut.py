# mut.py: each guard of the change taken away once; a test must fail. Run in the root of the tree.
import os, subprocess, sys
N, C, R, E = 'internal/runtime/agent_network.go', 'internal/runtime/container.go', 'internal/runtime/runtime.go', 'cmd/run.go'
S, A, D = 'internal/runtime/spawner.go', 'internal/runtime/repo_address.go', 'internal/runtime/desired.go'
RT, E2E, SCR = ('./internal/runtime', 'TheNetworkOfAnAgent|WithoutRootDocker|WithoutASocket|WithoutTheAgentImage|DockerOfAnotherMachine|AsRootTheProgram|AsRootNothing|AnAgentRunsTheProgram|ThePersonHears|WhatIsTakenBack|TheCheckOfTheTools|TheSocketMayLie|PodmanIsTakenOnly|AnAgentHasTheNumber|PodmanCopiesTheImage|TheDaemonTakesBack|NoConversationIsLeft|ARenewedSignIn|AsRootDocker|BesideTheDaemon'), ('./internal/e2e', 'AnAgentInAContainer|AnotherProgramOnThePort'), ('./internal/e2e', 'TheScriptsStop')
HTTP, INS = ('./internal/runtimehttp', 'Sandbox|682'), ('./internal/e2e', 'TheInstallersLetOthers')
H, P = 'internal/runtime/sign_in_helper.go', 'scripts/stop.sh'
M = [
 ('the network of the machine as the default', N, '\t\treturn []string{"--network", "container:chepherd"}\n\t}\n\treturn nil', '\t\treturn []string{"--network", "container:chepherd"}\n\t}\n\treturn []string{"--network", "host"}', RT),
 ('the network of the daemon always, as before', N, '\tif besideAgents() {\n\t\treturn []string{"--network"', '\tif true {\n\t\treturn []string{"--network"', RT),
 ('beside the daemon no shared network', N, '\tif besideAgents() {\n\t\treturn []string{"--network"', '\tif false {\n\t\treturn []string{"--network"', RT),
 ('CHEPHERD_CONTAINER_NETWORK does nothing', N, 'n != "" {\n\t\treturn []string{"--network", n}', 'n == "-" {\n\t\treturn []string{"--network", n}', RT),
 ('podman on a Mac', N, '\tcase "podman":\n\t\tif hostOS != "linux"', '\tcase "podman":\n\t\tif false', RT),
 ('docker on a Mac', N, '\tcase "docker":\n\t\tif hostOS != "linux"', '\tcase "docker":\n\t\tif false', RT),
 ('Docker Desktop on Linux', N, '== "Docker Desktop"', '== "-"', RT),
 ('CHEPHERD_MCP_URL and the socket', N, ' && os.Getenv("CHEPHERD_MCP_URL") == ""\n', '\n', RT),
 ('beside the daemon a socket', N, 'r.inVM == "" && !besideAgents() &&', 'r.inVM == "" &&', RT),
 ('in a virtual machine a socket', N, '!r.sharedHome() && r.inVM == "" &&', '!r.sharedHome() &&', RT),
 ('without containers a socket', N, 'return !r.sharedHome() && r.inVM', 'return r.inVM', RT),
 ('the folder is open to the others', N, 'os.Chmod(closed, 0o700)', 'os.Chmod(closed, 0o755)', RT),
 ('the agents user cannot use the socket', N, 'err = os.Chmod(in+toolsSocket, 0o666)', 'err = nil', RT),
 ('the real path of the socket', N, 'fmt.Sprintf("/proc/self/fd/%d/", dir.Fd())', 'mounted + "/"', RT),
 ('a start without tools', R, 'if err := r.canStart(); err != nil {', 'if err := r.canStart(); false {', RT),
 ('a missing image', N, 'strings.Contains(strings.ToLower(err.Error()), "no such image")', 'false', RT),
 ('any fault of docker is a missing image', N, 'err != nil && strings.Contains(strings.ToLower(err.Error()), "no such image")', 'err != nil', RT),
 ('docker without root', N, 'strings.Contains(options, "name=rootless")', 'options == "-"', RT),
 ('the program of a Mac in a container', N, 'hostOS != "linux" || besideAgents()', 'besideAgents()', RT),
 ('the program of the daemon container is mounted', N, 'hostOS != "linux" || besideAgents()', 'hostOS != "linux"', RT),
 ('podman takes an image of docker', C, '"image", "exists", image)...).Run() == nil\n', '"image", "exists", image)...).Run() == nil || exec.Command("docker", "image", "inspect", image).Run() == nil\n', RT),
 ('an agent as root', C, 'hostOS != "linux" || uid == 0 || besideAgents()', 'hostOS != "linux" || besideAgents()', RT),
 ('on a Mac: a number', C, 'hostOS != "linux" || uid == 0 || besideAgents()', 'uid == 0 || besideAgents()', RT),
 ('beside the daemon: a number', C, 'hostOS != "linux" || uid == 0 || besideAgents()', 'hostOS != "linux" || uid == 0', RT),
 ('podman: the number without the person', C, '		as = append(as, "--userns=keep-id") // with', '		_ = as // with', RT),
 ('docker: a number of podman', C, 'if engine == "podman" {\n\t\tas', 'if true {\n\t\tas', RT),
 ('podman: an agent of its own number', C, 'append(append(append(podArgs, noLabels...), asDaemon("podman")...), agentNetwork()...)', 'append(append(podArgs, noLabels...), agentNetwork()...)', RT),
 ('docker: an agent of the number 1000', C, 'append(append(append(dockerArgs, noLabels...), asDaemon("docker")...), agentNetwork()...)', 'append(append(dockerArgs, noLabels...), agentNetwork()...)', RT),
 ('the check without the number', N, 'append(append(append(append(command, "run", "--rm"), noLabels...), asDaemon(cr.Name())...), agentNetwork()...)', 'append(append(append(command, "run", "--rm"), noLabels...), agentNetwork()...)', RT),
 ('podman with labels', C, 'append(append(append(podArgs, noLabels...), asDaemon("podman")...), agentNetwork()...)', 'append(append(podArgs, asDaemon("podman")...), agentNetwork()...)', RT),
 ('docker with labels', C, 'append(append(append(dockerArgs, noLabels...), asDaemon("docker")...), agentNetwork()...)', 'append(append(dockerArgs, asDaemon("docker")...), agentNetwork()...)', RT),
 ('the check with labels', N, 'append(append(append(append(command, "run", "--rm"), noLabels...), asDaemon(cr.Name())...), agentNetwork()...)', 'append(append(append(command, "run", "--rm"), asDaemon(cr.Name())...), agentNetwork()...)', RT),
 ('nobody copies the image', S, 'if err := podman.copyImage(); err != nil {', 'if err := error(nil); podman == nil && err != nil {', RT),
 ('a full disk is not said', S, 'if err := podman.copyImage(); err != nil {', 'if err := podman.copyImage(); false {', RT),
 ('each start copies the image', C, 'if id != "" && id == r.copied {', 'if false {', RT),
 ('an image that was built anew is not copied', C, 'if id != "" && id == r.copied {', 'if r.copied != "" {', RT),
 ('three at once copy the image', C, '	r.copying.Lock()\n	defer r.copying.Unlock()\n', '', RT),
 ('the container of the copy stays', C, '	_, _ = inTime("podman", "rm", name)\n', '', RT),
 ('nothing is taken back', R, '	r.takeBack()\n	r.cleanOldState()\n', '	r.cleanOldState()\n', RT),
 ('it is taken back after the cleaning', R, '	r.takeBack()\n	r.cleanOldState()\n', '	r.cleanOldState()\n	r.takeBack()\n', RT),
 ('the homes are not taken back', A, '"agents/*/home", ', '', RT),
 ('the secrets are not taken back', A, '"agents/*/secrets/*", ', '', RT),
 ('the clones are not taken back', A, ', "workspaces/*"}', '}', RT),
 ('what is the person\'s is taken back too', A, 'err == nil && int(is.Sys().(*syscall.Stat_t).Uid) != person', 'err == nil && int(is.Sys().(*syscall.Stat_t).Uid) != -1-person', RT),
 ('it is taken back as root and beside the agents', A, ' || asDaemon("podman") == nil || len(', ' || len(', RT),
 ('a link is followed', A, 'in.Lchown(name, uid, gid)', 'in.Chown(name, uid, gid)', RT),
 ('a link is followed and nothing holds it', A, 'in.Lchown(name, uid, gid)', 'os.Chown(filepath.Join(in.Name(), name), uid, gid)', RT),
 ('a link in the place of a folder is followed', A, 'is, err := in.Lstat(name)', 'is, err := in.Stat(name)', RT),
 ('a link above a folder is followed, as chown -hR does it', A, 'errs = append(errs, giveTo(uid, gid, state, name))\n', 'errs = append(errs, filepath.WalkDir(filepath.Join(stateDir, name), func(path string, _ fs.DirEntry, err error) error { return errors.Join(err, os.Lchown(path, uid, gid)) }))\n', RT),
 ('what is in a folder is not taken back', A, 'errs = append(errs, giveTo(uid, gid, dir, name))', '_ = name', RT),
 ('the folder comes before what is in it', A, '	var errs []error\n	if is.IsDir() {', '	errs := []error{in.Lchown(name, uid, gid)}\n	if is.IsDir() {', RT),
 ('a closed home begins a new conversation', D, 'if closed && r.containerRuntime.Name() == "podman" {', 'if false {', RT),
 ('docker: podman renews the sign-in', R, 'if r.containerRuntime.Name() == "docker" {\n		command', 'if false {\n		command', RT),
 ('a renewed sign-in is open for others', R, 'umask 077 && ', '', RT),
 ('a renewed sign-in in parts', R, 'cat > "$1.new" && mv -f "$1.new" "$1"', 'cat 1<> "$1"', RT),
 ('a renewal that failed is not said', R, 'if out, err := write.CombinedOutput(); err != nil {', 'if out, err := write.CombinedOutput(); err != nil && len(out) == -1 {', RT),
 ('docker as root is not said', N, 'if uid, _ := daemonUser(); uid == 0 && hostOS == "linux" {', 'if false {', RT),
 ('the only mount becomes the working folder', C, 'if i == 0 && m.Mode != "ro"', 'if i == 0', RT),
 ('the check leaves its folder', N, '\tdefer os.RemoveAll(dir)\n', '', RT),
 ('the check takes any answer', N, 'strings.TrimSpace(out) != strings.TrimSpace(healthy)', 'false', RT),
 ('the daemon opens no socket', E, 'rt.ShareTools(mcpSrv.AddHTTPListener)', 'error(nil)', E2E),
 ('no process in the container', R, '\tmounts, argv = r.withTools(r.withName(mounts), argv, id)\n', '\tmounts = r.withName(mounts)\n', E2E),
 ('the port is open already', N, 'case errors.Is(err, syscall.EADDRINUSE):', 'case false:', E2E),
 ('Ctrl-C ends the process too', N, 'Setsid: true', 'Setsid: false', E2E),
 ('the image has the number of the port', N, 'mcpPortFromListenAddr(r.mcpListenAddr), toolsAt', '"9090", toolsAt', E2E),
 ('the sandbox is Gitea on the machine too', 'internal/runtimehttp/server.go', 'if !reachesEmbeddedGiteaFn(s.rt) {', 'if s.rt.ContainerRuntime().Name() == "bare" {', HTTP),
 ('the sandbox is never Gitea', 'internal/runtimehttp/server.go', 'if !reachesEmbeddedGiteaFn(s.rt) {', 'if true {', HTTP),
 ('stop.sh leaves the agents of an older version', P, ' && podman rm -f $users >/dev/null; then', '; then', SCR),
 ('stop.sh does not name what it removes', P, '  echo "also removed, because they used the network of chepherd: $users" >&2\n', '', SCR),
 ('stop.sh: a podman that does not work is no Agenity', P, "there=$(podman ps -aq --filter 'name=^chepherd$')", "there=$(podman ps -aq --filter 'name=^chepherd$' || true)", SCR),
 ('the folder of the socket under a strict umask', N, 'os.Chmod(mounted, 0o755)', 'nil', RT),
 ('the process has the environment of the agent', N, '\t\thand.Env = []string{}\n', '', E2E),
 ('any program may have the port', N, 'if !toolsAnswer(port) {', 'if false {', E2E),
 ('any answer is that of the tool server', N, 'string(said) == healthy', 'len(said) > 0', E2E),
 ('the tool server itself may not have the port', N, 'if !toolsAnswer(port) {', 'if true {', E2E),
 ('the process does not say that it lives', N, 'io.WriteString(alive, start)', 'io.WriteString(alive, "-")', E2E),
 ('Agenity does not know the start', N, '\tr.ports.Store(start, session)\n', '', E2E),
 ('the agents user cannot use the other socket', N, 'return os.Chmod(socket, 0o666)', 'return nil', RT),
 ('the other socket of an earlier daemon', N, '\t_ = os.Remove(socket) // of an earlier daemon\n', '', RT),
 ('a start is known for ever', N, 'r.ports.LoadAndDelete(string(start))', 'r.ports.Load(string(start))', RT),
 ('the end of a container is told as the end of the tools', N, '\ttime.Sleep(endTime)\n', '', RT),
 ('a container that is gone', N, 'err != nil || !running {', 'err != nil && running {', RT),
 ('an agent that has ended', N, '!info.Exited && !info.stopped &&', '!info.stopped &&', RT),
 ('an agent that somebody stopped', N, '!info.Exited && !info.stopped &&', '!info.Exited &&', RT),
 ('nothing stands at the agent', N, 'name, info.Note = info.Name, strings.TrimSpace(info.Note+" "+what)', 'name = info.Name', RT),
 ('a docker of another machine', N, 'kernel != "" && kernel != strings', 'kernel == "-" && kernel != strings', RT),
 ('a docker of another machine, with a way of its own', N, 'r.bySocket() && kernel', 'kernel', RT),
 ('a program that others cannot run', N, 'is.Mode()&0o001 == 0', 'is.Mode() == 0', RT),
 ('as root the state folder in /root', N, 'strings.HasPrefix(path, "/root/")', 'false', RT),
 ('a program that others cannot run, for a person', N, 'engine == "podman" && asDaemon(engine) == nil {', 'engine == "podman" {', RT),
 ('the program of the machine for an agent', N, 'argv[0] = programInContainer(agent, argv[0])', '_ = programInContainer', RT),
 ('the program of the machine for the sign-in', H, 'r.resolve(agent, nil, nil)', 'agent.Resolve(nil, nil)', RT),
 ('an agent has no name', R, 'r.withTools(r.withName(mounts), ', 'r.withTools(mounts, ', RT),
 ('the sign-in has no name', H, 'r.withName([]Mount{{cwd, cwd, "rw"}})', '[]Mount{{cwd, cwd, "rw"}}', RT),
 ('a name for the user of the image', N, 'uid == 1000 || asDaemon', 'asDaemon', RT),
 ('a name where the number is not given', N, 'uid == 1000 || asDaemon(r.containerRuntime.Name()) == nil', 'uid == 1000', RT),
 ('the check from another network', N, 'append(append(append(append(command, "run", "--rm"), noLabels...), asDaemon(cr.Name())...), agentNetwork()...)', 'append(append(append(command, "run", "--rm"), noLabels...), asDaemon(cr.Name())...)', RT),
 ('the terminal says nothing before the copy', C, '\tfmt.Fprintln(os.Stderr, "[chepherd-spawn-pipeline] podman makes the image', '\tdefer fmt.Fprintln(os.Stderr, "[chepherd-spawn-pipeline] podman makes the image', RT),
 ('the dashboard does not hear of the copy', C, 'if r.tell != nil {', 'if false {', RT),
 ('the dashboard hears of a copy that was there', C, 'time.AfterFunc(copySays, func', 'time.AfterFunc(0*copySays, func', RT),
 ('Ctrl-C leaves an agent that ignores it', E, 'rt.Shutdown(15 * time.Second)', 'rt.Shutdown(10 * time.Second)', E2E),
 ('install.sh under a strict umask', 'install.sh', 'chmod 755 "$INSTALL_DIR', 'chmod +x "$INSTALL_DIR', INS),
 ('the other install.sh under a strict umask', 'web/public/install.sh', 'chmod 755 "${BIN_DIR}', 'chmod +x "${BIN_DIR}', INS),
 ('the sandbox is Gitea with any network of the person', 'internal/runtime/embedded_gitea.go', 'return !r.sharedHome() && besideAgents() }', 'return !r.sharedHome() && (besideAgents() || os.Getenv("CHEPHERD_CONTAINER_NETWORK") != "") }', HTTP),
 ('stop.sh ends well when it failed', 'scripts/stop.sh', '  exit 1\nfi\n', 'fi\n', SCR),
 ('stop.sh does not ask Agenity to end', 'scripts/stop.sh', 'podman stop --time 20 chepherd >/dev/null 2>&1 || true\n', '', SCR),
 ('stop.sh believes', 'scripts/stop.sh', 'if podman container inspect chepherd >/dev/null 2>&1; then', 'if false; then', SCR),
 ('start.sh as before', 'scripts/start.sh', '"$(dirname "$0")/stop.sh" >/dev/null', 'podman rm -f chepherd 2>/dev/null || true', SCR),
]
def test(where): return subprocess.run(['go', 'test', where[0], '-count=1', '-run', where[1]], capture_output=True, text=True, timeout=600)
for w in (RT, HTTP, SCR, E2E, INS):
    r = test(w); print('RESULT as it is:', w[0], w[1][:30], 'exit', r.returncode, flush=True)
    if r.returncode: said = (r.stdout + r.stderr).split('\n'); print('\n'.join('BAD ' + l[:600] for i, l in enumerate(said) if '--- FAIL' in l or '_test.go:' in l or 'panic' in l or any('_test.go:' in x for x in said[max(0, i-6):i]))[:9000]); sys.exit(1)
missed = 0
if sys.argv[1:]: M = [m for m in M if m[0] in sys.argv[1:]]
if os.environ.get('PART'): i, n = map(int, os.environ['PART'].split('/')); M = M[i::n]
for what, f, a, b, where in M:
    s = open(f).read()
    if s.count(a) != 1: print('RESULT not found once:', what, s.count(a)); missed += 1; continue
    open(f, 'w').write(s.replace(a, b))
    try:
        r = test(where); out = r.stdout + r.stderr
        built = '[build failed]' not in out and 'vet:' not in out
        ok = r.returncode != 0 and built; missed += not ok
        first = next((l.strip() for l in out.split('\n') if '_test.go:' in l), out[-200:].replace('\n', ' '))
        print('RESULT', 'noticed ' if ok else 'NOT BUILT' if not built else 'NOT NOTICED', '|', what, '|', first[:170], flush=True)
    finally: open(f, 'w').write(s)
print('RESULT missed:', missed); sys.exit(bool(missed))
