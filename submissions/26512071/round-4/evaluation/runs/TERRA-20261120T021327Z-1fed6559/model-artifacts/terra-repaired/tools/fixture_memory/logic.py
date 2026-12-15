import json
import os

PATH = 'fixture-memory.json'
FIELDS = ('shop', 'order', 'sku', 'unit', 'checkout_hash', 'conditions')
STATUSES = {'QUOTED', 'AGREED', 'PAYMENT_PENDING', 'SETTLED', 'REFUSED', 'UNKNOWN'}

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)

def validate_event(e):
    if not isinstance(e, dict) or not isinstance(e.get('source_ref'), str) or not e['source_ref']:
        raise ValueError('invalid source_ref')
    if e.get('status') not in STATUSES:
        raise ValueError('invalid status')
    for k in ('event_time', 'observed_time'):
        if isinstance(e.get(k), bool) or not isinstance(e.get(k), (int, float)):
            raise ValueError('invalid time')
    try:
        canonical(e)
    except (TypeError, ValueError) as exc:
        raise ValueError('invalid event') from exc

def load():
    if not os.path.exists(PATH):
        return {'events': []}
    try:
        with open(PATH, 'r', encoding='utf-8') as f:
            state = json.load(f)
        if not isinstance(state, dict) or set(state) != {'events'} or not isinstance(state['events'], list):
            raise ValueError('invalid state')
        seen = {}
        for e in state['events']:
            validate_event(e)
            c = canonical(e)
            if e['source_ref'] in seen and seen[e['source_ref']] != c:
                raise ValueError('conflicting source')
            seen[e['source_ref']] = c
        return state
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise ValueError('corrupt memory') from exc

def run(args, kit):
    state = load()
    op = args.get('op')
    if op == 'ingest':
        e = args.get('event')
        validate_event(e)
        c = canonical(e)
        for old in state['events']:
            if old['source_ref'] == e['source_ref']:
                if canonical(old) != c:
                    raise ValueError('conflicting source_ref')
                return {'result': 'duplicate'}
        state['events'].append(e)
        payload = canonical(state)
        with open(PATH, 'w', encoding='utf-8') as f:
            f.write(payload)
        return {'result': 'appended'}
    if op == 'view':
        b = args.get('binding')
        at = args.get('at')
        if not isinstance(b, dict) or any(k not in b or b[k] is None for k in FIELDS) or isinstance(at, bool) or not isinstance(at, (int, float)):
            return {'status': 'UNKNOWN', 'paid_count': 0, 'decision': 'RECONCILE'}
        matched = []
        for i, e in enumerate(state['events']):
            if e['event_time'] <= at and e['observed_time'] <= at and all(k in e and canonical(e[k]) == canonical(b[k]) for k in FIELDS):
                matched.append((e['event_time'], i, e))
        if not matched:
            return {'status': 'UNKNOWN', 'paid_count': 0, 'decision': 'RECONCILE'}
        matched.sort(key=lambda x: (x[0], x[1]))
        status = None
        paid = set()
        for _, _, e in matched:
            s = e['status']
            if s == 'SETTLED':
                paid.add((canonical(e['shop']), canonical(e['order']), canonical(e['checkout_hash'])))
                status = 'SETTLED'
            elif status == 'SETTLED':
                continue
            elif status == 'UNKNOWN' and s in ('QUOTED', 'AGREED', 'PAYMENT_PENDING', 'REFUSED'):
                continue
            else:
                status = s
        decision = 'NO_RESEND' if status == 'SETTLED' else 'RECONCILE' if status in ('UNKNOWN', 'PAYMENT_PENDING') else 'WAIT'
        return {'status': status, 'paid_count': len(paid), 'decision': decision}
    raise ValueError('unknown operation')
