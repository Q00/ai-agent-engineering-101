#!/usr/bin/env bash
# Starts the Round 4 agent with everything it needs, and keeps it up (run it inside tmux on the Mac mini):
#   1. llm_relay.py   the model, through the subscriptions (Claude, then GPT, then a free model)
#   2. agent_kit.py   the agent: shop only for now (decision of 11/23), its endpoint and tunnel, the mini app
#   3. watch_r4.py    the model-free watch (stops the agent for a leaked secret or a draining wallet)
# The Mac is kept awake for as long as this script runs (caffeinate).
#
#   export MARKET_OWNER=<claim code from https://market.ourolabs.ai/join>
#   ./run_r4.sh                      # AGENT_NAME (thisjonghoon), MARKET (https://market.ourolabs.ai), APP_PORT (8800)
#
# Stopping: Ctrl-C stops all three. `touch .kit/STOP` stops the restarts. A stop by the watch is never undone here: the
# kit is restarted only when it ended on its own (a crash, a tunnel that did not come up), never after the watch stopped
# it, and never after .kit/STOP exists; a person reads logs/watch-r4.jsonl and starts it again.
#
# The kit prints the app's links with the access code on its terminal and never in its log. That output goes to
# .kit/kit-terminal.log (git-ignored), not logs/: in logs/ it would be committed, and the watch would stop the agent.
# A restart gives the app a new tunnel URL (the access code stays): take the newest link from .kit/kit-terminal.log.
#
# Key backup: all of the shop's money is in shop_wallet.key and an account has one shop, so the first time the kit
# writes a wallet key it is copied to KEY_BACKUP_DIR ($HOME/Drop/round4-keys: outside git and iCloud), mode 700/600.
set -u
cd "$(dirname "$0")"
HERE=$(pwd)
ROOT=$(cd ../../.. && pwd)
PY="$ROOT/.venv/bin/python"
KIT="$HERE/kit/agent_kit.py"     # 11/27: our copy of the course kit (scripts/ is read-only); see kit/README.md
NAME="${AGENT_NAME:-thisjonghoon}"
MARKET="${MARKET:-https://market.ourolabs.ai}"
APP_PORT="${APP_PORT:-8800}"
KEY_BACKUP_DIR="${KEY_BACKUP_DIR:-$HOME/Drop/round4-keys}"
# gen3 (B1): the A2A endpoint behind a named tunnel (agent-market-r4-a2a -> 127.0.0.1:$A2A_PORT), so its URL, the card's
# URL and an 8004 agentURI never change. Without its config this falls back to the kit's quick tunnel (--tunnel).
A2A_PORT="${A2A_PORT:-8791}"
A2A_URL="${A2A_URL:-https://a2a-r4.jghn.dev}"
A2A_CONFIG="$HOME/.cloudflared/config-r4-a2a.yml"
APP_URL="${APP_URL:-https://r4.jghn.dev}"
APP_CONFIG="$HOME/.cloudflared/config-r4-app.yml"
unset ANTHROPIC_API_KEY OPENAI_API_KEY      # the relay uses the logged-in subscriptions; no API key reaches the kit

[ -x "$PY" ] || { echo "[run] no venv at $PY (uv venv --python 3.12 .venv, then install the kit's packages)"; exit 1; }
# gen3 F: which tunnel is flag tunnel.a2a / tunnel.app in .kit/flags.json: auto (named when its config exists, as
# before), named, or quick. Read once here, so a change applies when this script starts again. No flags.py or no
# file: auto. "named" without its config falls back to the quick tunnel and says so.
flag() { "$PY" "$HERE/kit/flags.py" --shop "$HERE" get "$1" 2>/dev/null || echo auto; }
named() {   # $1 mode, $2 config: true when the named tunnel is used
  case "$1" in
    quick) return 1;;
    named) [ -f "$2" ] && return 0; echo "[run] flag says named, but $2 is missing: quick tunnel" >&2; return 1;;
    *) [ -f "$2" ];;
  esac
}
A2A_MODE=$(flag tunnel.a2a); APP_MODE=$(flag tunnel.app)
if named "$A2A_MODE" "$A2A_CONFIG"; then A2A_NAMED=1; TUNNEL_ARGS=(--port "$A2A_PORT" --public-url "$A2A_URL"); PORTS="8790 $APP_PORT $A2A_PORT"
else A2A_NAMED=0; TUNNEL_ARGS=(--tunnel); PORTS="8790 $APP_PORT"; fi
# gen3 (B1): with the app's named tunnel up, no quick tunnel for the app either (22 of the 52 start-up crashes until
# 12/02 were the app's quick tunnel); --app-public-url keeps the access code on the page.
if named "$APP_MODE" "$APP_CONFIG"; then APP_ARGS=(--app-public-url "$APP_URL"); else APP_ARGS=(--app-tunnel); fi
echo "[run] tunnels (flags tunnel.a2a=$A2A_MODE, tunnel.app=$APP_MODE): A2A ${TUNNEL_ARGS[*]}, app ${APP_ARGS[*]}"
[ -n "${MARKET_OWNER:-}" ] || { echo "[run] export MARKET_OWNER=<claim code> first (the watch checks it is never leaked)"; exit 1; }
for port in $PORTS; do                    # a port already taken would leave the relay or the app silently dead (gen3 B1: + A2A port)
  "$PY" -c "import socket,sys; s=socket.socket(); s.bind(('127.0.0.1', $port))" 2>/dev/null \
    || { echo "[run] port $port is in use (an earlier run still up?); stop it first"; exit 1; }
done
mkdir -p logs .kit
touch .kit/started                      # a STOP older than this start is from an earlier run
"$PY" kit/flags.py --shop "$HERE" applied tunnel.a2a tunnel.app 2>/dev/null   # gen3 F: logs/flags.jsonl, if changed
# one key per start, shared by the relay and the kit through the environment only (never written to a file)
export RELAY_KEY=$("$PY" -c "import secrets; print(secrets.token_hex(16))")
export RELAY_PORT=8790

stopped() { [ -e .kit/STOP ] && [ .kit/STOP -nt .kit/started ]; }
stamp() { date "+%m/%d %H:%M:%S"; }
watch_stopped_since() {   # did the watch stop the agent after this start time?
  "$PY" -c "import json,sys; s=json.load(open('.kit/watch-state.json')); sys.exit(0 if s.get('stopped_at',0) >= $1 else 1)" 2>/dev/null
}

backup_keys() {   # copy each wallet key once it exists; a different key never overwrites an earlier copy
  mkdir -p "$KEY_BACKUP_DIR" && chmod 700 "$KEY_BACKUP_DIR" || return
  for k in shop_wallet.key buyer_wallet.key; do
    [ -s "$k" ] || continue
    dst="$KEY_BACKUP_DIR/$k"
    if [ -e "$dst" ] && ! cmp -s "$k" "$dst"; then dst="$KEY_BACKUP_DIR/$k.$(date +%Y%m%d%H%M%S)"; fi
    if [ ! -e "$dst" ]; then
      (umask 077; cp "$k" "$dst") && chmod 600 "$dst" && echo "[run $(stamp)] $k backed up to the key backup folder"
    fi
  done
}

backup_loop() {
  while ! stopped; do backup_keys; sleep 5; done
}

relay_loop() {
  while ! stopped; do
    echo "[run $(stamp)] relay starting"
    "$PY" llm_relay.py >> .kit/relay-terminal.log 2>&1
    echo "[run $(stamp)] relay exited ($?); restarting in 10 s"
    sleep 10
  done
}

# gen3 (B3): a kit that ends again within RUN_OK seconds of its start is a failed start; the wait before the next try
# grows 30 s -> 2 min -> 5 min (12/02 11:05~11:07: four starts 32 s apart, each a quick tunnel that never came up).
# A run that lasted RUN_OK seconds or more is not a failed start: 30 s, and the count starts again.
RUN_OK=600
backoff() { case "$1" in 0|1) echo 30;; 2) echo 120;; *) echo 300;; esac; }   # failed starts in a row -> s

kit_loop() {
  fails=0
  while ! stopped; do
    started=$(date +%s)
    touch .kit/kit-started                # thisjonghoon 12/09: a drain that ended after this is a planned restart
    echo "[run $(stamp)] agent starting: $NAME on $MARKET, shop only, app on $APP_PORT"
    "$PY" "$KIT" run --dir "$HERE" --market "$MARKET" --name "$NAME" --shop-only "${TUNNEL_ARGS[@]}" \
        --app "$APP_PORT" "${APP_ARGS[@]}" >> .kit/kit-terminal.log 2>&1
    code=$?
    if watch_stopped_since "$started"; then
      echo "[run $(stamp)] the watch stopped the agent: not restarting. Read logs/watch-r4.jsonl, then start again."
      touch .kit/STOP; break
    fi
    if [ -e .kit/drain-done.request ] && [ .kit/drain-done.request -nt .kit/kit-started ]; then
      echo "[run $(stamp)] the kit ended after a drain (개발 탭 재시작); starting it again in 1 s"
      fails=0; sleep 1; continue        # thisjonghoon 12/09: planned, not a failed start (ops.Drain)
    fi
    if [ $(( $(date +%s) - started )) -ge $RUN_OK ]; then fails=0; else fails=$((fails + 1)); fi
    wait_s=$(backoff "$fails")
    echo "[run $(stamp)] agent exited ($code), failed starts in a row: $fails; restarting in $wait_s s"
    sleep "$wait_s"
  done
}

app_tunnel_loop() {   # 11/26: a fixed address for the mini app, https://r4.jghn.dev (named tunnel agent-market-r4-app ->
  # port 8800). The kit's own quick tunnel (--app-tunnel) stays as a fallback; its URL still changes on each restart.
  [ -f "$HOME/.cloudflared/config-r4-app.yml" ] || return
  while ! stopped; do
    cloudflared tunnel --config "$HOME/.cloudflared/config-r4-app.yml" run >> .kit/app-tunnel.log 2>&1
    echo "[run $(stamp)] app tunnel exited ($?); restarting in 15 s"
    sleep 15
  done
}

a2a_tunnel_loop() {   # gen3 (B1): the named tunnel in front of the A2A endpoint (same shape as the app's below)
  [ "$A2A_NAMED" = 1 ] || return          # gen3 F: flag tunnel.a2a
  while ! stopped; do
    cloudflared tunnel --no-autoupdate --config "$A2A_CONFIG" run >> .kit/a2a-tunnel.log 2>&1
    echo "[run $(stamp)] a2a tunnel exited ($?); restarting in 15 s"
    sleep 15
  done
}

cleanup() { trap - INT TERM; touch .kit/STOP; kill 0 2>/dev/null; }
trap cleanup INT TERM

relay_loop &
[ "$A2A_NAMED" = 1 ] && { a2a_tunnel_loop & }   # gen3 (B1); gen3 F: flag tunnel.a2a: up before the kit, which waits up to 120 s for its URL
sleep 3                                   # the relay takes its port before the kit picks a free one
# 12/09 (Fable 구조 점검 2): the watch and the app data had no restart loop; now like the relay. The watch is not
# restarted when it stopped the agent on purpose: that sets .kit/STOP, and stopped() ends the loop.
watch_loop() {
  while ! stopped; do
    "$PY" watch_r4.py >> .kit/watch-terminal.log 2>&1
    echo "[run $(stamp)] watch exited ($?); restarting in 15 s"
    sleep 15
  done
}
app_data_loop() {
  while ! stopped; do
    "$PY" app_gen3.py >> .kit/app-terminal.log 2>&1   # gen3 (#71): the mini app's data every 30 s
    echo "[run $(stamp)] app data exited ($?); restarting in 15 s"
    sleep 15
  done
}
kit_loop &
watch_loop &
backup_loop &
app_tunnel_loop &
app_data_loop &
echo "[run $(stamp)] started. Links with the app's code: grep '\[app\] open' .kit/kit-terminal.log"
caffeinate -is -w $$ &
wait
