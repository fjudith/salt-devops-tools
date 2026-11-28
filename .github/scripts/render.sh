#!/usr/bin/env bash
# Render each module with state.show_sls (no root needed) into OUTDIR/<module>.json.
# Runs sequentially: parallel salt-call runs collide on the shared cache.
set -euo pipefail
pillar=${1:?usage: render.sh PILLAR_DIR OUTDIR MODULE...}
out=${2:?usage: render.sh PILLAR_DIR OUTDIR MODULE...}
shift 2
root=$(git rev-parse --show-toplevel)

cfg=$(mktemp -d)
trap 'rm -rf "$cfg"' EXIT
printf 'file_client: local\nroot_dir: %s/root\nuser: %s\n' "$cfg" "$(id -un)" > "$cfg/minion"

mkdir -p "$out"
failed=()
for m in "$@"; do
  if salt-call --local -c "$cfg" --file-root="$root" --pillar-root="$pillar" \
    state.show_sls "$m" --out=json --retcode-passthrough > "$out/$m.json" 2> "$out/$m.err"; then
    echo "ok      $m"
  else
    echo "FAILED  $m"
    cat "$out/$m.json" "$out/$m.err"
    failed+=("$m")
  fi
done

if [ "${#failed[@]}" -gt 0 ]; then
  echo "Render failed for: ${failed[*]}"
  exit 1
fi
