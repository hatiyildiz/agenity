package runtime

import (
	"cmp"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	goruntime "runtime"
	"strings"
	"syscall"
	"time"
)

// The network of an agent's container, and its way to the tool server. That server
// listens on 127.0.0.1 where the daemon runs, and 127.0.0.1 of a container is another
// one. Facts decide between three cases, no name does:
//
//   - The daemon is in a container itself and podman's socket of the machine is mounted
//     there (scripts/start.sh, see besideAgents). The agents share its network.
//   - The containers run in a virtual machine (macOS, Docker Desktop, see nameInVM).
//     They have a name for 127.0.0.1 of this machine.
//   - Else the daemon and the containers are on one Linux. An agent has the network that
//     podman or docker gives to every container. The tool server listens on a socket too,
//     a file that is mounted into the container (ShareTools), and a small process there
//     hands its 127.0.0.1 on to that file (WithToolsPort).
//
// CHEPHERD_CONTAINER_NETWORK sets another network, CHEPHERD_MCP_URL another way.

const (
	toolsAt     = "/run/agenity" // the folder of the socket, in the container
	toolsSocket = "tools.sock"

	// WithToolsPortCommand is the subcommand that runs WithToolsPort, and with only the
	// path of a socket HandToolsOn.
	WithToolsPortCommand = "with-tools-port"
)

var hostOS = goruntime.GOOS // for tests

// besideAgents says whether the daemon runs in a container beside those of the agents.
func besideAgents() bool {
	_, err := os.Stat(hostPodmanSocketPath)
	return err == nil
}

// agentNetwork returns the arguments of podman or docker for the network of an agent.
func agentNetwork() []string {
	if n := os.Getenv("CHEPHERD_CONTAINER_NETWORK"); n != "" {
		return []string{"--network", n}
	}
	if besideAgents() {
		return []string{"--network", "container:chepherd"}
	}
	return nil
}

// nameInVM is the name that containers have for this machine when podman or docker runs
// them in a virtual machine, and "" when they run on this machine.
func nameInVM(cr ContainerRuntime) string {
	switch cr.Name() {
	case "podman":
		if hostOS != "linux" {
			return "host.containers.internal"
		}
	case "docker":
		if hostOS != "linux" {
			return "host.docker.internal"
		}
		if on, _ := inTime("docker", "info", "--format", "{{.OperatingSystem}}"); strings.TrimSpace(on) == "Docker Desktop" {
			return "host.docker.internal"
		}
	}
	return ""
}

// bySocket says whether agents reach the tool server through the mounted socket.
func (r *Runtime) bySocket() bool {
	return !r.sharedHome() && r.inVM == "" && !besideAgents() && os.Getenv("CHEPHERD_MCP_URL") == ""
}

// ShareTools lets the tool server listen on the socket that is mounted into the
// containers of agents, when they need it. It takes calls as the port does, with the
// same credentials. When that does not work, the error says what to do, and so does the
// start of an agent.
func (r *Runtime) ShareTools(listen func(addr string) error) error {
	if !r.bySocket() {
		return nil
	}
	// The agents' user in the container can be another one than the daemon's (asDaemon), so
	// the file is open. The folder above the mounted one keeps the machine's others out.
	closed := filepath.Join(r.stateDir, "tools")
	mounted := filepath.Join(closed, "mounted")
	err := os.MkdirAll(mounted, 0o755)
	if err == nil {
		err = errors.Join(os.Chmod(closed, 0o700), os.Chmod(mounted, 0o755))
	}
	var dir *os.File
	if err == nil {
		dir, err = os.Open(mounted)
	}
	if err == nil {
		// The path of a socket may have 107 characters, that of a state folder more.
		socket := fmt.Sprintf("/proc/self/fd/%d/%s", dir.Fd(), toolsSocket)
		if err = listen("unix://" + socket); err == nil {
			err = os.Chmod(socket, 0o666)
		}
	}
	r.toolsDir, r.toolsErr = dir, err
	return r.canStart()
}

// canStart is nil when a container of an agent can work, else it says what to do.
func (r *Runtime) canStart() error {
	if r.toolsErr != nil && r.bySocket() {
		return fmt.Errorf("agents in containers cannot reach Agenity's tools, because no socket can be made in %s (%w): start Agenity with --state-dir and a folder on a local disk",
			filepath.Join(r.stateDir, "tools"), r.toolsErr)
	}
	if r.containerRuntime != nil && r.containerRuntime.Name() == "docker" { // podman is not taken without it
		if _, err := inTime("docker", "image", "inspect", agentImage); err != nil && strings.Contains(strings.ToLower(err.Error()), "no such image") {
			return fmt.Errorf("docker does not have the image that agents run in: build it with `docker build -t %s -f Dockerfile.agent .` in the source of Agenity", agentImage)
		}
		// There the person is root in the container and every other user a stranger.
		if o, _ := inTime("docker", "info", "--format", "{{.SecurityOptions}}"); strings.Contains(o, "name=rootless") {
			return errors.New("docker runs without root here, and then an agent cannot write into its own home: use podman, or the docker service of the system")
		}
		if uid, _ := daemonUser(); uid == 0 && hostOS == "linux" {
			return errors.New("Agenity runs as root here, and then an agent, which is never root, cannot write into its own home with docker: start Agenity as a user who may use docker, or use podman")
		}
	}
	return nil
}

// withTools adds to the mounts and the command of an agent what it needs to reach the
// tool server through the socket.
func (r *Runtime) withTools(mounts []Mount, argv []string) ([]Mount, []string) {
	if r.toolsDir == nil || !r.bySocket() {
		return mounts, argv
	}
	return append(mounts, Mount{r.toolsDir.Name(), toolsAt, "ro"}),
		append([]string{r.agentsProgram(), WithToolsPortCommand, mcpPortFromListenAddr(r.mcpListenAddr), toolsAt + "/" + toolsSocket}, argv...)
}

// agentsProgram is where an agent finds this program.
func (r *Runtime) agentsProgram() string {
	if r.sharedHome() {
		exe, _ := os.Executable()
		return cmp.Or(exe, "chepherd")
	}
	return cmp.Or(mountedProgram(), "/usr/local/bin/chepherd") // the one in the agent image
}

// mountedProgram is the path of this program when containers get it mounted there (see
// mcpMounts), else "". A container cannot run the program of a Mac, podman on the
// machine does not see the one in the daemon's container, and an update can have
// removed it.
func mountedProgram() string {
	exe, err := os.Executable()
	if err == nil {
		_, err = os.Stat(exe)
	}
	if err != nil || hostOS != "linux" || besideAgents() {
		return ""
	}
	return exe
}

// WithToolsPort runs first in the container of an agent. It opens the port of the tool
// server on 127.0.0.1 there, leaves a process that hands each connection on to the
// mounted socket, and becomes the program of the agent.
func WithToolsPort(port, socket string, command []string) error {
	program, err := exec.LookPath(command[0])
	if err != nil {
		return err
	}
	ln, err := net.Listen("tcp", net.JoinHostPort("127.0.0.1", port))
	switch {
	case errors.Is(err, syscall.EADDRINUSE):
		// CHEPHERD_CONTAINER_NETWORK=host: it is the port of the tool server itself.
	case err != nil:
		return err
	default:
		f, err := ln.(*net.TCPListener).File()
		if err != nil {
			return err
		}
		self, err := os.Executable()
		if err != nil {
			return err
		}
		hand := exec.Command(self, WithToolsPortCommand, socket)
		hand.Env = []string{}
		hand.ExtraFiles = []*os.File{f}
		hand.SysProcAttr = &syscall.SysProcAttr{Setsid: true} // Ctrl-C in the terminal is for the agent
		if err := hand.Start(); err != nil {
			return err
		}
	}
	return syscall.Exec(program, command, os.Environ())
}

// HandToolsOn is the process that WithToolsPort leaves. It got the open port as a file.
// It ends with the container.
func HandToolsOn(socket string) error {
	ln, err := net.FileListener(os.NewFile(3, "port"))
	if err != nil {
		return err
	}
	for {
		from, err := ln.Accept()
		if err != nil {
			time.Sleep(100 * time.Millisecond) // too many open files, for example
			continue
		}
		go func() {
			defer from.Close()
			to, err := net.Dial("unix", socket)
			if err != nil {
				return
			}
			defer to.Close()
			go func() {
				_, _ = io.Copy(to, from)
				_ = to.(*net.UnixConn).CloseWrite()
			}()
			_, _ = io.Copy(from, to)
		}()
	}
}

// CheckTools starts a container with the network of an agent and asks from there for an
// answer of this process, as an agent asks for its tools. It works in stateDir and
// removes what it made. engine is "" when agents run without containers.
func CheckTools(stateDir string) (engine string, err error) {
	var cr ContainerRuntime
	for _, c := range []ContainerRuntime{&PodmanRuntime{}, &DockerRuntime{}} {
		if c.Available() == nil {
			cr = c
			break
		}
	}
	if cr == nil {
		return "", nil
	}
	if _, err := os.Stat(stateDir); err != nil {
		stateDir = "" // no Agenity ran here yet
	}
	dir, err := os.MkdirTemp(stateDir, "check-tools-")
	if err != nil {
		return cr.Name(), err
	}
	defer os.RemoveAll(dir)
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return cr.Name(), err
	}
	const answer = "the tools"
	server := &http.Server{Handler: http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { fmt.Fprint(w, answer) })}
	defer server.Close()
	go func() { _ = server.Serve(ln) }()
	r := &Runtime{stateDir: dir, containerRuntime: cr, inVM: nameInVM(cr), mcpListenAddr: ln.Addr().String()}
	if err := r.ShareTools(func(addr string) error {
		ln, err := net.Listen("unix", strings.TrimPrefix(addr, "unix://"))
		if err == nil {
			go func() { _ = server.Serve(ln) }()
		}
		return err
	}); err != nil {
		return cr.Name(), err
	}

	mounts, argv := r.withTools(nil, []string{"curl", "-sS", "--max-time", "10", strings.Replace(r.deriveAgentMCPURL(), "ws://", "http://", 1)})
	command := []string{"docker"}
	if podman, ok := cr.(*PodmanRuntime); ok {
		command = podmanArgs()
		if err := podman.copyImage(); err != nil {
			return cr.Name(), err
		}
	}
	command = append(append(append(append(command, "run", "--rm"), noLabels...), asDaemon(cr.Name())...), agentNetwork()...)
	for _, m := range mounts {
		command = append(command, "-v", m.From+":"+m.At+":"+m.Mode)
	}
	if exe := mountedProgram(); exe != "" {
		command = append(command, "-v", exe+":"+exe+":ro")
	}
	out, err := inTime(append(append(command, "--entrypoint", argv[0], agentImage), argv[1:]...)...)
	if err == nil && strings.TrimSpace(out) != answer {
		err = fmt.Errorf("%s: %.200q in place of an answer", cr.Name(), out)
	}
	return cr.Name(), err
}
