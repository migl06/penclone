#!/usr/bin/env bash
# Merge a pull request of this repository once every check is green (issue #125).
#
#   tools/merge_when_green.sh NUMBER
#
# GitHub does the merge (auto-merge, squash); this script never bypasses a check. While the pull request waits, it brings the
# branch up to date whenever another pull request was merged first. Exit codes: 0 merged, 2 conflict, 3 failed check,
# 4 not allowed or closed, 5 timeout.
set -euo pipefail

pr="${1:?usage: tools/merge_when_green.sh NUMBER}"
[[ "$pr" =~ ^[0-9]+$ ]] || { echo "not a pull request number: $pr" >&2; exit 4; }
interval="${MERGE_POLL_SECONDS:-20}"
deadline=$((SECONDS + ${MERGE_TIMEOUT_SECONDS:-3600}))

field() { gh pr view "$pr" --json "$1" --jq "$2" 2>/dev/null; }

if [ "$(field isCrossRepository .isCrossRepository)" != false ]; then
  echo "#$pr comes from a fork: the maintainer reviews and merges it" >&2; exit 4
fi
[ "$(field isDraft .isDraft)" = false ] || { echo "#$pr is a draft" >&2; exit 4; }
title="$(field title .title)"

if [ "$(field state .state)" = OPEN ]; then
  gh pr merge "$pr" --auto --squash --subject "$title (#$pr)" --body ""
fi

while [ "$SECONDS" -lt "$deadline" ]; do
  case "$(field state .state)" in
    MERGED) echo "#$pr is merged"; exit 0 ;;
    CLOSED) echo "#$pr was closed without a merge" >&2; exit 4 ;;
  esac
  case "$(field mergeStateStatus .mergeStateStatus)" in
    DIRTY) echo "#$pr conflicts with main: merge origin/main into the branch and solve it" >&2; exit 2 ;;
    BEHIND) echo "main moved on: updating the branch"; gh pr update-branch "$pr" || true ;;
    *)
      # the required job reports last, so a failure here is final for this commit
      bad="$(gh pr checks "$pr" --json name,bucket --jq '.[] | select(.bucket=="fail" or .bucket=="cancel") | .name' 2>/dev/null || true)"
      if grep -qx 'all checks passed' <<<"$bad"; then
        echo "#$pr has failed checks:" >&2; echo "$bad" >&2; exit 3
      fi ;;
  esac
  sleep "$interval"
done
echo "#$pr is not merged yet; auto-merge stays on" >&2
exit 5
