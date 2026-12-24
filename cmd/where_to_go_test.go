package cmd

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestWhereToGo(t *testing.T) {
	built, empty := t.TempDir(), t.TempDir()
	page := filepath.Join(built, "app", "index.html")
	if err := os.Mkdir(filepath.Dir(page), 0o700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(page, nil, 0o600); err != nil {
		t.Fatal(err)
	}
	const address, build = "http://127.0.0.1:8080", "npm run build"
	for name, c := range map[string]struct {
		listen, webDir, version string
		inside                  bool
		says, saysNot           []string
	}{
		"with the dashboard":    {"127.0.0.1:8080", built, "0.9.8", false, []string{address + "/app/"}, []string{build}},
		"on every address":      {"0.0.0.0:8080", built, "0.9.8", false, []string{address + "/app/"}, nil},
		"on every address, too": {":8080", built, "0.9.8", false, []string{address + "/app/"}, nil},
		"a program without it":  {"127.0.0.1:8080", "", "0.9.8", false, []string{"does not contain it", "--branch v0.9.8 ", build, "run --web-dir "}, []string{address}},
		"a build of a clone":    {"127.0.0.1:8080", "", "0.0.0-20261224-a1b4aa0+dirty", false, []string{"git clone https://", build}, []string{address, "--branch"}},
		"a folder without it":   {"127.0.0.1:8080", empty, "dev", false, []string{filepath.Join(empty, "app"), build}, []string{address, "--branch"}},
		"a release":             {"127.0.0.1:8080", "", "0.9.8", true, []string{address + "/app/"}, []string{build}},
		"a wrong folder":        {"127.0.0.1:8080", empty, "0.9.8", true, []string{filepath.Join(empty, "app"), "without --web-dir"}, []string{address, build}},
		"nothing to connect to": {"", built, "0.9.8", false, []string{"--listen is empty"}, []string{"http"}},
	} {
		t.Run(name, func(t *testing.T) {
			defer func(v string) { Version = v }(Version)
			Version = c.version
			text := whereToGo(c.listen, c.webDir, c.inside)
			for _, want := range c.says {
				if !strings.Contains(text, want) {
					t.Errorf("it does not say %q: %s", want, text)
				}
			}
			for _, unwanted := range c.saysNot {
				if strings.Contains(text, unwanted) {
					t.Errorf("it says %q: %s", unwanted, text)
				}
			}
		})
	}
}
