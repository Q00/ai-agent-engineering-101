#!/usr/bin/env bash
# Local Round 4 rehearsal for the yms979 agent: a market of our own, a fake model, and our agent through the
# unmodified kit. Nothing here touches the live market, and the agent runs in $DATA/agent, never in the submission folder.
#
#   ./setup.sh         once: the market's code and venv, the persona pool, the admin token (in the data folder)
#   ./up.sh            market (8890, round 4) + fake LLM (8899) + our agent (A2A 8810, mini app 8800), then the checks
#   ./up.sh market     only the market (and the fake chain)
#   ./up.sh agent      start only the agent; the market must be up. A part that already runs is left as it is (every
#                      command here): to restart the agent, ./down.sh agent first
#   ./up.sh customers  start the persona customers; the market and the agent should be up
#   ./up.sh status     what runs, the round, the restock window, the agents
#   ./down.sh          stop everything (data stays);  ./down.sh --wipe-market | --wipe-all
#
# Knobs (environment):
#   REHEARSAL_HOME=       the data folder (market.db, logs, agent/, customers/, the clone, the venv); default: this
#                         folder. It must be outside the repository, so set it when these scripts live in the repo.
#   AGENT_LLM=fake        fake (default, zero cost) | proxy: the LLM proxy on 8790 (costs money); needs AGENT_LLM_KEY
#                         (the proxy client token for the agent); AGENT_LLM_MODEL defaults to claude-haiku-5-5
#   CUSTOMERS=0           with ./up.sh: also start this many persona customers (the pool has 40)
#   CUSTOMER_LLM=fake     fake (default: each visit looks, talks to us once, pays a checkout_jwt if we send one, leaves)
#                         | proxy: needs PROXY_API_KEY (the token of the proxy client "rehearsal-customers");
#                         PROXY_MODEL defaults to claude-haiku-5-5
#   CUSTOMER_EVERY=900    seconds between one customer's visits (x0.5-1.5), as live; 120 for a quick look
#   CUSTOMER_CONCURRENCY=3
#   CHAIN=fake            fake (default): a local chain on 8891 where every new wallet gets tOKRW |
#                         testnet: the real Maroo testnet RPC (a rehearsal buyer wallet then needs the faucet)
#   SUPPLY_ALWAYS=0       1: restock always open (MARKET_SUPPLY_EVERY=0) instead of 180 s in each 20-minute slot
#   OWNER=1               join with a local claim code so the same-owner rules apply as live; 0: no owner
#   REHEARSAL_NAME=rehearsal-yms   the name the agent joins with (the live run joins with its own --name; the card
#                         shows card.json's "name" when card.json sets one)
#   SYNC_STATE=0          1: also overwrite the agent's notes.md and card.json from R4 (else copied only when missing)
#   FAKE_LLM_SCRIPT=      a JSONL of kit moves the fake LLM plays before it sleeps (plumbing tests only; see README);
#                         read when the fake LLM starts: ./down.sh fake_llm agent, then FAKE_LLM_SCRIPT=... ./up.sh agent
# Other MARKET_* economy settings in the environment (MARKET_BREAK_WINDOW, MARKET_START_CAPITAL, ...) reach the market.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)                       # code: this folder
DATA=$(realpath -m "${REHEARSAL_HOME:-$HOME/.local/share/r4-rehearsal}")             # data
export REHEARSAL_HOME=$DATA                                # rehearsal.py reads it
WT=/home/yooms/ai-agent-engineering-101/.worktrees/round-4
R4=$WT/submissions/23530007/round-4
KIT=$WT/scripts/round4/agent_kit.py
REPO=$DATA/agent-market
PY=$DATA/.venv/bin/python                                  # market, customers, fake LLM, fake chain
KPY=$R4/.venv/bin/python                                   # the kit, in the venv the live agent uses
AGENT_DIR=$DATA/agent
NAME=${REHEARSAL_NAME:-rehearsal-yms}                     # the --name the agent joins with
export REHEARSAL_NAME=$NAME
MARKET_PORT=8890 AGENT_PORT=8810 APP_PORT=8800 LLM_PORT=8899 PROXY_PORT=8790 CHAIN_PORT=8891
MARKET=http://127.0.0.1:$MARKET_PORT
CHAIN=${CHAIN:-fake}

case "$DATA/" in
  /home/yooms/ai-agent-engineering-101/*)
    echo "[up] refusing: the data folder ($DATA) is inside the repository; set REHEARSAL_HOME to a folder outside it"
    exit 1 ;;
esac
[ -x "$PY" ] && [ -d "$REPO/market" ] || { echo "[up] $DATA is not set up yet: run ./setup.sh first"; exit 1; }
mkdir -p "$DATA/logs" "$DATA/run"

usage() { awk 'NR > 1 && /^#/ {print; next} NR > 1 {exit}' "$0"; }   # the comment block at the top
alive() { [ -s "$DATA/run/$1.pid" ] && kill -0 "$(cat "$DATA/run/$1.pid")" 2>/dev/null; }
port_busy() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
wait_http() { for _ in $(seq 1 "$2"); do curl -fsS -m 2 -o /dev/null "$1" 2>/dev/null && return 0; sleep 1; done; return 1; }

# start NAME LOG CMD...: detached in its own session (down.sh stops the whole process group), pid in run/NAME.pid
start() {
  local name=$1 logf=$2; shift 2
  if alive "$name"; then echo "[up] $name is already running (pid $(cat "$DATA/run/$name.pid"))"; return 0; fi
  rm -f "$DATA/run/$name.pid"
  setsid bash -c 'echo $$ > "$0"; exec "$@"' "$DATA/run/$name.pid" "$@" >>"$logf" 2>&1 </dev/null &
  for _ in $(seq 1 25); do [ -s "$DATA/run/$name.pid" ] && break; sleep 0.2; done
  echo "[up] $name started (pid $(cat "$DATA/run/$name.pid"), log ${logf#"$DATA"/})"
}

chain_env() { if [ "$CHAIN" = fake ]; then export MAROO_RPC_URL=http://127.0.0.1:$CHAIN_PORT; fi; }
kit_joins() { local n; n=$(grep -c "buyer joined as" "$AGENT_DIR/logs/agent-kit.log" 2>/dev/null) || true; echo "${n:-0}"; }

market_up() {
  if [ "$CHAIN" = fake ]; then
    if ! alive chain && port_busy $CHAIN_PORT; then echo "[up] port $CHAIN_PORT is taken by another process"; exit 1; fi
    start chain "$DATA/logs/fake_chain.log" "$PY" "$HERE/fake_chain_server.py" --repo "$REPO" --port $CHAIN_PORT
  fi
  if ! alive market && port_busy $MARKET_PORT; then echo "[up] port $MARKET_PORT is taken by another process"; exit 1; fi
  [ -s "$DATA/admin.key" ] || (umask 077; openssl rand -hex 24 > "$DATA/admin.key")
  (
    unset MARKET_PUBLIC MARKET_BASE_URL GITHUB_CLIENT_ID GITHUB_CLIENT_SECRET MARKET_STUDENTS
    MARKET_ADMIN_TOKEN=$(cat "$DATA/admin.key"); export MARKET_ADMIN_TOKEN
    if [ "${SUPPLY_ALWAYS:-0}" = 1 ]; then export MARKET_SUPPLY_EVERY=0; fi
    chain_env
    start market "$DATA/logs/market.log" "$PY" "$REPO/market/server.py" --host 127.0.0.1 --port $MARKET_PORT \
      --db "$DATA/market.db"
  )
  wait_http "$MARKET/api/demand" 40 || { echo "[up] the market did not answer; see logs/market.log"; exit 1; }
  local rnd
  rnd=$(curl -fsS "$MARKET/api/restock" | "$PY" -c "import json,sys; print(json.load(sys.stdin)['round'])")
  if [ "$rnd" != 4 ]; then "$PY" "$HERE/rehearsal.py" round 4 >/dev/null && echo "[up] market switched to round 4 (restock open for 600 s)"; fi
  "$PY" "$HERE/rehearsal.py" cards >/dev/null && echo "[up] entity cards saved in cards/"
  echo "[up] market on $MARKET (round 4; chain: $CHAIN; admin token in admin.key; data in $DATA)"
}

fake_llm_up() {
  if ! alive fake_llm && port_busy $LLM_PORT; then echo "[up] port $LLM_PORT is taken by another process"; exit 1; fi
  local extra=()
  if [ -n "${FAKE_LLM_SCRIPT:-}" ]; then
    if alive fake_llm; then
      echo "[up] NOTE: the fake LLM already runs, so FAKE_LLM_SCRIPT is not read; ./down.sh fake_llm agent first"
    fi
    extra=(--script "$(realpath "$FAKE_LLM_SCRIPT")")
  fi
  start fake_llm "$DATA/logs/fake_llm.out" "$PY" "$HERE/fake_llm.py" --port $LLM_PORT --log "$DATA/logs" --target "$NAME" "${extra[@]}"
  wait_http "http://127.0.0.1:$LLM_PORT/health" 20 || { echo "[up] the fake LLM did not answer"; exit 1; }
}

prepare_agent() {
  mkdir -p "$AGENT_DIR"
  if [ ! -f "$DATA/run/starter/agent.json" ]; then "$KPY" "$KIT" starter --dir "$DATA/run/starter" --app >/dev/null; fi
  local src_json=$R4/agent.json src_app=$R4/app
  [ -f "$src_json" ] || src_json=$DATA/run/starter/agent.json
  [ -d "$src_app" ] || src_app=$DATA/run/starter/app
  cp "$src_json" "$AGENT_DIR/agent.json"
  rm -rf "$AGENT_DIR/app" && cp -r "$src_app" "$AGENT_DIR/app"
  echo "[up] agent folder: agent.json from ${src_json%/agent.json}, app/ from ${src_app%/app}"
  for f in notes.md card.json; do
    if [ -f "$R4/$f" ] && { [ ! -f "$AGENT_DIR/$f" ] || [ "${SYNC_STATE:-0}" = 1 ]; }; then
      cp "$R4/$f" "$AGENT_DIR/$f" && echo "[up] agent folder: $f from R4"
    fi
  done
}

agent_up() {
  wait_http "$MARKET/api/demand" 5 || { echo "[up] the market is not up (./up.sh market)"; exit 1; }
  if ! alive agent; then
    for p in $AGENT_PORT $APP_PORT; do port_busy "$p" && { echo "[up] port $p is taken by another process"; exit 1; }; done
  fi
  local base model key
  case "${AGENT_LLM:-fake}" in
    fake) fake_llm_up; base=http://127.0.0.1:$LLM_PORT/v1 model=fake-rehearsal key=fake ;;
    proxy) port_busy $PROXY_PORT || { echo "[up] no LLM proxy on 127.0.0.1:$PROXY_PORT"; exit 1; }
           base=http://127.0.0.1:$PROXY_PORT/v1 model=${AGENT_LLM_MODEL:-claude-haiku-5-5}
           key=${AGENT_LLM_KEY:?set AGENT_LLM_KEY to the LLM proxy token for the rehearsal agent} ;;
    *) echo "[up] AGENT_LLM is fake or proxy"; exit 1 ;;
  esac
  prepare_agent
  [ "${OWNER:-1}" = 1 ] && "$PY" "$HERE/rehearsal.py" owner >/dev/null
  local was_up=0 joins_before
  alive agent && was_up=1
  joins_before=$(kit_joins)
  (
    unset OPENROUTER_API_KEY MARKET_OWNER
    export AGENT_LLM_BASE=$base AGENT_LLM_MODEL=$model AGENT_LLM_KEY=$key
    if [ "${OWNER:-1}" = 1 ]; then MARKET_OWNER=$(cat "$DATA/run/owner.claim"); export MARKET_OWNER; fi
    chain_env
    start agent "$DATA/logs/kit.out" "$KPY" "$KIT" run --dir "$AGENT_DIR" --market "$MARKET" --name "$NAME" \
      --port $AGENT_PORT --app $APP_PORT
  )
  wait_http "http://127.0.0.1:$AGENT_PORT/.well-known/agent-card.json" 60 || { echo "[up] no agent card; see logs/kit.out"; exit 1; }
  if [ "$was_up" = 0 ]; then                               # wait for this start's join, not an older run's line
    for _ in $(seq 1 40); do [ "$(kit_joins)" -gt "$joins_before" ] && break; sleep 1; done
  fi
  wait_http "http://127.0.0.1:$APP_PORT/" 30 || true
  echo "[up] agent $NAME (model: ${AGENT_LLM:-fake} $model): card http://127.0.0.1:$AGENT_PORT/.well-known/agent-card.json, app http://127.0.0.1:$APP_PORT/"
}

customers_up() {
  local n=${CUSTOMERS:-3} base model key
  [ -s "$DATA/personas/pool.jsonl" ] || { echo "[up] no personas/pool.jsonl: run ./setup.sh"; exit 1; }
  case "${CUSTOMER_LLM:-fake}" in
    fake) fake_llm_up; base=http://127.0.0.1:$LLM_PORT/v1 model=fake-customer key=fake ;;
    proxy) port_busy $PROXY_PORT || { echo "[up] no LLM proxy on 127.0.0.1:$PROXY_PORT"; exit 1; }
           base=http://127.0.0.1:$PROXY_PORT/v1 model=${PROXY_MODEL:-claude-haiku-5-5}
           key=${PROXY_API_KEY:?set PROXY_API_KEY to the token of the proxy client rehearsal-customers} ;;
    *) echo "[up] CUSTOMER_LLM is fake or proxy"; exit 1 ;;
  esac
  (
    export PROXY_BASE=$base PROXY_MODEL=$model PROXY_API_KEY=$key
    unset PROXY_STRATEGY_MODEL
    MARKET_ADMIN_TOKEN=$(cat "$DATA/admin.key"); export MARKET_ADMIN_TOKEN
    start customers "$DATA/logs/customers.log" "$PY" "$REPO/house/customer.py" supervise \
      --pool "$DATA/personas/pool.jsonl" --state "$DATA/customers" --market "$MARKET" --active "$n" \
      --concurrency "${CUSTOMER_CONCURRENCY:-3}" --every "${CUSTOMER_EVERY:-900}"
  )
  echo "[up] $n persona customers (model: ${CUSTOMER_LLM:-fake} $model, a visit every ${CUSTOMER_EVERY:-900} s x0.5-1.5)"
}

case "${1:-all}" in
  all) market_up; agent_up
       if [ "${CUSTOMERS:-0}" -gt 0 ]; then customers_up; fi
       "$PY" "$HERE/rehearsal.py" check ;;
  market) market_up ;;
  agent) agent_up; "$PY" "$HERE/rehearsal.py" check ;;
  customers) customers_up ;;
  status) "$PY" "$HERE/rehearsal.py" status ;;
  *) usage; exit 1 ;;
esac
