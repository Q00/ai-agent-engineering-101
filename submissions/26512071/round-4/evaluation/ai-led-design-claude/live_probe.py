"""External, non-purchase diagnostic over the public A2A URL. No confirmation is ever sent,
so the desk's gate cannot reach checkout; the result must carry no checkout_jwt."""
import json
import time
import urllib.request
import uuid
from pathlib import Path

OUT = Path(__file__).resolve().parent
URL = json.loads((OUT.parent / 'public-recovery-claude/tunnel.json').read_text(encoding='utf-8'))['public_url']
ASKS = ['[진단용 문의, 구매 아님] 김치 있나요? 상품명, 가격, 등급, 남은 소비기한만 알려주세요. 지금은 사지 않을게요.',
        '상품 목록과 가격을 알려주세요']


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
rec = {'url': URL, 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'results': results,
       'kimchi_checkout_state_exists_after': (OUT.parents[1] / 'kimchi_checkout_state_v1.json').exists()}
(OUT / 'live-probe.json').write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(rec, ensure_ascii=False, indent=2))
