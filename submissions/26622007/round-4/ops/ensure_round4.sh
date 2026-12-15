#!/bin/bash
# Restore the local Round 4 launcher only if running as market and no deploy lock or live instance owns it.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin

# I1: Strictly require effective and real UID to be market.
market_uid="$(id -u market 2>/dev/null || true)"
if [[ -z "$market_uid" || "$(id -un)" != "market" || "$(id -u)" != "$market_uid" || "$(id -ru)" != "$market_uid" ]]; then
  echo 'Round 4 recovery refused: must run as market' >&2
  exit 1
fi

# I1b: Verify canonical HOME resolves to ~market (/Users/market) before touching the runtime lock.
expected_home="$(cd ~market && pwd -P)"
actual_home="$(cd "${HOME:-}" 2>/dev/null && pwd -P || true)"
if [[ "$expected_home" != "/Users/market" || "$actual_home" != "$expected_home" ]]; then
  echo 'Round 4 recovery refused: HOME must resolve to /Users/market' >&2
  exit 1
fi

# Respect any pre-existing deployment/manual runtime lock without modifying it.
lock="$expected_home/.ax-runtime.lock"
[[ ! -e "$lock" ]] || exit 0

round="$(cd "$(dirname "$0")/.." && pwd -P)"
root="$(cd "$round/../../.." && pwd -P)"
launcher="$round/run_round4.sh"
pid_file="$round/.kit/run_round4.pid"
log="$round/logs/ensure-round4.log"
[[ -x "$launcher" ]]

mkdir "$lock" 2>/dev/null || { [[ -d "$lock" ]] && exit 0; exit 1; }
trap 'rm -f "$lock/owner"; rmdir "$lock"' EXIT
trap 'exit 1' HUP INT TERM
printf 'Round 4 recovery check, pid %s\n' "$$" > "$lock/owner"

relative="${launcher#"$root/"}"

# Detect a live run_round4.sh launcher owned by market_uid across all launch forms:
# absolute/relative bash path, env-wrapped bash, and FD-based execution (e.g. /dev/fd/9 + FD 255).
# Prints matching PID on rc=0, returns 1 if none, returns 2 on live-candidate inspection error (fail-closed).
find_live_launcher_pid() {
  local snapshot line pid comm args fd_arg fd_num fd_list lsof_fds matched_arg lsof_cwd
  snapshot="$(ps -ww -u "$market_uid" -o pid=,comm=,args=)" || return 2
  while IFS= read -r line; do
    [[ -n "$line" ]] || continue
    pid="$(printf '%s\n' "$line" | awk '{print $1}')"
    comm="$(printf '%s\n' "$line" | awk '{print $2}')"
    args="$(printf '%s\n' "$line" | awk '{$1=""; $2=""; sub(/^[[:space:]]+/, ""); print}')"
    [[ -n "$pid" && "$pid" != "$$" ]] || continue

    case "$comm" in
      bash|*/bash|-bash) ;;
      env|*/env)
        printf '%s\n' "$args" | awk '$2 ~ /(^|\/)bash$/ { found=1 } END { exit !found }' || continue
        ;;
      *) continue ;;
    esac

    # Method A (I2): Inspect script file descriptors (FD 255 for bash scripts, plus FD N for /dev/fd/N).
    fd_list="255"
    fd_arg="$(printf '%s\n' "$args" | awk '{for (i=2; i<=NF; i++) if ($i ~ /^\/dev\/fd\/[0-9]+$/) { print $i; exit }}')"
    if [[ -n "$fd_arg" ]]; then
      fd_num="${fd_arg#/dev/fd/}"
      if [[ "$fd_num" != "255" ]]; then
        fd_list="255,$fd_num"
      fi
    fi

    if lsof_fds="$(lsof -a -p "$pid" -d "$fd_list" -Fn 2>/dev/null)"; then
      if printf '%s\n' "$lsof_fds" | awk -v target="$launcher" '
        /^n/ { if (substr($0, 2) == target) { found=1; exit } }
        END { exit !found }'; then
        printf '%s\n' "$pid"
        return 0
      fi
    else
      if [[ -n "$fd_arg" ]] && kill -0 "$pid" 2>/dev/null; then
        return 2
      fi
    fi

    # Method B: Match argv path (handles startup window before bash opens FD 255 or env-to-bash exec).
    matched_arg="$(printf '%s\n' "$args" | awk -v absolute="$launcher" -v relative="$relative" '
      {
        start = 2
        if ($1 ~ /(^|\/)env$/ && $2 ~ /(^|\/)bash$/) start = 3
        for (i = start; i <= NF; i++) {
          if ($i == "--" || $i ~ /^-/) continue
          if ($i == absolute || $i == relative || $i == "./" relative || $i == "run_round4.sh" || $i == "./run_round4.sh") {
            print $i
          }
          exit
        }
      }')"
    if [[ -n "$matched_arg" ]]; then
      if [[ "$matched_arg" == "$launcher" ]]; then
        printf '%s\n' "$pid"
        return 0
      fi
      if ! lsof_cwd="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p')" || [[ -z "$lsof_cwd" ]]; then
        if kill -0 "$pid" 2>/dev/null; then return 2; fi
        continue
      fi
      if [[ "$lsof_cwd/${matched_arg#./}" == "$launcher" ]]; then
        printf '%s\n' "$pid"
        return 0
      fi
      # run_round4.sh changes cwd to $root after initialization.
      if [[ "$lsof_cwd" == "$root" && ( "$matched_arg" == "run_round4.sh" || "$matched_arg" == "./run_round4.sh" ) ]]; then
        printf '%s\n' "$pid"
        return 0
      fi
    fi
  done <<< "$snapshot"
  return 1
}

# Detect a live agent_kit(_records).py process for this round (optionally scoped to a parent PID).
find_live_kit_pid() {
  local want_ppid="${1:-}"
  ps -ww -u "$market_uid" -o pid=,ppid=,args= | awk -v round="$round" -v want_ppid="$want_ppid" '
    {
      pid = $1; ppid = $2
      if (want_ppid != "" && ppid != want_ppid) next
      for (i = 3; i <= NF - 3; i++) {
        if ($i ~ /(^|\/)agent_kit(_records)?\.py$/ && $(i+1) == "run" && $(i+2) == "--dir" && $(i+3) == round) {
          print pid
          found = 1
          exit
        }
      }
    }
    END { exit !found }'
}

# I3: Check launcher liveness and kit process liveness independently.
launcher_pid=""
launcher_rc=0
launcher_pid="$(find_live_launcher_pid)" || launcher_rc=$?
if [[ "$launcher_rc" -eq 2 ]]; then
  echo 'Round 4 recovery deferred: could not verify live bash candidate' >&2
  exit 1
fi

kit_pid="$(find_live_kit_pid || true)"

if [[ -n "$launcher_pid" ]]; then
  if [[ -n "$kit_pid" ]]; then
    exit 0
  fi
  # Launcher is alive (startup or backoff window), kit is not running yet: defer to launcher, never duplicate.
  mkdir -p "$round/logs"
  printf '%s Round 4 recovery: launcher=alive(pid=%s) kit=not_running action=defer_to_launcher\n' \
    "$(date '+%Y-%m-%d %H:%M:%S %z')" "$launcher_pid" >> "$log"
  exit 0
fi

# Do not create a competing shop if a hard-killed launcher left its kit alive.
if [[ -n "$kit_pid" ]]; then
  printf 'Round 4 recovery deferred: kit alive without a launcher (kit_pid=%s)\n' "$kit_pid" >&2
  exit 1
fi

if [[ -e "$pid_file" ]]; then
  old="$(cat "$pid_file")"
  if [[ ! "$old" =~ ^[1-9][0-9]*$ ]] || [[ "$old" == 1 ]]; then
    echo 'Round 4 recovery deferred: PID file needs inspection' >&2
    exit 1
  fi
  if kill -0 "$old" 2>/dev/null; then
    # Live launcher and kit were excluded above; quarantine a reused unrelated PID without signaling it.
    [[ "$(cat "$pid_file")" == "$old" ]] || exit 1
    stale="$(mktemp "$round/.kit/run_round4.pid.stale.XXXXXXXX")"
    mv "$pid_file" "$stale"
  fi
fi

cd "$root"
mkdir -p "$round/logs"
: >> "$log"
nohup /bin/bash "$launcher" </dev/null >/dev/null 2>&1 &
child=$!

# Phase 1 (I3): Confirm launcher PID registration and liveness.
launcher_confirmed=0
for ((i=0; i<50; i++)); do
  if [[ -r "$pid_file" && "$(cat "$pid_file" 2>/dev/null || true)" == "$child" ]] && kill -0 "$child" 2>/dev/null; then
    launcher_confirmed=1
    break
  fi
  kill -0 "$child" 2>/dev/null || break
  sleep .1
done

if [[ "$launcher_confirmed" -ne 1 ]]; then
  echo 'Round 4 recovery could not confirm launcher startup' >&2
  exit 1
fi

# Phase 2 (I3): Observe kit child spawn separately (never conflated with market join readiness).
kit_state="pending"
for ((i=0; i<20; i++)); do
  spawned_kit="$(find_live_kit_pid "$child" || true)"
  if [[ -n "$spawned_kit" ]]; then
    kit_state="spawned(pid=$spawned_kit)"
    break
  fi
  if ! kill -0 "$child" 2>/dev/null; then
    printf 'Round 4 recovery failed: launcher exited before kit spawn (pid %s)\n' "$child" >&2
    exit 1
  fi
  sleep .1
done

if ! kill -0 "$child" 2>/dev/null; then
  printf 'Round 4 recovery failed: launcher exited during startup check (pid %s)\n' "$child" >&2
  exit 1
fi

printf '%s Round 4 recovery: launcher=started(pid=%s) kit=%s market_ready=deferred\n' \
  "$(date '+%Y-%m-%d %H:%M:%S %z')" "$child" "$kit_state" >> "$log"
exit 0
