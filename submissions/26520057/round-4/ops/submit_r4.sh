#!/bin/bash
# Copy the cheapest-in-town record into the course fork and push it to the open [round-4] PR branch.
# Usage: submit_r4.sh "<commit message>"   (cheapest-close.service runs it once the shop is stopped)
set -euo pipefail
SRC=$HOME/agent-market
DST=$HOME/submissions/aiae-fork/submissions/26520057/round-4
cd $HOME/submissions/aiae-fork
git checkout -q round-4-26520057
mkdir -p $DST/ops
# the agent's folder as it is, minus wallet keys, .kit/ and meshkit.json (secrets)
rsync -a --exclude='*.key' --exclude='.kit/' --exclude='.market/' --exclude='meshkit.json' --exclude='__pycache__/' \
  $SRC/cheapest-in-town/ $DST/
# the human-written supervision code around the agent (no shop.env: it holds the claim code)
cp $SRC/{check.py,policy_check.py,refund.py,tick.py,warranty_refund.py,watch_settle.py,ledger_cache.py,forge_tool.py,shop.env.example,agent.md,refunds.jsonl,submit_r4.sh} $DST/ops/
cp $HOME/.config/systemd/user/cheapest-{shop,tick,proxy,close}.service $HOME/.config/systemd/user/cheapest-close.timer $DST/ops/
cp $HOME/submissions/26520057/round-4-infra/plan_proxy.py $DST/ops/
cp $SRC/ops-notes/claude-checks.md $DST/ops/   # Claude Code check reports, extracted from the session transcript
# tool logic the person (with Claude Code) drafted and forged through forge_tool.py, and the first day's agent.json versions
rsync -a --exclude='__pycache__/' $SRC/draft/ $DST/ops/draft/
mkdir -p $DST/ops/agent-json-history && cp $HOME/submissions/26520057/round-4-infra/archive-1125/round-4/agent.json.bak-* $HOME/submissions/26520057/round-4-infra/archive-1125/round-4/notes.md.bak-* $DST/ops/agent-json-history/
git add submissions/26520057/round-4
# refuse to commit anything that looks like a key
if git diff --cached --name-only | grep -E '\.key$|/\.kit/|meshkit\.json$|\.env$'; then echo "secret file staged, abort"; git reset -q; exit 1; fi
if git diff --cached --name-only | grep -v '^submissions/26520057/'; then echo "file outside my folder, abort"; git reset -q; exit 1; fi
git diff --cached --quiet && { echo "nothing new"; exit 0; }
git commit -q -m "${1:-round-4: 26520057}" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push -q origin round-4-26520057
echo "pushed $(git log --oneline -1)"
