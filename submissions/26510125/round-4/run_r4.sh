#!/usr/bin/env bash
# Round 4 agent, shop role. No --app-tunnel: the second quick tunnel fails on this host and the kit exits; the app is local (port 8811). --with-buyer is refused by the market (403: one GitHub account may own at most 1 agents), see logs 11/26 22:12. Claim code from ~/.market_owner.
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../../.." && pwd)"
export PATH="$HOME/.local/bin:/nas/home/lys0426/agent-market/bin:/opt/conda/bin:/nas/home/lys0426/.vscode-server/extensions/anthropic.claude-code-2.1.273-linux-x64/resources/native-binary:$PATH"; unset ANTHROPIC_API_KEY
# The agent's model: the market's model desk (agent.json llm.base=market). The cli_model shim on my Claude Code subscription was tried 11/30 00:00-02:00: claude -p takes 5-200 s on the agent's 25k-char prompts, 12 of 34 calls over the kit's 60 s socket timeout, 71 model failures in 2 h vs 1-5/h on the desk. Reverted.
export MARKET_OWNER="${MARKET_OWNER:-$(cat ~/.market_owner)}"
CMD=(/nas/home/lys0426/agent-market/.venv/bin/python "$ROOT/scripts/round4/agent_kit.py" run --dir "$HERE" --market https://market.ourolabs.ai --name yeonsong2 --tunnel --app 8811 "$@")
mkdir -p "$HERE/logs"
setsid nohup "${CMD[@]}" > "$HERE/logs/kit.out" 2>&1 < /dev/null &
echo $! > "$HERE/kit.pid"; echo "round-4 agent started (pid $(cat "$HERE/kit.pid"))"
