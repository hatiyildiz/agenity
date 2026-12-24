package e2e

import (
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

// docker without containers: it runs the command of an agent on this machine, with the
// folder that is mounted at /run/agenity in its place. $OUT gets the command line.
const dockerStandIn = `#!/bin/bash
[ "$1" = run ] || { echo Linux; exit 0; }
echo "$*" >> "$OUT"; shift
while [[ "$1" == -* ]]; do
  case "$1" in
  -v) [[ "$2" == *:/run/agenity:ro ]] && tools=${2%:/run/agenity:ro}; shift 2;;
  -e|--name|--network|--workdir|--user|--security-opt) shift 2;;
  --entrypoint) program=$2; shift 2;;
  *) shift;;
  esac
done
shift
exec $program "${@/#\/run\/agenity/$tools}"
`

// The program as a person starts it, with docker on the machine: an agent gets no network
// of the machine, and the command in its settings finds the tools on 127.0.0.1 there. Here
// both have one 127.0.0.1, so the tool server listens on another address.
func TestAnAgentInAContainerFindsTheTools(t *testing.T) {
	if runtime.GOOS != "linux" {
		t.Skip("elsewhere containers run in a virtual machine")
	}
	bin, tools := buildDaemon(t), t.TempDir()
	// A short one: here the socket is reached through its real path, which may have 107
	// characters. In a container that is short.
	state, err := os.MkdirTemp("", "s")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = os.RemoveAll(state) })
	state, _ = filepath.EvalSymlinks(state)
	if err := os.WriteFile(filepath.Join(tools, "docker"), []byte(dockerStandIn), 0o755); err != nil {
		t.Fatal(err)
	}
	// podman is there too, without the agent image.
	if err := os.WriteFile(filepath.Join(tools, "podman"), []byte("#!/bin/sh\nexit 1\n"), 0o755); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = exec.Command("pkill", "-f", bin+" with-tools-port").Run() }) // it ends with the container
	port, ran := freeTCPPort(t), filepath.Join(tools, "ran")
	d := startDaemon(t, bin, state, []string{
		"CHEPHERD_FORCE_BAREEXEC=", "OUT=" + ran, "PATH=" + tools + string(os.PathListSeparator) + os.Getenv("PATH"),
	}, "--mcp-listen", fmt.Sprintf("127.0.0.2:%d", port))
	d.serves(d.http, "/healthz")
	b, err := os.ReadFile(filepath.Join(state, "auth.printed"))
	if err != nil {
		t.Fatal(err)
	}
	token := strings.TrimSpace(string(b))

	work := t.TempDir()
	req, _ := http.NewRequest(http.MethodPost, "http://"+d.http+"/api/v1/sessions", strings.NewReader(fmt.Sprintf(`{"name":"ann","agent":"sovereign-shell","cwd":%q}`, work)))
	req.Header.Set("Authorization", "Bearer "+token)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	answer, _ := io.ReadAll(resp.Body)
	resp.Body.Close()
	if resp.StatusCode/100 != 2 {
		t.Fatalf("the start: %d %s\n%s", resp.StatusCode, answer, d.output())
	}

	doctor := exec.Command(bin, "doctor")
	doctor.Env = d.cmd.Env
	if out, _ := doctor.CombinedOutput(); !strings.Contains(string(out), "a container of docker reaches them") {
		t.Errorf("doctor says:\n%s", out)
	}

	address := fmt.Sprintf("127.0.0.1:%d", port)
	for limit := time.Now().Add(20 * time.Second); ; time.Sleep(100 * time.Millisecond) {
		c, err := net.Dial("tcp", address)
		if err == nil {
			c.Close()
			break
		}
		if time.Now().After(limit) {
			t.Fatalf("nothing opened the port of the tools for the agent: %v\n%s", err, d.output())
		}
	}
	// Ctrl-C in the terminal of the agent is not for the process that opened it.
	if out, err := exec.Command("pgrep", "-f", bin+" with-tools-port").Output(); err != nil {
		t.Errorf("that process: %v", err)
	} else if pid := strings.TrimSpace(string(out)); pid != "" {
		if sid, err := exec.Command("ps", "-o", "sid=", "-p", pid).Output(); err != nil || strings.TrimSpace(string(sid)) != pid {
			t.Errorf("process %s is in the session %s (%v)", pid, sid, err)
		}
	}
	line, err := os.ReadFile(ran)
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(string(line), "--network") {
		t.Errorf("the agent did not get docker's own network: %s", line)
	}

	b, err = os.ReadFile(filepath.Join(state, "sessions", "ann", ".mcp.json"))
	if err != nil {
		t.Fatal(err)
	}
	var settings struct {
		Servers map[string]struct {
			Command string
			Args    []string
			Env     map[string]string
		} `json:"mcpServers"`
	}
	if err := json.Unmarshal(b, &settings); err != nil {
		t.Fatal(err)
	}
	server, ok := settings.Servers["agenity"]
	if !ok || !strings.Contains(strings.Join(server.Args, " "), "ws://"+address+"/") {
		t.Fatalf("the settings of the agent do not name %s: %s", address, b)
	}
	for _, c := range []struct {
		token string
		found bool
	}{{token, true}, {"wrong", false}} {
		bridge := exec.Command(server.Command, server.Args...)
		bridge.Env = append(os.Environ(), "CHEPHERD_TOKEN="+c.token, "CHEPHERD_AGENT_NAME=ann")
		in, err := bridge.StdinPipe()
		if err != nil {
			t.Fatal(err)
		}
		out, err := bridge.StdoutPipe()
		if err != nil {
			t.Fatal(err)
		}
		if err := bridge.Start(); err != nil {
			t.Fatal(err)
		}
		end := time.AfterFunc(20*time.Second, func() { _ = bridge.Process.Kill() })
		fmt.Fprintln(in, `{"jsonrpc":"2.0","id":1,"method":"tools/list"}`)
		answer := make([]byte, 1<<20)
		n, _ := io.ReadAtLeast(out, answer, 2000)
		_ = in.Close()
		_ = bridge.Process.Kill()
		_ = bridge.Wait()
		end.Stop()
		if got := strings.Contains(string(answer[:n]), "send_to_session"); got != c.found {
			t.Errorf("with the token of the agent: %v; got tools: %v, %.500s\n%s", c.found, got, answer[:n], d.output())
		}
	}
}
