#!/usr/bin/env bash
# Run the commit-msg hooks (Conventional Commits) on every non-merge commit in BASE_REF..HEAD.
set -euo pipefail
base=${1:?usage: commit-msgs.sh BASE_REF}

msg=$(mktemp)
trap 'rm -f "$msg"' EXIT
failed=()
for sha in $(git rev-list --no-merges "$base..HEAD"); do
  git log -1 --format=%B "$sha" > "$msg"
  echo "== $(git log -1 --format='%h %s' "$sha")"
  if ! prek run --stage commit-msg --commit-msg-filename "$msg"; then
    failed+=("$sha")
  fi
done

if [ "${#failed[@]}" -gt 0 ]; then
  echo "Commit messages not following Conventional Commits: ${failed[*]}"
  exit 1
fi
