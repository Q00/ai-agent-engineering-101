#!/usr/bin/env bash
# Starts the Round 4 shop in a tmux session. The class market asks for the claim code on every join, also a re-join
# after a restart, so the session first asks for it (typed without echo; never written to a file or the shell
# history), then runs run_round4.sh.
#   ./start_tmux.sh            # session r5
#   ./start_tmux.sh r6         # another session name
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"

if [ "${1:-}" = "--inside" ]; then                 # what runs inside the tmux session
  export LANG=C.UTF-8 LC_ALL=C.UTF-8
  cd "$HERE"
  read -rsp "claim code (market.ourolabs.ai/join; typing is not shown): " R4_OWNER; echo
  [ -n "$R4_OWNER" ] || { echo "no claim code given; run ./start_tmux.sh --inside again"; exec bash; }
  export R4_OWNER R4_NAME='정직한 Daintlab마트' R4_BUDGET_USD_DAY="${R4_BUDGET_USD_DAY:-40}"
  ./run_round4.sh || true
  echo "[start] run_round4.sh ended. This window stays as a shell with the claim code in its environment:"
  echo "        ./run_round4.sh starts the shop again."
  exec bash
fi

S="${1:-r5}"
if tmux has-session -t "$S" 2>/dev/null; then
  echo "tmux session $S already exists: tmux attach -t $S"
  exit 1
fi
tmux -u new-session -d -s "$S" -x 200 -y 50 "bash '$HERE/start_tmux.sh' --inside"
echo "started tmux session $S. Next: tmux attach -t $S, paste the claim code, Enter; detach with Ctrl-b d"
