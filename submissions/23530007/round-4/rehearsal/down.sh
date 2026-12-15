#!/usr/bin/env bash
# Stop the local Round 4 rehearsal that up.sh started (each part runs in its own process group).
#
#   ./down.sh                stop everything; the market database, the agent folder and the customers stay
#   ./down.sh customers      stop only these parts (customers, agent, fake_llm, market, chain); e.g. to switch the
#                            customers from the fake model to the proxy without stopping the market
#   ./down.sh --wipe-market  also delete market.db (the next ./up.sh starts a new market in round 4) and customers/
#   ./down.sh --wipe-all     also delete the agent folder (wallets, forged tools, logs, notes), logs/ and cards/
# REHEARSAL_HOME picks the data folder as in up.sh. admin.key, the persona pool, the clone and the venv always stay.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
DATA=$(realpath -m "${REHEARSAL_HOME:-$HOME/.local/share/r4-rehearsal}")

stop() {
  local f=$DATA/run/$1.pid pid
  [ -s "$f" ] || return 0
  pid=$(cat "$f")
  if kill -0 "$pid" 2>/dev/null; then
    kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
    for _ in $(seq 1 30); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
    if kill -0 "$pid" 2>/dev/null; then kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null || true; fi
    echo "[down] $1 stopped (pid $pid)"
  fi
  rm -f "$f"
}

usage() { awk 'NR > 1 && /^#/ {print; next} NR > 1 {exit}' "$0"; }   # the comment block at the top

case "${1:-}" in                                 # check the arguments before stopping anything (a typo stops nothing)
  customers|agent|fake_llm|market|chain)
    for part in "$@"; do
      case "$part" in customers|agent|fake_llm|market|chain) ;; *) echo "[down] unknown part: $part"; usage; exit 1 ;; esac
    done
    for part in "$@"; do stop "$part"; done; exit 0 ;;
  ""|--wipe-market|--wipe-all) [ $# -le 1 ] || { usage; exit 1; } ;;
  *) usage; exit 1 ;;
esac
for part in customers agent fake_llm market chain; do stop "$part"; done

busy=()
for p in 8890 8810 8800 8899 8891; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null; then busy+=("$p"); fi
done
[ ${#busy[@]} -eq 0 ] || echo "[down] still listening (not started by up.sh?): ${busy[*]}"

wipe_market() {
  rm -f "$DATA"/market.db "$DATA"/market.db-wal "$DATA"/market.db-shm "$DATA/run/owner.claim"
  rm -rf "$DATA/customers"
}
case "${1:-}" in
  --wipe-market) wipe_market; echo "[down] market database and customers deleted" ;;
  --wipe-all) wipe_market; rm -rf "$DATA/agent" "$DATA/logs" "$DATA/cards"
              echo "[down] market database, customers, agent folder, logs and cards deleted" ;;
esac
