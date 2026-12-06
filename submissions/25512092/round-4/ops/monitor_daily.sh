#!/bin/sh
# usage: sh ops/monitor_daily.sh <final end epoch>
# Maintenance mode (owner 12/06): run the monitor (ops/alert.py) until the next 12:00; when that window ends normally,
# start the next one, every day until <final end epoch>. Any alert (non-zero exit) stops this script with the same code,
# so the operator is notified and decides; restart this script afterwards.
cd "$(dirname "$0")/.." || exit 9
FINAL=${1:?final end epoch}
while [ "$(date +%s)" -lt "$FINAL" ]; do
  END=$(python -c "import time;n=time.time();t=time.localtime(n);a=time.mktime((t.tm_year,t.tm_mon,t.tm_mday,12,0,0,0,0,-1));print(int(a if a>n+60 else a+86400))")
  [ "$END" -gt "$FINAL" ] && END=$FINAL
  echo "$(date '+%m/%d %H:%M') monitor window until $(date -d @"$END" '+%m/%d %H:%M')"
  python ops/alert.py . "$END"
  rc=$?
  [ $rc -ne 0 ] && exit $rc
done
