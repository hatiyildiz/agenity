package runtime

import (
	"fmt"
	"os"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"
	"unicode/utf8"

	"github.com/agenity-org/agenity/internal/ptyhost/session"
)

// Before claude-code takes a message it may ask about the folder, the bypass
// mode, tool servers and more. In a container the note of
// buildClaudeOnboardingStub answers most of that. Where a question still comes, the code here reads the screen
// first and presses Enter only when the option it wants is marked: the versions
// differ in the order of the options, their words and which one is marked.

// firstQuestion is one of the questions: words that stand on its screen, and the
// option that Agenity chooses, or nil when it does not know the question.
type firstQuestion struct {
	asks string
	want *regexp.Regexp
}

func (q *firstQuestion) wants(option string) bool {
	return q.want != nil && q.want.MatchString(option)
}

var firstQuestions = []firstQuestion{
	{"Yes, I trust this", regexp.MustCompile(`^Yes, I trust this (folder|repository)`)},
	{"Bypass Permissions mode", regexp.MustCompile(`^Yes, I accept`)},
	{"New MCP server found in this project", regexp.MustCompile(`^Use this and all future`)},
	{"Do you want to use this API key", regexp.MustCompile(`^No \(recommended\)`)},
	{"Select login method", regexp.MustCompile(`^Claude account with subscription`)},
	{"Choose the text style", regexp.MustCompile(`^(Auto|Dark mode)`)}, // the one it has marked itself
}

// terminal is what the code here needs of a session.
type terminal interface {
	RingSnapshot() []byte
	Rows() int
	Inject([]byte) (int, error)
	Done() <-chan struct{}
}

const (
	lookEvery = 500 * time.Millisecond
	// quietLooks without a question are the end: 12 s, because the question about
	// tool servers came up to 8 s after the one before it (#411).
	quietLooks = 24
	redrawTime = 3 * time.Second
)

// answering has the sessions that somebody answers for, each with a channel that
// is closed at the end.
var answering sync.Map

// AnswerFirstQuestions answers what claude-code asks at its start. It returns when
// it takes messages, when nothing is asked for a while, or when the session has
// ended. A question that Agenity cannot answer is left to a person, and it returns
// after that. When it is already under way for this session it only waits: two at
// a time would press keys for each other.
func AnswerFirstQuestions(sess *session.Session) {
	done := make(chan struct{})
	if other, busy := answering.LoadOrStore(sess, done); busy {
		<-other.(chan struct{})
		return
	}
	defer close(done)
	defer answering.Delete(sess)
	answerFirstQuestions(sess, sess.ID)
	fmt.Fprintf(os.Stderr, "[agenity-first-questions] %s: nothing is asked any more\n", sess.ID)
}

func answerFirstQuestions(t terminal, name string) {
	before, handled := "", ""
	for quiet := 0; quiet < quietLooks; quiet++ {
		select {
		case <-t.Done():
			return
		case <-time.After(lookEvery):
		}
		q, options, marked, ready := look(t)
		if q == nil {
			before, handled = "", ""
			if ready {
				return
			}
			continue
		}
		quiet = 0
		now := fmt.Sprint(options, marked)
		drawn := now == before // else it may still be drawing
		before = now
		// Once for each question: while it is slow to go away, a second Enter would
		// answer the next one unread.
		if !drawn || handled == q.asks {
			continue
		}
		handled = q.asks
		if answer, ok := choose(t, q); ok {
			fmt.Fprintf(os.Stderr, "[agenity-first-questions] %s: %q answered with %q\n", name, q.asks, answer)
		} else {
			fmt.Fprintf(os.Stderr, "[agenity-first-questions] %s: claude-code asks something that Agenity could not answer. No option was chosen: open the terminal of this agent and answer there. The options are %q\n", name, options)
		}
	}
}

// choose marks the option that q wants and presses Enter when the screen shows
// that it is marked. It presses Enter in no other case, and nothing at all when
// there is no such option.
func choose(t terminal, q *firstQuestion) (answer string, ok bool) {
	open, options, marked, _ := look(t)
	for range options {
		if open == nil || open.asks != q.asks || !slices.ContainsFunc(options, q.wants) {
			return "", false
		}
		if q.wants(options[marked]) {
			_, err := t.Inject([]byte("\r"))
			return options[marked], err == nil
		}
		if _, err := t.Inject([]byte("\x1b[B")); err != nil {
			return "", false
		}
		was, end := marked, time.Now().Add(redrawTime)
		for open == nil || marked == was {
			if time.Now().After(end) {
				return "", false
			}
			time.Sleep(lookEvery / 5)
			open, options, marked, _ = look(t)
		}
	}
	return "", false
}

// look returns the question that is open on the screen of t, its options and
// which of them is marked, or whether claude-code takes messages.
func look(t terminal) (q *firstQuestion, options []string, marked int, ready bool) {
	lines := screen(t.RingSnapshot(), t.Rows())
	at := len(lines) - 1
	for at >= 0 && !strings.HasPrefix(lines[at], "❯") {
		at--
	}
	if at < 0 {
		return nil, nil, 0, false
	}
	// Below the last mark: the end of the options, or the line that claude-code
	// shows under its input. Then the question above it is one of the past, or a
	// text of the conversation.
	if strings.Contains(strings.Join(lines[at:], " "), "bypass permissions on") {
		return nil, nil, 0, true
	}
	from, to := at, at+1
	for from > 0 && isText(lines[from-1]) {
		from--
	}
	for to < len(lines) && isText(lines[to]) {
		to++
	}
	if to-from < 2 {
		return nil, nil, 0, false // an input line, not options
	}
	for _, line := range lines[from:to] {
		options = append(options, optionStart.ReplaceAllString(line, ""))
	}
	text := strings.Join(lines[:to], " ")
	for i := range firstQuestions {
		if q := &firstQuestions[i]; strings.Contains(text, q.asks) && slices.ContainsFunc(options, q.wants) {
			return q, options, at - from, false
		}
	}
	return &firstQuestion{asks: strings.Join(options, "\n")}, options, at - from, false
}

func isText(line string) bool { return line != "" && !strings.HasPrefix(line, "─") }

// optionStart is what may stand before the words of an option: "❯", "1.", "✔".
var optionStart = regexp.MustCompile(`^❯?\s*(\d+\.)?\s*(✔\s*)?`)

// PressEnterToContinue presses Enter if the screen asks for just that.
func PressEnterToContinue(sess *session.Session) {
	text := strings.Join(screen(sess.RingSnapshot(), sess.Rows()), " ")
	if strings.Contains(strings.ToLower(text), "enter to continue") {
		_, _ = sess.Inject([]byte("\r"))
	}
}

// escape is one control code of a terminal at the beginning of a text.
var escape = regexp.MustCompile(`^\x1b(?:\[([0-?]*)[ -/]*([@-~])|\][^\x07\x1b]*(?:\x07|\x1b\\)|[()].|[^\[\]()])`)

// widest is more columns than any terminal has: an agent can print any number.
const widest = 2000

// screen returns the lines that a terminal with so many rows shows after raw,
// without colours and without the spaces around them. claude-code draws only what
// changes: a letter that is already in its place is not printed again. So the text
// must be put where it belongs before anybody can read it. The codes are the ones
// that claude-code uses.
func screen(raw []byte, rows int) []string {
	last := max(rows, 1) - 1
	lines, row, col := make([][]rune, last+1), 0, 0
	for text := string(raw); text != ""; {
		if text[0] == 0x1b {
			m := escape.FindStringSubmatch(text)
			if m == nil {
				break // the rest of the code is not there yet
			}
			text = text[len(m[0]):]
			n, err := strconv.Atoi(m[1])
			if err != nil && m[1] != "" {
				continue // a mode, or a colour: nothing moves
			}
			by := min(max(n, 1), widest)
			switch m[2] {
			case "A":
				row = max(row-by, 0)
			case "B":
				row = min(row+by, last)
			case "C":
				col = min(col+by, widest)
			case "D":
				col = max(col-by, 0)
			case "G":
				col = by - 1
			case "H":
				row, col = min(by-1, last), 0
			case "K": // the line from here on, or all of it
				if n == 0 {
					lines[row] = lines[row][:min(col, len(lines[row]))]
				} else if n == 2 {
					lines[row] = nil
				}
			}
			continue
		}
		c, size := utf8.DecodeRuneInString(text)
		text = text[size:]
		switch {
		case c == '\r':
			col = 0
		case c == '\n' && row < last:
			row++
		case c == '\n':
			lines = append(lines[1:], nil)
		case c >= ' ' && col < widest:
			for len(lines[row]) <= col {
				lines[row] = append(lines[row], ' ')
			}
			lines[row][col] = c
			col++
		}
	}
	shown := make([]string, len(lines))
	for i, line := range lines {
		shown[i] = strings.TrimSpace(string(line))
	}
	return shown
}
