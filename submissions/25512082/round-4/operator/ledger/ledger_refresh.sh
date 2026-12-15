#!/bin/bash
# (12/13 07:5x) buy_loop 쌀 시장가가 쓰는 원장 사본 갱신(shelf_ops의 갱신이 작동하지 않음). 60초마다.
cd /tmp/claude-1000/s/683940562608/scratchpad || exit 1
while true; do timeout 120 python3 fetch_ledger.py >/dev/null 2>&1; sleep 60; done
