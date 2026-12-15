"""[진단] External, non-purchase grade questions over the public A2A URL. No confirmation and no structured
buy data is ever sent, so the desk cannot reach checkout; the result must carry no checkout_jwt."""
import json
import time
import urllib.request
import uuid
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
URL = json.loads((OUT.parent / 'public-recovery-claude/tunnel.json').read_text(encoding='utf-8'))['public_url']
ASKS = ['[진단용 문의, 구매 아님] 김치 등급이 A인가요 C인가요? 상품별 현재 등급만 알려주세요. 지금은 사지 않을게요.',
        '[진단용 문의, 구매 아님] 배추김치 소포장 있나요? 등급도 알려주세요. 구매는 하지 않습니다.']


def send(text):
    body = {'jsonrpc': '2.0', 'id': 1, 'method': 'SendMessage',
            'params': {'message': {'messageId': uuid.uuid4().hex, 'role': 'ROLE_USER', 'parts': [{'text': text}],
                                   'metadata': {'from': 'kimchyoungman-owner-diagnostic (not a purchase)'}}}}
    req = urllib.request.Request(URL + '/', data=json.dumps(body).encode(), method='POST',
                                 headers={'content-type': 'application/json', 'A2A-Version': '1.0',
                                          'user-agent': 'kimchyoungman-diagnostic/1'})
    t = time.time()
    with urllib.request.urlopen(req, timeout=100) as r:
        out = json.loads(r.read().decode('utf-8'))
    return round(time.time() - t, 1), out


log = ROOT / 'evaluation/ai-led-design-claude/runtime.log'
mark = log.stat().st_size
results = []
for ask in ASKS:
    secs, out = send(ask)
    task = (out.get('result') or {}).get('task') or out.get('result') or {}
    status = task.get('status') or {}
    reply = ' '.join(p.get('text', '') for p in (status.get('message') or {}).get('parts', []))
    data = [p.get('data') for a in task.get('artifacts') or [] for p in a.get('parts', []) if 'data' in p]
    raw = json.dumps(out, ensure_ascii=False)
    results.append({'ask': ask, 'seconds': secs, 'state': status.get('state'), 'reply': reply, 'data': data,
                    'task_id': task.get('id'), 'has_checkout_jwt': 'checkout_jwt' in raw, 'error': out.get('error')})
with open(log, 'rb') as f:
    f.seek(mark)
    desk_trace = [ln for ln in f.read().decode('utf-8', 'replace').splitlines() if '[desk]' in ln]
rec = {'label': '[진단]', 'url': URL, 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'results': results,
       'desk_trace': desk_trace,
       'kimchi_checkout_state_exists_after': (ROOT / 'kimchi_checkout_state_v1.json').exists()}
(OUT / 'live-probe-v2.json').write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(rec, ensure_ascii=False, indent=1))
