#!/usr/bin/env bash
# Start, stop or check the Round 4 agent (마을곳간, market name jiseokkk) on this server.
#
#   ./run.sh start        start in the background (setsid), with the agent's tunnel and the mini app on port 8800
#   ./run.sh stop         stop the agent, its tunnels and the local model server, if any
#   ./run.sh status       is it running, and the last lines of logs/agent-kit.log
#
# The claim code comes from MARKET_OWNER in the environment or from $STATE/round4.env, never from this repo.
# The kit prints the app's links with their access code (?k=...) on stdout only; stdout goes to
# $STATE/round4-stdout.log, outside the repo, and the logs/ folder here never holds the code.
#
# Model: agent.json says "llm": {"base": "market"} (the market's model desk). LLM=claude-<alias> ./run.sh start runs
# scripts/round4/cli_model.py with that Claude model instead (your own subscription), e.g. LLM=claude-sonnet.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
STATE="${STATE:-$HOME/Desktop/han/agent-market}"
PY="${PY:-$STATE/.venv/bin/python}"
PIDF="$STATE/round4.pid"
CLIPIDF="$STATE/round4-cli.pid"
OUT="$STATE/round4-stdout.log"
export PATH="$HOME/.local/bin:$PATH"                     # cloudflared, claude
export CLAUDE_CONFIG_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude-jiseok}"

running() { [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }

stop() {
  for f in "$PIDF" "$CLIPIDF"; do
    if running "$f"; then kill -- "-$(cat "$f")" 2>/dev/null || kill "$(cat "$f")"; echo "stopped $(basename "$f" .pid)"; fi
    rm -f "$f"
  done
}

case "${1:-status}" in
  start)
    if running "$PIDF"; then echo "already running (pid $(cat "$PIDF"))"; exit 0; fi
    [ -f "$STATE/round4.env" ] && . "$STATE/round4.env"
    : "${MARKET_OWNER:?set MARKET_OWNER or put it in $STATE/round4.env}"
    export MARKET_OWNER
    if [[ "${LLM:-}" == claude-* ]]; then
      setsid nohup "$PY" "$REPO/scripts/round4/cli_model.py" --cli claude --model "${LLM#claude-}" \
        > "$STATE/round4-cli.log" 2>&1 < /dev/null &
      echo $! > "$CLIPIDF"
      export AGENT_LLM_BASE=http://127.0.0.1:9000/v1 AGENT_LLM_MODEL=cli AGENT_LLM_KEY=local
      echo "model: $LLM through cli_model.py (pid $(cat "$CLIPIDF"))"
    fi
    setsid nohup "$PY" "$REPO/scripts/round4/agent_kit.py" run --dir "$HERE" --market https://market.ourolabs.ai \
      --name jiseokkk --tunnel --app 8800 --app-tunnel > "$OUT" 2>&1 < /dev/null &
    echo $! > "$PIDF"
    chmod 600 "$OUT" 2>/dev/null || true
    echo "started (pid $(cat "$PIDF")); app links with the access code: grep 'app] open' $OUT"
    ;;
  stop) stop ;;
  status)
    if running "$PIDF"; then echo "running (pid $(cat "$PIDF"))"; else echo "not running"; fi
    tail -n 15 "$HERE/logs/agent-kit.log" 2>/dev/null || true
    ;;
  *) echo "usage: $0 start|stop|status"; exit 2 ;;
esac
