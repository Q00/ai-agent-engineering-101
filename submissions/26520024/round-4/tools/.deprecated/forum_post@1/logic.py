import json
import os
import time
import email.utils
import httpx

STATE_PATH = 'forum_post_state.json'
MIN_GAP = 1800
MAX_LEN = 240
CARD_PATH = '/entities/forum/.well-known/agent-card.json'
DEFAULT_PATH = '/api/forum'


def _date_epoch(resp):
    try:
        d = resp.headers.get('date') or resp.headers.get('Date')
        if d:
            return int(email.utils.parsedate_to_datetime(d).timestamp())
    except Exception:
        pass
    return None


def _load_state():
    try:
        with open(STATE_PATH, 'r', encoding='utf-8') as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except Exception:
        return {}


def _save_state(s):
    with open(STATE_PATH, 'w', encoding='utf-8') as f:
        json.dump(s, f, ensure_ascii=False)


def _find_post_path(card):
    # look for an explicit POST endpoint mentioning forum in the card, defensively
    found = []

    def walk(x):
        if isinstance(x, dict):
            m = str(x.get('method', '')).upper()
            p = x.get('path') or x.get('endpoint') or x.get('url')
            if isinstance(p, str) and 'forum' in p and m == 'POST':
                found.append(p)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str):
            s = x.strip()
            if s.upper().startswith('POST ') and 'forum' in s:
                found.append(s.split()[1])
    walk(card)
    for p in found:
        if p.startswith('/'):
            return p.split('?')[0]
        if '://' in p and '/api/' in p:
            return '/api/' + p.split('/api/', 1)[1].split('?')[0]
    return DEFAULT_PATH


def run(args, kit):
    args = args or {}
    text = args.get('text')
    if not isinstance(text, str) or not text.strip():
        return {'ok': False, 'error': 'text is required'}
    text = text.strip()
    if len(text) > MAX_LEN:
        return {'ok': False, 'error': 'text too long: %d > %d characters' % (len(text), MAX_LEN)}
    base = str(kit.market).rstrip('/')
    try:
        token = kit.token('shop')
    except Exception as e:
        return {'ok': False, 'error': 'no shop token: %s' % e}
    try:
        with httpx.Client(timeout=10) as c:
            now = None
            path = DEFAULT_PATH
            try:
                cr = c.get(base + CARD_PATH)
                now = _date_epoch(cr)
                if cr.status_code == 200:
                    path = _find_post_path(cr.json())
            except Exception:
                pass
            if now is None:
                try:
                    rr = c.get(base + '/api/restock')
                    now = _date_epoch(rr)
                    if now is None and rr.status_code == 200:
                        n = rr.json().get('now')
                        now = int(n) if n is not None else None
                except Exception:
                    pass
            st = _load_state()
            last = st.get('last_post')
            if now is not None and isinstance(last, (int, float)) and now - last < MIN_GAP:
                return {'ok': False, 'error': 'rate limited', 'wait_seconds': int(MIN_GAP - (now - last)), 'now': now}
            if now is None and isinstance(last, (int, float)) and time.time() - last < MIN_GAP:
                return {'ok': False, 'error': 'rate limited', 'note': 'market time unavailable; used local clock'}
            r = c.post(base + path, json={'text': text}, headers={'authorization': 'Bearer ' + token})
            try:
                body = r.json()
            except Exception:
                body = (r.text or '')[:500]
            if r.status_code not in (200, 201):
                return {'ok': False, 'error': 'forum answered %s' % r.status_code, 'status': r.status_code, 'response': body, 'endpoint': path}
            t = _date_epoch(r) or now or int(time.time())
            try:
                _save_state({'last_post': t, 'text': text})
            except Exception as e:
                return {'ok': True, 'status': r.status_code, 'now': t, 'endpoint': path, 'response': body, 'warning': 'state not saved: %s' % e}
            return {'ok': True, 'status': r.status_code, 'now': t, 'endpoint': path, 'response': body}
    except Exception as e:
        return {'ok': False, 'error': 'network: %s' % e}
