#!/usr/bin/env bash
# Start, stop or check the Round 4 agent (마을곳간, market name jiseokkk) on this server.
#
#   ./run.sh start        start in the background under a supervisor that restarts the kit whenever it exits
#                         (a quick tunnel that does not come up in 60 s ends the kit; see logs/agent-kit.log)
#   ./run.sh stop         stop the supervisor, the agent, its tunnels and the OpenAI relay
#   ./run.sh status       is it running, and the last lines of logs/agent-kit.log
#   ./run.sh check-llm    one test call to the model in .kit/llm.env, with the kit's own prompt and parser
#
# The claim code comes from MARKET_OWNER in the environment or from $STATE/round4.env, never from this repo.
# The kit prints the app's links with their access code (?k=...) on stdout only; stdout goes to
# $STATE/round4-stdout.log, outside the repo, and the logs/ folder here never holds the code.
#
# Model, from .kit/llm.env (gitignored; the agent's forged tools cannot read .kit/):
#   OPENAI_API_KEY set      -> openai_shim.py relays to OpenAI on 127.0.0.1:9010; the kit gets only a random token
#   AGENT_LLM_KEY/BASE set  -> that OpenAI-compatible endpoint, directly
#   neither                 -> the market's model desk that agent.json names
# (Claude through cli_model.py is not offered: on 11-27 Sonnet 5.5 refused this kit's answer format on every call.)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
# 12-14 20:4x: run the kit copy in kit/ (kit v5.2 + the kernel, AGENTS.md "Round 4 kit"). kit/KERNEL_OFF turns the kernel off
# (the copy then runs as plain v5.2); USE_UPSTREAM_KIT=1 runs scripts/round4 instead.
KITPY="$HERE/kit/agent_kit.py"
{ [ -f "$KITPY" ] && [ -z "${USE_UPSTREAM_KIT:-}" ]; } || KITPY="$REPO/scripts/round4/agent_kit.py"
STATE="${STATE:-$HOME/Desktop/han/agent-market}"
PY="${PY:-$STATE/.venv/bin/python}"
PIDF="$STATE/round4.pid"
SHIMPIDF="$STATE/round4-shim.pid"
OUT="$STATE/round4-stdout.log"
SHIMLOG="$STATE/round4-openai.log"
export PATH="$HOME/.local/bin:$PATH"                     # cloudflared

running() { [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }

kill_group() {
  if running "$1"; then kill -- "-$(cat "$1")" 2>/dev/null || kill "$(cat "$1")"; echo "stopped $(basename "$1" .pid)"; fi
  rm -f "$1"
}

# setup_llm PORT PIDFILE: read .kit/llm.env and point the kit (AGENT_LLM_*) at the model it names.
setup_llm() {
  local port="$1" pidfile="$2" token
  if [ -f "$HERE/.kit/llm.env" ]; then . "$HERE/.kit/llm.env"; fi    # plain shell variables, not exported
  if [ -n "${OPENAI_API_KEY:-}" ]; then
    : "${AGENT_LLM_MODEL:?set AGENT_LLM_MODEL in .kit/llm.env}"
    token="$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')"
    # The upstream is pinned: a shell-wide OPENAI_BASE_URL (this server's ~/.bashrc points it at OpenRouter) must
    # not send the OpenAI key elsewhere. OPENAI_UPSTREAM in .kit/llm.env may change it on purpose.
    OPENAI_BASE_URL="${OPENAI_UPSTREAM:-https://api.openai.com/v1}" \
    OPENAI_FALLBACK_MODEL="${OPENAI_FALLBACK_MODEL:-}" OPENAI_BUDGET_USD="${OPENAI_BUDGET_USD:-}" \
    OPENAI_BUDGET_UNTIL="${OPENAI_BUDGET_UNTIL:-}" OPENAI_SPEND_FILE="$STATE/round4-openai-spend.json" \
    OPENAI_EXTRA="${OPENAI_EXTRA:-}" \
    OPENAI_API_KEY="$OPENAI_API_KEY" SHIM_TOKEN="$token" OPENAI_REASONING_EFFORT="${OPENAI_REASONING_EFFORT:-}" \
      OPENAI_MAX_COMPLETION_TOKENS="${OPENAI_MAX_COMPLETION_TOKENS:-16000}" \
      setsid nohup "$PY" "$HERE/openai_shim.py" --port "$port" >> "$SHIMLOG" 2>&1 < /dev/null &
    echo $! > "$pidfile"
    chmod 600 "$SHIMLOG" 2>/dev/null || true
    unset OPENAI_API_KEY
    for _ in $(seq 1 40); do (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null && break; sleep 0.25; done
    export AGENT_LLM_BASE="http://127.0.0.1:$port/v1" AGENT_LLM_KEY="$token" AGENT_LLM_MODEL
    echo "model: $AGENT_LLM_MODEL on OpenAI through openai_shim.py (port $port, reasoning effort ${OPENAI_REASONING_EFFORT:-default})"
  elif [ -n "${AGENT_LLM_KEY:-}" ] && [ -n "${AGENT_LLM_BASE:-}" ] && [ -n "${AGENT_LLM_MODEL:-}" ]; then
    export AGENT_LLM_BASE AGENT_LLM_MODEL AGENT_LLM_KEY
    echo "model: $AGENT_LLM_MODEL at $AGENT_LLM_BASE"
  else
    unset AGENT_LLM_BASE AGENT_LLM_MODEL AGENT_LLM_KEY
    echo "model: the market's model desk (no key in .kit/llm.env)"
  fi
}

case "${1:-status}" in
  start)
    if running "$PIDF"; then echo "already running (pid $(cat "$PIDF"))"; exit 0; fi
    [ -f "$STATE/round4.env" ] && . "$STATE/round4.env"
    : "${MARKET_OWNER:?set MARKET_OWNER or put it in $STATE/round4.env}"
    export MARKET_OWNER
    kill_group "$SHIMPIDF" > /dev/null
    setup_llm 9010 "$SHIMPIDF"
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
      done' "$PY" "$KITPY" run --dir "$HERE" --market https://market.ourolabs.ai \
      --name jiseokkk --tunnel --app 8800 $([ -n "${NO_APP_TUNNEL:-}" ] || echo --app-tunnel) >> "$OUT" 2>&1 < /dev/null &
    # NO_APP_TUNNEL=1 ./run.sh start: the app stays on 127.0.0.1:8800 only (owner/owner_say.py uses that). Added 12-06
    # 22:27 after a reboot: restarts asked Cloudflare for two quick tunnels each time, it answered 429, and the second
    # (app) tunnel kept timing out, which ends the kit.
    echo $! > "$PIDF"
    chmod 600 "$OUT" 2>/dev/null || true
    echo "started under a supervisor (pid $(cat "$PIDF")); app links with the access code: grep 'app] open' $OUT | tail -2"
    ;;
  stop)
    kill_group "$PIDF"
    kill_group "$SHIMPIDF"
    kill_group "$STATE/round4-cli.pid" > /dev/null          # left over from the cli_model trial on 11-27, if any
    ;;
  status)
    if running "$PIDF"; then echo "running (supervisor pid $(cat "$PIDF"))"; else echo "not running"; fi
    if running "$SHIMPIDF"; then echo "OpenAI relay running; last call: $(grep -F '[openai]' "$SHIMLOG" | tail -n 1)"; fi
    if [ -f "$STATE/round4-openai-spend.json" ]; then
      "$PY" - "$STATE/round4-openai-spend.json" <<'PYSPEND'
import datetime, json, sys
s = json.load(open(sys.argv[1]))
d = datetime.date.today().isoformat()
print(f"OpenAI spend: total ${s['total']:.3f}, today ${s['days'].get(d, 0):.3f}, calls {s['calls']}")
PYSPEND
    fi
    tail -n 15 "$HERE/logs/agent-kit.log" 2>/dev/null || true
    ;;
  check-llm)
    CHECKPID="$STATE/round4-shim-check.pid"
    setup_llm 9011 "$CHECKPID"
    if [ -z "${AGENT_LLM_KEY:-}" ]; then echo "put your key in $HERE/.kit/llm.env first"; exit 1; fi
    # The kit's own system prompt, max_tokens and parser, and a forge-sized answer: a model that spends the budget
    # on thinking shows up here as finish_reason "length" or "no move parsed".
    rc=0
    "$PY" - "$REPO/scripts/round4" <<'PYCHECK' || rc=$?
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
    sys.exit(1)
PYCHECK
    kill_group "$CHECKPID" > /dev/null
    exit $rc
    ;;
  *) echo "usage: $0 start|stop|status|check-llm"; exit 2 ;;
esac
