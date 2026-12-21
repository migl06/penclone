#!/usr/bin/env bash
# A pull request may not change the quality test set together with the code it measures (issue #126): otherwise a change
# could make its own test easier. Usage: check_separate.sh BASE HEAD
set -euo pipefail
changed="$(git diff --name-only --no-renames "$1" "$2")"
tests="$(grep '^tests/quality/' <<<"$changed" || true)"
code="$(grep -E '^(pipeline|engine)/' <<<"$changed" || true)"
if [ -n "$tests" ] && [ -n "$code" ]; then
  printf 'Put the test set and the measured code into separate pull requests:\n%s\n%s\n' "$tests" "$code"
  exit 1
fi
echo "test set and measured code are not changed together"
