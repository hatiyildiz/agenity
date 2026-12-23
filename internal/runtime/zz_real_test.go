package runtime

import (
	"io"
	"os"
	"os/exec"
	"strings"
	"testing"

	"github.com/creack/pty"
)

// Real podman, podman --remote or docker. All values are made up.
func TestZZReal(t *testing.T) {
	var rt ContainerRuntime
	switch os.Getenv("ZZ_ENGINE") {
	case "podman":
		rt = &PodmanRuntime{}
	case "docker":
		rt = &DockerRuntime{}
	default:
		t.Skip("no ZZ_ENGINE")
	}
	custom := "marker-custom line one\nline two 'quoted' \"double\" $HOME `id` end"
	want := map[string]string{
		"GITHUB_TOKEN":   "marker-known",
		"CHEPHERD_TOKEN": "marker-own",
		"MY_CUSTOM":      custom,
		"DOCKER_HOST":    "tcp://marker.invalid:1",
		"CONTAINER_HOST": "tcp://marker.invalid:1",
		"HTTPS_PROXY":    "http://marker.invalid:1",
		"PATH":           "/marker/bin:/usr/bin:/bin",
		"HOME":           "/home/agent",
	}
	env := os.Environ()
	for k, v := range want {
		if k != "HOME" {
			env = append(env, k+"="+v)
		}
	}
	env = append(env, " ZZ_BLANK=marker-blank", "ZZ_STAR*=marker-star", "BASH_FUNC_zz%%=() { echo marker-func; }")
	want["ZZ_BLANK"] = "marker-blank"
	args, clientEnv := rt.SpawnArgs("probe", t.TempDir(), t.TempDir(), t.TempDir(), []string{"/usr/bin/env", "-0"}, env)
	if line := strings.Join(args, " "); strings.Contains(line, "marker") {
		t.Errorf("a value is on the command line: %s", line)
	}
	t.Logf("client: %s", strings.Join(args[:6], " "))
	cmd := exec.Command(args[0], args[1:]...)
	cmd.Env = clientEnv
	f, err := pty.Start(cmd)
	if err != nil {
		t.Fatal(err)
	}
	b, _ := io.ReadAll(f)
	werr := cmd.Wait()
	got := map[string]string{}
	for _, e := range strings.Split(strings.ReplaceAll(string(b), "\r\n", "\n"), "\x00") {
		if k, v, ok := strings.Cut(e, "="); ok {
			got[strings.TrimSpace(k)] = v
		}
	}
	if werr != nil {
		t.Errorf("the container ended with %v: %.600s", werr, b)
	}
	for k, v := range want {
		if got[k] != v {
			t.Errorf("RESULT %s: got %q, want %q", k, got[k], v)
		} else {
			t.Logf("RESULT %s arrived", k)
		}
	}
	for k := range got {
		if strings.HasPrefix(k, envCarrier) {
			t.Errorf("RESULT %s is left over in the agent", k)
		}
	}
}

func TestZZGitea(t *testing.T) {
	if os.Getenv("ZZ_GITEA") == "" {
		t.Skip("no ZZ_GITEA")
	}
	dir := t.TempDir()
	try := func(step, repo string) string {
		info, err := EnsureEmbeddedGitea(dir, repo)
		if err != nil {
			t.Fatalf("RESULT %s: %v", step, err)
		}
		out, err := exec.Command("git", "ls-remote", info.CloneURLForRepo(repo)).CombinedOutput()
		t.Logf("RESULT %s: password of %d characters, ls-remote error=%v, main found=%v", step, len(info.AdminPass), err, strings.Contains(string(out), "refs/heads/main"))
		if err != nil || !strings.Contains(string(out), "refs/heads/main") {
			t.Errorf("RESULT %s does not work", step)
		}
		return info.AdminPass
	}
	first := try("first start", "one")
	_ = exec.Command("podman", "rm", "-f", giteaContainerName).Run()
	giteaCached = nil
	if again := try("new container, same data", "two"); again != first {
		t.Errorf("RESULT the password changed")
	}
	_ = exec.Command("podman", "rm", "-f", giteaContainerName).Run()
}
