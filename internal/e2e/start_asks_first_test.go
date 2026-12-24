package e2e

import (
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
"image exists") [ "$3" != "$MISSING" ];;
"pull "*) echo "pull $2" >> "$CALLS"; [ "$MISSING" = elsewhere/agenity ];;
"build "*) echo build >> "$CALLS";;
"stop "* | "rm "*) echo stop >> "$CALLS";;
run*)
  if [[ " $* " == *" --name chepherd "* ]]; then echo start >> "$CALLS"
  else eval "$QUESTION"; fi;;
esac
`

// scripts/start.sh asks the image before it builds, stops or starts anything. An Agenity
// that runs goes on when the new image does not work here, whatever the reason is.
func TestStartAsksTheImageFirst(t *testing.T) {
	script := filepath.Join(repository(t), "scripts", "start.sh")
	const image, agents = "chepherd:latest", "chepherd-agent:latest"
	for _, c := range []struct {
		name, image, missing, question string
		calls                          string
		says                           []string
	}{
		{"it works", image, "", "echo 'Server: 4.9.3'", "stop start ", nil},
		{"it works, no agent image yet", image, agents, "true", "build stop start ", nil},
		{"an image from elsewhere, not here yet", "elsewhere/agenity", "elsewhere/agenity", "true", "pull elsewhere/agenity stop start ", nil},
		{"podman is too old", image, agents, "echo 'Error: server API version is too old. Client \"4.0.0\" server \"3.4.4\"' >&2; exit 125", "",
			[]string{"needs podman 4.0 or newer", "podman version 3.4.4", "agenity run --listen 127.0.0.1:8083 --state-dir ~/.local/state/chepherd --cwd ~/repos"}},
		{"the processor is too old", image, agents, "echo 'Fatal glibc error: CPU does not support x86-64-v2' >&2; exit 127", "",
			[]string{"does not work on this machine (exit 127)", "CPU does not support x86-64-v2"}},
		{"no answer", image, agents, "sleep 60", "", []string{"no answer within 60 seconds"}},
		{"no such image", image, image, "true", "pull chepherd:latest ", []string{"there is no image chepherd:latest"}},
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
			cmd := exec.Command("bash", script)
			cmd.Dir = t.TempDir()
			cmd.Env = append(os.Environ(), "PATH="+bin+":"+os.Getenv("PATH"), "HOME="+t.TempDir(), "CALLS="+calls,
				"QUESTION="+c.question, "MISSING="+c.missing, "CHEPHERD_IMAGE="+c.image, "CHEPHERD_PORT=", "CHEPHERD_AGENT_IMAGE=", "CHEPHERD_SKIP_AGENT_IMAGE_CHECK=")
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
