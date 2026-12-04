#!/bin/bash
# Install a tool into the live shop only outside a buying window (12-02, diagnosis: never install supply or HQ buying paths
# while a window runs). Waits while the KST minute is in a window (:00-:07, :20-:27, :40-:47) or a supply run is alive.
# The [f]orge pattern does not match this script's own command line (13:3x: 'pgrep -f tools/supply' matched itself, forever).
#   sudo bash hq/install_when_idle.sh <round-4 dir> <tool> <staged logic.py> "<why>"
set -eu
D=$1; T=$2; SRC=$3; WHY=$4
idle() { m=$((10#$(TZ=Asia/Seoul date +%M) % 20)); [ $m -ge 8 ] && ! pgrep -f "[f]orge_runner.*$T" >/dev/null; }
for i in $(seq 1 120); do idle && break; sleep 10; done
# 12-04 (diagnosis): after 20 minutes still in a window or with supply running, the loop used to fall through and install
idle || { echo "idle 대기 시간 초과: 설치 안 함 ($(TZ=Asia/Seoul date +%H:%M:%S))"; exit 1; }
cd "$D"; TS=$(date +%s)
sudo -u market cp -r tools/$T tools/.deprecated/$T@before-$TS
rm -rf tools/.hq-$T; sudo -u market cp -r tools/$T tools/.hq-$T; rm -f tools/.hq-$T/forge.json
install -o market -g market -m 644 "$SRC" tools/.hq-$T/logic.py
sudo -u market python3 hq/install_tool.py "$D" "$T" "$WHY" | tail -1
echo "installed at $(TZ=Asia/Seoul date +%H:%M:%S), previous files in tools/.deprecated/$T@before-$TS"
