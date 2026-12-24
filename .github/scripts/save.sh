#!/usr/bin/env bash
# Commit the given files if they exist and changed. Usage: save.sh MESSAGE FILE...
set -euo pipefail
message=$1; shift
for file in "$@"; do
  if [ -e "$file" ]; then git add "$file"; fi
done
if git diff --cached --quiet; then exit 0; fi
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git commit -m "$message"
git push
