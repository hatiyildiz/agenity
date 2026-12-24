#!/usr/bin/env bash
# Stop the running chepherd container.
set -euo pipefail

if ! podman container inspect chepherd >/dev/null 2>&1; then
  echo "chepherd was not running"
  exit 0
fi
# Agenity ends its agents and notes that they come back; that takes a moment.
podman stop --time 20 chepherd >/dev/null 2>&1 || true
# podman does not remove a container whose network others use, as the agents do. One that
# is still there, for example of an older version, goes first.
podman ps -aq --filter network=container:chepherd | xargs -r podman rm -f >/dev/null || true
podman rm -f -i chepherd >/dev/null || true # start.sh runs it with --rm: it may be gone
if podman container inspect chepherd >/dev/null 2>&1; then
  echo "chepherd could not be stopped, see above" >&2
  exit 1
fi
echo "chepherd stopped"
