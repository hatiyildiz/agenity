package runtime_test

import (
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/agenity-org/agenity/internal/runtime"
	"github.com/agenity-org/agenity/internal/runtimehttp"
)

// Real podman and the real Gitea. Not for the repository. It needs an image
// chepherd-agent:latest with git, scripts/agent-entrypoint.sh and USER agent.
//
//	as root, CHEPHERD_CONTAINER_NETWORK=bridge ZZ_ADDRESS=gitea
//	as a plain user, CHEPHERD_CONTAINER_NETWORK=host ZZ_ADDRESS=unshare ZZ_AGENITY=<the built program>

func zzStart(t *testing.T, state string) (*runtime.Runtime, *runtimehttp.Server) {
	t.Helper()
	rt, err := runtime.New(state)
	if err != nil {
		t.Fatal(err)
	}
	if n := rt.ContainerRuntime().Name(); n != "podman" {
		t.Fatalf("container runtime %q", n)
	}
	return rt, runtimehttp.New(rt)
}

func zzRun(t *testing.T, name string, args ...string) string {
	t.Helper()
	out, err := exec.Command(name, args...).CombinedOutput()
	if err != nil {
		t.Errorf("%s: %v %s", name, err, out)
	}
	return string(out)
}

func zzWait(t *testing.T, what string, ok func() bool) {
	t.Helper()
	for range 90 {
		if ok() {
			t.Logf("RESULT %s: yes", what)
			return
		}
		time.Sleep(time.Second)
	}
	t.Errorf("RESULT %s: no", what)
}

const zzWork = `cd "$PWD"; echo $RANDOM > "$CHEPHERD_AGENT_NAME.txt"; git add "$CHEPHERD_AGENT_NAME.txt"; git -c user.name=a -c user.email=a@example.org commit -qm "$CHEPHERD_AGENT_NAME"; git fetch -q origin && git push -q origin "HEAD:refs/heads/$CHEPHERD_AGENT_NAME"; git status; sleep 60`

func TestZZAddressGitea(t *testing.T) {
	if os.Getenv("ZZ_ADDRESS") != "gitea" {
		t.Skip("no ZZ_ADDRESS=gitea")
	}
	state := t.TempDir()
	t.Cleanup(func() { _ = exec.Command("podman", "rm", "-f", "chepherd-gitea").Run() })
	info, err := runtime.EnsureEmbeddedGitea(state, "demo")
	if err != nil {
		t.Fatal(err)
	}
	clean := info.CloneURLForRepo("demo")
	config := filepath.Join(state, "workspaces", "embedded-demo", ".git", "config")
	rt, srv := zzStart(t, state)
	agent := func(name string) {
		body := `{"name":"` + name + `","agent":"sovereign-shell","team":"crew","provider_id":"embedded","cwd":"/home/chepherd/repos/demo/demo","agent_args":["-c",` + zzJSON(zzWork) + `]}`
		rec := httptest.NewRecorder()
		srv.Handler().ServeHTTP(rec, httptest.NewRequest(http.MethodPost, "/api/v1/sessions", strings.NewReader(body)))
		if rec.Code != http.StatusCreated {
			t.Fatalf("RESULT %s does not start: %d %s", name, rec.Code, rec.Body)
		}
		zzWait(t, name+" pushed to Gitea", func() bool {
			out, _ := exec.Command("git", "ls-remote", clean).CombinedOutput()
			return strings.Contains(string(out), "refs/heads/"+name)
		})
		rec = httptest.NewRecorder()
		srv.Handler().ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/v1/sessions", nil))
		b, err := os.ReadFile(config)
		if err != nil {
			t.Error(err)
		}
		t.Logf("RESULT %s: password in the API: %v, in .git/config: %v", name, strings.Contains(rec.Body.String(), info.AdminPass), strings.Contains(string(b), info.AdminPass))
		if strings.Contains(rec.Body.String()+string(b), info.AdminPass) {
			t.Error("RESULT the password can be read")
		}
		_ = rt.Stop(name)
	}
	agent("first")
	// As 0.9.5 left it.
	old := strings.Replace(clean, "http://", "http://chepherd-admin:"+info.AdminPass+"@", 1)
	zzRun(t, "git", "config", "--file", config, "remote.origin.url", old)
	zzRun(t, "git", "config", "--file", config, "--remove-section", "credential."+info.CloneURLBase)
	rt, srv = zzStart(t, state)
	agent("second")
}

func zzJSON(s string) string {
	return `"` + strings.NewReplacer(`\`, `\\`, `"`, `\"`, "\n", `\n`).Replace(s) + `"`
}

func TestZZAddressUnshare(t *testing.T) {
	if os.Getenv("ZZ_ADDRESS") != "unshare" {
		t.Skip("no ZZ_ADDRESS=unshare")
	}
	const address = "https://ada:marker@git.example.org/o/r.git"
	state, err := os.MkdirTemp("", "zz-")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = exec.Command("podman", "unshare", "rm", "-rf", state).Run() })
	workspaces := filepath.Join(state, "workspaces")
	old := filepath.Join(workspaces, runtime.SanitizeID(address))
	zzRun(t, "git", "init", "-q", old)
	if err := os.Chmod(old, 0o700); err != nil {
		t.Fatal(err)
	}
	rt, _ := zzStart(t, state)
	if _, _, err := rt.Spawn(runtime.SpawnSpec{Name: "first", AgentSlug: "sovereign-shell", Cwd: old, AgentArgs: []string{"-c", "echo work > work.txt; sleep 60"}}); err != nil {
		t.Fatal(err)
	}
	zzWait(t, "the agent works in the folder", func() bool {
		return exec.Command("podman", "unshare", "test", "-s", filepath.Join(old, "work.txt")).Run() == nil
	})
	_ = rt.Stop("first")
	// Until 0.9.5 such a clone was closed, and it belongs to the agents' user now.
	zzRun(t, "podman", "unshare", "chmod", "700", old)
	if _, _, err := rt.Spawn(runtime.SpawnSpec{Name: "first", AgentSlug: "sovereign-shell", Cwd: old, AgentArgs: []string{"-c", "echo again > restarted.txt; sleep 60"}}); err != nil {
		t.Fatalf("RESULT the first agent does not start again: %v", err)
	}
	zzWait(t, "the first agent works in the closed clone again", func() bool {
		return exec.Command("podman", "unshare", "test", "-s", filepath.Join(old, "restarted.txt")).Run() == nil
	})
	_ = rt.Stop("first")
	_, err = os.ReadFile(filepath.Join(old, ".git", "config"))
	t.Logf("RESULT the daemon reads the clone now: %v", err)
	zzRun(t, "podman", "unshare", "git", "config", "--file", filepath.Join(old, ".git", "config"), "remote.origin.url", address)

	runtime.CleanStateCommand = []string{os.Getenv("ZZ_AGENITY"), "clean-state"}
	rt, _ = zzStart(t, state)
	dir := old // it keeps its name
	told := 0
	for _, e := range rt.Events(0) {
		if e.Kind == "password_in_folder_name" && strings.Contains(e.Body, "https://git.example.org/o/r.git") && !strings.Contains(e.Body, "marker") {
			told++
		}
	}
	t.Logf("RESULT events about the folder, without the password: %d", told)
	if told != 1 {
		t.Error("RESULT want one event about the folder")
	}
	ps, err := runtime.LoadGitProviders(state)
	if err != nil || len(ps) != 1 || ps[0].User != "ada" || ps[0].Token != "marker" {
		t.Errorf("RESULT the password from the clone is not in the list of git servers (%d entries, %v)", len(ps), err)
	}
	c := zzRun(t, "podman", "unshare", "cat", filepath.Join(dir, ".git", "config"))
	w := zzRun(t, "podman", "unshare", "cat", filepath.Join(dir, "work.txt"))
	t.Logf("RESULT password in .git/config: %v, work kept: %v", strings.Contains(c, "marker"), w == "work\n")
	if strings.Contains(c, "marker") || w != "work\n" {
		t.Errorf("RESULT not clean: %s %s", c, w)
	}
	if _, _, err := rt.Spawn(runtime.SpawnSpec{Name: "second", AgentSlug: "sovereign-shell", Cwd: dir, AgentArgs: []string{"-c", "cat work.txt > again.txt; git config user.name x; printf 'protocol=https\nhost=git.example.org\n\n' | GIT_TERMINAL_PROMPT=0 git credential fill > login.txt; sleep 60"}}); err != nil {
		t.Fatal(err)
	}
	zzWait(t, "the next agent works in the folder and can write its settings", func() bool {
		out, _ := exec.Command("podman", "unshare", "cat", filepath.Join(dir, ".git", "config"), filepath.Join(dir, "again.txt")).Output()
		return strings.Contains(string(out), "name = x") && strings.Contains(string(out), "work\n")
	})
	zzWait(t, "git in the container knows the name and the password", func() bool {
		out, _ := exec.Command("podman", "unshare", "cat", filepath.Join(dir, "login.txt")).Output()
		return strings.Contains(string(out), "username=ada\npassword=marker\n")
	})
	zzWait(t, "the daemon still shows its branch and its address", func() bool {
		for _, info := range rt.List() {
			if info.Name == "second" {
				t.Logf("RESULT branch %q, address %q", info.Branch, info.RepoURL)
				return info.Branch != "" && info.RepoURL == "https://git.example.org/o/r"
			}
		}
		return false
	})
	_ = rt.Stop("second")
}
