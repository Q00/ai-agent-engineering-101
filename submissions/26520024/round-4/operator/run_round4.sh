#!/usr/bin/env bash
# Starts the Claude team gateway, then the Round 4 kit on top of it. Ctrl-C stops both.
#
#   R4_NAME=<nickname> R4_OWNER=<claim code> ./run_round4.sh            # after Round 4 opens (Nov 24, 19:00 KST)
#   R4_NAME=... R4_OWNER=... ./run_round4.sh --with-buyer               # extra args go to agent_kit.py run
#
# Kit v5.1 joins as a shop only by default (one shop per GitHub account on the class market). The shop wallet gets
# 5,000,000 credits' worth of tOKRW from the market at its first join; no faucet is needed unless --with-buyer.
#
# Env: R4_MARKET (default https://market.ourolabs.ai), R4_GATEWAY_PORT (8790), R4_APP_PORT (8800),
#      R4_MODEL_<ROLE> to change one role's model (SELLER, BUYER, ANALYST, STRATEGIST, TOOLSMITH).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
AGENT="$HERE/round-4"

: "${R4_NAME:?set R4_NAME to your market nickname}"
: "${R4_OWNER:=${MARKET_OWNER:-}}"
# The class market asks for the claim code on every join, also a re-join after a restart (401 without it; checked
# 2026-11-25). Get it at market.ourolabs.ai/join (sign in with GitHub).
[ -n "$R4_OWNER" ] || { echo "set R4_OWNER to your claim code (market.ourolabs.ai/join)"; exit 1; }
OWNER_ARGS=()
[ -n "$R4_OWNER" ] && OWNER_ARGS=(--owner "$R4_OWNER")

# shellcheck disable=SC1091
set +u                                      # conda's (de)activate hooks read unset variables
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate round4                       # python 3.11, kit deps, cloudflared, a pinned claude CLI
set -u

PORT="${R4_GATEWAY_PORT:-8790}"
MARKET="${R4_MARKET:-https://market.ourolabs.ai}"
# The market's clock rules restock windows and the join signature (±600 s). Measure ours against it; never change it.
python "$HERE/gateway/clock.py" --check --market "$MARKET" || { echo "[run] clock too far off; not starting"; exit 1; }
export R4_GATEWAY_KEY="${R4_GATEWAY_KEY:-$(python -c 'import secrets; print(secrets.token_hex(16))')}"
export AGENT_LLM_BASE="http://127.0.0.1:$PORT/v1" AGENT_LLM_MODEL="claude-team" AGENT_LLM_KEY="$R4_GATEWAY_KEY"

LOG="$AGENT/logs/restarts.log"; mkdir -p "$AGENT/logs"
note() { echo "[run] $*"; echo "$(date '+%F %T') $*" >> "$LOG"; }
nap() { sleep "$1" & wait $! || true; }                 # Ctrl-C ends a wait at once

GW=""
start_gateway() {
  python "$HERE/gateway/server.py" --agent-dir "$AGENT" --state "$HERE/state" --port "$PORT" --market "$MARKET" &
  GW=$!
  for _ in $(seq 1 30); do
    curl -fs "http://127.0.0.1:$PORT/health" >/dev/null && return 0
    sleep 1
  done
  return 1
}
gateway_alive() { [ -n "$GW" ] && kill -0 "$GW" 2>/dev/null && curl -fs -m 5 "http://127.0.0.1:$PORT/health" >/dev/null; }

STOP=0
KIT=""
trap 'STOP=1; [ -n "$KIT" ] && kill "$KIT" 2>/dev/null; true' INT TERM
trap 'kill $GW 2>/dev/null || true' EXIT

start_gateway || { echo "[run] the gateway did not start"; exit 1; }

# Uptime decides the rank (week 13: rank vs uptime 0.89), so the kit is restarted when it stops, until Ctrl-C.
# A restart opens a new tunnel: the shop re-joins with the same name and key, and the mini app prints a new link.
cd "$REPO"
BACKOFF=10
while [ "$STOP" = 0 ]; do
  if ! gateway_alive; then
    note "gateway down; starting it again"
    kill "$GW" 2>/dev/null || true
    start_gateway || { note "gateway failed to start; retrying in 30 s"; nap 30; continue; }
  fi
  if ! python "$HERE/gateway/clock.py" --check --market "$MARKET"; then
    note "clock too far off the market (see above); waiting 300 s"   # settings are never changed here
    nap 300; continue
  fi
  began=$(date +%s)
  python scripts/round4/agent_kit.py run --dir "$AGENT" --market "$MARKET" \
    --name "$R4_NAME" ${OWNER_ARGS[@]+"${OWNER_ARGS[@]}"} --tunnel --app "${R4_APP_PORT:-8800}" --app-tunnel "$@" &
  KIT=$!
  rc=0; wait "$KIT" || rc=$?
  KIT=""
  [ "$STOP" = 1 ] && break
  ran=$(( $(date +%s) - began ))
  [ "$ran" -ge 600 ] && BACKOFF=10                       # it ran a while: a fresh failure, start soon
  note "kit stopped (exit $rc after ${ran} s); restarting in ${BACKOFF} s"
  nap "$BACKOFF"
  BACKOFF=$(( BACKOFF * 2 > 300 ? 300 : BACKOFF * 2 ))
done
note "stopped by the owner"
