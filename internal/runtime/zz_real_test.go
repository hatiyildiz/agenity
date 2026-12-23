package runtime

import (
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"github.com/creack/pty"
)

// Real podman, podman --remote or docker. All values are made up. Everything is
// readable and writable for everybody, so that what an agent cannot see or do is
// the work of the mounts and not of the permissions.
func zzEngine(t *testing.T) (*Runtime, string, string) {
	t.Helper()
	var rt ContainerRuntime
	switch os.Getenv("ZZ_ENGINE") {
	case "podman":
		rt = &PodmanRuntime{}
	case "docker":
		rt = &DockerRuntime{}
	default:
		t.Skip("no ZZ_ENGINE")
	}
	home, err := filepath.EvalSymlinks(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	state := filepath.Join(home, ".local/state/chepherd")
	t.Setenv("CHEPHERD_FORCE_BAREEXEC", "1")
	for path, body := range map[string]string{
		"auth.printed": "marker-hidden", "vault.json": "marker-hidden", "vault.key": "marker-hidden",
		"sessions/other/.mcp.json": "marker-hidden", "sessions/probe/.mcp.json": "marker-own-settings", "agents/other/home/talk": "marker-hidden",
		"workspaces/clone/README": "marker-clone", "../other/file": "marker-other", "../../../repos/a/sub/README": "marker-repo",
	} {
		path = filepath.Join(state, path)
		if err := os.MkdirAll(filepath.Dir(path), 0o777); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, []byte(body), 0o666); err != nil {
			t.Fatal(err)
		}
	}
	r, err := New(state)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(r.Close)
	r.containerRuntime = rt
	if err := exec.Command("chmod", "-R", "a+rwX", home).Run(); err != nil {
		t.Fatal(err)
	}
	return r, home, state
}

// zzRun starts a container as Spawn does and returns what the script printed.
func zzRun(t *testing.T, r *Runtime, name string, spec SpawnSpec, script string) string {
	t.Helper()
	if err := r.settleFolder(&spec); err != nil {
		t.Fatal(err)
	}
	mounts, err := r.mounts(name, spec.folder)
	if err != nil {
		t.Fatal(err)
	}
	if err := exec.Command("chmod", "-R", "a+rwX", filepath.Join(r.stateDir, "agents")).Run(); err != nil {
		t.Fatal(err)
	}
	env := append(os.Environ(), "CHEPHERD_MCP_CONFIG="+filepath.Join(r.stateDir, "sessions/probe/.mcp.json"))
	args, clientEnv := r.containerRuntime.SpawnArgs(name, t.TempDir(), t.TempDir(), spec.Cwd, mounts, []string{"/bin/sh", "-c", script}, env)
	cmd := exec.Command(args[0], args[1:]...)
	cmd.Env = clientEnv
	f, err := pty.Start(cmd)
	if err != nil {
		t.Fatal(err)
	}
	b, _ := io.ReadAll(f)
	if err := cmd.Wait(); err != nil {
		t.Errorf("RESULT the container ended with %v: %.900s", err, b)
	}
	_ = r.containerRuntime.StopContainer(name)
	return strings.ReplaceAll(string(b), "\r\n", "\n")
}

func TestZZHomeAsFolder(t *testing.T) {
	r, home, state := zzEngine(t)
	out := zzRun(t, r, "probe", SpawnSpec{Cwd: home}, fmt.Sprintf(`
H='%s'; S='%s'
echo "in the state folder: $(ls -A "$S" | tr '\n' ' ')"
echo "in sessions: $(ls -A "$S/sessions" | tr '\n' ' ')"
if grep -rq marker-hidden "$H" 2>/dev/null; then echo BAD a secret is visible; grep -rl marker-hidden "$H"; else echo OK no secret is visible; fi
grep -q marker-own-settings "$S/sessions/probe/.mcp.json" && echo OK own settings
grep -q marker-clone "$S/workspaces/clone/README" && echo OK clone
grep -q marker-other "$S/../other/file" && echo OK the folder next to it
grep -q marker-repo "$H/repos/a/sub/README" && echo OK repository
echo x > "$S/workspaces/clone/new" && echo OK the clone can be written
echo x > "$H/new" && echo OK the home can be written
mv "$H/repos" "$H/repos2" && mv "$H/repos2" "$H/repos" && echo OK another folder can be moved
for f in .local .local/state .local/state/chepherd; do
  if mv "$H/$f" "$H/$f-moved" 2>/dev/null; then echo "BAD $f can be moved"; else echo "OK $f cannot be moved"; fi
done
if umount "$S" 2>/dev/null; then echo BAD the cover can be taken away; else echo OK the cover stays; fi
if echo x > "$S/new" 2>/dev/null; then echo BAD the cover can be written; else echo OK the cover cannot be written; fi
`, home, state))
	t.Logf("RESULT home as folder:\n%s", out)
	if n := strings.Count(out, "OK "); n != 13 || strings.Contains(out, "BAD ") {
		t.Errorf("RESULT %d of 13 are OK", n)
	}
	for _, file := range []string{"auth.printed", "vault.json", "vault.key"} {
		if b, err := os.ReadFile(filepath.Join(state, file)); string(b) != "marker-hidden" {
			t.Errorf("RESULT %s changed on the machine: %q %v", file, b, err)
		}
	}
}

// An agent that begins further down in the folder of another one.
func TestZZBelowAFolder(t *testing.T) {
	r, home, _ := zzEngine(t)
	a := filepath.Join(home, "repos/a")
	spec := SpawnSpec{Cwd: filepath.Join(a, "sub"), folder: folder{at: a, real: a}}
	out := zzRun(t, r, "probe-below", spec, `pwd; cat README; echo; ls -A ..`)
	t.Logf("RESULT below a folder:\n%s", out)
	if !strings.Contains(out, spec.Cwd) || !strings.Contains(out, "marker-repo") {
		t.Error("RESULT it does not begin there")
	}
}

func TestZZLongestName(t *testing.T) {
	r, home, _ := zzEngine(t)
	out := zzRun(t, r, strings.Repeat("n", maxNameBytes), SpawnSpec{Cwd: filepath.Join(home, "repos/a")}, `echo started`)
	t.Logf("RESULT longest name: %s", out)
	if !strings.Contains(out, "started") {
		t.Error("RESULT a container with the longest name does not start")
	}
}

// A real agent makes links in its folder, from inside its container, to places
// that only the machine has.
func TestZZLinksOfAnAgent(t *testing.T) {
	r, home, state := zzEngine(t)
	repo := filepath.Join(home, "repos/a")
	secret := filepath.Join(home, "private")
	if err := os.WriteFile(secret, []byte("marker-private"), 0o666); err != nil {
		t.Fatal(err)
	}
	spec := SpawnSpec{Cwd: repo}
	if err := r.settleFolder(&spec); err != nil {
		t.Fatal(err)
	}
	if err := r.worksIn(spec.folder.real); err != nil {
		t.Fatal(err)
	}
	out := zzRun(t, r, "probe-links", spec, fmt.Sprintf(`
cd '%s' && ln -s '%s' out && ln -s '%s' key && ln -s sub/README in && ln -s ../private up && mkdir -p .git && ln -s '%s' .git/config && ls -la && echo made
`, repo, secret, filepath.Join(state, "vault.key"), secret))
	t.Logf("RESULT the agent made:\n%s", out)
	if !strings.Contains(out, "made") {
		t.Fatal("RESULT no links")
	}
	for _, name := range []string{"out", "key", "up", ".git/config"} {
		if b, err := r.ReadFile(filepath.Join(repo, name)); err == nil {
			t.Errorf("RESULT BAD the daemon read %s: %q", name, b)
		}
		if err := r.writeFile(filepath.Join(repo, name), []byte("overwritten"), 0o755, 0o644); err != nil {
			t.Logf("RESULT writing to %s: %v", name, err)
		}
	}
	if b, err := r.ReadFile(filepath.Join(repo, "in")); err != nil || string(b) != "marker-repo" {
		t.Errorf("RESULT BAD a link inside the folder does not count: %q, %v", b, err)
	}
	for path, want := range map[string]string{secret: "marker-private", filepath.Join(state, "vault.key"): "marker-hidden"} {
		if b, err := os.ReadFile(path); err != nil || string(b) != want {
			t.Errorf("RESULT BAD %s holds %q now, %v", path, b, err)
		}
	}
	t.Log("RESULT links judged")
}
