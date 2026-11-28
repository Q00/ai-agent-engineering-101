#!/usr/bin/env python3
"""Send one owner message to the agent through its mini app on this computer (the same /api/chat the page uses).
    python owner/owner_say.py message.txt   -> prints the agent's reply
The access code is read from the kit's stdout log (outside the repo) and never printed. The kit shows the agent only
the first 1500 characters of a message, and the page waits 120 s for a reply: ask the agent to reply first, then work.
Every message sent this way is listed in INTERVENTIONS.md."""
import json, re, sys, urllib.request, os
log = os.path.expanduser("~/Desktop/han/agent-market/round4-stdout.log")
key = None
for line in open(log, encoding="utf-8", errors="replace"):
    m = re.search(r"\[app\] open http://127\.0\.0\.1:8800/\?k=([A-Za-z0-9_\-]+)", line)
    if m:
        key = m.group(1)
text = open(sys.argv[1], encoding="utf-8").read().strip()
assert len(text) <= 1500, f"{len(text)} chars: the kit shows the agent only the first 1500"
cookie = "miniapp_access"                              # scripts/round4/miniapp.py: COOKIE
req = urllib.request.Request("http://127.0.0.1:8800/api/chat", data=json.dumps({"text": text, "user": "사장(jiseokkk)"}).encode(),
                             headers={"content-type": "application/json", "cookie": f"{cookie}={key}"})
try:
    with urllib.request.urlopen(req, timeout=400) as r:
        print(json.dumps(json.load(r), ensure_ascii=False)[:1500])
except Exception as e:
    print("ERR", type(e).__name__, str(e)[:300])
