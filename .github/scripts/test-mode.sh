#!/usr/bin/env bash
# Run `state.apply <module> test=True` (needs root) for each module and fail on any
# state with result False, unless "<module> <state_id>" is listed in ALLOWLIST.
set -euo pipefail
pillar=${1:?usage: test-mode.sh PILLAR_DIR ALLOWLIST MODULE...}
allowlist=${2:?usage: test-mode.sh PILLAR_DIR ALLOWLIST MODULE...}
shift 2
root=$(git rev-parse --show-toplevel)
here=$(cd "$(dirname "$0")" && pwd)
sudo=sudo
[ "$(id -u)" -eq 0 ] && sudo=

out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
failed=()
for m in "$@"; do
  # salt-call exits non-zero when a state fails in test mode; the JSON is checked below.
  $sudo salt-call --local --file-root="$root" --pillar-root="$pillar" \
    state.apply "$m" test=True --out=json > "$out/$m.json" 2> "$out/$m.err" || true
  if python3 "$here/test-mode-check.py" "$m" "$out/$m.json" "$allowlist"; then
    echo "ok      $m"
  else
    cat "$out/$m.err"
    failed+=("$m")
  fi
done

if [ "${#failed[@]}" -gt 0 ]; then
  echo "test=True failed for: ${failed[*]}"
  exit 1
fi
