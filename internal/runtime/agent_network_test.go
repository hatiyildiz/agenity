package runtime

import (
	"errors"
	"net"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
)

// engines puts programs called podman and docker first in the PATH. Each prints what it
// is given here, whatever it is asked, unless that is "": then it has no agent image.
func engines(t *testing.T, podman, docker string) {
	t.Helper()
	does := map[string]string{}
	for name, says := range map[string]string{"podman": podman, "docker": docker} {
		if does[name] = "echo '" + says + "'"; says == "" {
			does[name] = `[ "$1" != image ]`
		}
	}
	enginesDoing(t, does)
}

// enginesDoing puts programs that do this first in the PATH.
func enginesDoing(t *testing.T, programs map[string]string) {
	t.Helper()
	bin := t.TempDir()
	for name, does := range programs {
		if err := os.WriteFile(filepath.Join(bin, name), []byte("#!/bin/sh\n"+does+"\n"), 0o755); err != nil {
			t.Fatal(err)
		}
	}
	t.Setenv("PATH", bin+":"+os.Getenv("PATH"))
	for _, name := range []string{"CHEPHERD_CONTAINER_NETWORK", "CHEPHERD_MCP_URL", "CHEPHERD_FORCE_BAREEXEC"} {
		t.Setenv(name, "")
	}
}

// inTheContainer makes this process one that has the podman socket of the machine, as
// scripts/start.sh starts the daemon.
func inTheContainer(t *testing.T) {
	t.Helper()
	was := hostPodmanSocketPath
	hostPodmanSocketPath = filepath.Join(t.TempDir(), "podman.sock")
	t.Cleanup(func() { hostPodmanSocketPath = was })
	if err := os.WriteFile(hostPodmanSocketPath, nil, 0o600); err != nil {
		t.Fatal(err)
	}
}

func on(t *testing.T, system string) {
	t.Helper()
	was := hostOS
	hostOS = system
	t.Cleanup(func() { hostOS = was })
}

// Where the daemon and the containers run decides on the network of an agent and on its
// way to the tools. An agent never gets the network of the machine by itself.
func TestTheNetworkOfAnAgentAndItsWayToTheTools(t *testing.T) {
	exe, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	const image = "/usr/local/bin/chepherd"
	for _, c := range []struct {
		name            string
		engine          ContainerRuntime
		system          string // "" is linux
		docker          string // what `docker info` says
		beside          bool
		network, url    string // of the person
		wantNetwork     string // "" is none, so the one of podman or docker
		wantURL         string
		socket          bool
		program, listen string
	}{
		{name: "podman", engine: &PodmanRuntime{}, wantURL: "ws://127.0.0.1:9095/mcp/ws", socket: true, program: exe},
		{name: "docker", engine: &DockerRuntime{}, wantURL: "ws://127.0.0.1:9095/mcp/ws", socket: true, program: exe},
		{name: "podman, the daemon in its container", engine: &PodmanRuntime{}, beside: true, listen: "0.0.0.0:9095",
			wantNetwork: "container:chepherd", wantURL: "ws://127.0.0.1:9095/mcp/ws", program: image},
		{name: "podman on a Mac", engine: &PodmanRuntime{}, system: "darwin", wantURL: "ws://host.containers.internal:9095/mcp/ws", program: image},
		{name: "docker on a Mac", engine: &DockerRuntime{}, system: "darwin", wantURL: "ws://host.docker.internal:9095/mcp/ws", program: image},
		{name: "Docker Desktop on Linux", engine: &DockerRuntime{}, docker: "Docker Desktop", wantURL: "ws://host.docker.internal:9095/mcp/ws", program: exe},
		{name: "no containers", engine: &BareExecRuntime{}, wantURL: "ws://127.0.0.1:9095/mcp/ws", program: exe},
		{name: "another network", engine: &PodmanRuntime{}, network: "host", wantNetwork: "host", wantURL: "ws://127.0.0.1:9095/mcp/ws", socket: true, program: exe},
		{name: "another network, the daemon in its container", engine: &PodmanRuntime{}, beside: true, network: "a-net",
			wantNetwork: "a-net", wantURL: "ws://127.0.0.1:9095/mcp/ws", program: image},
		{name: "another way", engine: &DockerRuntime{}, url: "ws://192.0.2.7:9090/mcp/ws", wantURL: "ws://192.0.2.7:9090/mcp/ws", program: exe},
	} {
		t.Run(c.name, func(t *testing.T) {
			if c.docker == "" {
				c.docker = "Ubuntu 26.04.1 LTS"
			}
			engines(t, "yes", c.docker)
			on(t, "linux")
			if c.system != "" {
				on(t, c.system)
			}
			t.Setenv("CHEPHERD_CONTAINER_NETWORK", c.network)
			t.Setenv("CHEPHERD_MCP_URL", c.url)
			if c.beside {
				inTheContainer(t)
			}
			r := &Runtime{stateDir: t.TempDir(), containerRuntime: c.engine, inVM: nameInVM(c.engine)}
			if r.mcpListenAddr = "127.0.0.1:9095"; c.listen != "" {
				r.mcpListenAddr = c.listen
			}
			var socket string
			if err := r.ShareTools(func(addr string) error {
				socket = strings.TrimPrefix(addr, "unix://")
				return os.WriteFile(socket, nil, 0o600)
			}); err != nil {
				t.Fatal(err)
			}
			if (socket != "") != c.socket {
				t.Fatalf("the tool server listens on the socket %q, want one: %v", socket, c.socket)
			}

			if c.url == "" { // else writeMCPConfig takes that
				if got := r.deriveAgentMCPURL(); got != c.wantURL {
					t.Errorf("the tools are at %s, want %s", got, c.wantURL)
				}
			}
			if got := r.agentsProgram(); c.program == image && got != image || c.program != image && got != exe {
				t.Errorf("the program in the container is %s, want %s", got, c.program)
			}

			agent := []string{"/usr/bin/claude", "--flag"}
			mounts, argv := r.withTools([]Mount{{"/work", "/work", "rw"}}, agent)
			want := agent
			if c.socket {
				want = append([]string{exe, "with-tools-port", "9095", "/run/agenity/tools.sock"}, agent...)
			}
			if !slices.Equal(argv, want) {
				t.Errorf("the container runs %q, want %q", argv, want)
			}
			if c.engine.Name() == "bare" {
				return
			}

			args, _ := c.engine.SpawnArgs("ann", t.TempDir(), "", "/work", mounts, argv, nil)
			line := strings.Join(args, " ")
			if n := strings.Count(line, "--network"); c.wantNetwork == "" && n != 0 || c.wantNetwork != "" && (n != 1 || !strings.Contains(line, " --network "+c.wantNetwork+" ")) {
				t.Errorf("want the network %q in: %s", c.wantNetwork, line)
			}
			if !strings.Contains(line, " --security-opt label=disable ") {
				t.Errorf("with SELinux it can use nothing that is mounted: %s", line)
			}
			if got := strings.Contains(line, exe+":"+exe+":ro"); got != (c.program == exe) {
				t.Errorf("this program is mounted: %v, in: %s", got, line)
			}
			dir := filepath.Join(r.stateDir, "tools", "mounted")
			if got := strings.Contains(line, " -v "+dir+":/run/agenity:ro "); got != c.socket {
				t.Errorf("the folder of the socket is mounted: %v, in: %s", got, line)
			}
			if !c.socket {
				return
			}
			// An agent without a folder of its own has only this mount.
			if args, _ = c.engine.SpawnArgs("ann", t.TempDir(), "", "/work", mounts[1:], argv, nil); !slices.Contains(args, dir+":/run/agenity:ro") {
				t.Errorf("the only mount: %q", args)
			}
			// The agents' user in a container is somebody else, and has to reach it. The
			// other users of this machine must not.
			for path, mode := range map[string]os.FileMode{filepath.Dir(dir): 0o700, dir: 0o755, filepath.Join(dir, "tools.sock"): 0o666} {
				if info, err := os.Stat(path); err != nil || info.Mode().Perm() != mode {
					t.Errorf("%s: %v, %v, want %v", path, info, err, mode)
				}
			}
		})
	}
}

// When no socket can be made, the terminal and the start of an agent say what to do.
func TestWithoutASocketAnAgentDoesNotStartWithoutTools(t *testing.T) {
	engines(t, "yes", "yes")
	r, err := New(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	r.containerRuntime = &PodmanRuntime{}
	inTheTerminal := r.ShareTools(func(string) error { return errors.New("operation not supported") })
	_, _, err = r.Spawn(SpawnSpec{Name: "ann", AgentSlug: "claude-code", Cwd: t.TempDir()})
	for _, want := range []string{"agents in containers cannot reach Agenity's tools", filepath.Join(r.stateDir, "tools"), "operation not supported", "start Agenity with --state-dir"} {
		for _, err := range []error{inTheTerminal, err} {
			if err == nil || !strings.Contains(err.Error(), want) {
				t.Errorf("it says %v, without %q", err, want)
			}
		}
	}
	// With another way it needs no socket.
	t.Setenv("CHEPHERD_MCP_URL", "ws://192.0.2.7:9090/mcp/ws")
	if err := r.canStart(); err != nil {
		t.Error(err)
	}
}

func TestWithoutRootDockerSaysWhatToDo(t *testing.T) {
	engines(t, "", "[name=seccomp,profile=builtin name=rootless name=cgroupns]")
	r := &Runtime{containerRuntime: &DockerRuntime{}}
	if err := r.canStart(); err == nil || !strings.Contains(err.Error(), "use podman, or the docker service of the system") {
		t.Errorf("it says %v", err)
	}
	if r.containerRuntime = (&PodmanRuntime{}); r.canStart() != nil {
		t.Errorf("podman: %v", r.canStart())
	}
}

// docker is taken without the agent image too. Its own error speaks of a repository that
// does not exist and of a login.
func TestWithoutTheAgentImageDockerSaysHowToBuildIt(t *testing.T) {
	r, err := New(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	r.containerRuntime = &DockerRuntime{}
	engines(t, "yes", "yes")
	if err := r.canStart(); err != nil {
		t.Errorf("with the image: %v", err)
	}
	enginesDoing(t, map[string]string{"docker": `[ "$1" = image ] && echo "Error response from daemon: No such image: $3" >&2; [ "$1" != image ]`})
	if _, _, err := r.Spawn(SpawnSpec{Name: "ann", AgentSlug: "claude-code", Cwd: t.TempDir()}); err == nil || !strings.Contains(err.Error(), "build it with `docker build -t chepherd-agent:latest -f Dockerfile.agent .`") {
		t.Errorf("the answer is %v", err)
	}
	enginesDoing(t, map[string]string{"docker": `echo "Cannot connect to the Docker daemon" >&2; exit 1`})
	if err := r.canStart(); err != nil {
		t.Errorf("this is not about the image: %v", err)
	}
}

func TestTheCheckOfTheTools(t *testing.T) {
	for _, c := range []struct{ podman, docker, engine, says string }{
		{"exit 1", "exit 1", "", ""},
		{`[ "$1" = image ] || case "$*" in *" label=disable "*) echo 'the tools';; esac`, "exit 1", "podman", ""},
		{"exit 1", "echo 'the tools'", "docker", ""},
		{"exit 1", "echo something else", "docker", "something else"},
		{`[ "$1" = image ] || { echo 'no route to host' >&2; exit 7; }`, "exit 1", "podman", "no route to host"},
	} {
		enginesDoing(t, map[string]string{"podman": c.podman, "docker": c.docker})
		state := t.TempDir()
		engine, err := CheckTools(state)
		if engine != c.engine || (err != nil) != (c.says != "") || err != nil && !strings.Contains(err.Error(), c.says) {
			t.Errorf("podman does %q and docker %q: %q, %v", c.podman, c.docker, engine, err)
		}
		if left, err := os.ReadDir(state); err != nil || len(left) != 0 {
			t.Errorf("it leaves %v, %v", left, err)
		}
	}
}

// The path of a state folder may be longer than that of a socket may be.
func TestTheSocketMayLieInALongFolder(t *testing.T) {
	engines(t, "yes", "yes")
	r := &Runtime{stateDir: filepath.Join(t.TempDir(), strings.Repeat("a-long-name/", 12)), containerRuntime: &PodmanRuntime{}}
	if err := r.ShareTools(func(addr string) error {
		ln, err := net.Listen("unix", strings.TrimPrefix(addr, "unix://"))
		if err == nil {
			t.Cleanup(func() { ln.Close() })
		}
		return err
	}); err != nil {
		t.Fatal(err)
	}
	if info, err := os.Stat(filepath.Join(r.stateDir, "tools", "mounted", "tools.sock")); err != nil || info.Mode().Type() != os.ModeSocket {
		t.Errorf("%v, %v", info, err)
	}
}

// An image that only docker has is of no use to podman, which was taken then because
// it was asked first. Its containers did not start.
func TestPodmanIsTakenOnlyWithAnImageOfItsOwn(t *testing.T) {
	for _, c := range []struct{ podman, docker, want string }{{"yes", "yes", "podman"}, {"", "yes", "docker"}} {
		engines(t, c.podman, c.docker)
		if got := DetectRuntime().Name(); got != c.want {
			t.Errorf("podman has the image: %q, docker: %q: took %s, want %s", c.podman, c.docker, got, c.want)
		}
	}
}

// docker leaves the owner of a mounted folder as it is, and a person has not always the
// number of the user in the image.
func TestWithDockerAnAgentCanWriteWhatThePersonCan(t *testing.T) {
	engines(t, "yes", "yes")
	was := daemonUser
	t.Cleanup(func() { daemonUser = was })
	for uid, want := range map[int]string{1000: "", 0: "", 1001: " --user 1001:100 "} {
		daemonUser = func() (int, int) { return uid, 100 }
		args, _ := (&DockerRuntime{}).SpawnArgs("ann", t.TempDir(), "", "/work", nil, []string{"claude"}, nil)
		if line := strings.Join(args, " "); !strings.Contains(line, want) || want == "" && strings.Contains(line, "--user") {
			t.Errorf("for the user %d, want %q: %s", uid, want, line)
		}
	}
	on(t, "darwin") // there docker hands on the files as those of whoever asks
	daemonUser = func() (int, int) { return 501, 20 }
	if args, _ := (&DockerRuntime{}).SpawnArgs("ann", t.TempDir(), "", "/work", nil, []string{"claude"}, nil); slices.Contains(args, "--user") {
		t.Errorf("on a Mac: %q", args)
	}
}
