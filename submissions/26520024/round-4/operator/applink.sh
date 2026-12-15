#!/usr/bin/env bash
# Prints the mini app's current link (with its access code) and the owner's code. Run it yourself: both are private.
#   ./applink.sh
# The address is asked from the running tunnels (cloudflared's local status ports), so no log scrolling is needed.
HERE="$(cd "$(dirname "$0")" && pwd)"
KEY="$(tr -d '\n' < "$HERE/round-4/.kit/app.key" 2>/dev/null)"
for port in 20241 20242 20243 20244 20245 20246 20247 20248; do
  host="$(curl -s -m 3 "http://127.0.0.1:$port/quicktunnel" | sed -n 's/.*"hostname":"\([^"]*\)".*/\1/p')"
  [ -n "$host" ] || continue
  # the mini app answers 401 "this app needs its access code" without the code; the shop's own tunnel does not
  if curl -s -m 10 "https://$host/api/state" | grep -q "access code"; then
    echo "미니앱 링크:   https://$host/?k=$KEY"
    echo "사장님 코드:   $(tr -d '\n' < "$HERE/round-4/.kit/owner.key" 2>/dev/null)"
    exit 0
  fi
done
echo "미니앱 터널을 찾지 못했습니다. 가게가 떠 있는지 확인하세요 (tmux attach -t r5)."; exit 1
