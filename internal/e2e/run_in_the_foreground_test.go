package e2e

import (
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"syscall"
	"testing"
	"time"

	"github.com/creack/pty"
)

// onTerminal starts the program as a person does, and returns their keys. What the
// person sees goes into its log.
func (d *startedDaemon) onTerminal() (keys *os.File) {
	d.t.Helper()
	seen, err := os.Create(d.log)
	if err != nil {
		d.t.Fatal(err)
	}
	keys, err = pty.StartWithSize(d.cmd, &pty.Winsize{Rows: 30, Cols: 120})
	if err != nil {
		d.t.Fatal(err)
	}
	d.t.Cleanup(func() { _, _ = keys.Close(), seen.Close() })
	d.started()
	go func() { _, _ = io.Copy(seen, keys) }()
	return keys
}

// shows waits until want is on the terminal.
func (d *startedDaemon) shows(want string) {
	d.t.Helper()
	for end := time.Now().Add(20 * time.Second); !strings.Contains(d.output(), want); time.Sleep(10 * time.Millisecond) {
		if time.Now().After(end) {
			d.t.Fatalf("no %q after 20 seconds, only %q", want, d.output())
		}
	}
}

func TestARunOnATerminalEndsWithItsAgents(t *testing.T) {
	bin, dir := buildDaemon(t), t.TempDir()
	agent, agents, signIn := filepath.Join(dir, "agent"), filepath.Join(dir, "agents.json"), filepath.Join(dir, ".claude/.credentials.json")
	rows, _ := json.Marshal([]map[string]string{{"slug": "claude-code", "binary": agent}})
	mkdir(t, filepath.Dir(signIn))
	for file, content := range map[string]string{
		// It outlives its terminal, so only whoever stops it ends it.
		agent:  "#!/bin/sh\ntrap '' HUP\necho $$ > \"" + dir + "/pid\"\nexec sleep 600\n",
		agents: string(rows),
		signIn: `{"claudeAiOauth":{"accessToken":"x","expiresAt":9999999999999}}`,
	} {
		if err := os.WriteFile(file, []byte(content), 0o700); err != nil {
			t.Fatal(err)
		}
	}
	for name, end := range map[string]func(d *startedDaemon, keys *os.File){
		"Ctrl-C":  func(_ *startedDaemon, keys *os.File) { _, _ = keys.WriteString("\x03") },
		"SIGINT":  func(d *startedDaemon, _ *os.File) { _ = d.cmd.Process.Signal(syscall.SIGINT) },
		"SIGTERM": func(d *startedDaemon, _ *os.File) { _ = d.cmd.Process.Signal(syscall.SIGTERM) },
	} {
		t.Run(name, func(t *testing.T) {
			d := newDaemon(t, bin, t.TempDir(), []string{"HOME=" + dir, "CHEPHERD_AGENTS_PATH=" + agents})
			keys := d.onTerminal()
			d.shows("Press Ctrl-C to stop")
			file := regexp.MustCompile(`Sign-in token: in the file (\S+)`).FindStringSubmatch(d.output())
			if file == nil {
				t.Fatalf("it does not say where the token is: %s", d.output())
			}
			token, err := os.ReadFile(file[1])
			if err != nil {
				t.Fatal(err)
			}
			if code := d.ask(http.MethodPost, "http://"+d.http+"/api/v1/sessions", `{"name":"ada","agent":"claude-code"}`, string(token)); code/100 != 2 {
				t.Fatalf("the start of an agent answers %d: %s", code, d.output())
			}
			pid := pidIn(t, filepath.Join(dir, "pid"))
			if err := syscall.Kill(pid, 0); err != nil {
				t.Fatalf("the agent does not run: %v", err)
			}

			start := time.Now()
			end(d, keys)
			select {
			case <-d.ended:
			case <-time.After(20 * time.Second):
				t.Fatal("it still runs after 20 seconds")
			}
			t.Logf("it ended after %v", time.Since(start).Round(time.Millisecond))
			if code := d.cmd.ProcessState.ExitCode(); code != 0 {
				t.Errorf("exit code %d", code)
			}
			if err := syscall.Kill(pid, 0); !errors.Is(err, syscall.ESRCH) {
				t.Errorf("the agent still runs: %v", err)
				_ = syscall.Kill(pid, syscall.SIGKILL)
			}
		})
	}
}

// pidIn waits for the process number in the file, and takes the file away.
func pidIn(t *testing.T, file string) int {
	t.Helper()
	for end := time.Now().Add(20 * time.Second); time.Now().Before(end); time.Sleep(10 * time.Millisecond) {
		text, _ := os.ReadFile(file)
		if pid, err := strconv.Atoi(strings.TrimSpace(string(text))); err == nil {
			_ = os.Remove(file)
			return pid
		}
	}
	t.Fatalf("nobody has written %s", file)
	return 0
}

func TestTheStartNamesTheDashboardOnlyWhenItIsThere(t *testing.T) {
	bin, web, state := buildDaemon(t), t.TempDir(), t.TempDir()
	mkdir(t, filepath.Join(web, "app"))
	if err := os.WriteFile(filepath.Join(web, "app/index.html"), []byte("<title>the dashboard</title>"), 0o600); err != nil {
		t.Fatal(err)
	}
	const token = "the-token-of-the-start-before"
	if err := os.WriteFile(filepath.Join(state, "auth.printed"), []byte(token), 0o600); err != nil {
		t.Fatal(err)
	}
	dashboard := regexp.MustCompile(`http://\S+/app/`)

	with := newDaemon(t, bin, state, nil, "--web-dir", web)
	with.onTerminal()
	with.shows("Press Ctrl-C to stop")
	address := dashboard.FindString(with.output())
	if address == "" {
		t.Fatalf("it does not name the dashboard: %s", with.output())
	}
	if code := with.ask(http.MethodGet, address, "", ""); code != http.StatusOK {
		t.Errorf("%s answers %d", address, code)
	}
	if strings.Contains(with.output(), token) {
		t.Errorf("the token itself is on the terminal: %s", with.output())
	}
	with.stop()

	without := newDaemon(t, bin, state, nil)
	without.onTerminal()
	without.shows("Press Ctrl-C to stop")
	if address := dashboard.FindString(without.output()); address != "" || !strings.Contains(without.output(), "npm run build") {
		t.Errorf("it names %q, or does not say how to get the dashboard: %s", address, without.output())
	}
}
