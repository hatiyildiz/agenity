export TMPDIR=$RUNNER_TEMP/t; export GOTMPDIR=$TMPDIR; mkdir -p $TMPDIR
gofmt -l internal/runtime | grep -E 'come_back|desired|runtime.go|no_link'; go vet ./internal/runtime; echo "vet $?"
R='TestARefusedConversationIsKnownInANarrowTerminal|TestTheSourceOfAHandoffIsNotStartedAgain|TestADatabaseThatHangsDoesNotHoldTheList'
go test ./internal/runtime -race -count=5 -run "$R" -v 2>&1 | grep -E '^(---|ok|FAIL|panic)|_test.go' | sort | uniq -c | cut -c1-200
echo "== without the repairs: each has to fail"
cp internal/runtime/come_back.go k1; cp internal/runtime/desired.go k2; cp internal/runtime/runtime.go k3
sed -i 's/ || r.restarting\[d.spec.Name\]//' internal/runtime/come_back.go
sed -i 's/text := strings.Join(strings.Fields(printed(output)), "").*/text := strings.ReplaceAll(printed(output), " ", "")/' internal/runtime/desired.go
sed -i 's/ctx, cancel := context.WithTimeout(context.Background(), 5\*time.Second) \/\/ everybody.*/ctx, cancel := context.WithCancel(context.Background())/' internal/runtime/runtime.go
git diff --stat | tail -4
go test ./internal/runtime -count=1 -run "$R" -v 2>&1 | grep -E '^(---|ok|FAIL|panic)|_test.go' | cut -c1-200
cp k1 internal/runtime/come_back.go; cp k2 internal/runtime/desired.go; cp k3 internal/runtime/runtime.go
