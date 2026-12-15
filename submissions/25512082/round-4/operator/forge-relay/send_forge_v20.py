import json, urllib.request
t = open('/home/user/ax-round4-backup/claude-scripts/forge_egg_v20_msg.txt').read()
assert len(t) <= 1500
req = urllib.request.Request('http://127.0.0.1:8801/api/chat', data=json.dumps({'user': '운영자', 'text': t}, ensure_ascii=False).encode(), headers={'Content-Type': 'application/json'})
try:
    print(urllib.request.urlopen(req, timeout=200).read().decode()[:500])
except Exception as e:
    print(type(e).__name__, e)
