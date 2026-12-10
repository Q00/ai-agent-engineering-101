"""Send one owner-chat message to the local app as user 사장. Never prints the access key or page token.
usage: python owner_chat.py <round-4 dir> <message file (utf-8)>"""
import sys, re, json, urllib.request
from pathlib import Path
root, msgf = sys.argv[1], sys.argv[2]
key = (Path(root) / '.kit' / 'app.key').read_text(encoding='utf-8').strip()
base = 'http://127.0.0.1:8800'
hdr = {'cookie': 'miniapp_access=' + key}
js = urllib.request.urlopen(urllib.request.Request(base + '/miniapp.js', headers=hdr), timeout=15).read().decode('utf-8')
tok = re.search(r"'x-page-token': '([^']+)'", js).group(1)
text = Path(msgf).read_text(encoding='utf-8').strip()
req = urllib.request.Request(base + '/api/chat', data=json.dumps({'text': text, 'user': '사장'}).encode('utf-8'),
                             headers=dict(hdr, **{'content-type': 'application/json', 'x-page-token': tok}), method='POST')
r = json.loads(urllib.request.urlopen(req, timeout=200).read().decode('utf-8'))
print(json.dumps(r, ensure_ascii=False)[:3000])
