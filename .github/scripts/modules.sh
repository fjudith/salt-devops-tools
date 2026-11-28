#!/usr/bin/env bash
# Print the state modules listed in top.sls, one per line.
#   modules.sh                    all modules
#   modules.sh --changed BASE_REF modules touched by `git diff BASE_REF...HEAD`
#                                 (all modules when shared files change)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

all_modules() {
  sed -n '/^ *- /s/^ *- //p' top.sls
}

if [ "${1:-}" != "--changed" ]; then
  all_modules
  exit 0
fi
base=${2:?usage: modules.sh --changed BASE_REF}

mapfile -t modules < <(all_modules)
mapfile -t changed < <(git diff --name-only "$base...HEAD")

for path in "${changed[@]}"; do
  case "$path" in
    top.sls | pillar.sls.example | common/* | .github/workflows/pr-validation.yaml | .github/scripts/*)
      all_modules
      exit 0
      ;;
  esac
done

for path in "${changed[@]}"; do
  best=
  for m in "${modules[@]}"; do
    dir="${m//./\/}/"
    if [[ "$path" == "$dir"* ]] && [ "${#dir}" -gt "${#best}" ]; then
      best=$dir
    fi
  done
  if [ -n "$best" ]; then
    best=${best%/}
    echo "${best//\//.}"
  fi
done | sort -u
