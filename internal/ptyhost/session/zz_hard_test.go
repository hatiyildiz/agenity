package session

import (
	"bytes"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	mrand "math/rand/v2"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"testing"
	"time"
)

func masters() int {
	es, _ := os.ReadDir("/proc/self/fd")
	n := 0
	for _, e := range es {
		l, _ := os.Readlink("/proc/self/fd/" + e.Name())
		if strings.Contains(l, "ptmx") {
			n++
		}
	}
	return n
}

func threads() string {
	b, _ := os.ReadFile("/proc/self/status")
	for _, l := range strings.Split(string(b), "\n") {
		if strings.HasPrefix(l, "Threads:") {
			return strings.TrimSpace(strings.TrimPrefix(l, "Threads:"))
		}
	}
	return "?"
}

func loops(what string) int {
	b := make([]byte, 8<<20)
	b = b[:runtime.Stack(b, true)]
	return bytes.Count(b, []byte(what))
}

func cpu() time.Duration {
	var u syscall.Rusage
	_ = syscall.Getrusage(syscall.RUSAGE_SELF, &u)
	return time.Duration(u.Utime.Nano() + u.Stime.Nano())
}

func switches() int64 {
	var u syscall.Rusage
	_ = syscall.Getrusage(syscall.RUSAGE_SELF, &u)
	return u.Nvcsw + u.Nivcsw
}

func waitFor(t *testing.T, s *Session, what string, d time.Duration) bool {
	end := time.Now().Add(d)
	for time.Now().Before(end) {
		if bytes.Contains(s.RingSnapshot(), []byte(what)) {
			return true
		}
		time.Sleep(5 * time.Millisecond)
	}
	return false
}

// 1. the last output of a program that ends at once
func TestZZTail(t *testing.T) {
	want := &bytes.Buffer{}
	for i := 1; i <= 20000; i++ {
		fmt.Fprintf(want, "%d\r\n", i)
	}
	want.WriteString("END")
	var starts, lost, failed, slow atomic.Int32
	end := time.Now().Add(15 * time.Second)
	var wg sync.WaitGroup
	for w := range 16 {
		wg.Go(func() {
			for time.Now().Before(end) {
				cmd, exp := "seq 1 20000; printf END; exit 3", want.Bytes()
				if w%2 == 0 {
					cmd, exp = "printf END; exit 3", []byte("END")
				}
				s, err := New("tail", Spec{Command: []string{"/bin/sh", "-c", cmd}})
				if err != nil {
					failed.Add(1)
					t.Logf("start: %v", err)
					continue
				}
				starts.Add(1)
				begin := time.Now()
				<-s.Done()
				select {
				case <-s.readDone:
				default:
					slow.Add(1)
				}
				if got := s.RingSnapshot(); !bytes.Equal(got, exp) {
					lost.Add(1)
					tail := got
					if len(tail) > 40 {
						tail = tail[len(tail)-40:]
					}
					t.Logf("lost: %d of %d bytes, ends %q, after %v", len(got), len(exp), tail, time.Since(begin))
				}
				if s.ExitCode() != 3 {
					t.Logf("exit code %d", s.ExitCode())
				}
			}
		})
	}
	wg.Wait()
	t.Logf("RESULT tail: %d starts, %d refused, %d with lost output, %d reader not done at Done; masters open %d, readLoops %d", starts.Load(), failed.Load(), lost.Load(), slow.Load(), masters(), loops("readLoop"))
}

// 2. a child of the program goes on, in its own session, and holds the terminal
func TestZZDetached(t *testing.T) {
	for _, silent := range []bool{false, true} {
		dir := t.TempDir()
		f := filepath.Join(dir, "log")
		body := "echo 1 && echo ok1 >>" + f + " || echo bad1 >>" + f + "; sleep 1;"
		var all string
		for i := range 6 {
			all += strings.ReplaceAll(body, "1 ", fmt.Sprintf("%d ", i))
		}
		if silent {
			all = "sleep 6; echo late && echo ok >>" + f + " || echo bad >>" + f + "; echo late2 && echo ok >>" + f + " || echo bad >>" + f
		}
		script := filepath.Join(dir, "bg.sh")
		_ = os.WriteFile(script, []byte("trap 'echo HUP >>"+f+"' HUP\n"+all+"\n"), 0o755)
		before := masters()
		begin := time.Now()
		s, err := New("detached", Spec{Command: []string{"/bin/sh", "-c", "setsid /bin/sh " + script + " & sleep 0.3; echo started"}})
		if err != nil {
			t.Fatal(err)
		}
		<-s.Done()
		done := time.Since(begin)
		time.Sleep(300 * time.Millisecond)
		t.Logf("RESULT detached silent=%v: Done after %v; then masters open %d (before %d), readLoops %d", silent, done.Round(time.Millisecond), masters(), before, loops("readLoop"))
		time.Sleep(6 * time.Second)
		b, _ := os.ReadFile(f)
		t.Logf("RESULT detached silent=%v: the background program noted %q; ring %q; masters open %d, readLoops %d", silent, b, s.RingSnapshot(), masters(), loops("readLoop"))
	}
}

// 3. a program that does not read; Close meanwhile
func TestZZBlockedWrite(t *testing.T) {
	for _, held := range []bool{false, true} {
		cmd := "stty raw -echo; echo ready; exec sleep 60"
		if held {
			cmd = "stty raw -echo; setsid sleep 12 & sleep 0.3; echo ready; exec sleep 60"
		}
		s, err := New("blocked", Spec{Command: []string{"/bin/sh", "-c", cmd}})
		if err != nil {
			t.Fatal(err)
		}
		if !waitFor(t, s, "ready", 10*time.Second) {
			t.Fatal("not ready")
		}
		time.Sleep(400 * time.Millisecond)
		type res struct {
			n   int
			err error
			d   time.Duration
		}
		ch := make(chan res, 1)
		begin := time.Now()
		go func() {
			n, err := s.Write(make([]byte, 1<<20))
			ch <- res{n, err, time.Since(begin)}
		}()
		time.Sleep(time.Second)
		rz := time.Now()
		rerr := s.Resize(40, 100)
		rd := time.Since(rz)
		c := time.Now()
		_ = s.Close()
		cd := time.Since(c)
		var out string
		select {
		case r := <-ch:
			out = fmt.Sprintf("Write returned %d, %v after %v", r.n, r.err, r.d.Round(time.Millisecond))
		case <-time.After(3 * time.Second):
			out = "Write still hangs 3 s after Close"
		}
		t.Logf("RESULT blocked held=%v: Resize %v in %v; Close took %v; %s; masters %d", held, rerr, rd.Round(time.Millisecond), cd.Round(time.Millisecond), out, masters())
	}
}

// 4. much input arrives whole and in order, at a fast and at a slow reader
func TestZZBigWrite(t *testing.T) {
	for _, slow := range []bool{false, true} {
		size := 6_000_000
		reader := "head -c 6000000"
		if slow {
			size = 400_000
			reader = "dd bs=97 count=400000 iflag=count_bytes,fullblock status=none"
		}
		data := make([]byte, size)
		_, _ = rand.Read(data)
		s, err := New("big", Spec{Command: []string{"/bin/sh", "-c", "stty raw -echo; echo ready; " + reader + " | sha256sum"}})
		if err != nil {
			t.Fatal(err)
		}
		if !waitFor(t, s, "ready", 10*time.Second) {
			t.Fatal("not ready")
		}
		begin := time.Now()
		c0 := cpu()
		for off := 0; off < size; {
			n := min(1+mrand.IntN(200_000), size-off)
			k, err := s.Write(data[off : off+n])
			if err != nil || k != n {
				t.Errorf("write at %d: %d of %d, %v", off, k, n, err)
				break
			}
			off += n
		}
		select {
		case <-s.Done():
		case <-time.After(60 * time.Second):
			t.Errorf("does not end")
			_ = s.Close()
		}
		h := sha256.Sum256(data)
		t.Logf("RESULT bigwrite slow=%v: hash right %v, %v, cpu %v", slow, bytes.Contains(s.RingSnapshot(), []byte(hex.EncodeToString(h[:]))), time.Since(begin).Round(time.Millisecond), (cpu() - c0).Round(time.Millisecond))
	}
}

// 5. everything at once
func TestZZStorm(t *testing.T) {
	var mu sync.Mutex
	kinds := map[string]int{}
	note := func(what string, err error) {
		mu.Lock()
		defer mu.Unlock()
		k := "nil"
		if err != nil {
			k = err.Error()
			if errors.Is(err, os.ErrClosed) {
				k += " (os.ErrClosed)"
			}
			if errors.Is(err, syscall.EAGAIN) {
				k = "EAGAIN!! " + k
			}
		}
		kinds[what+": "+k]++
	}
	var starts atomic.Int32
	var longest atomic.Int64
	end := time.Now().Add(20 * time.Second)
	var stop atomic.Bool
	var gc sync.WaitGroup
	gc.Go(func() {
		for !stop.Load() {
			runtime.GC()
			time.Sleep(time.Millisecond)
		}
	})
	var wg sync.WaitGroup
	for range 12 {
		wg.Go(func() {
			for time.Now().Before(end) {
				s, err := New("storm", Spec{Command: []string{"/bin/sh", "-c", "stty raw -echo; echo ready; cat"}})
				if err != nil {
					note("start", err)
					continue
				}
				starts.Add(1)
				var in sync.WaitGroup
				run := func(f func()) {
					in.Go(func() {
						for {
							select {
							case <-s.Done():
								f() // once after the end
								return
							default:
								f()
							}
						}
					})
				}
				run(func() { note("resize", s.Resize(uint16(1+mrand.IntN(200)), uint16(1+mrand.IntN(200)))) })
				run(func() { _, err := s.Write([]byte("hello")); note("write", err) })
				run(func() { _, err := s.Inject(make([]byte, 9000)); note("inject", err) })
				run(func() {
					sub, _, err := s.Subscribe(4)
					if err != nil {
						return
					}
					select {
					case <-sub.Ch:
					case <-sub.Done:
					case <-time.After(time.Millisecond):
					}
					s.Unsubscribe(sub)
				})
				time.Sleep(time.Duration(mrand.IntN(60)) * time.Millisecond)
				c := time.Now()
				if mrand.IntN(2) == 0 {
					_ = s.Signal(syscall.SIGKILL)
					<-s.Done()
				} else {
					_ = s.Close()
				}
				if d := int64(time.Since(c)); d > longest.Load() {
					longest.Store(d)
				}
				in.Wait()
			}
		})
	}
	wg.Wait()
	stop.Store(true)
	gc.Wait()
	time.Sleep(200 * time.Millisecond)
	var ks []string
	for k, n := range kinds {
		ks = append(ks, fmt.Sprintf("%7d %s", n, k))
	}
	sort.Strings(ks)
	t.Logf("RESULT storm: %d starts, longest end %v, masters open %d, readLoops %d\n%s", starts.Load(), time.Duration(longest.Load()).Round(time.Millisecond), masters(), loops("readLoop"), strings.Join(ks, "\n"))
}

// 6. cost: a flood, and many terminals that drip
func TestZZCost(t *testing.T) {
	c0, w0, b0 := cpu(), switches(), time.Now()
	s, err := New("flood", Spec{Command: []string{"/bin/sh", "-c", "stty raw -echo; head -c 400000000 /dev/zero"}})
	if err != nil {
		t.Fatal(err)
	}
	<-s.Done()
	t.Logf("RESULT flood 400 MB: %v, cpu %v, switches %d", time.Since(b0).Round(time.Millisecond), (cpu() - c0).Round(time.Millisecond), switches()-w0)

	var all []*Session
	for range 150 {
		s, err := New("drip", Spec{Command: []string{"/usr/bin/python3", "-S", "-c", "import time,sys\nprint('ready',flush=True)\ntime.sleep(4)\nfor i in range(400):\n print(i,flush=True); time.sleep(0.02)\n"}})
		if err != nil {
			t.Logf("start: %v", err)
			continue
		}
		all = append(all, s)
	}
	for _, s := range all {
		waitFor(t, s, "ready", 20*time.Second)
	}
	t.Logf("RESULT idle: %d terminals, threads %s, goroutines %d", len(all), threads(), runtime.NumGoroutine())
	time.Sleep(4 * time.Second)
	c0, w0, b0 = cpu(), switches(), time.Now()
	time.Sleep(5 * time.Second)
	t.Logf("RESULT drip: %d terminals x 50 lines/s: cpu %v in %v, switches %d, threads %s", len(all), (cpu() - c0).Round(time.Millisecond), time.Since(b0).Round(time.Millisecond), switches()-w0, threads())
	var wg sync.WaitGroup
	for _, s := range all {
		wg.Go(func() { _ = s.Signal(syscall.SIGKILL); <-s.Done() })
	}
	b0 = time.Now()
	wg.Wait()
	t.Logf("RESULT all ended in %v, masters %d", time.Since(b0).Round(time.Millisecond), masters())
}

// 7. what the program finds on its own side, and on the shell line
func TestZZChildSide(t *testing.T) {
	s, err := New("child", Spec{Rows: 33, Cols: 99, Command: []string{"/bin/sh", "-c", "grep flags /proc/$$/fdinfo/0 /proc/$$/fdinfo/1 /proc/$$/fdinfo/2; tty; stty size; stty -a; ls -l /proc/$$/fd"}})
	if err != nil {
		t.Fatal(err)
	}
	fl, _, e := syscall.Syscall(syscall.SYS_FCNTL, uintptr(masterNumber()), syscall.F_GETFL, 0)
	t.Logf("RESULT master flags %o (%v), nonblocking %v", fl, e, fl&syscall.O_NONBLOCK != 0)
	<-s.Done()
	t.Logf("RESULT child side:\n%s", s.RingSnapshot())
	t.Logf("RESULT Resize after the end: %v ; Write: %v", s.Resize(1, 1), func() error { _, err := s.Write([]byte("x")); return err }())
}

func masterNumber() int {
	es, _ := os.ReadDir("/proc/self/fd")
	for _, e := range es {
		l, _ := os.Readlink("/proc/self/fd/" + e.Name())
		if strings.Contains(l, "ptmx") {
			var n int
			_, _ = fmt.Sscan(e.Name(), &n)
			return n
		}
	}
	return -1
}
