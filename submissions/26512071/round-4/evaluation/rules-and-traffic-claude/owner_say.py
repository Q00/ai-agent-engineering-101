"""Send one trusted owner message to the local key-gated mini app (127.0.0.1 only); key never printed."""
import json, sys, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parents[2]/'scripts/round4'))
import miniapp
key = (ROOT/'.kit/app.key').read_text(encoding='utf-8').strip()
text = Path(sys.argv[1]).read_text(encoding='utf-8')
req = urllib.request.Request('http://127.0.0.1:18840/api/chat', data=json.dumps({'text': text, 'user': 'owner'}).encode(),
                             headers={'content-type': 'application/json', 'cookie': f'{miniapp.COOKIE}={key}'})
t = time.time()
with urllib.request.urlopen(req, timeout=400) as r:
    out = json.loads(r.read())
rec = {'sent_at': time.strftime('%H:%M:%S', time.localtime(t)), 'seconds': round(time.time()-t, 1), 'message_file': sys.argv[1], 'response': out}
Path(sys.argv[2]).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8'); print(json.dumps(rec, ensure_ascii=False)[:1500])
