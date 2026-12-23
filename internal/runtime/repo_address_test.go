package runtime

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestCutUserPart(t *testing.T) {
	for _, tc := range []struct{ address, clean, user, password string }{
		{"https://ada:secret@host/o/r.git", "https://host/o/r.git", "ada", "secret"},
		{"http://ada:secret@10.0.0.2:3000/o/r", "http://10.0.0.2:3000/o/r", "ada", "secret"},
		{"HTTPS://ada:secret@host/o/r", "HTTPS://host/o/r", "ada", "secret"},
		{"https://TOKEN@host/o/r", "https://host/o/r", "TOKEN", ""},
		{"https://:TOKEN@host/o/r", "https://host/o/r", "", "TOKEN"},
		{"https://ada:a%40b%2Fc+d@host/o/r", "https://host/o/r", "ada", "a@b/c+d"},
		{"https://ada:100%@host/o/r", "https://host/o/r", "ada", "100%"},
		{"https://ada:a:b@c@host/o/r", "https://host/o/r", "ada", "a:b@c"},
		{"https://ada:a/b#c?d@host/o/r", "https://host/o/r", "ada", "a/b#c?d"},
		{"https://ada:secret@host", "https://host", "ada", "secret"},
		{"github:https://ada:secret@host/o/r", "github:https://host/o/r", "ada", "secret"},
		// An @ behind the host is none of ours.
		{"https://ada:secret@host/o/r@v1", "https://host/o/r@v1", "ada", "secret"},
		{"https://host/@scope/r?q=a@b", "https://host/@scope/r?q=a@b", "", ""},
		{"https://host:8443/o/r@v1", "https://host:8443/o/r@v1", "", ""},
		{"https://[::1]:3000/o/r@v1", "https://[::1]:3000/o/r@v1", "", ""},
		// The user of ssh is no secret, and nothing works without it.
		{"git@host:o/r.git", "git@host:o/r.git", "", ""},
		{"ssh://git@host:22/o/r.git", "ssh://git@host:22/o/r.git", "", ""},
		{"git+ssh://git@host/o/r.git", "git+ssh://git@host/o/r.git", "", ""},
		{"ssh://git:secret@host/o/r.git", "ssh://git@host/o/r.git", "", ""},
		{"/home/ada/o@r", "/home/ada/o@r", "", ""},
		{"embedded", "embedded", "", ""},
		{"", "", "", ""},
	} {
		clean, user, password := CutUserPart(tc.address)
		if clean != tc.clean || user != tc.user || password != tc.password {
			t.Errorf("%s: %q, %q, %q; want %q, %q, %q", tc.address, clean, user, password, tc.clean, tc.user, tc.password)
		}
		if again := WithoutUser(clean); again != clean {
			t.Errorf("%s: a second cut gives %s", clean, again)
		}
	}
}

func put(t *testing.T, path, body string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(body), 0o644); err != nil {
		t.Fatal(err)
	}
}

func got(t *testing.T, path string) string {
	t.Helper()
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return string(b)
}

const oldConfig = "[remote \"origin\"]\n\turl = http://chepherd-admin:leakme@10.0.0.2:3000/chepherd-admin/demo.git\n"

// An agent can turn .git of its folder into a link to another repository.
func TestPrepareCloneFollowsNoLinkOut(t *testing.T) {
	own, clone := t.TempDir(), t.TempDir()
	put(t, filepath.Join(own, ".git", "config"), oldConfig)
	if err := os.Symlink(filepath.Join(own, ".git"), filepath.Join(clone, ".git")); err != nil {
		t.Fatal(err)
	}
	if _, _, err := prepareClone(clone, "http://10.0.0.2:3000"); err == nil {
		t.Error("no error")
	}
	if c := got(t, filepath.Join(own, ".git", "config")); c != oldConfig {
		t.Errorf("another repository was changed: %s", c)
	}
	if exists(filepath.Join(own, ".git", "info")) {
		t.Error("another repository got an exclude file")
	}
}

// With podman and a daemon outside a container, a clone belongs to the agents'
// user after the first start, and the daemon cannot write there.
func TestCleanStateWhereTheDaemonCannotWrite(t *testing.T) {
	if os.Getuid() == 0 {
		t.Skip("root can write everywhere")
	}
	state, bin := t.TempDir(), t.TempDir()
	const address = "https://ada:leakme@git.example.org/o/r.git"
	workspaces := filepath.Join(state, "workspaces")
	gitea := filepath.Join(workspaces, "embedded-demo")
	typed := filepath.Join(workspaces, SanitizeID(address))
	put(t, filepath.Join(gitea, ".git", "config"), oldConfig)
	put(t, filepath.Join(typed, ".git", "config"), "[remote \"origin\"]\n\turl = "+address+"\n")
	put(t, filepath.Join(state, "embedded-gitea", "credentials.json"), `{"clone_url_base":"http://10.0.0.2:3000","admin_pass":"leakme"}`)
	for path, mode := range map[string]os.FileMode{filepath.Join(gitea, ".git", "config"): 0o444, typed: 0} {
		if err := os.Chmod(path, mode); err != nil {
			t.Fatal(err)
		}
	}
	// Stand-ins: podman, which opens the folders as its namespace does, and the
	// program itself, which is this test binary with TestCleanStateProgram.
	program, calls := filepath.Join(bin, "agenity"), filepath.Join(bin, "calls")
	put(t, program, "#!/bin/sh\nCLEAN_STATE=1 exec '"+os.Args[0]+"' -test.run='^TestCleanStateProgram$' -- \"$@\"\n")
	put(t, filepath.Join(bin, "podman"), "#!/bin/sh\n[ \"$1\" = unshare ] || exit 0\necho \"$@\" >> '"+calls+"'\nshift\nchmod 700 '"+workspaces+"'/*\nchmod 600 '"+workspaces+"'/*/.git/config\nexec \"$@\"\n")
	for _, p := range []string{program, filepath.Join(bin, "podman")} {
		if err := os.Chmod(p, 0o755); err != nil {
			t.Fatal(err)
		}
	}
	t.Setenv("PATH", bin+string(os.PathListSeparator)+os.Getenv("PATH"))
	t.Setenv("CHEPHERD_FORCE_BAREEXEC", "")
	CleanStateCommand = []string{program, "clean-state"}
	t.Cleanup(func() { CleanStateCommand = nil })

	if _, err := New(state); err != nil {
		t.Fatal(err)
	}
	if want := "unshare " + program + " clean-state " + state + "\n"; got(t, calls) != want {
		t.Errorf("podman was called with %q, want %q", got(t, calls), want)
	}
	c := got(t, filepath.Join(gitea, ".git", "config"))
	if strings.Contains(c, "leakme") || !strings.Contains(c, `[credential "http://10.0.0.2:3000"]`) {
		t.Errorf("the clone of the embedded Gitea has %s", c)
	}
	if c := got(t, filepath.Join(WorkspaceDir(state, "https://git.example.org/o/r.git"), ".git", "config")); strings.Contains(c, "leakme") {
		t.Errorf("the other clone has %s", c)
	}
	if exists(typed) {
		t.Error("the folder with the password in its name is still there")
	}
}

// TestCleanStateProgram is `agenity clean-state <state folder>` for the test above.
func TestCleanStateProgram(t *testing.T) {
	if os.Getenv("CLEAN_STATE") == "" {
		t.Skip("run by TestCleanStateWhereTheDaemonCannotWrite")
	}
	if err := CleanState(os.Args[len(os.Args)-1]); err != nil {
		t.Fatal(err)
	}
}

// Two clones of one repository, one with the password in its name: both stay.
func TestCleanStateKeepsBothClones(t *testing.T) {
	state := t.TempDir()
	const address, clean = "https://ada:leakme@git.example.org/o/r.git", "https://git.example.org/o/r.git"
	for a, work := range map[string]string{address: "old", clean: "new"} {
		put(t, filepath.Join(WorkspaceDir(state, a), ".git", "config"), "[remote \"origin\"]\n\turl = "+a+"\n")
		put(t, filepath.Join(WorkspaceDir(state, a), "work.txt"), work)
	}
	if err := CleanState(state); err != nil {
		t.Fatal(err)
	}
	if w := got(t, filepath.Join(WorkspaceDir(state, clean), "work.txt")); w != "new" {
		t.Errorf("the clone of now has the work %q", w)
	}
	if w := got(t, filepath.Join(WorkspaceDir(state, clean)+"-2", "work.txt")); w != "old" {
		t.Errorf("the clone from before has the work %q", w)
	}
}
