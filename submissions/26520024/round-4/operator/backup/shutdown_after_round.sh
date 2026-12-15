#!/bin/bash
# After Round 4 ends (market 23:59 = server about 23:52): at server 00:05 take a last reading, stop the agent the
# way the owner would (Ctrl-C in tmux r5), check both processes are gone, close the two watch sessions.
# The r5 session itself is left open. Cancel before 00:05 with: kill <pid of this script>.
cd /nas/home/uichan/ai-agent-engineering-101/submissions/26520024/week-12 || exit 1
GW=1060487; KIT=1061605
until [ "$(date +%H%M)" -ge 0005 ] && [ "$(date +%H%M)" -lt 0600 ]; do sleep 20; done
echo "== $(date) last reading"
conda run -n round4 python watch/mon.py 2>&1 | grep -E "^books|^usage|have [1-9]|^sales|^ +[0-9][0-9]:|^answers|^errors|^talks" | cut -c1-230
curl -s -m 20 https://market.ourolabs.ai/api/board | python3 -c "
import json,sys
d=json.load(sys.stdin); print('round',d.get('round'),d.get('current'))
for r in d['shops'][:10]: print(r['rank'],r['name'])"
alive() { kill -0 $GW 2>/dev/null || kill -0 $KIT 2>/dev/null; }
for try in 1 2 3; do
  alive || break
  echo "== $(date) Ctrl-C to r5 (try $try)"
  tmux send-keys -t r5 C-c
  for i in $(seq 30); do alive || break; sleep 2; done
done
if alive; then echo "== $(date) STILL RUNNING: gateway $(kill -0 $GW 2>/dev/null && echo up || echo down), kit $(kill -0 $KIT 2>/dev/null && echo up || echo down); nothing was force-killed"
else echo "== $(date) agent and gateway are down"; fi
tmux kill-session -t watch 2>/dev/null && echo "watch session closed"
tmux kill-session -t appstatus 2>/dev/null && echo "appstatus session closed"
echo "== $(date) left running:"; pgrep -af "agent_kit.py|gateway/server.py|cloudflared" | cut -c1-120
tmux ls
