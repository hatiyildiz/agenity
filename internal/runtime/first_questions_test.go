package runtime

import (
	"encoding/json"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"sync"
	"testing"
	"testing/synctest"
	"time"

	"github.com/agenity-org/agenity/internal/ptyhost/session"
)

const down, enter, person = "\x1b[B", "\r", "a person"

// step is a key and what claude-code printed after it. The first one of a
// recording has no key; "50 rows" stands for another size of the terminal.
type step [2]string

// recorded returns recordings of real claude-code in a terminal of 24 rows and 80
// columns, one after the other: of the second one and the next ones without the
// first step, because the one before ends with the same question.
func recorded(t *testing.T, version string, names ...string) (steps []step) {
	t.Helper()
	var all map[string][]step
	if err := json.Unmarshal([]byte(mustRead(t, "testdata/claude_first_questions.json")), &all); err != nil {
		t.Fatal(err)
	}
	for i, name := range names {
		s := all[version+" "+name]
		if len(s) == 0 {
			t.Fatalf("there is no recording %s %s", version, name)
		}
		steps = append(steps, s[min(i, 1):]...)
	}
	return steps
}

// replay is a terminal that prints what was recorded, each time for the key that
// was pressed then. At any other key nothing happens. After Enter the next screen
// takes a moment, and one more before it hears a key. After a minute a person
// answers, if the recording has that, and after two the agent ends.
type replay struct {
	steps   []step
	shown   string
	rows    int
	pressed []string
	start   time.Time
	due     time.Time // when the next screen is drawn
	hears   time.Time // from when on it hears keys
	done    chan struct{}
}

func (r *replay) next() {
	r.shown += r.steps[0][1]
	r.steps = r.steps[1:]
	if len(r.steps) == 0 {
		return
	}
	if rows, ok := map[string]int{"50 rows": 50, "20 rows": 20, "12 rows": 12}[r.steps[0][0]]; ok {
		r.rows = rows
		r.next()
	}
}

func (r *replay) RingSnapshot() []byte {
	if len(r.steps) > 0 && r.steps[0][0] == person && time.Since(r.start) > time.Minute {
		r.next()
	}
	if !r.due.IsZero() && !time.Now().Before(r.due) {
		r.hears, r.due = r.due.Add(lookEvery/2), time.Time{}
		r.next()
	}
	return []byte(r.shown)
}

func (r *replay) Inject(b []byte) (int, error) {
	r.pressed = append(r.pressed, string(b))
	if len(r.steps) == 0 || r.steps[0][0] != string(b) || time.Now().Before(r.hears) || !r.due.IsZero() {
		return len(b), nil
	}
	if string(b) == enter {
		r.due = time.Now().Add(lookEvery * 9 / 10)
	} else {
		r.next()
	}
	return len(b), nil
}

func (r *replay) Rows() int             { return r.rows }
func (r *replay) Done() <-chan struct{} { return r.done }

// Each question of both versions gets the answer that is wanted, whatever is
// marked at first, and Enter is pressed only when that answer is marked.
func TestFirstQuestionsAreReadBeforeTheyAreAnswered(t *testing.T) {
	for _, c := range []struct {
		version    string
		recordings []string
		before     int // so many keys were pressed before by a person
		want       []string
		ready      bool // the recording ends where claude-code takes messages
	}{
		// "No, exit" is first and marked in the newer one, last in the older one.
		{"2.1.357", []string{"folder-yes", "bypass"}, 0, []string{down, enter, down, enter}, true},
		{"2.1.185", []string{"folder-yes", "bypass"}, 0, []string{enter, down, enter}, true},
		{"2.1.357", []string{"folder-home"}, 0, []string{down, enter}, false},
		{"2.1.185", []string{"folder-home"}, 0, []string{enter}, false},
		{"2.1.357", []string{"folder"}, 1, []string{enter}, false},
		{"2.1.185", []string{"folder"}, 1, []string{down, enter}, false},
		{"2.1.357", []string{"folder-and-tool-server", "tool-server"}, 0, []string{down, enter, down, down, enter}, false},
		{"2.1.185", []string{"folder-and-tool-server", "tool-server"}, 0, []string{enter, down, enter}, false},
		{"2.1.357", []string{"api-key"}, 0, []string{enter}, false},
		{"2.1.185", []string{"api-key"}, 0, []string{enter}, false},
		{"2.1.357", []string{"sign-in"}, 0, []string{enter, enter}, false},
		{"2.1.185", []string{"sign-in"}, 0, []string{enter, enter}, false},
		// A person opens the terminal in the dashboard, which gives it another size.
		{"2.1.357", []string{"folder-grows"}, 0, []string{down, enter}, false},
		{"2.1.185", []string{"folder-grows"}, 0, []string{enter}, false},
		{"2.1.357", []string{"folder-shrinks"}, 1, []string{enter}, false},
		{"2.1.185", []string{"folder-shrinks"}, 1, []string{down, enter}, false},
		// So small that the question does not fit, with the older one still below it.
		{"2.1.357", []string{"bypass-shrinks"}, 0, []string{down, enter}, false},
		{"2.1.185", []string{"bypass-shrinks"}, 0, []string{down, enter}, false},
		// Not one of the questions: a person chooses.
		{"2.1.357", []string{"two-tool-servers"}, 0, nil, false},
		{"2.1.185", []string{"two-tool-servers"}, 0, nil, false},
		{"2.1.357", []string{"ready"}, 0, nil, true},
		{"2.1.185", []string{"ready"}, 0, nil, true},
	} {
		t.Run(c.version+" "+strings.Join(c.recordings, ", "), func(t *testing.T) {
			r := &replay{steps: recorded(t, c.version, c.recordings...), rows: 24}
			for range c.before + 1 {
				r.next()
			}
			took := answer(t, r)
			if !slices.Equal(r.pressed, c.want) {
				t.Errorf("pressed %q, want %q", r.pressed, c.want)
			}
			if c.ready != (took < 10*time.Second) {
				t.Errorf("it took %s; claude-code took messages at the end: %v", took, c.ready)
			}
		})
	}
}

// answer runs answerFirstQuestions on r, in a time of its own.
func answer(t *testing.T, r *replay) (took time.Duration) {
	synctest.Test(t, func(t *testing.T) {
		r.start, r.done = time.Now(), make(chan struct{})
		time.AfterFunc(2*time.Minute, func() { close(r.done) })
		answerFirstQuestions(r, t.Name())
		took = time.Since(r.start)
	})
	return took
}

// Where the option cannot be marked, Enter is not pressed: it would end the agent
// here. When a person has answered, the next question is answered again.
func TestNoEnterWhenTheAnswerIsNotMarked(t *testing.T) {
	folder, bypass := recorded(t, "2.1.357", "folder-yes"), recorded(t, "2.1.357", "bypass")
	r := &replay{steps: append([]step{folder[0], {person, folder[1][1] + folder[2][1]}}, bypass[1:]...), rows: 24}
	r.next()
	took := answer(t, r)
	if want := []string{down, down, enter}; !slices.Equal(r.pressed, want) {
		t.Errorf("pressed %q, want %q", r.pressed, want)
	}
	if took < time.Minute || took > 90*time.Second {
		t.Errorf("it took %s, want a little more than the minute of the person", took)
	}
}

// A screen that Agenity does not know gets no key at all.
func TestNoEnterOnAnUnknownScreen(t *testing.T) {
	for _, shown := range []string{
		"❯\r\nsome text\r\n",
		"❯ No, exit\r\n  Yes, delete it\r\n",
		"Yes, I trust this folder\r\n\r\n❯ No, exit\r\n  Yes, delete it\r\n",
		"❯ Yes, I trust this folder\r\n",
		"Do you want to use this API key?\r\n\r\n❯ No, exit\r\n  Yes\r\n",
	} {
		r := &replay{steps: []step{{"", shown}}, rows: 24}
		r.next()
		if answer(t, r); len(r.pressed) > 0 {
			t.Errorf("%q: pressed %q", shown, r.pressed)
		}
	}
}

// In another size claude-code draws everything again, from the top of the screen.
func TestScreenTakesAnotherSize(t *testing.T) {
	for _, version := range []string{"2.1.357", "2.1.185"} {
		for _, name := range []string{"folder-grows", "folder-shrinks", "bypass-shrinks"} {
			r := &replay{steps: recorded(t, version, name), rows: 24}
			for len(r.steps) > 0 {
				r.next()
			}
			marks := 0
			for _, line := range screen([]byte(r.shown), r.rows) {
				if strings.HasPrefix(line, "❯") {
					marks++
				}
			}
			if marks != 1 {
				t.Errorf("%s %s: %d marks are on the screen, want one", version, name, marks)
			}
		}
	}
}

// An agent can print what it likes, and a browser can send any size.
func TestScreenTakesAnything(t *testing.T) {
	for _, raw := range []string{"", "\x1b", "\x1b]0;x", "\x1b[9223372036854775807Bx", "\x1b[9223372036854775807Gx\x1b[9223372036854775807Cx",
		"\x1b[9223372036854775807Hx\x1b[9223372036854775807Ax", "\x1b[99999999999999999999Gx", "\x1b[-1Gx", "\n\n\n\xffx", "x\x1b[5G\x1b[K\x1b[2K\x1b[1K"} {
		for _, rows := range []int{-1, 0, 1, 24} {
			if got := len(screen([]byte(raw), rows)); got != max(rows, 1) {
				t.Errorf("%q in %d rows gives %d lines", raw, rows, got)
			}
		}
	}
}

// The dashboard and the shepherd's loop both ask for the answers of one agent. In
// a real terminal it gets one Enter, and both know when it is ready.
func TestOneAnswersForASession(t *testing.T) {
	dir := t.TempDir()
	for _, name := range []string{"folder", "ready"} {
		write(t, filepath.Join(dir, name), recorded(t, "2.1.185", name)[0][1])
	}
	s, err := session.New("one", session.Spec{Cwd: dir, Command: []string{"/bin/sh", "-c",
		"stty raw -echo; cat folder; dd bs=1 count=1 of=first 2>/dev/null; cat ready; dd bs=1 count=1 of=second 2>/dev/null; sleep 60"}})
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()
	var wg sync.WaitGroup
	for range 3 {
		wg.Go(func() { AnswerFirstQuestions(s) })
	}
	wg.Wait()
	if got := mustRead(t, filepath.Join(dir, "first")); got != enter {
		t.Errorf("the question got %q", got)
	}
	if b, _ := os.ReadFile(filepath.Join(dir, "second")); len(b) > 0 {
		t.Errorf("after the question the agent got %q", b)
	}
}
