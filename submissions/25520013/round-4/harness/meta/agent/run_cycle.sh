#!/bin/bash
# One cycle of the lee-sungsoo meta agent. Cron line (labpc WSL, system time is KST):
#   20 0-23/3 * * * /home/sungsoo/r4-v1/meta/agent/run_cycle.sh
#   * * * * * /home/sungsoo/r4-v1/meta/agent/run_cycle.sh --auto-queue
# Stop: touch ~/r4-v1/meta/agent/STOP   (or remove the cron line: crontab -l | grep -v meta/agent/run_cycle.sh | crontab -)
A="$(cd "$(dirname "$0")" && pwd)"
export PATH="$A/bin:/usr/local/bin:/usr/bin:/bin" HOME="${HOME:-/home/sungsoo}" LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1
cd "$A" || exit 1
if [[ "${1:-}" == "--auto-queue" ]]; then
    /usr/bin/python3 "$A/cycle.py" --health-only >> "$A/cycle.log" 2>&1
fi
# Full scheduled cycles wait for the lock. Invocations with arguments remain nonblocking.
lock_options=()
if (( $# > 0 )); then
    lock_options=(-n)
fi
exec /usr/bin/flock "${lock_options[@]}" "$A/.lock" /usr/bin/python3 "$A/cycle.py" "$@" >> "$A/cycle.log" 2>&1
