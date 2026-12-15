#!/usr/bin/env bash
# /tmp 감시 9종 복구(재부팅 후). 중복 실행 확인 후 없는 것만 기동. 사용: bash ~/ax-round4-backup/qs-watchers/restore_qs_watchers.sh
set -u
D=/home/user/ax-round4-backup/qs-watchers
export PATH=/home/user/miniconda3/envs/AX/bin:$PATH
cd "$D/scripts" && sha256sum -c --quiet ../SHA256SUMS || { echo "해시 불일치: 복구 중단"; exit 1; }
for f in "$D"/scripts/*.py; do cp -p "$f" /tmp/; done   # 스크립트가 /tmp 경로를 서로 참조하므로 /tmp에 둔다
cd /home/user/student/AX
# 직접 기동 7개(예약 답변 감시 qs-reservation-reply-watch는 supervisor가 띄우고, qs_forum_gate는 홍보가 import)
for n in qs-forum-promo-with-urgent qs-all-sale-notices qs-reservation-reply-supervisor qs-report-continuous-ledger qs-dec5-transaction-stage-watch qs-dec6-exception-notice qs-report-completion-notice; do
  if pgrep -f "/tmp/$n.py" >/dev/null; then echo "이미 실행 중(건너뜀): $n $(pgrep -f /tmp/$n.py | tr '\n' ' ')"; continue; fi
  setsid nohup python3 -u /tmp/$n.py </dev/null >>"$D/logs/$n.log" 2>&1 &
  echo "기동: $n PID $!"
done
sleep 10
pgrep -fa "/tmp/qs[-_]" | grep -v pgrep
