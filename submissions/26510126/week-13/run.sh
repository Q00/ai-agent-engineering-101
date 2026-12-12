#!/usr/bin/env bash
# 13주차 과제 전체를 처음부터 재현한다. 새 로그 폴더를 인자로 주면 거기에 쓴다.
#   bash run.sh /tmp/w13-replay
# 제출한 기록: logs/run-2/ (logs/ 바로 아래 것은 모의 환불로 만든 첫 실행, 버린 시도)
# 인자가 없으면 logs/에 쓰는데, 이미 기록이 있으면 덮어쓰지 않고 멈춘다(append-only).
set -euo pipefail
cd "$(dirname "$0")"
OUT="${1:-logs}"
mkdir -p "$OUT"
LOG="$OUT/transaction_log.jsonl"
CP="$OUT/checkpoints.jsonl"
if [ -s "$LOG" ] || [ -s "$CP" ]; then
  echo "$OUT already has a record; pass a new directory to replay" >&2
  exit 1
fi
WHO="${W13_WHO:-Jonghoon (owner, console)}"

echo "== 1. T2-tissue: 20,000 credits, over auto_limit -> confirm"
python3 trade.py --trade T2-tissue --log "$LOG" --who "$WHO" ${W13_ANSWER:+--answer "$W13_ANSWER"}

echo; echo "== 2. T1-pork: 10,814 credits, trusted seller -> auto"
python3 trade.py --trade T1-pork --log "$LOG"

echo; echo "== 3. T3-kimchi: paid on Maroo testnet (7,200 to the shop + 148 to the market), market refused to settle"
python3 trade.py --trade T3-kimchi --log "$LOG"

echo; echo "== 4. refund T3-kimchi (the shop's 7,200 went back on chain 11/25 11:27; the market's 148 is a mock leg)"
python3 refund.py --log "$LOG" --trade T3-kimchi \
  --reason "paid but the market refused settlement; refund the sender wallet once, after checking the payment on chain"

echo; echo "== 5. append-only: re-run T3-kimchi, earlier lines must stay byte-identical"
N=$(wc -l < "$LOG"); BEFORE=$(shasum -a 256 "$LOG" | cut -d' ' -f1)
python3 trade.py --trade T3-kimchi --log "$LOG"
AFTER=$(head -n "$N" "$LOG" | shasum -a 256 | cut -d' ' -f1)
[ "$BEFORE" = "$AFTER" ] && echo "[append-only] first $N lines unchanged ($BEFORE)" || { echo "[append-only] FAIL"; exit 1; }

echo; echo "== 6. checkpoints (separate log)"
python3 trade.py --trade T1-pork --log "$CP" --seller thisjonghoon-official
python3 trade.py --trade T2-tissue --log "$CP" --answer n --who "checkpoint: decline path"

echo; echo "== 7. third-party replay"
python3 verify.py "$LOG"
echo; python3 verify.py "$CP"

echo; echo "== 8. tamper test: change one ledger delta in a copy, the verifier must fail"
T="${TMPDIR:-/tmp}/w13-tampered-$$.jsonl"
python3 - "$LOG" "$T" <<'EOF'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
for r in rows:
    if r["kind"] == "ledger_post":
        r["data"]["entries"][1]["delta"] += 100   # seller +100
        break
open(sys.argv[2], "w", encoding="utf-8").write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
EOF
if python3 verify.py "$T" > "$OUT/tamper-verify.txt"; then echo "[tamper] FAIL: not detected"; exit 1
else grep FAIL "$OUT/tamper-verify.txt" | head -5; echo "[tamper] detected"; fi
