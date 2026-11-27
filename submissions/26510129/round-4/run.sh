#!/usr/bin/env bash
# Start, stop or check the Round 4 agent (마을곳간, market name jiseokkk) on this server.
#
#   ./run.sh start        start in the background under a supervisor that restarts the kit whenever it exits
#                         (a quick tunnel that does not come up in 60 s ends the kit; see logs/agent-kit.log)
#   ./run.sh stop         stop the supervisor, the agent, its tunnels and the local model server, if any
#   ./run.sh status       is it running, and the last lines of logs/agent-kit.log
#   ./run.sh check-llm    one test call to the model in .kit/llm.env, with the kit's own prompt and parser
#
# Model: .kit/llm.env (AGENT_LLM_BASE, AGENT_LLM_MODEL, AGENT_LLM_KEY) when its key is filled in; otherwise the
# market's model desk that agent.json names. .kit/ is gitignored and the agent's forged tools cannot read it.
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

load_llm() {                                            # .kit/llm.env, used only when its key is filled in
  if [ -f "$HERE/.kit/llm.env" ]; then . "$HERE/.kit/llm.env"; fi
  if [ -n "${AGENT_LLM_KEY:-}" ] && [ -n "${AGENT_LLM_BASE:-}" ] && [ -n "${AGENT_LLM_MODEL:-}" ]; then
    export AGENT_LLM_BASE AGENT_LLM_MODEL AGENT_LLM_KEY
    echo "model: $AGENT_LLM_MODEL at $AGENT_LLM_BASE (.kit/llm.env)"
  else
    unset AGENT_LLM_BASE AGENT_LLM_MODEL AGENT_LLM_KEY
    echo "model: the market's model desk (no key in .kit/llm.env)"
  fi
}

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
    [ -z "${LLM:-}" ] && load_llm
    if [[ "${LLM:-}" == claude-* ]]; then
      setsid nohup "$PY" "$REPO/scripts/round4/cli_model.py" --cli claude --model "${LLM#claude-}" \
        > "$STATE/round4-cli.log" 2>&1 < /dev/null &
      echo $! > "$CLIPIDF"
      export AGENT_LLM_BASE=http://127.0.0.1:9000/v1 AGENT_LLM_MODEL=cli AGENT_LLM_KEY=local
      echo "model: $LLM through cli_model.py (pid $(cat "$CLIPIDF"))"
    fi
    # The supervisor: run the kit; when it exits, wait (30 s, 60 s, ... up to 5 min) and run it again. A run that
    # lasted over 10 minutes resets the wait. Everything stays in one process group, so stop ends it all.
    setsid nohup bash -c '
      n=0
      while true; do
        t0=$(date +%s)
        echo "$(date "+%F %T") [supervisor] starting the kit"
        "$0" "$@" || true
        echo "$(date "+%F %T") [supervisor] the kit exited"
        if [ $(( $(date +%s) - t0 )) -gt 600 ]; then n=0; fi
        n=$((n + 1)); w=$(( 30 * n )); [ $w -gt 300 ] && w=300
        sleep $w
      done' "$PY" "$REPO/scripts/round4/agent_kit.py" run --dir "$HERE" --market https://market.ourolabs.ai \
      --name jiseokkk --tunnel --app 8800 --app-tunnel >> "$OUT" 2>&1 < /dev/null &
    echo $! > "$PIDF"
    chmod 600 "$OUT" 2>/dev/null || true
    echo "started under a supervisor (pid $(cat "$PIDF")); app links with the access code: grep 'app] open' $OUT | tail -2"
    ;;
  stop) stop ;;
  check-llm)
    load_llm
    [ -n "${AGENT_LLM_KEY:-}" ] || { echo "put your key in $HERE/.kit/llm.env first"; exit 1; }
    # The kit's own system prompt, max_tokens and parser, and a forge-sized answer: a reasoning model that spends
    # the 4,000-token budget on thinking shows up here as finish_reason "length" or "no move parsed".
    "$PY" - "$REPO/scripts/round4" <<'PYCHECK'
import json, sys, time, urllib.error, urllib.request, os
sys.path.insert(0, sys.argv[1])
import agent_kit as k
msgs = [{"role": "system", "content": f"{k.WORLD}\n\n{k.FORMAT}"},
        {"role": "user", "content": "Test turn. Forge a tool named echo_test: logic.py defines run(args, kit) that returns "
                                    "{'ok': True, 'keys': sorted(args)}; test.py asserts run({'a': 1}, kit)['ok']; "
                                    "permission {}. Answer with the forge_tool move."}]
body = {"model": os.environ["AGENT_LLM_MODEL"], "messages": msgs, "max_tokens": 4000}
req = urllib.request.Request(os.environ["AGENT_LLM_BASE"].rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                             headers={"authorization": "Bearer " + os.environ["AGENT_LLM_KEY"],
                                      "content-type": "application/json", "user-agent": "agent-market-kit/check"})
t0 = time.time()
try:
    out = json.load(urllib.request.urlopen(req, timeout=180))
except urllib.error.HTTPError as e:
    sys.exit(f"FAIL: HTTP {e.code}: {e.read(400).decode('utf-8', 'replace')}")
choice = out["choices"][0]
text = choice["message"].get("content") or ""
move = k.parse(text)
ok = bool(move and move.get("action") == "forge_tool" and "def run" in str((move.get("args") or {}).get("logic", "")))
print(f"{'OK' if ok else 'FAIL'}: {time.time() - t0:.1f} s, finish_reason {choice.get('finish_reason')}, "
      f"usage {out.get('usage')}, {'move ' + str(move.get('action')) if move else 'no move parsed'}")
if not ok:
    print("answer began:", text[:300])
PYCHECK
    ;;
  status)
    if running "$PIDF"; then echo "running (supervisor pid $(cat "$PIDF"))"; else echo "not running"; fi
    tail -n 15 "$HERE/logs/agent-kit.log" 2>/dev/null || true
    ;;
  *) echo "usage: $0 start|stop|status|check-llm"; exit 2 ;;
esac
