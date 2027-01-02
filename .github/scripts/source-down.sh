#!/usr/bin/env bash
# =====================================================================
# source-down.sh "<name>" <limit>: a source we read did not answer.
#
# The last good data stays live. One missed run is a warning; <limit>
# runs in a row (this one included) is an error, so a dead source cannot
# hide behind green runs. The streak is read from the workflow's own
# history: this script runs in a step called "Source was down", which
# earlier runs either ran or skipped. Needs GH_TOKEN and actions: read.
# =====================================================================
set -euo pipefail
name="${1:?name}"; limit="${2:?limit}"
wf="${GITHUB_WORKFLOW_REF%%@*}"; wf="${wf##*/}"
api="repos/${GITHUB_REPOSITORY}/actions"
streak=1
runs=$(gh api "$api/workflows/$wf/runs?branch=${GITHUB_REF_NAME}&status=completed&per_page=$((limit + 1))" \
  --jq '.workflow_runs[].id')
for id in $runs; do
  [ "$streak" -lt "$limit" ] || break
  [ "$id" != "${GITHUB_RUN_ID}" ] || continue
  did=$(gh api "$api/runs/$id/jobs" \
    --jq '[.jobs[].steps[] | select(.name == "Source was down") | .conclusion][0] // "skipped"')
  [ "$did" != "skipped" ] || break
  streak=$((streak + 1))
done
if [ "$streak" -ge "$limit" ]; then
  echo "::error::$name has not answered for $streak runs in a row; the site is showing old data from it."
  exit 1
fi
echo "::warning::$name did not answer (run $streak of $limit before this fails). The last good data stays; the next run tries again."
