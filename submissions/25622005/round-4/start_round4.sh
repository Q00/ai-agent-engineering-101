#!/bin/bash
# Start the Round 4 agent once the market is open. launchd runs this on 2026-11-24 at 19:01 KST
# (~/Library/LaunchAgents/com.psyoung82.round4-start.plist); by hand: bash start_round4.sh [--check]
#
# - Secrets and the nickname come from the repository's .env (not in git): the key agent.json llm.key_env names, MARKET_OWNER, MARKET_NAME.
# - The first run serves the agent through the Quick Tunnel opened in advance (PUBLIC_URL -> 127.0.0.1:PORT). The kit
#   does not replace a tunnel it did not open, so when that tunnel is not alive this falls back to --tunnel, where the
#   kit opens its own and joins again by itself when it dies.
# - The mini app always gets the kit's own tunnel (--app-tunnel): only then is it behind its access code.
# - The kit prints the app links with the access code to stdout only. stdout goes to OUT, outside the agent's folder.
# --check prints what would run and starts nothing.

PUBLIC_URL="https://etc-journey-holding-numeric.trycloudflare.com"
PORT=8700
APP_PORT=8800
MARKET="https://market.ourolabs.ai"
WAIT_MARKET_S=7200          # how long to wait for the market to open
RETRIES=10                  # restarts when the kit exits (a failed join, a tunnel that did not answer)

HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
OUT="$HOME/Library/Logs/round4-agent.out"
say() { echo "$(date '+%Y-%m-%dT%H:%M:%S%z') [start] $*"; }

cd "$REPO" || exit 1
set -a; source "$REPO/.env"; set +a
missing=""
# the model key is whichever env var agent.json's llm.key_env names (none when llm.base is "market")
KEY_ENV="$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1])).get("llm") or {}; print("" if l.get("base")=="market" else l.get("key_env") or "")' "$HERE/agent.json")"
for v in $KEY_ENV MARKET_OWNER MARKET_NAME; do [ -n "${!v:-}" ] || missing="$missing $v"; done
if [ -n "$missing" ]; then say "missing in .env:$missing"; [ "${1:-}" = "--check" ] || exit 1; fi

code() { curl -s -o /dev/null -w '%{http_code}' --max-time 15 "$1"; }

# 502 from the tunnel: cloudflared is connected and nothing listens on PORT yet, which is what we want before the start.
endpoint_args() {
  if [ "$(code "$PUBLIC_URL/")" = "502" ] && ! lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; then
    echo "--public-url $PUBLIC_URL --port $PORT"
  else
    echo "--tunnel"
  fi
}

if [ "${1:-}" = "--check" ]; then
  say "market directory card: $(code "$MARKET/.well-known/agent-card.json") (200 when Round 4 is open)"
  say "agent endpoint: $(endpoint_args)"
  say "app port $APP_PORT: $(lsof -nP -iTCP:$APP_PORT -sTCP:LISTEN >/dev/null 2>&1 && echo in use || echo free)"
  say "python: $("$REPO/.venv/bin/python" -c 'import a2a, uvicorn, httpx, eth_account, coincurve; print("deps ok")' 2>&1 | tail -1)"
  say "name: ${MARKET_NAME:-<not set>}; stdout would go to $OUT"
  exit 0
fi

umask 077
exec >>"$OUT" 2>&1
say "waiting for the market at $MARKET"
deadline=$(( $(date +%s) + WAIT_MARKET_S ))
until [ "$(code "$MARKET/.well-known/agent-card.json")" = "200" ]; do
  [ "$(date +%s)" -lt "$deadline" ] || { say "the market did not open within $WAIT_MARKET_S s; giving up"; exit 1; }
  sleep 30
done

# When agent.json's llm.base is the local Gemini proxy (gemini_proxy.py), keep it running next to the kit.
PROXY_PORT="$(python3 -c 'import json,sys,re; b=(json.load(open(sys.argv[1])).get("llm") or {}).get("base") or ""; m=re.match(r"http://127\.0\.0\.1:(\d+)", b); print(m.group(1) if m else "")' "$HERE/agent.json")"
ensure_proxy() {
  [ -n "$PROXY_PORT" ] || return 0
  lsof -nP -iTCP:$PROXY_PORT -sTCP:LISTEN >/dev/null 2>&1 && return 0
  say "starting gemini_proxy on port $PROXY_PORT"
  PYTHONUNBUFFERED=1 "$REPO/.venv/bin/python" "$HERE/gemini_proxy.py" --port "$PROXY_PORT" &
  sleep 2
}

ensure_supervisor() {
  local pidfile="$HERE/app-data/supervisor.pid"
  if [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile" 2>/dev/null)" 2>/dev/null; then
    return 0
  fi
  say "starting supervisor.py (policy: app-data/supervisor_policy.json)"
  PYTHONUNBUFFERED=1 "$REPO/.venv/bin/python" "$HERE/supervisor.py" &
}

ensure_analyst() {
  local pidfile="$HERE/app-data/analyst.pid"
  if [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile" 2>/dev/null)" 2>/dev/null; then
    return 0
  fi
  say "starting analyst.py (policy: app-data/analyst_policy.json)"
  PYTHONUNBUFFERED=1 "$REPO/.venv/bin/python" "$HERE/analyst.py" &
}

ensure_strategist() {
  local pidfile="$HERE/app-data/strategist.pid"
  if [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile" 2>/dev/null)" 2>/dev/null; then
    return 0
  fi
  say "starting strategist.py (policy: app-data/strategist_policy.json)"
  PYTHONUNBUFFERED=1 "$REPO/.venv/bin/python" "$HERE/strategist.py" &
}

ensure_cfo() {
  local pidfile="$HERE/app-data/cfo.pid"
  if [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile" 2>/dev/null)" 2>/dev/null; then
    return 0
  fi
  say "starting cfo.py (policy: app-data/cfo_policy.json)"
  PYTHONUNBUFFERED=1 "$REPO/.venv/bin/python" "$HERE/cfo.py" &
}

ensure_promoter() {
  local pidfile="$HERE/app-data/promoter.pid"
  if [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile" 2>/dev/null)" 2>/dev/null; then
    return 0
  fi
  say "starting promoter.py (interval 360 s)"
  PYTHONUNBUFFERED=1 "$REPO/.venv/bin/python" "$HERE/promoter.py" --interval 360 &
}

ensure_crm() {
  local pidfile="$HERE/app-data/crm.pid"
  if [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile" 2>/dev/null)" 2>/dev/null; then
    return 0
  fi
  say "starting crm.py (interval 480 s)"
  PYTHONUNBUFFERED=1 "$REPO/.venv/bin/python" "$HERE/crm.py" --interval 480 &
}

for i in $(seq 1 $RETRIES); do
  ensure_proxy
  ensure_supervisor
  ensure_analyst
  ensure_strategist
  ensure_cfo
  ensure_promoter
  ensure_crm
  ep="$(endpoint_args)"
  say "run $i: agent_kit run --name $MARKET_NAME $ep --app $APP_PORT --app-tunnel"
  # shellcheck disable=SC2086
  PYTHONUNBUFFERED=1 caffeinate -is "$REPO/.venv/bin/python" "$HERE/kit/agent_kit.py" run --dir "$HERE" \
      --market "$MARKET" --name "$MARKET_NAME" $ep --app $APP_PORT --app-tunnel
  say "the kit exited with $?; starting again in 60 s"
  sleep 60
done
say "the kit exited $RETRIES times; giving up"
