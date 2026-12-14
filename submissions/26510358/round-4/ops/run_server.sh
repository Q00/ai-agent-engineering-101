#!/usr/bin/env bash
# Keep the shop running on the server, independent of any SSH/VSCode session.
#   ops/run_server.sh up        start systemd user services shop-kit, shop-desk (+ shop-shim with LLM=own, shop-mesh if ~/meshkit exists),
#                               enabled so they come back after a reboot (needs `loginctl enable-linger`)
#   ops/run_server.sh link      print the latest owner-app link (https://...trycloudflare.com/?k=...)
#   ops/run_server.sh restart   restart every installed service (after git pull); "restart kit|shim|desk" for one
#   ops/run_server.sh down      stop and disable everything
#   ops/run_server.sh status    services alive, recent kit events, model failures, today's tokens, disk
# Env: LLM=own (default) the shim to OpenAI (agent.json llm.model, gpt-6.1-terra,
#      AGENT_REASONING_EFFORT in .env), LLM=market the market's model desk (no shim, no key), LLM=claude the shim to `claude -p` Opus 5.5 medium with OpenAI as fallback, LLM=desk the market's model desk through the shim (16k answers, edit forge),
#      KIT_FLAGS="--with-buyer" adds kit flags. The mode is baked into the units at `up`: switch with down, then LLM=... up.
# BACKEND=tmux keeps the old tmux session "shop" (for hosts without systemd, e.g. WSL).
# systemd restarts a process 60 s after it exits (RESTART_SEC; quick tunnels answer 429 when asked too often; tmux: 10 s). Output goes to round-4/.kit/<name>.log,
# which is git-ignored on purpose: the kit prints the app link with its access code there.
set -uo pipefail
SELF=$(cd "$(dirname "$0")" && pwd)/$(basename "$0")
R=$(cd "$(dirname "$SELF")/.." && pwd)          # submissions/26510358/round-4
ROOT=$(cd "$R/../../.." && pwd)                 # repository root
S=$ROOT/submissions/26510358
PY=${PY:-$HOME/.venvs/round4/bin/python}
NAME=${NAME:-Hermes Shop}
LLM=${LLM:-own}                                 # own = OpenAI gpt-6.1-terra; market = the model desk; own/claude use ops/llm_shim.py and the key in .env
MARKET=${MARKET:-https://market.ourolabs.ai}
SESSION=${SESSION:-shop}
UNITS=$HOME/.config/systemd/user
if [ -z "${BACKEND:-}" ]; then systemctl --user show-environment >/dev/null 2>&1 && BACKEND=systemd || BACKEND=tmux; fi
read -r -a APP <<< "${APP_FLAGS:---app 8800 --app-tunnel}"
read -r -a EXTRA <<< "${KIT_FLAGS:-}"
export PATH="$HOME/.local/bin:$PATH"            # cloudflared/tmux installed without root; cron has no login PATH
export PYTHONUNBUFFERED=1                      # logs reach .kit/*.log at once, not when a buffer fills
mkdir -p "$R/.kit"
cd "$ROOT"

forever() {                                     # name, command...
  local name=$1; shift
  if [ -n "${INVOCATION_ID:-}" ]; then          # under systemd: run once, Restart= brings it back
    echo "[$(date '+%F %T')] start $name (systemd)" >> "$R/.kit/$name.log"
    exec "$@" >> "$R/.kit/$name.log" 2>&1
  fi
  while true; do
    echo "[$(date '+%F %T')] start $name" | tee -a "$R/.kit/$name.log"
    "$@" 2>&1 | tee -a "$R/.kit/$name.log"
    echo "[$(date '+%F %T')] $name exited, restart in 10 s" | tee -a "$R/.kit/$name.log"
    sleep 10
  done
}

unit() {                                        # name, env... : write ~/.config/systemd/user/shop-<name>.service
  local name=$1; shift; mkdir -p "$UNITS"
  {
    echo "[Unit]"
    echo "Description=round-4 $NAME: $name"
    echo "After=network-online.target${AFTER:+ $AFTER}"
    echo "StartLimitIntervalSec=0"
    echo "[Service]"
    for e in "$@"; do printf 'Environment="%s"\n' "$e"; done
    echo "ExecStart=$SELF $name"
    echo "ExecStopPost=/bin/sh -c 'echo \"[\$\$(date \"+%%F %%T\")] $name exited (\$\$SERVICE_RESULT \$\$EXIT_STATUS), systemd restarts in ${RESTART_SEC:-60} s\" >> $R/.kit/$name.log'"
    echo "Restart=always"
    echo "RestartSec=${RESTART_SEC:-60}"
    echo "[Install]"
    echo "WantedBy=default.target"
  } > "$UNITS/shop-$name.service"
}

sd() { systemctl --user "$@"; }
names() { for n in shim kit desk front mesh; do [ -f "$UNITS/shop-$n.service" ] && echo "shop-$n"; done; }

if [ "$BACKEND" = systemd ]; then case "${1:-}" in
  up)
    if sd is-active -q shop-kit; then echo "already up: $SELF status"; exit 0; fi
    rm -f "$UNITS"/shop-{shim,kit,desk,mesh}.service
    U="shop-kit"
    if [ "$LLM" != market ]; then RESTART_SEC=10 unit shim "PY=$PY" "LLM=$LLM"; U="shop-shim $U"; AFTER=shop-shim.service; fi
    unit kit "LLM=$LLM" "NAME=$NAME" "MARKET=$MARKET" "PY=$PY" "APP_FLAGS=${APP[*]}" "KIT_FLAGS=${EXTRA[*]:-}"
    AFTER=
    RESTART_SEC=10 unit desk "PY=$PY"; U="$U shop-desk"   # /owner/* for the app: funnel, experiments, limits
    RESTART_SEC=5 unit front "PY=$PY"; U="$U shop-front"  # shop.hermes-market.shop: page on browser GET /, rest -> kit (12-01)
    if ss -ltn 2>/dev/null | grep -q ':18765 '; then echo "mesh: port 18765 is already served by another process, no shop-mesh"
    elif [ -d "$HOME/meshkit/meshkit-py" ]; then unit mesh "PY=$PY"; U="$U shop-mesh"; fi
    sd daemon-reload && sd enable --now $U
    echo "up: $U. logs: tail -f $R/.kit/kit.log   app link (after ~1 min): $SELF link"
    loginctl show-user "$USER" -p Linger 2>/dev/null | grep -q yes || echo "warning: linger is off, services stop when you log out: loginctl enable-linger $USER"
    exit 0 ;;
  restart)
    if [ -n "${2:-}" ]; then sd restart "shop-$2"; else sd restart $(names); fi; exit ;;
  down)
    U=$(names); [ -n "$U" ] && sd disable --now $U; echo "down: ${U:-nothing installed}"; exit 0 ;;
  status)
    for n in $(names); do echo "$n $(sd is-active "$n") since $(sd show "$n" -p ActiveEnterTimestamp --value) restarts=$(sd show "$n" -p NRestarts --value)"; done
    [ -z "$(names)" ] && echo "no shop services installed: $SELF up"
    set -- status-common ;;
esac; fi

case "${1:-}" in
  up)
    if tmux has-session -t "$SESSION" 2>/dev/null; then echo "already up: tmux attach -t $SESSION"; exit 0; fi
    KIT=$(printf "LLM=%q NAME=%q %q kit" "$LLM" "$NAME" "$SELF")   # tmux windows do not see this shell's env; respawn reuses it
    if [ "${LLM:-}" = market ]; then            # the market's model desk needs no shim
      tmux new-session -d -s "$SESSION" -n kit "$KIT"
    else
      tmux new-session -d -s "$SESSION" -n shim "$SELF shim"
      sleep 3                                   # the shim must answer before the agent's first model call
      tmux new-window -d -t "$SESSION" -n kit "$KIT"
    fi
    tmux new-window -d -t "$SESSION" -n desk "$SELF desk"
    [ -d "$HOME/meshkit/meshkit-py" ] && tmux new-window -d -t "$SESSION" -n mesh "$SELF mesh"
    echo "up. watch: tmux attach -t $SESSION   app link (after ~1 min): $SELF link" ;;
  shim)
    set -a; . "$S/.env"; set +a
    [ "${LLM:-}" = claude ] && export SHIM_BACKEND=claude
    if [ "${LLM:-}" = desk ]; then export SHIM_BACKEND=desk; set -a; . "$R/.kit/owner.env"; set +a; fi
    forever shim "$PY" "$R/ops/llm_shim.py" ;;
  front)                                        # shop.hermes-market.shop -> 127.0.0.1:8889 -> kit 8890 (ops/shop_front.py)
    forever front "$PY" "$R/ops/shop_front.py" ;;
  desk)                                         # app.hermes-market.shop/owner/* -> 127.0.0.1:8801 (tunnel path rule)
    forever desk "$PY" "$R/ops/owner_desk.py" ;;
  mesh)
    export PORT=18765; cd "$HOME/meshkit/meshkit-py" && forever mesh "$PY" -I examples/miniapp_server.py ;;
  kit)
    set -a; [ -f "$S/.env" ] && . "$S/.env"; . "$R/.kit/owner.env"; set +a        # claim code: MARKET_OWNER=mk-... (.kit/ is git-ignored)
    [ "${LLM:-}" = market ] && export AGENT_LLM_BASE=market
    # LLM=desk (12-01): the market's model desk (the professor's API) through ops/llm_shim.py: the kit talks to the shim
    # as to its own model (agent.json llm.base), the shim forwards to <market>/llm/v1 with the shop's token, so answers
    # get 16k tokens, edit forge, stub guard, goal patch and clock note. (LLM=relay, MARKET -> shim, was tried 14:57 and
    # reverted: tools may only reach permission.network hosts, so 127.0.0.1 broke status/pay_guard.)
    # The kit checks its new trycloudflare URL from this host at once; the local resolver then caches "not found"
    # and the check fails for 120 s (11-24). Flushing the cache for the first 3 minutes needs no root.
    command -v resolvectl >/dev/null && ( for _ in $(seq 36); do resolvectl flush-caches 2>/dev/null; sleep 5; done ) &
    # Shop A2A address: the named tunnel (shop-tunnel, ~/.cloudflared/hermes-shop.yml) maps SHOP_PUBLIC_URL to
    # 127.0.0.1:SHOP_PORT, so a kit restart keeps the same URL. A quick tunnel changed it on every restart and left the
    # market listing a dead URL until the kit joined again (11-26: 12:46-12:50). SHOP_PUBLIC_URL= (empty) goes back to --tunnel.
    SHOP_PUBLIC_URL=${SHOP_PUBLIC_URL-https://shop.hermes-market.shop}; SHOP_PORT=${SHOP_PORT:-8890}
    if [ -n "$SHOP_PUBLIC_URL" ]; then WHERE=(--public-url "$SHOP_PUBLIC_URL" --port "$SHOP_PORT"); else WHERE=(--tunnel); fi
    forever kit "$PY" "$R/kit/agent_kit.py" run --dir "$R" --market "$MARKET" --name "$NAME" "${WHERE[@]}" \
      "${APP[@]}" ${EXTRA[@]+"${EXTRA[@]}"} ;;
  link)
    grep -o 'https://[^ ]*?k=[^ ]*' "$R/.kit/kit.log" 2>/dev/null | tail -1 || echo "no link yet: is the kit up?" ;;
  status|status-common)
    [ "$BACKEND" = tmux ] && { tmux list-windows -t "$SESSION" -F '#{window_name} #{?pane_dead,DEAD,alive}' 2>/dev/null || echo "tmux session $SESSION is not up"; }
    echo "--- recent kit events"
    grep -E '\[(tunnel|market|kit|mind|maroo)\]' "$R/.kit/kit.log" 2>/dev/null | grep -v '?k=' | tail -8
    echo "--- model failures in the last 500 kit lines: $(tail -500 "$R/.kit/kit.log" 2>/dev/null | grep -c 'model call failed')"
    "$PY" - "$R/logs/llm-shim.jsonl" <<'PY' 2>/dev/null
import json, sys, time
day = time.strftime("%F"); n = tok = bad = 0
for line in open(sys.argv[1]):
    r = json.loads(line)
    if time.strftime("%F", time.localtime(r["ts"])) == day:
        n += 1; bad += r.get("status") != 200; tok += (r.get("usage") or {}).get("total_tokens", 0)
print(f"--- shim today: {n} calls, {bad} not 200, {tok:,} tokens")
PY
    echo "--- disk: $(du -sh "$R/.kit" "$R/logs" 2>/dev/null | tr '\n' ' ')  free: $(df -h "$R" | awk 'NR==2{print $4}')" ;;
  restart)
    tmux respawn-window -k -t "$SESSION:${2:-kit}" ;;
  down)
    tmux kill-session -t "$SESSION" ;;
  *)
    echo "usage: $0 up|link|status|restart [kit|shim|mesh]|down"; exit 2 ;;
esac
