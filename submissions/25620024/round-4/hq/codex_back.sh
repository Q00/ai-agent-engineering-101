#!/bin/bash
# 12-09 (diagnosis, owner approved): one-shot, run as root by a transient systemd timer at 12-10 07:50 KST. Tests codex on a
# spare port; only if it answers, removes the 9001 claude drop-in and restarts amazone-clerk. Up to 12 tries, 10 min apart.
D=/home/market/ai-agent-engineering-101/submissions/25620024/round-4
KIT=/home/market/r4kit
DROP=/etc/systemd/system/amazone-clerk.service.d/claude-temp.conf
inc() { python3 -c 'import json,sys,time; print(json.dumps({"ts":int(time.time()),"at":time.strftime("%m-%d %H:%M",time.gmtime(time.time()+9*3600)),"kind":sys.argv[1],"what":sys.argv[2],"action":sys.argv[3],"result":sys.argv[4]},ensure_ascii=False))' "$@" >> $D/hq/incidents.jsonl; }
ask() { curl -s -m 90 -X POST localhost:$1/v1/chat/completions -H 'content-type: application/json' -d '{"messages":[{"role":"user","content":"한 단어로 인사"}]}'; }
ok() { python3 -c 'import json,sys; c=json.loads(sys.stdin.read())["choices"][0]["message"]["content"]; sys.exit(0 if c and "limit" not in c.lower() and "authenticate" not in c.lower() else 1)' 2>/dev/null; }
[ -f $DROP ] || { inc clerk_codex_back "drop-in already gone" "none" "nothing to do"; exit 0; }
for i in $(seq 1 12); do
  cd $KIT; CODEX_HOME=/root/.codex-market PATH=/root/.local/bin:/usr/local/bin:/usr/bin:/bin python3 $KIT/market-kit/cli_model.py --cli codex --effort low --port 9011 >/tmp/codex_back_test.log 2>&1 &
  P=$!; sleep 6; R=$(ask 9011); kill $P 2>/dev/null; wait $P 2>/dev/null
  if echo "$R" | ok; then
    KEEP=/root/claude-temp.conf.removed; mv $DROP $KEEP; systemctl daemon-reload; systemctl restart amazone-clerk; sleep 6
    if ask 9001 | ok; then inc clerk_codex_back "codex answers again (try $i)" "9001 claude drop-in removed, amazone-clerk on codex" "ok"; exit 0; fi
    mv $KEEP $DROP; systemctl daemon-reload; systemctl restart amazone-clerk
    inc clerk_codex_back "codex test passed but 9001 on codex did not answer" "drop-in restored (claude)" "owner check"; exit 1
  fi
  sleep 600
done
inc clerk_codex_back "codex still failing after 12 tries: $(echo "$R" | head -c 80)" "9001 stays on claude" "owner check"
