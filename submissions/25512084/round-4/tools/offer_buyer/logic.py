import json, os, uuid
import httpx

LOG = 'data/buyer_offers.json'


def _load():
    try:
        with open(LOG, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _save(d):
    os.makedirs('data', exist_ok=True)
    tmp = LOG + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, LOG)


def run(args, kit):
    card = args.get('card_url')
    text = args.get('text')
    if not card or not text:
        return {'ok': False, 'error': 'bad_args'}
    log = _load()
    key = card + '|' + text[:60]
    if key in log and not args.get('force'):
        return {'ok': False, 'error': 'duplicate', 'sent_at': log[key]}
    base = card.split('/.well-known')[0]
    body = {'jsonrpc': '2.0', 'id': uuid.uuid4().hex, 'method': 'message/send',
            'params': {'message': {'role': 'user', 'messageId': uuid.uuid4().hex,
                                   'parts': [{'kind': 'text', 'text': text}]}}}
    try:
        with httpx.Client(timeout=30) as c:
            r = c.post(base + '/', json=body, headers={'content-type': 'application/json'})
            status = r.status_code
            try:
                j = r.json()
            except Exception:
                j = {'raw': r.text[:400]}
    except Exception as e:
        return {'ok': False, 'error': type(e).__name__ + ': ' + str(e)[:200]}
    reply = None
    try:
        parts = j['result']['message']['parts']
        reply = ' '.join(p.get('text', '') for p in parts if p.get('kind') == 'text')[:600]
    except Exception:
        reply = str(j)[:400]
    log[key] = {'status': status, 'count': log.get(key, {}).get('count', 0) + 1 if isinstance(log.get(key), dict) else 1}
    _save(log)
    return {'ok': status in (200, 201, 202), 'status': status, 'reply': reply, 'card_url': card}
