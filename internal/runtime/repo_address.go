package runtime

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"slices"
	"strconv"
	"strings"
)

// CutUserPart takes the user part out of the address of a repository:
// https://user:password@host/path becomes https://host/path. An address for ssh
// keeps its user, which is no secret there (git@host:path, ssh://git@host/path).
// The text may hold more than the address, such as "github:https://…".
func CutUserPart(address string) (clean, user, password string) {
	before, rest, found := strings.Cut(address, "://")
	if !found {
		return address, "", ""
	}
	end := strings.IndexAny(rest, "/?#")
	if end < 0 {
		end = len(rest)
	}
	at := strings.LastIndexByte(rest[:end], '@')
	if host, port, _ := strings.Cut(rest[:end], ":"); at < 0 && !strings.HasPrefix(host, "[") && strings.Trim(port, "0123456789") != "" {
		// No port is like that: it is a password with one of these three in it.
		at = strings.LastIndexByte(rest, '@')
	}
	if at < 0 {
		return address, "", ""
	}
	user, password, _ = strings.Cut(rest[:at], ":")
	if scheme := strings.ToLower(before); strings.HasSuffix(scheme, "ssh") || strings.HasSuffix(scheme, "ssh+git") {
		return before + "://" + user + rest[at:], "", ""
	}
	return before + "://" + rest[at+1:], unescape(user), unescape(password)
}

func unescape(s string) string {
	if plain, err := url.PathUnescape(s); err == nil {
		return plain
	}
	return s
}

// WithoutUser is the address without its user part, for everything that is
// shown, stored or handed on.
func WithoutUser(address string) string {
	clean, _, _ := CutUserPart(address)
	return clean
}

// CleanAddress takes the user part out of what a person typed for a git server.
// Its password becomes the token, which is stored encrypted, unless there is one.
func (p *GitProvider) CleanAddress() (changed bool) {
	was := *p
	var user, password string
	p.RepoURL, user, password = CutUserPart(p.RepoURL)
	p.ID, p.DisplayName = WithoutUser(p.ID), WithoutUser(p.DisplayName)
	switch {
	case p.Token != "" || p.TokenCipher != "":
	case password != "":
		p.User, p.Token = user, password
	default:
		p.Token = user // https://TOKEN@host
	}
	return *p != was
}

// SanitizeID makes a name for a folder out of an address or a name.
func SanitizeID(id string) string {
	var b strings.Builder
	for _, c := range id {
		if (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_' {
			b.WriteRune(c)
		} else {
			b.WriteRune('-')
		}
	}
	return b.String()
}

// WorkspaceDir is the folder of the clone of a repository.
func WorkspaceDir(stateDir, address string) string {
	return filepath.Join(stateDir, "workspaces", SanitizeID(address))
}

// giteaHelper gives git the password of the embedded Gitea. The settings of a
// clone only name the variable; the agent gets its value as it gets the tokens
// of the other git servers.
const (
	giteaPasswordEnv = "AGENITY_GITEA_PASSWORD"
	giteaHelper      = `!f() { test "$1" = get && test -n "$` + giteaPasswordEnv + `" && printf 'username=` + giteaAdminUser + `\npassword=%s\n' "$` + giteaPasswordEnv + `"; }; f`
)

// notToCommit are the files that Agenity puts into the folder of an agent.
var notToCommit = []string{".mcp.json", "graphify-out/"}

var urlLine = regexp.MustCompile(`(?mi)^[ \t]*(?:push)?url[ \t]*=.*$`)

// prepareClone makes a repository in the state folder ready for an agent: no
// password in its addresses, a way to push to the embedded Gitea, and our own
// files out of the commits. What is right already is not written again. It
// returns the addresses that had a user part, as they were, and whether the
// repository is one of the embedded Gitea.
//
// An agent can write in the folder, so a link that leads out of it is not followed.
func prepareClone(dir, gitea string) (had []string, ofGitea bool, err error) {
	root, err := os.OpenRoot(dir)
	if err != nil {
		return nil, false, err
	}
	defer root.Close()
	before, err := root.ReadFile(".git/config")
	if err != nil {
		return nil, false, err
	}
	config := urlLine.ReplaceAllStringFunc(string(before), func(line string) string {
		clean := WithoutUser(line)
		if clean != line {
			_, address, _ := strings.Cut(line, "=")
			address = strings.TrimSpace(address)
			if plain, err := strconv.Unquote(address); err == nil {
				address = plain
			}
			had = append(had, address)
		}
		return clean
	})
	if ofGitea = gitea != "" && strings.Contains(config, gitea+"/"); ofGitea {
		// The empty helper drops those of the machine: one that stores what it
		// sees would write the password into a file.
		section := fmt.Sprintf("[credential %q]\n\thelper =\n\thelper = %q\n", gitea, giteaHelper)
		if !strings.Contains(config, section) {
			config = strings.TrimSuffix(config, "\n") + "\n" + section
		}
	}
	if config != string(before) {
		if err := root.WriteFile(".git/config", []byte(config), 0o644); err != nil {
			return had, ofGitea, err
		}
	}

	exclude, err := root.ReadFile(".git/info/exclude")
	if err != nil && !errors.Is(err, fs.ErrNotExist) {
		return had, ofGitea, err
	}
	lines := strings.Split(strings.TrimSuffix(string(exclude), "\n"), "\n")
	n := len(lines)
	for _, name := range notToCommit {
		if !slices.Contains(lines, name) {
			lines = append(lines, name)
		}
	}
	if len(lines) == n {
		return had, ofGitea, nil
	}
	if err := root.MkdirAll(".git/info", 0o755); err != nil {
		return had, ofGitea, err
	}
	return had, ofGitea, root.WriteFile(".git/info/exclude", []byte(strings.Join(lines, "\n")+"\n"), 0o644)
}

// prepareWorkspace does it for the folder that an agent is about to start in,
// if the daemon made it, never for a folder of the person's own. It returns what
// the agent needs in its environment to push.
func (r *Runtime) prepareWorkspace(cwd string) []string {
	rel, err := filepath.Rel(filepath.Join(r.stateDir, "workspaces"), cwd)
	if err != nil || rel == "." || !filepath.IsLocal(rel) {
		return nil
	}
	name, _, _ := strings.Cut(rel, string(filepath.Separator))
	r.workspaceMu.Lock() // the agents of a team start at the same moment
	defer r.workspaceMu.Unlock()
	gitea, _ := loadGiteaCredsFromState(r.stateDir)
	if gitea == nil {
		gitea = &EmbeddedGiteaInfo{}
	}
	_, ofGitea, err := prepareClone(filepath.Join(r.stateDir, "workspaces", name), gitea.CloneURLBase)
	// With podman the folder belongs to the agents' user after the first start.
	// It was prepared then, or by CleanState.
	if err != nil && !errors.Is(err, fs.ErrNotExist) && !errors.Is(err, fs.ErrPermission) {
		fmt.Fprintf(os.Stderr, "runtime: the repository in %s is not prepared: %v\n", cwd, err)
	}
	if errors.Is(err, fs.ErrPermission) {
		// Its settings cannot be read, but the name tells it: sandboxDir gives it
		// to the clones of the embedded Gitea and to no other.
		ofGitea = ofGitea || strings.HasPrefix(name, "embedded-")
	}
	if !ofGitea || gitea.AdminPass == "" {
		return nil
	}
	return []string{giteaPasswordEnv + "=" + gitea.AdminPass}
}

// CleanStateCommand runs CleanState as a program of its own. `run` sets it.
var CleanStateCommand []string

// cleanOldState runs CleanState when the daemon starts, before any agent does.
func (r *Runtime) cleanOldState() {
	err := CleanState(r.stateDir)
	if errors.Is(err, fs.ErrPermission) && r.containerRuntime.Name() == "podman" && len(CleanStateCommand) > 0 {
		// Clones that belong to the agents' user: do it as cleanupStaleSecretsDirs does.
		args := append(append([]string{"unshare"}, CleanStateCommand...), r.stateDir)
		var out []byte
		if out, err = exec.Command("podman", args...).CombinedOutput(); err != nil {
			err = fmt.Errorf("podman unshare: %w (%s)", err, strings.TrimSpace(string(out)))
		}
	}
	if err != nil {
		fmt.Fprintf(os.Stderr, "runtime: a password in the address of an old clone may still be in %s: %v\n", r.stateDir, err)
	}
}

// CleanState takes the passwords out of the addresses that earlier versions left
// in the state folder: in the list of git servers, in the settings of the clones
// and in the names of their folders, in the session files and the saved teams.
// The work in the clones stays.
//
// It also opens each clone for reading, and closes the folder that they are in
// for the other users of the machine. With podman a clone belongs to the agents'
// user after the first start, and the daemon still reads its address and branch.
func CleanState(stateDir string) error {
	providers, err := LoadGitProviders(stateDir)
	errs := []error{err}
	gitea := ""
	if info, err := loadGiteaCredsFromState(stateDir); err == nil {
		gitea = info.CloneURLBase
	}
	moved := map[string]string{}
	closed := os.Chmod(filepath.Join(stateDir, "workspaces"), 0o700) == nil
	workspaces, _ := os.ReadDir(filepath.Join(stateDir, "workspaces"))
	for _, e := range workspaces {
		if !e.IsDir() {
			continue
		}
		dir := filepath.Join(stateDir, "workspaces", e.Name())
		var had []string
		fi, err := e.Info()
		if mode := fs.FileMode(0o055); err == nil && closed && fi.Mode()&mode != mode {
			err = os.Chmod(dir, fi.Mode().Perm()|mode)
		}
		if err == nil {
			had, _, err = prepareClone(dir, gitea)
		}
		if errors.Is(err, fs.ErrNotExist) {
			continue // not a repository
		}
		if err != nil {
			var pathErr *fs.PathError
			if errors.As(err, &pathErr) {
				err = pathErr.Err // the path may hold the password
			}
			errs = append(errs, err)
			continue
		}
		// The whole address was the name of the folder.
		for _, address := range had {
			if e.Name() != SanitizeID(address) || onlyAName(address, providers) {
				continue
			}
			to := WorkspaceDir(stateDir, WithoutUser(address))
			for free, n := to, 2; exists(to); n++ { // both are kept
				to = fmt.Sprintf("%s-%d", free, n)
			}
			if err := os.Rename(dir, to); err != nil {
				errs = append(errs, errors.New("a folder could not be renamed"))
			} else {
				moved[dir] = to
			}
			break
		}
	}
	sessions, _ := filepath.Glob(filepath.Join(stateDir, "sessions", "*.json"))
	teams, _ := filepath.Glob(filepath.Join(stateDir, "teams", "*", "apply.json"))
	for _, path := range append(sessions, teams...) {
		errs = append(errs, cleanRecord(path, moved))
	}
	return errors.Join(errs...)
}

// onlyAName tells whether the user part of an address is no secret: a server
// that hands out addresses with the person's name in them (Bitbucket does) has a
// token beside it. The clone then stays where it is.
func onlyAName(address string, providers []*GitProvider) bool {
	clean, user, password := CutUserPart(address)
	return password == "" && slices.ContainsFunc(providers, func(p *GitProvider) bool {
		return p.Token != "" && p.Token != user && p.RepoURL != "" && strings.HasPrefix(clean, p.RepoURL)
	})
}

func exists(path string) bool {
	_, err := os.Lstat(path)
	return !errors.Is(err, fs.ErrNotExist)
}

var addressInRecord = regexp.MustCompile(`"(?:github_url|repo_url)":\s*"(?:[^"\\]|\\.)*"`)

// cleanRecord takes the passwords out of a JSON file and leaves the rest as it is.
func cleanRecord(path string, moved map[string]string) error {
	before, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	after := addressInRecord.ReplaceAllFunc(before, func(field []byte) []byte {
		return []byte(WithoutUser(string(field)))
	})
	for from, to := range moved {
		from, to := inJSON(from), inJSON(to)
		for _, end := range []string{`"`, "/"} { // the folder itself, or one in it
			after = bytes.ReplaceAll(after, []byte(from+end), []byte(to+end))
		}
	}
	if bytes.Equal(before, after) {
		return nil
	}
	if err := os.WriteFile(path+".tmp", after, 0o600); err != nil {
		return err
	}
	return os.Rename(path+".tmp", path)
}

// inJSON is the text as it stands in a JSON file, with the quote before it.
func inJSON(s string) string {
	b, _ := json.Marshal(s) // a text can always be written
	return strings.TrimSuffix(string(b), `"`)
}
