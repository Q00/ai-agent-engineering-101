#!/bin/bash
# Operate the Round 4 agent on the server: market4.sh init | build | start | stop | restart | status | logs [n] | links
set -euo pipefail
ROOT=/srv/market
DIR="$ROOT/round4/submissions/26620029/round-4/deploy"
AGENT="$ROOT/round4/submissions/26620029/round-4"
SEC="$ROOT/secrets/r4"
KITDIR="$ROOT/state/r4/kit"
FLAG="$ROOT/control/R4_STOPPED"
dc() { docker compose -p market-r4 --env-file "$ROOT/control/compose.env" -f "$DIR/compose.yaml" "$@"; }

newkey() {                     # a Maroo (EVM) private key in hex, written straight to the file, never printed
  [ -s "$1" ] && return 0
  ( umask 077; docker run --rm --entrypoint python market-r4:1 \
      -c "from eth_account import Account; print(Account.create().key.hex())" > "$1" )
  chmod 600 "$1"
}

case "${1:-status}" in
  init)
    mkdir -p "$SEC" "$KITDIR" && chmod 700 "$SEC" "$KITDIR"
    dc build
    newkey "$SEC/shop_wallet.key"; newkey "$SEC/buyer_wallet.key"
    for f in owner.txt llm.env; do
      [ -s "$SEC/$f" ] && echo "ok      $SEC/$f" || echo "missing $SEC/$f (create it yourself, mode 600)"
    done
    echo "wallets: shop and buyer keys in $SEC (mode 600)" ;;
  build)    dc build ;;
  start)    # the key files must exist before compose mounts them, or Docker makes root-owned directories in their place
    for f in shop_wallet.key buyer_wallet.key; do [ -f "$SEC/$f" ] || { echo "no $SEC/$f; run init first"; exit 1; }; done
    rm -f "$FLAG"; dc up -d --build ;;
  stop)     touch "$FLAG"; dc stop ;;               # the flag keeps a reboot from starting it again
  restart)  [ -e "$FLAG" ] && { echo "R4_STOPPED flag set; use start"; exit 1; }; dc restart agent ;;
  logs)     tail -n "${2:-50}" "$AGENT/logs/agent-kit.log" ;;
  links)    # the [app] open lines carry the access code: for your own terminal only, do not paste them anywhere
    docker logs market-r4 2>&1 | grep -a '\[app\] open' | tail -n 2 ;;
  status)
    echo "flag: $([ -e "$FLAG" ] && echo R4_STOPPED || echo running-allowed)"
    docker ps -a --filter name=market-r4 --format '{{.Names}} {{.Status}}'
    docker stats --no-stream --format 'mem {{.MemUsage}} cpu {{.CPUPerc}}' market-r4 2>/dev/null || true
    free -m | sed -n 1,3p
    df -h "$ROOT" | tail -1
    if [ -e "$AGENT/logs/agent-kit.log" ]; then
      echo "log age: $(( $(date +%s) - $(stat -c %Y "$AGENT/logs/agent-kit.log") )) s"
      grep -a -E '\[maroo\]|\[tunnel\]|\[market\] shop joined|\[kit\] the agent is awake' "$AGENT/logs/agent-kit.log" | tail -4
    else
      echo "no logs/agent-kit.log yet"; docker logs --tail 3 market-r4 2>&1 | grep -av '\[app\] open' || true
    fi ;;
  *) echo "usage: market4.sh init|build|start|stop|restart|status|logs [n]|links"; exit 2 ;;
esac
