# nested bind mounts: does an empty read-only folder over a sub-folder hold, with writable mounts on top of it?
E=$1; H=$HOME/m/home; S=$H/a/b/c; C=$HOME/m/cover
mkdir -p "$S/box/one" "$S/work/one" "$S/work/two" "$H/a/next" "$H/repos/r" "$C/box/one" "$C/work/one" "$C/work/two"
echo hidden > "$S/top"; echo hidden > "$S/box/two"; echo own > "$S/box/one/f"; echo w1 > "$S/work/one/f"; echo near > "$H/a/next/f"; echo repo > "$H/repos/r/f"
chmod -R a+rwX "$HOME/m"; chmod a+x "$HOME"
cat > "$HOME/m/in.sh" <<'IN'
S=$H/a/b/c
say() { echo "RESULT $W $1"; }
say "user $(id -u); in c: $(ls -A $S | tr '\n' ' ')"
if grep -rq hidden $H 2>/dev/null; then say "BAD something hidden is visible: $(grep -rl hidden $H | tr '\n' ' ')"; else say "OK nothing hidden is visible"; fi
[ "$(cat $S/box/one/f)" = own ] && say "OK box"; [ "$(cat $S/work/one/f)" = w1 ] && say "OK work"
[ "$(cat $H/a/next/f)" = near ] && say "OK next"; [ "$(cat $H/repos/r/f)" = repo ] && say "OK repo"
echo x > $S/work/one/new && say "OK work can be written"
echo x > $H/new && say "OK home can be written"
if (echo x > $S/box/one/new) 2>/dev/null; then say "BAD box can be written"; else say "OK box cannot be written"; fi
for f in a a/b a/b/c; do if mv $H/$f $H/$f-m 2>/dev/null; then say "BAD $f moved"; else say "OK $f cannot be moved"; fi; done
if umount $S 2>/dev/null; then say "BAD unmounted"; else say "OK cannot be unmounted"; fi
if (echo x > $S/new) 2>/dev/null; then say "BAD cover written"; else say "OK cover cannot be written"; fi
IN
for U in 0 1000; do
  $E run --rm --user $U -e W="$E/user$U" -e H="$H" -v "$H:$H:rw" -v "$H/a:$H/a:rw" -v "$H/a/b:$H/a/b:rw" -v "$C:$S:ro" -v "$S/work/one:$S/work/one:rw" -v "$S/work/two:$S/work/two:rw" -v "$S/box/one:$S/box/one:ro" -v "$HOME/m/in.sh:/in.sh:ro" docker.io/library/debian:stable-slim sh /in.sh
  echo "RESULT $E/user$U exit $?; outside: top=$(cat "$S/top") c: $(ls -A "$S" | tr '\n' ' ')"
done
