#!/usr/bin/env bash
# Hourly commit of the harness's own outputs, so the reports (with the tool audit and its payment checks), alerts and
# the cron-sent owner-message rows are committed even when no Claude session is open. Added 12-14 15:2x, the person:
# "이렇게 도구 이상 감지하는거 알려주는 거 보고서에 커밋될 수 있도록".
# Only these generated paths are committed (git commit --only); never anything else in the working tree. No push.
# Remove with: crontab -l | grep -v round-4/harness/auto_commit.sh | crontab -
R4="$(cd "$(dirname "$0")/.." && pwd)"
cd "$R4" || exit 1
P=(harness/out/strategist harness/out/reports harness/out/latest.md harness/out/tool_audit.md harness/out/tool_audit.json harness/out/alerts.log
   harness/out/snapshots.jsonl harness/out/harness.log harness/out/owner_cron.log harness/out/keepalive.log
   harness/out/shadow/summary.md harness/out/shadow/summary.json INTERVENTIONS.md)
EXIST=()
for p in "${P[@]}"; do [ -e "$p" ] && EXIST+=("$p"); done
[ -e "$(git rev-parse --git-dir)/index.lock" ] && exit 0          # a commit is in progress elsewhere; try next hour
git add -- "${EXIST[@]}" 2>/dev/null
if ! git diff --cached --quiet -- "${EXIST[@]}"; then
  git commit -q --only -m "round-4: harness reports, tool audit (payment checks), alerts and cron owner messages (auto, $(date '+%m-%d %H:%M'))" \
    -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -- "${EXIST[@]}" \
    && echo "$(date '+%F %T') auto_commit: $(git log --oneline -1)" >> harness/out/keepalive.log
fi
