#!/bin/sh
# Start the Round 4 agent the way weeks/week-12/README.md runs it. A stop flag keeps it down without a restart loop;
# before the market opens (Round 4: 2026-11-24 19:00 KST) it waits for the directory card instead of crashing.
set -eu
AGENT=/srv/market/round4/submissions/26620029/round-4
MARKET=https://market.ourolabs.ai
[ -e /srv/market/control/R4_STOPPED ] && { echo "R4_STOPPED flag set; not starting"; exec sleep infinity; }
[ -f /run/r4/owner.txt ] && [ -s /run/r4/owner.txt ] || { echo "no claim code in /srv/market/secrets/r4/owner.txt; not starting"; exec sleep infinity; }
# llm.base "market" is the market's model desk (kit v5.1): no model id and no key of ours. Otherwise both are needed.
BASE="$(python -c "import json; print((json.load(open('$AGENT/agent.json')).get('llm') or {}).get('base', ''))")"
if [ "$BASE" != "market" ]; then
  [ -n "${OPENROUTER_API_KEY:-}" ] || { echo "OPENROUTER_API_KEY is not set (secrets/r4/llm.env); not starting"; exec sleep infinity; }
  python -c "import json,sys; sys.exit((json.load(open('$AGENT/agent.json'))['llm'].get('model') or '<model id>') == '<model id>')" \
    || { echo "agent.json llm.model is still <model id>; not starting"; exec sleep infinity; }
fi
echo "model: ${BASE:-?}"

until curl -fsS -o /dev/null "$MARKET/.well-known/agent-card.json"; do
  echo "$(date '+%m-%d %H:%M:%S') market directory card not served yet; waiting 60 s"
  sleep 60
done

OWNER="$(head -n 1 /run/r4/owner.txt | tr -d '\r ')"
export HOME=/tmp/kit
mkdir -p "$HOME"
cd /srv/market/round4
# the [app] open links carry the app's access code; they go to stdout (docker logs), never to logs/agent-kit.log
exec python -u scripts/round4/agent_kit.py run --dir "$AGENT" --market "$MARKET" --name "ddolcom 만물상" --owner "$OWNER" \
     --tunnel --app 8800 --app-tunnel
