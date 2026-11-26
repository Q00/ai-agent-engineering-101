#!/usr/bin/env bash
# Round 4 operations: one tmux session with five windows (proxy, agent, watch, brain, share: info desk report links) that keeps the agent running.
#
#   ops/run.sh start [options]   start the session (or bring back windows that died)
#   ops/run.sh stop  [options]   stop the kit, then the session
#   ops/run.sh restart-agent     stop the kit; its loop starts it again at once (new tunnels; the new app link goes to
#                                the phone). With no kit running (the loop waits after a failed start), it wakes the loop.
#   ops/run.sh hold              stop the kit and keep it stopped (the session, proxy and watch stay up)
#   ops/run.sh resume            end a hold: the loop starts the kit again at once
#   ops/run.sh status [options]  windows, kit process, restarts, then ops/status.py
#   ops/run.sh plan  [options]   print what start would run (secrets are never printed)
#   ops/run.sh selftest          check the kit's sandbox without starting anything
#   ops/run.sh links             print the saved app links (they carry the access code: your own terminal only)
#
# Options (also as R4_<NAME> environment variables; the last start's options stay the defaults for that folder):
#   --market URL      R4_MARKET      default https://market.ourolabs.ai; any other URL is a rehearsal
#   --rehearsal                      the local rehearsal market, http://127.0.0.1:8890
#   --name NAME       R4_NAME        default yms979
#   --dir DIR         R4_DIR         default this round-4 folder; a rehearsal needs a folder outside the repository
#   --session S       R4_SESSION     default r4 (a rehearsal: r4-rehearsal)
#   --port N          R4_PORT        the agent's A2A port, default 8810
#   --app-port N      R4_APP_PORT    the mini app's port, default 8800 (0: no app)
#   --tunnel/--no-tunnel, --app-tunnel/--no-app-tunnel   default on for the live market, off for a rehearsal
#   --llm-base URL    R4_LLM_BASE    an OpenAI-compatible endpoint instead of the proxy (e.g. a fake LLM on :8899)
#   --llm-model ID    R4_LLM_MODEL   AGENT_LLM_MODEL for the kit (only matters when agent.json names no model)
#   --proxy-url URL   R4_PROXY_URL   the proxy, default http://127.0.0.1:8790
#   --no-proxy                       do not run ops/llm_proxy.py in a proxy window
#   --no-sandbox      R4_SANDBOX=0   run the kit without the user-namespace sandbox (see RUNBOOK.md, 7)
#   --push                           push alerts in a rehearsal too
#
# The agent loop does not start a kit while another program holds its ports (a second kit, a rehearsal on the same
# ports): two kits on one port would answer for each other.
#
# The claim code is read from /run/user/<uid>/r4_owner.key (written by start from R4_OWNER), else
# ~/.config/ai-agent-market/owner.key, else ~/.config/ai-agent-market/owner. It and the proxy token reach the kit
# through a pipe on stdin, never through its arguments or environment, which other processes and forged tools can read.
set -uo pipefail

OPS=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
R4=$(dirname "$OPS")
REPO=$(cd "$R4/../../.." && pwd -P)
KIT="$REPO/scripts/round4/agent_kit.py"
PY="$R4/.venv/bin/python"
CFG="$HOME/.config/ai-agent-market"
LIVE_MARKET="https://market.ourolabs.ai"
REAL_UID=$(id -u)
RUNTIME="/run/user/$REAL_UID"
SAFE_PATH="$R4/.venv/bin:$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"
STATE_ROOT="${R4_STATE_ROOT:-$HOME/.local/state/r4-ops}"

say() { printf '[run] %s %s\n' "$(date '+%m-%d %H:%M:%S')" "$*"; }
die() { printf '[run] 오류: %s\n' "$*" >&2; exit 1; }
inside_git() {                       # is $1 (or a folder above it) a git checkout? (a worktree has a .git file)
  local d=$1
  while [ -n "$d" ] && [ "$d" != / ]; do
    [ -e "$d/.git" ] && return 0
    d=$(dirname "$d")
  done
  return 1
}
port_busy() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }   # something already listens on 127.0.0.1:$1

# --- the kit launcher: reads the claim code and the proxy token from stdin, then runs the kit in this process
LAUNCHER='
import os, runpy, signal, sys
def stop(*_):
    raise KeyboardInterrupt
# unshare --fork leaves SIGINT and SIGTERM ignored; Ctrl-C, stop and restart-agent all mean "stop cleanly"
signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGHUP, stop)
owner = sys.stdin.readline().strip()
token = sys.stdin.readline().strip()
null = os.open(os.devnull, os.O_RDONLY)
os.dup2(null, 0)
os.close(null)
if token:
    os.environ["AGENT_LLM_KEY"] = os.environ["R4_LLM_TOKEN"] = token
kit, argv = sys.argv[1], sys.argv[2:]
if owner:
    argv += ["--owner", owner]
sys.argv = [kit] + argv
runpy.run_path(kit, run_name="__main__")
'

# --- the sandbox, run as root of a new user namespace with its own mount and PID namespaces.
# $HOME and /tmp are replaced by views that hold only the bind mounts named in the specs (rw:path or ro:path);
# /var/tmp, /dev/shm and /run/user/<uid> become empty, and the docker socket becomes /dev/null. Bash stays PID 1 (the
# "exit" after "$@" stops bash from exec-ing the kit, which as PID 1 would drop signals); when the namespace ends,
# everything in it ends (no orphaned cloudflared).
# shellcheck disable=SC2016  # this is bash source for the sandbox: it expands there, not here
SANDBOX_SH='
set -euo pipefail
real_uid=$1 home=$2 n=$3
shift 3
specs=("${@:1:$n}")
shift "$n"
st=/mnt
mount -t tmpfs -o mode=0755,size=512m r4sandbox "$st"
mkdir -p "$st/home" "$st/tmp"
chmod 1777 "$st/tmp"
for spec in "${specs[@]}"; do
  mode=${spec%%:*} path=${spec#*:}
  case "$path" in
    "$home"/*) dst="$st/home${path#"$home"}" ;;
    /tmp/*) dst="$st/tmp${path#/tmp}" ;;
    *) continue ;;
  esac
  if [ -d "$path" ]; then mkdir -p "$dst"; else mkdir -p "$(dirname "$dst")"; [ -e "$dst" ] || : > "$dst"; fi   # never truncate a file inside an already bound folder
  mount --bind "$path" "$dst"
  if [ "$mode" = ro ]; then mount -o remount,bind,ro "$dst"; fi
done
mount --rbind "$st/home" "$home"
mount --rbind "$st/tmp" /tmp
for d in /var/tmp /dev/shm "/run/user/$real_uid"; do
  if [ -d "$d" ]; then mount -t tmpfs -o mode=0700,size=64m r4empty "$d"; fi
done
if [ -S /run/docker.sock ]; then mount --bind /dev/null /run/docker.sock; fi
cd /
"$@"
exit $?
'

SELFTEST_PY='
import os, pathlib, subprocess, sys
home, d, kit = pathlib.Path(os.environ["HOME"]), pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
ro, tunnel = [pathlib.Path(p) for p in sys.argv[3].split(":") if p], sys.argv[4] == "1"
bad = [p for p in (".claude", ".config", ".ssh", ".netrc", ".cache", ".bash_history", ".local/state") if (home / p).exists()]
assert not bad, f"visible in the sandbox: {bad}"
assert kit.is_file(), "the kit is not visible"
assert os.access(d, os.W_OK), "the agent folder is not writable"
for p in ro:
    assert not os.access(p, os.W_OK), f"{p} is writable"
assert not pathlib.Path("/run/docker.sock").is_socket(), "the docker socket is reachable"
assert len([p for p in os.listdir("/proc") if p.isdigit()]) < 20, "other processes are visible"
import httpx, uvicorn, a2a, eth_account  # noqa: F401  (the kit needs them)
if tunnel:
    subprocess.run(["cloudflared", "--version"], check=True, capture_output=True, timeout=30)
print("SANDBOX-OK")
'

# --- options

parse_opts() {                       # flag > R4_* environment > the last start for this folder > default
  local -A o=()
  local rehearsal=0 k
  while [ $# -gt 0 ]; do
    case "$1" in
      --market|--name|--dir|--session|--port|--app-port|--llm-base|--llm-model|--proxy-url)
        [ $# -ge 2 ] || die "$1 에 값이 필요함"
        k=${1#--}; k=${k//-/_}; o[${k^^}]=$2; shift ;;
      --tunnel) o[TUNNEL]=1 ;;
      --no-tunnel) o[TUNNEL]=0 ;;
      --app-tunnel) o[APP_TUNNEL]=1 ;;
      --no-app-tunnel) o[APP_TUNNEL]=0 ;;
      --no-proxy) o[PROXY_MODE]=0 ;;
      --no-sandbox) o[SANDBOX]=0 ;;
      --sandbox) o[SANDBOX]=1 ;;
      --push) o[PUSH]=1 ;;
      --rehearsal) rehearsal=1 ;;
      *) die "모르는 옵션: $1 (ops/run.sh 맨 위 설명 참고)" ;;
    esac
    shift
  done
  DIR=${o[DIR]:-${R4_DIR:-$R4}}
  DIR=$(realpath -m -- "$DIR") || die "폴더 경로를 읽을 수 없음: $DIR"   # start creates it (preflight); nothing else does
  STATE="$STATE_ROOT/$(basename "$DIR")-$(printf '%s' "$DIR" | sha1sum | cut -c1-8)"
  ENVFILE="$STATE/run.env"
  # shellcheck disable=SC2034  # read through ${!s} in pick() after the eval below
  local s_MARKET="" s_NAME="" s_SESSION="" s_PORT="" s_APP_PORT="" s_TUNNEL="" s_APP_TUNNEL="" s_LLM_BASE="" \
        s_LLM_MODEL="" s_PROXY_URL="" s_PROXY_MODE="" s_PUSH=""
  if [ -f "$ENVFILE" ]; then                # written by write_env with printf %q, outside the agent's folder
    eval "$(grep -E '^(MARKET|NAME|SESSION|PORT|APP_PORT|TUNNEL|APP_TUNNEL|LLM_BASE|LLM_MODEL|PROXY_URL|PROXY_MODE|PUSH)=' "$ENVFILE" | sed 's/^/s_/')"
  fi
  pick() { local v=${o[$1]:-}; [ -n "$v" ] || { local e="R4_$1"; v=${!e:-}; }; [ -n "$v" ] || { local s="s_$1"; v=${!s:-}; }; printf '%s' "${v:-$2}"; }
  MARKET=$(pick MARKET "$LIVE_MARKET"); NAME=$(pick NAME yms979); SESSION=$(pick SESSION "")
  PORT=$(pick PORT 8810); APP_PORT=$(pick APP_PORT 8800); TUNNEL=$(pick TUNNEL ""); APP_TUNNEL=$(pick APP_TUNNEL "")
  LLM_BASE=$(pick LLM_BASE ""); LLM_MODEL=$(pick LLM_MODEL ""); PROXY_URL=$(pick PROXY_URL http://127.0.0.1:8790)
  PROXY_MODE=${o[PROXY_MODE]:-${R4_PROXY_MODE:-}}; PUSH=$(pick PUSH "")
  SANDBOX=${o[SANDBOX]:-${R4_SANDBOX:-1}}       # not taken from the last start: a failed self-test must not stick
  BACKOFF_MIN=${R4_BACKOFF_MIN:-10}; BACKOFF_MAX=${R4_BACKOFF_MAX:-300}
  [ "$rehearsal" = 1 ] && [ "$MARKET" = "$LIVE_MARKET" ] && MARKET=http://127.0.0.1:8890
  MARKET=${MARKET%/}
  if [ "$MARKET" = "$LIVE_MARKET" ]; then
    MODE=live
    : "${SESSION:=r4}" "${TUNNEL:=1}" "${APP_TUNNEL:=1}" "${PUSH:=1}"
    LINKS="$CFG/r4_app_links.key"
  else
    MODE=rehearsal
    # the rehearsal's wallets, logs and tools must never land in the submission or in any git checkout
    if inside_git "$DIR"; then
      die "리허설($MARKET)에는 git 저장소 안의 폴더를 쓰지 않습니다($DIR): --dir 로 저장소 밖 폴더를 주세요 (예: --dir /tmp/r4-rehearsal)"
    fi
    case "$REPO/" in "$DIR/"*) die "리허설 폴더가 저장소를 품고 있음($DIR): --dir 로 저장소 밖의 빈 폴더를 주세요" ;; esac
    : "${SESSION:=r4-rehearsal}" "${TUNNEL:=0}" "${APP_TUNNEL:=0}" "${PUSH:=0}"
    LINKS="$CFG/r4_app_links_rehearsal.key"
  fi
  if [ -n "$LLM_BASE" ]; then : "${PROXY_MODE:=0}"; else : "${PROXY_MODE:=1}"; fi
  # dedupe keys and the hourly push budget: a rehearsal (even printing only) keeps its own, so it can never use up or
  # silence the live alerts (watch keys such as kit_down:crit or the day's digest are the same in every folder)
  if [ "$MODE" = live ]; then NOTIFY_STATE=${R4_NOTIFY_STATE:-$STATE_ROOT/notify.json}
  else NOTIFY_STATE=${R4_NOTIFY_STATE:-$STATE/notify.json}; fi
  [ -n "${R4_LINKS_FILE:-}" ] && LINKS=$R4_LINKS_FILE
  return 0
}

write_env() {
  mkdir -p "$STATE" && chmod 700 "$STATE_ROOT" "$STATE"
  local v
  : > "$ENVFILE.tmp"
  for v in MODE MARKET NAME DIR SESSION PORT APP_PORT TUNNEL APP_TUNNEL LLM_BASE LLM_MODEL PROXY_URL PROXY_MODE \
           SANDBOX PUSH STATE LINKS NOTIFY_STATE BACKOFF_MIN BACKOFF_MAX; do
    printf '%s=%q\n' "$v" "${!v}" >> "$ENVFILE.tmp"
  done
  mv "$ENVFILE.tmp" "$ENVFILE"
  "$PY" -I -c 'import json, sys, time
e = dict(a.split("=", 1) for a in sys.argv[2:])
num = lambda k: int(e.get(k) or 0)
flag = lambda k: e.get(k) == "1"
json.dump({"mode": e["MODE"], "market": e["MARKET"], "name": e["NAME"], "dir": e["DIR"], "session": e["SESSION"],
           "port": num("PORT"), "app_port": num("APP_PORT"), "tunnel": flag("TUNNEL"), "app_tunnel": flag("APP_TUNNEL"),
           "llm_via_proxy": flag("PROXY_MODE"), "proxy": e["PROXY_URL"], "sandbox": flag("SANDBOX"),
           "push": flag("PUSH"), "written_at": int(time.time())}, open(sys.argv[1], "w"), indent=1)' \
    "$STATE/run.json" MODE="$MODE" MARKET="$MARKET" NAME="$NAME" DIR="$DIR" SESSION="$SESSION" PORT="$PORT" \
    APP_PORT="$APP_PORT" TUNNEL="$TUNNEL" APP_TUNNEL="$APP_TUNNEL" PROXY_MODE="$PROXY_MODE" PROXY_URL="$PROXY_URL" \
    SANDBOX="$SANDBOX" PUSH="$PUSH"
}

load_env() {
  [ -f "$1" ] || die "설정 파일이 없음: $1 (ops/run.sh start 를 먼저)"
  # shellcheck disable=SC1090
  . "$1"
}

# --- pieces of the agent loop

kit_args() {
  KARGS=(run --dir "$DIR" --market "$MARKET" --name "$NAME" --port "$PORT")
  [ "$TUNNEL" = 1 ] && KARGS+=(--tunnel)
  if [ "${APP_PORT:-0}" != 0 ]; then
    KARGS+=(--app "$APP_PORT")
    [ "$APP_TUNNEL" = 1 ] && KARGS+=(--app-tunnel)
  fi
  return 0
}

kit_env() {                          # the kit's whole environment: no secrets, nothing inherited
  local json_model model
  KENV=(HOME="$HOME" PATH="$SAFE_PATH" LANG=C.UTF-8 TERM=dumb AGENT_LLM_BASE="${LLM_BASE:-$PROXY_URL/v1}")
  if [ -n "$LLM_MODEL" ]; then KENV+=(AGENT_LLM_MODEL="$LLM_MODEL"); return 0; fi
  json_model=$("$PY" -I -c 'import json, sys
try:
    m = (json.load(open(sys.argv[1], encoding="utf-8")).get("llm") or {}).get("model") or ""
except Exception:
    m = ""
print("" if m.startswith("<") else m)' "$DIR/agent.json" 2>/dev/null)
  [ -n "$json_model" ] && return 0          # the kit uses agent.json llm.model (the proxy may still choose)
  if [ "$PROXY_MODE" = 1 ]; then              # agent.json names no model: take the one the proxy gives the agent
    model=$(curl -fsS -m 5 "$PROXY_URL/budget" 2>/dev/null | "$PY" -I -c 'import json, sys
try:
    m = json.load(sys.stdin).get("models") or {}
except Exception:
    m = {}
print(m.get("agent") or next(iter(m.values()), ""))' 2>/dev/null)
  fi
  KENV+=(AGENT_LLM_MODEL="${model:-claude-sonnet-5-5}")
  return 0
}

sandbox_specs() {
  SPECS=("rw:$DIR")
  case "$OPS/" in "$DIR"/*) SPECS+=("ro:$OPS") ;; esac
  local p
  for p in $(sandbox_extra_ro); do SPECS+=("ro:$p"); done
  SPECS+=("ro:$R4/.venv" "ro:$(dirname "$KIT")")
  local home
  home=$(sed -n 's/^home *= *//p' "$R4/.venv/pyvenv.cfg" 2>/dev/null)
  [ -n "$home" ] && SPECS+=("ro:$(dirname "$home")")
  local cf
  cf=$(PATH=$SAFE_PATH command -v cloudflared 2>/dev/null) && SPECS+=("ro:$(readlink -f "$cf")")
  return 0
}

# Host-run code, the owner's page and git rules inside the agent folder: a forged tool must not edit what later runs outside
# the sandbox (rehearsal/), the app page the owner opens with the access cookie (app/; watch writes status.json from
# outside, so the kit still serves it), or un-ignore the wallet keys (.gitignore). Paths without spaces only.
sandbox_extra_ro() {
  local p
  for p in "$DIR/rehearsal" "$DIR/.gitignore" "$DIR/app"; do
    case "$p" in "$R4"/*) [ -e "$p" ] && printf '%s\n' "$p" ;; esac
  done
  return 0
}

sandbox_ro_paths() {
  local out="$R4/.venv" p
  case "$OPS/" in "$DIR"/*) out="$out:$OPS" ;; esac
  for p in $(sandbox_extra_ro); do out="$out:$p"; done
  printf '%s' "$out"
}

sandbox_selftest() {
  sandbox_specs
  kit_env
  local out
  out=$(env -i "${KENV[@]}" unshare --user --map-root-user --mount --pid --fork --mount-proc --kill-child \
        bash -c "$SANDBOX_SH" r4-sandbox "$REAL_UID" "$HOME" "${#SPECS[@]}" "${SPECS[@]}" \
        "$PY" -I -c "$SELFTEST_PY" "$DIR" "$KIT" "$(sandbox_ro_paths)" "$TUNNEL" </dev/null 2>&1)
  if [[ "$out" == *SANDBOX-OK* ]]; then return 0; fi
  printf '%s\n' "$out" | tail -5 >&2
  return 1
}

read_owner() {
  OWNER=""
  [ "$MODE" = live ] || return 0
  local f
  for f in "$RUNTIME/r4_owner.key" "$CFG/owner.key" "$CFG/owner"; do
    if [ -s "$f" ]; then IFS= read -r OWNER < "$f" || true; OWNER=${OWNER//[$'\r\n\t ']/}; [ -n "$OWNER" ] && return 0; fi
  done
  return 0
}

read_token() {
  TOKEN=""
  if [ "$PROXY_MODE" = 1 ] && [ -f "$OPS/llm_proxy.py" ]; then
    # a rehearsal through the proxy runs on its own client (llm.json rehearsal-agent: own caps, own ledger line)
    local client=agent
    [ "$MODE" = rehearsal ] && client=rehearsal-agent
    TOKEN=$("$PY" -I "$OPS/llm_proxy.py" token "$client" 2>/dev/null | tail -1) || TOKEN=""
  elif [ -n "$LLM_BASE" ]; then
    TOKEN=rehearsal
  fi
  return 0
}

launch_kit() {
  if [ "$SANDBOX" = 1 ]; then
    env -i "${KENV[@]}" unshare --user --map-root-user --mount --pid --fork --mount-proc --kill-child \
      bash -c "$SANDBOX_SH" r4-sandbox "$REAL_UID" "$HOME" "${#SPECS[@]}" "${SPECS[@]}" \
      "$PY" -I -u -c "$LAUNCHER" "$KIT" "${KARGS[@]}"
  else
    env -i "${KENV[@]}" "$PY" -I -u -c "$LAUNCHER" "$KIT" "${KARGS[@]}"
  fi
}

kill_tunnels() {                     # cloudflared a kit started but could not stop (see watch.py tidy_tunnels)
  local p pid ppid
  for p in "$PORT" "$APP_PORT"; do
    { [ -n "$p" ] && [ "$p" != 0 ]; } || continue
    for pid in $(pgrep -f "^cloudflared tunnel --no-autoupdate --url http://127\.0\.0\.1:$p\$" 2>/dev/null); do
      ppid=$(ps -o ppid= -p "$pid" 2>/dev/null | tr -d ' ')
      # only orphans: a tunnel whose parent is a running kit (this folder's or another's, e.g. live while a
      # rehearsal stops) is that kit's
      if [ -n "$ppid" ] && tr '\0' ' ' < "/proc/$ppid/cmdline" 2>/dev/null | grep -q 'agent_kit\.py run '; then continue; fi
      kill "$pid" 2>/dev/null
    done
  done
  return 0
}

loop_pid() {                         # the agent loop's bash: its pid file, else the agent pane; never a reused pid
  local pid
  for pid in "$(cat "$STATE/agent-loop.pid" 2>/dev/null)" \
             "$(tmux display-message -p -t "=$SESSION:agent" '#{pane_pid}' 2>/dev/null)"; do
    if [ -n "$pid" ] && tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null | grep -qF "agent-loop $ENVFILE"; then
      printf '%s' "$pid"
      return 0
    fi
  done
  return 1
}

kit_pids() {
  "$PY" -I - "$DIR" <<'PYEOF'
import os, sys
from pathlib import Path
want = Path(sys.argv[1]).resolve()
for p in Path("/proc").iterdir():
    if not p.name.isdigit():
        continue
    try:
        a = [x.decode("utf-8", "replace") for x in (p / "cmdline").read_bytes().split(b"\0") if x]
    except OSError:
        continue
    if a and os.path.basename(a[0]).startswith("python") and any(x.endswith("agent_kit.py") for x in a) \
            and "run" in a and "--dir" in a and a.index("--dir") + 1 < len(a) and Path(a[a.index("--dir") + 1]).resolve() == want:
        print(p.name)
PYEOF
}

wait_market() {
  local n=0
  until curl -fsS -m 10 -o /dev/null "$MARKET/.well-known/agent-card.json" 2>/dev/null; do
    [ -n "${STOP:-}" ] && return 1
    [ $((n % 6)) -eq 0 ] && say "시장 디렉터리 카드가 아직 없음 ($MARKET/.well-known/agent-card.json): 10초마다 확인"
    n=$((n + 1))
    sleep 10 & wait $!
  done
  return 0
}

wait_proxy() {
  local _
  for _ in $(seq 1 "$1"); do
    curl -fsS -m 3 -o /dev/null "$PROXY_URL/healthz" 2>/dev/null && return 0
    [ -n "${STOP:-}" ] && return 1
    sleep 1
  done
  say "프록시 $PROXY_URL/healthz 응답 없음: kit는 그대로 시작 (a2a 툴은 LLM 없이도 답함)"
  return 0
}

# --- the three loops (each runs in its own tmux window)

agent_loop() {
  load_env "$1"
  trap 'STOP=1' INT TERM HUP
  trap 'WAKE=1' USR1                   # restart-agent / resume: skip the wait and start the kit now
  local backoff=$BACKOFF_MIN t0 t1 rc push=() busy_said="" held_said=""
  [ "$PUSH" = 1 ] || push=(--no-push)
  [ "$MODE" = rehearsal ] && push+=(--label "[리허설] ")
  mkdir -p "$DIR/logs"
  echo $$ > "$STATE/agent-loop.pid"
  while [ -z "${STOP:-}" ]; do
    load_env "$1"                      # a later start may have changed the settings; they apply from the next kit
    WAKE=""
    if [ -e "$STATE/hold" ]; then
      [ -n "$held_said" ] || say "hold 중: kit를 시작하지 않고 기다림 (ops/run.sh resume 으로 다시 시작)"
      held_said=1
      sleep 30 & wait $!
      continue
    fi
    held_said=""
    wait_market || break
    if port_busy "$PORT" || { [ "${APP_PORT:-0}" != 0 ] && port_busy "$APP_PORT"; }; then
      [ -n "$busy_said" ] || say "포트 $PORT 또는 $APP_PORT 를 다른 프로그램이 이미 씀 (다른 kit나 리허설?): kit를 시작하지 않고 30초마다 다시 확인. 확인: ss -ltnp | grep -E ':($PORT|$APP_PORT) '"
      busy_said=1
      sleep 30 & wait $!
      continue
    fi
    busy_said=""
    [ "$PROXY_MODE" = 1 ] && { wait_proxy 60 || break; }
    kit_args
    kit_env
    sandbox_specs
    read_owner
    read_token
    [ "$MODE" = live ] && [ -z "$OWNER" ] && say "claim code를 못 찾음 ($CFG/owner.key): 시장이 참가를 거절할 수 있음"
    [ "$PROXY_MODE" = 1 ] && [ -z "$TOKEN" ] && say "프록시 토큰을 못 받음 (ops/llm_proxy.py token agent): LLM 호출이 401로 실패할 수 있음"
    WAKE=""                              # a wake that came while waiting is used up by this start
    t0=$(date +%s)
    say "kit 시작: $MODE, $NAME, 포트 $PORT/$APP_PORT, 터널 $TUNNEL/$APP_TUNNEL, 샌드박스 $SANDBOX, 모델 경유 ${LLM_BASE:-$PROXY_URL/v1}"
    { printf '%s\n%s\n' "$OWNER" "$TOKEN"; } | launch_kit 2>&1 | \
      "$PY" -I -u "$OPS/notify.py" applinks --links-file "$LINKS" --state-dir "$STATE" \
        --console-log "$DIR/logs/kit-console.log" "${push[@]}"
    rc=${PIPESTATUS[1]}
    OWNER="" TOKEN=""
    t1=$(date +%s)
    echo "$t0 $t1 $rc" >> "$STATE/restarts.log"
    kill_tunnels
    [ -n "${STOP:-}" ] && break
    [ $((t1 - t0)) -ge 600 ] && backoff=$BACKOFF_MIN
    if [ -n "${WAKE:-}" ]; then          # restart-agent arrived while the kit ran: start again without the backoff
      say "kit 종료 (코드 $rc, $((t1 - t0))초 실행). restart-agent 요청이라 곧 다시 시작"
      backoff=$BACKOFF_MIN
      sleep 2 & wait $!
      continue
    fi
    say "kit 종료 (코드 $rc, $((t1 - t0))초 실행). ${backoff}초 뒤 다시 시작 (바로 하려면 ops/run.sh restart-agent)"
    sleep "$backoff" & wait $!
    if [ -n "${WAKE:-}" ]; then backoff=$BACKOFF_MIN; else backoff=$((backoff * 2 > BACKOFF_MAX ? BACKOFF_MAX : backoff * 2)); fi
  done
  rm -f "$STATE/agent-loop.pid"
  say "agent 루프 끝 (Ctrl-C 또는 stop). 다시 켜기: ops/run.sh start"
}

proxy_loop() {
  load_env "$1"
  trap 'STOP=1' INT TERM HUP
  local backoff=5 t0 rc
  while [ -z "${STOP:-}" ]; do
    if [ ! -f "$OPS/llm_proxy.py" ]; then
      say "ops/llm_proxy.py 가 없음: 30초 뒤 다시 확인"
      sleep 30 & wait $!
      continue
    fi
    if curl -fsS -m 3 -o /dev/null "$PROXY_URL/healthz" 2>/dev/null; then
      say "프록시가 이미 $PROXY_URL 에서 답함 (다른 곳에서 실행 중): 60초 뒤 다시 확인"
      sleep 60 & wait $!
      continue
    fi
    t0=$(date +%s)
    say "프록시 시작: ops/llm_proxy.py serve --config ops/llm.json"
    "$PY" -I -u "$OPS/llm_proxy.py" serve --config "$OPS/llm.json"
    rc=$?
    [ -n "${STOP:-}" ] && break
    [ $(($(date +%s) - t0)) -ge 300 ] && backoff=5
    say "프록시 종료 (코드 $rc). ${backoff}초 뒤 다시 시작"
    sleep "$backoff" & wait $!
    backoff=$((backoff * 2 > 120 ? 120 : backoff * 2))
  done
}

brain_loop() {                       # ops/brain.py: the analyst (Sonnet, 3 h) and the strategist (Opus, 6 h and on events)
  load_env "$1"
  trap 'STOP=1' INT TERM HUP
  local flags=(--dir "$DIR" --state-dir "$STATE" --market "$MARKET" --name "$NAME" --proxy "$PROXY_URL")
  [ "$MODE" = rehearsal ] && flags+=(--dry-run)
  local rc
  while [ -z "${STOP:-}" ]; do
    "$PY" -I -u "$OPS/brain.py" loop "${flags[@]}"
    rc=$?
    [ -n "${STOP:-}" ] && break
    say "brain 종료 (코드 $rc): 60초 뒤 다시 시작"
    sleep 60 & wait $!
  done
}

watch_loop() {
  load_env "$1"
  trap 'STOP=1' INT TERM HUP
  local flags=(--dir "$DIR" --state-dir "$STATE" --market "$MARKET" --name "$NAME" --proxy "$PROXY_URL")
  if [ "$PUSH" = 1 ]; then flags+=(--push); else flags+=(--dry-run); fi
  local rc
  while [ -z "${STOP:-}" ]; do
    "$PY" -I -u "$OPS/watch.py" loop "${flags[@]}"
    rc=$?
    [ -n "${STOP:-}" ] && break
    say "watch 종료 (코드 $rc): 10초 뒤 다시 시작"
    sleep 10 & wait $!
  done
}

share_loop() {                       # ops/share_server.py + a quick tunnel: one-file report links for other shops (live only)
  load_env "$1"
  trap 'STOP=1' INT TERM HUP
  local port=8820 log="$DIR/logs/share_tunnel.log" urlf="$DIR/state/infodesk/share_url.txt" spid="" tpid="" url
  mkdir -p "$DIR/state/infodesk"
  while [ -z "${STOP:-}" ]; do
    # the tunnel alive but the server gone (restarted for a code change): start only the server, the address stays
    if pgrep -f "^cloudflared tunnel --no-autoupdate --url http://127\.0\.0\.1:$port\$" >/dev/null && \
       ! curl -s -m 3 -o /dev/null "http://127.0.0.1:$port/" 2>/dev/null; then
      say "공유 서버만 다시 시작 (터널 주소는 그대로)"
      "$PY" -I -u "$OPS/share_server.py" serve --port "$port" & spid=$!
      sleep 3 & wait $!
    fi
    # adopt a server and tunnel already running (links already sent keep working: a new quick tunnel = a new address)
    if curl -s -m 3 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/" 2>/dev/null | grep -q 404 && \
       pgrep -f "^cloudflared tunnel --no-autoupdate --url http://127\.0\.0\.1:$port\$" >/dev/null; then
      url=$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' "$log" 2>/dev/null | tail -1)
      [ -n "$url" ] && [ "$(cat "$urlf" 2>/dev/null)" != "$url" ] && printf '%s\n' "$url" > "$urlf" && say "공유 링크 주소: $url"
      sleep 60 & wait $!
      continue
    fi
    pkill -f "^cloudflared tunnel --no-autoupdate --url http://127\.0\.0\.1:$port\$" 2>/dev/null
    pkill -f "share_server\.py serve --port $port" 2>/dev/null
    say "공유 서버와 터널 시작 (포트 $port). 터널 주소가 바뀌면 이전에 보낸 링크는 열리지 않습니다"
    "$PY" -I -u "$OPS/share_server.py" serve --port "$port" & spid=$!
    PATH=$SAFE_PATH cloudflared tunnel --no-autoupdate --url "http://127.0.0.1:$port" >> "$log" 2>&1 & tpid=$!
    sleep 15 & wait $!
    url=$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' "$log" 2>/dev/null | tail -1)
    [ -n "$url" ] && printf '%s\n' "$url" > "$urlf" && say "공유 링크 주소: $url"
    while [ -z "${STOP:-}" ] && kill -0 "$spid" 2>/dev/null && kill -0 "$tpid" 2>/dev/null; do sleep 30 & wait $!; done
    kill "$spid" "$tpid" 2>/dev/null
    [ -n "${STOP:-}" ] && break
    say "공유 서버나 터널이 멈춤: 30초 뒤 다시 시작"
    sleep 30 & wait $!
  done
  kill "$spid" "$tpid" 2>/dev/null
}

# --- commands

window_cmd() {                      # each window starts from an empty environment (nothing inherited from tmux)
  printf '%q ' env -i HOME="$HOME" PATH="$SAFE_PATH" LANG=C.UTF-8 TERM=screen-256color USER="${USER:-$(id -un)}" \
    R4_NOTIFY_STATE="$NOTIFY_STATE" bash "$OPS/run.sh" "$1-loop" "$ENVFILE"
}

new_window() {                       # a window that stays (dead) when its loop ends, so the last lines stay readable
  local wid
  wid=$(tmux new-window -d -P -F '#{window_id}' -t "=$SESSION:" -n "$1" -c "$DIR" "$(window_cmd "$1")") || return 1
  tmux set-option -w -t "$wid" remain-on-exit on >/dev/null
}

new_session() {                      # a placeholder window first, so every real window gets the long history
  tmux new-session -d -s "$SESSION" -n init -c "$DIR" -x 220 -y 50 "sleep 30" || die "tmux 세션을 만들 수 없음"
  tmux set-option -t "=$SESSION:" history-limit 50000 >/dev/null
  [ "$PROXY_MODE" = 1 ] && new_window proxy
  new_window agent
  new_window watch
  [ "$PROXY_MODE" = 1 ] && new_window brain
  [ "$MODE" = live ] && new_window share
  tmux kill-window -t "=$SESSION:init" 2>/dev/null
  tmux select-window -t "=$SESSION:agent" 2>/dev/null
  return 0
}

preflight() {
  mkdir -p "$DIR" || die "폴더를 만들 수 없음: $DIR"
  [ -x "$PY" ] || die "가상환경 파이썬이 없음: $PY"
  [ -f "$KIT" ] || die "kit가 없음: $KIT"
  command -v tmux >/dev/null || die "tmux 가 없음"
  if [ "$TUNNEL" = 1 ] || [ "$APP_TUNNEL" = 1 ]; then
    PATH=$SAFE_PATH command -v cloudflared >/dev/null || die "cloudflared 가 없음 (터널에 필요)"
  fi
  if [ ! -f "$DIR/agent.json" ]; then
    [ "$MODE" = rehearsal ] || die "$DIR/agent.json 이 없음"
    cp "$R4/agent.json" "$DIR/agent.json" && say "리허설 폴더에 agent.json 복사"
    [ -d "$R4/app" ] && [ ! -d "$DIR/app" ] && cp -r "$R4/app" "$DIR/app" && say "리허설 폴더에 app/ 복사"
  fi
  if [ "$MODE" = rehearsal ]; then     # the live folder has these too (data/ moved to research/pre_open on 11-24: copied only if present)
    local f
    for f in notes.md card.json; do
      [ -f "$R4/$f" ] && [ ! -e "$DIR/$f" ] && cp "$R4/$f" "$DIR/$f" && say "리허설 폴더에 $f 복사"
    done
    [ -d "$R4/data" ] && [ ! -e "$DIR/data" ] && cp -r "$R4/data" "$DIR/data" && say "리허설 폴더에 data/ 복사"
  fi
  if [ "$MODE" = live ]; then
    if [ -n "${R4_OWNER:-}" ]; then
      (umask 077 && printf '%s\n' "$R4_OWNER" > "$RUNTIME/r4_owner.key") && say "R4_OWNER 를 $RUNTIME/r4_owner.key 로 넘김 (재부팅하면 사라짐)"
    fi
    read_owner
    [ -n "$OWNER" ] || die "claim code가 없음: https://market.ourolabs.ai/join 에서 복사해 $CFG/owner.key 에 저장 (RUNBOOK 1장)"
    OWNER=""
  fi
  if [ "$SANDBOX" = 1 ]; then
    if ! command -v unshare >/dev/null || ! sandbox_selftest; then
      say "경고: 샌드박스 자체 시험 실패 → 샌드박스 없이 실행 (RUNBOOK 7장)."
      SANDBOX=0
    else
      say "샌드박스 자체 시험 통과: kit에는 \$HOME 비밀 파일, 다른 프로세스, docker 소켓이 보이지 않음"
    fi
  fi
}

cmd_start() {
  parse_opts "$@"
  if ! tmux has-session -t "=$SESSION" 2>/dev/null && [ -n "$(loop_procs)" ]; then
    # e.g. after a bare `tmux kill-session`: the loops trap HUP, so they (and the kit) keep running without a window
    die "창 없이 돌고 있는 이 폴더의 루프가 있음 (pid $(loop_procs | tr '\n' ' ')): ops/run.sh stop 후 다시 start"
  fi
  preflight
  write_env
  if [ "$MODE" = rehearsal ] && [ "$PROXY_MODE" = 1 ]; then
    say "경고: 리허설이 프록시(실제 모델, 실제 비용; llm.json rehearsal-agent 항목: 하루 15, 합계 40 USD 상한, 전체 예산도 같이 씀)를 씁니다. 가짜 모델이면 --llm-base http://127.0.0.1:8899/v1"
  fi
  if [ -z "$(kit_pids)" ] && { port_busy "$PORT" || { [ "${APP_PORT:-0}" != 0 ] && port_busy "$APP_PORT"; }; }; then
    say "경고: 포트 $PORT 또는 $APP_PORT 를 다른 프로그램이 쓰고 있어, 비워질 때까지 agent 루프가 kit를 시작하지 않습니다 (ss -ltnp 로 확인)"
  fi
  if tmux has-session -t "=$SESSION" 2>/dev/null; then
    local want=(agent watch) name dead
    [ "$PROXY_MODE" = 1 ] && want=(proxy agent watch brain)
    [ "$MODE" = live ] && want+=(share)
    for name in "${want[@]}"; do
      dead=$(tmux list-windows -t "=$SESSION" -F '#{window_name} #{pane_dead}' | awk -v n="$name" '$1 == n {print $2}')
      if [ -z "$dead" ]; then new_window "$name"; say "창 $name 새로 만듦"
      elif [ "$dead" = 1 ]; then tmux respawn-window -t "=$SESSION:$name" "$(window_cmd "$name")"; say "창 $name 다시 시작"
      else say "창 $name 실행 중"; fi
    done
  else
    new_session
    say "tmux 세션 $SESSION 시작 ($MODE: $MARKET, 이름 $NAME, 폴더 $DIR)"
  fi
  cat <<EOF
[run] 보기: tmux attach -t $SESSION   (창 전환 Ctrl-b n, 빠져나오기 Ctrl-b d)
[run] 상태: ops/run.sh status$( [ "$MODE" = live ] || printf ' --dir %q --market %q' "$DIR" "$MARKET")   멈추기: ops/run.sh stop$( [ "$MODE" = live ] || printf ' --dir %q --market %q' "$DIR" "$MARKET")
[run] 앱 링크(접속 코드 포함)는 $LINKS 에 저장되고$( [ "$PUSH" = 1 ] && echo ' 휴대폰으로 푸시됩니다' || echo ', 리허설이라 푸시하지 않습니다').
EOF
}

resolve_existing() {                 # the settings start wrote, for stop/status/restart-agent
  parse_opts "$@"
  if [ -f "$ENVFILE" ]; then load_env "$ENVFILE"; fi
}

stop_kit() {                         # Ctrl-C to the kit, then wait up to 25 s for its clean stop
  local pids _
  pids=$(kit_pids)
  [ -n "$pids" ] || return 1
  say "kit 멈추는 중 (pid ${pids//$'\n'/ })"
  # shellcheck disable=SC2086  # one pid per word
  kill -INT $pids 2>/dev/null
  for _ in $(seq 1 25); do
    [ -z "$(kit_pids)" ] && break
    sleep 1
  done
  return 0
}

live_panes() { tmux list-panes -s -t "=$SESSION" -F '#{pane_pid} #{pane_dead}' 2>/dev/null | awk '$2 == 0 {print $1}'; }

loop_procs() {                       # every loop process of this folder (the loops and their subshells)
  pgrep -f -- "run\.sh (agent|proxy|watch|brain|share)-loop $(printf '%s' "$ENVFILE" | sed 's/[][\.*^$]/\\&/g')" 2>/dev/null
}

cmd_stop() {
  resolve_existing "$@"
  local pids loop w _
  loop=$(loop_pid)
  [ -n "$loop" ] && kill -INT "$loop" 2>/dev/null   # the loop ends after the kit instead of starting it again
  stop_kit
  if tmux has-session -t "=$SESSION" 2>/dev/null; then
    # A closed pane signals only its first process, and the loops trap HUP and wait for their child: watch.py and
    # the proxy would outlive the session. End each window's process group first (each pane is its own group).
    for w in $(live_panes); do kill -TERM -- "-$w" 2>/dev/null; done
    for _ in $(seq 1 15); do [ -z "$(live_panes)" ] && break; sleep 1; done
    tmux kill-session -t "=$SESSION" && say "tmux 세션 $SESSION 종료"
  fi
  pids=$(kit_pids)
  # shellcheck disable=SC2086  # one pid per word
  [ -n "$pids" ] && { kill -KILL $pids 2>/dev/null; say "남은 kit 강제 종료 (pid ${pids//$'\n'/ })"; }
  pids=$(loop_procs)
  if [ -n "$pids" ]; then                # last resort: a loop that outlived its window, with its child (watch.py, proxy)
    local pid pg
    for pid in $pids; do
      pg=$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d ' ')
      if [ "$pg" = "$pid" ]; then kill -KILL -- "-$pg" 2>/dev/null; else kill -KILL "$pid" 2>/dev/null; fi
    done
    say "남은 루프 강제 종료 (pid ${pids//$'\n'/ })"
  fi
  rm -f "$STATE/agent-loop.pid"
  kill_tunnels
  say "멈춤. 다시 켜기: ops/run.sh start"
}

wake_loop() {                        # USR1: the agent loop stops waiting (backoff, hold, busy ports) and starts the kit
  local loop
  loop=$(loop_pid)
  [ -n "$loop" ] && kill -USR1 "$loop" 2>/dev/null
}

cmd_restart_agent() {
  resolve_existing "$@"
  [ -e "$STATE/hold" ] && die "hold 중이라 kit를 다시 시작하지 않습니다: ops/run.sh resume"
  if [ -n "$(kit_pids)" ]; then
    wake_loop                          # arrives after the kit ends: the loop then skips its backoff
    stop_kit
    say "kit에 Ctrl-C 보냄. agent 창의 루프가 곧 다시 시작하고, 새 앱 링크는 휴대폰으로 갑니다"
  elif wake_loop; then
    say "실행 중인 kit가 없어(시작 실패 뒤 기다리는 중) agent 루프를 깨움: 바로 다시 시작합니다 (tmux attach -t $SESSION 으로 확인)"
  else
    die "실행 중인 kit도 agent 루프도 없음: ops/run.sh start"
  fi
}

cmd_hold() {
  resolve_existing "$@"
  mkdir -p "$STATE" && : > "$STATE/hold"
  if stop_kit; then say "hold: kit를 멈췄고 다시 시작하지 않습니다"; else say "hold: kit가 이미 멈춰 있음, 다시 시작하지 않습니다"; fi
  say "tmux 세션과 proxy, watch 창은 그대로입니다. 다시 켜기: ops/run.sh resume"
}

cmd_resume() {
  resolve_existing "$@"
  rm -f "$STATE/hold"
  if wake_loop; then say "resume: hold 를 지웠고 agent 루프가 바로 kit를 시작합니다"
  else say "resume: hold 를 지웠지만 agent 루프가 없음: ops/run.sh start"; fi
}

cmd_status() {
  resolve_existing "$@"
  [ -d "$DIR" ] || die "폴더가 없음: $DIR"
  if tmux has-session -t "=$SESSION" 2>/dev/null; then
    tmux list-windows -t "=$SESSION" -F '[run] 창 #{window_name}: #{?pane_dead,죽음 (ops/run.sh start 로 다시),실행 중}'
  else
    say "tmux 세션 $SESSION 없음"
  fi
  local pids
  pids=$(kit_pids)
  pids=${pids//$'\n'/ }
  say "kit 프로세스: ${pids:-없음}"
  [ -e "$STATE/hold" ] && say "hold 중: kit를 다시 시작하지 않음 (ops/run.sh resume)"
  if [ -f "$STATE/restarts.log" ]; then
    say "최근 kit 종료 (시작 종료 코드):"
    tail -3 "$STATE/restarts.log" | while read -r a b c; do echo "      $(date -d "@$a" '+%m-%d %H:%M') → $(date -d "@$b" '+%m-%d %H:%M') 코드 $c"; done
  fi
  "$PY" -I "$OPS/status.py" --dir "$DIR" --state-dir "$STATE" --market "$MARKET" --name "$NAME" --proxy "$PROXY_URL"
}

cmd_plan() {
  parse_opts "$@"
  kit_args
  kit_env
  sandbox_specs
  echo "모드 $MODE · 시장 $MARKET · 이름 $NAME · 폴더 $DIR · 세션 $SESSION · 상태 $STATE"
  echo "창: $( [ "$PROXY_MODE" = 1 ] && echo 'proxy, ')agent, watch · 알림 $( [ "$PUSH" = 1 ] && echo 푸시 || echo '출력만') · 앱 링크 파일 $LINKS"
  echo "kit 환경: ${KENV[*]}"
  if [ "$SANDBOX" = 1 ]; then
    echo "샌드박스 바인드: ${SPECS[*]}"
    printf 'kit: <claim code, 프록시 토큰 → stdin> | env -i ... unshare --user --map-root-user --mount --pid --fork --mount-proc --kill-child bash -c <sandbox> ... '
  else
    printf 'kit: <claim code, 프록시 토큰 → stdin> | env -i ... '
  fi
  printf '%q ' "$PY" -I -u -c '<launcher>' "$KIT" "${KARGS[@]}"
  echo
  echo "kit 출력 → ops/notify.py applinks --links-file $LINKS --state-dir $STATE --console-log $DIR/logs/kit-console.log"
}

cmd_selftest() {
  parse_opts "$@"
  [ -d "$DIR" ] || die "폴더가 없음: $DIR"
  command -v unshare >/dev/null || die "unshare 가 없음"
  if sandbox_selftest; then
    say "샌드박스 자체 시험 통과 ($DIR): \$HOME 비밀 파일, 다른 프로세스, docker 소켓이 kit에게 보이지 않고 ops/ 와 .venv/ 는 읽기 전용"
  else
    die "샌드박스 자체 시험 실패 (위 메시지). start 는 샌드박스 없이 실행하게 됩니다: RUNBOOK.md 7장"
  fi
}

cmd_links() {
  parse_opts "$@"
  [ -f "$LINKS" ] || die "저장된 링크 없음: $LINKS"
  echo "[run] 접속 코드가 들어 있는 링크입니다. 다른 사람에게 보내지 마세요."
  tail -4 "$LINKS"
}

main() {
  local cmd=${1:-}
  [ $# -gt 0 ] && shift
  case "$cmd" in
    start) cmd_start "$@" ;;
    stop) cmd_stop "$@" ;;
    restart-agent) cmd_restart_agent "$@" ;;
    hold) cmd_hold "$@" ;;
    resume) cmd_resume "$@" ;;
    status) cmd_status "$@" ;;
    plan) cmd_plan "$@" ;;
    selftest) cmd_selftest "$@" ;;
    links) cmd_links "$@" ;;
    agent-loop) agent_loop "$@" ;;
    proxy-loop) proxy_loop "$@" ;;
    watch-loop) watch_loop "$@" ;;
    brain-loop) brain_loop "$@" ;;
    share-loop) share_loop "$@" ;;
    *) sed -n '2,/^set -uo/{/^#/s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"; exit 2 ;;
  esac
}

main "$@"
