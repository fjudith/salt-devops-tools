#!/usr/bin/env bash
# Build two pillar roots from pillar.sls.example:
#   OUTDIR/on   every tool enabled
#   OUTDIR/off  every tool disabled
set -euo pipefail
out=${1:?usage: make-pillars.sh OUTDIR}
root=$(git rev-parse --show-toplevel)

for mode in on off; do
  mkdir -p "$out/$mode"
  printf "base:\n  '*':\n    - devops\n" > "$out/$mode/top.sls"
done
sed 's/enabled: *false/enabled: true/' "$root/pillar.sls.example" > "$out/on/devops.sls"
sed 's/enabled: *true/enabled: false/' "$root/pillar.sls.example" > "$out/off/devops.sls"
