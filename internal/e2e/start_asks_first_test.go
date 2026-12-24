package e2e

import (
	"errors"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

// A podman that says yes to everything. $QUESTION is what the container does in which
// start.sh asks the image; what touches Agenity itself is noted in $CALLS.
const podmanAsked = `#!/bin/bash
case "$1 $2" in
"--version ") echo "podman version 3.4.4";;
"container inspect") ! grep -qs stop "$CALLS";;
"ps -aq") grep -qs stop "$CALLS" || echo 0123456789ab;;
"port chepherd") printf '8080/tcp -> 127.0.0.1:8083\n9090/tcp -> 127.0.0.1:9090\n';;
"image exists") [ "$3" != "$MISSING" ];;
"pull "*) echo "pull $2" >> "$CALLS"; [ "$MISSING" = elsewhere/agenity ];;
"build "*) echo build >> "$CALLS";;
"stop "* | "rm "*) echo stop >> "$CALLS";;
run*)
  if [[ " $* " == *" --name chepherd "* ]]; then echo start >> "$CALLS"
    [ "$PWD" -ef "$CLONE" ] && [[ " $* " == *" $PWD/web/dist:/app/web/dist:ro "* ]] || exit 125
  else eval "$QUESTION"; fi;;
esac
`

// cloneWithDashboard is a folder with the scripts and a built dashboard, and nothing else.
func cloneWithDashboard(t *testing.T) string {
	t.Helper()
	clone := t.TempDir()
	for _, name := range []string{"scripts/start.sh", "scripts/stop.sh", "Dockerfile.agent", "web/dist/app/index.html"} {
		text, err := os.ReadFile(filepath.Join(repository(t), name))
		if err != nil && !strings.HasPrefix(name, "web/") {
			t.Fatal(err)
		}
		if err := errors.Join(os.MkdirAll(filepath.Dir(filepath.Join(clone, name)), 0o755), os.WriteFile(filepath.Join(clone, name), text, 0o755)); err != nil {
			t.Fatal(err)
		}
	}
	return clone
}

// scripts/start.sh asks the image before it builds, stops or starts anything. An Agenity
// that runs goes on when the new image does not work here, whatever the reason is.
func TestStartAsksTheImageFirst(t *testing.T) {
	other, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer other.Close()
	_, taken, _ := net.SplitHostPort(other.Addr().String())
	const image, agents = "chepherd:latest", "chepherd-agent:latest"
	for _, c := range []struct {
		name, image, missing, question string
		port                           string
		calls                          string
		says                           []string
	}{
		{"it works", image, "", "echo 'Server: 4.9.3'", "", "stop start ", nil},
		{"it works, no agent image yet", image, agents, "true", "", "build stop start ", nil},
		{"an image from elsewhere, not here yet", "elsewhere/agenity", "elsewhere/agenity", "true", "", "pull elsewhere/agenity stop start ", nil},
		{"no dashboard", image, "web", "true", "", "", []string{"the dashboard is not built", "npm run build"}},
		{"another program has the port", image, agents, "true", taken, "", []string{"another program has port " + taken}},
		{"no number for the port", image, agents, "true", "dashboard", "", []string{"CHEPHERD_PORT is dashboard"}},
		{"a number too high for a port", image, agents, "true", "80830", "", []string{"CHEPHERD_PORT is 80830"}},
		{"the port of the tools", image, agents, "true", "9090", "", []string{"CHEPHERD_PORT is 9090"}},
		{"podman is too old", image, agents, "echo 'Error: server API version is too old. Client \"4.0.0\" server \"3.4.4\"' >&2; exit 125", "", "",
			[]string{"needs podman 4.0 or newer", "podman version 3.4.4", "agenity run --listen 127.0.0.1:8083 --state-dir ~/.local/state/chepherd --cwd ~/repos"}},
		{"the processor is too old", image, agents, "echo 'Fatal glibc error: CPU does not support x86-64-v2' >&2; exit 127", "", "",
			[]string{"does not work on this machine (exit 127)", "CPU does not support x86-64-v2"}},
		{"no answer", image, agents, "sleep 60", "", "", []string{"no answer within 60 seconds"}},
		{"no such image", image, image, "true", "", "pull chepherd:latest ", []string{"there is no image chepherd:latest"}},
	} {
		t.Run(c.name, func(t *testing.T) {
			timeout, err := exec.LookPath("timeout")
			if err != nil {
				t.Skip("no timeout here")
			}
			bin := t.TempDir()
			for name, text := range map[string]string{
				"podman": podmanAsked, "systemctl": "#!/bin/sh\n",
				"timeout": "#!/bin/bash\n[ \"$1 $2 $3\" = '-k 5 60' ] || exit 99\nexec " + timeout + " 1 \"${@:4}\"\n",
			} {
				if err := os.WriteFile(filepath.Join(bin, name), []byte(text), 0o755); err != nil {
					t.Fatal(err)
				}
			}
			calls := filepath.Join(bin, "calls")
			clone, elsewhere := cloneWithDashboard(t), t.TempDir()
			if c.missing == "web" {
				if err := os.RemoveAll(filepath.Join(clone, "web")); err != nil {
					t.Fatal(err)
				}
			}
			script, err := filepath.Rel(elsewhere, filepath.Join(clone, "scripts", "start.sh"))
			if err != nil {
				t.Fatal(err)
			}
			cmd := exec.Command("bash", script)
			cmd.Dir = elsewhere
			cmd.Env = append(os.Environ(), "PATH="+bin+":"+os.Getenv("PATH"), "HOME="+t.TempDir(), "CALLS="+calls, "CLONE="+clone,
				"QUESTION="+c.question, "MISSING="+c.missing, "CHEPHERD_IMAGE="+c.image, "CHEPHERD_PORT="+c.port, "CHEPHERD_AGENT_IMAGE=", "CHEPHERD_SKIP_AGENT_IMAGE_CHECK=")
			out, _ := cmd.CombinedOutput()
			want := 0
			if c.says != nil {
				want, c.says = 1, append(c.says, "An Agenity that is running was not touched.")
			}
			if code := cmd.ProcessState.ExitCode(); code != want {
				t.Errorf("exit %d, want %d", code, want)
			}
			for _, s := range c.says {
				if !strings.Contains(string(out), s) {
					t.Errorf("it does not say %q", s)
				}
			}
			b, _ := os.ReadFile(calls)
			got := strings.ReplaceAll(strings.ReplaceAll(string(b), "\n", " "), "stop stop ", "stop ")
			if got != c.calls {
				t.Errorf("it did %q, want %q", got, c.calls)
			}
			if t.Failed() {
				t.Logf("it said:\n%s", out)
			}
		})
	}
}
