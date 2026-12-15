import httpx
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

VILLAGE_KEYS = ['day', 'part', 'weather', 'market_day', 'payday', 'households', 'in_town', 'wanting_to_come']
NESTS = ['village', 'clock', 'data', 'state', 'today', 'restock', 'window']


def to_epoch(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        v = float(v)
        return v / 1000.0 if v > 1e11 else v
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        try:
            return to_epoch(float(s))
        except ValueError:
            pass
        try:
            d = datetime.fromisoformat(s.replace('Z', '+00:00'))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return d.timestamp()
        except ValueError:
            pass
        try:
            return parsedate_to_datetime(s).timestamp()
        except Exception:
            return None
    return None


def pick(body, *keys):
    if not isinstance(body, dict):
        return None
    for k in keys:
        if k in body and body[k] is not None:
            return body[k]
    for n in NESTS:
        sub = body.get(n)
        if isinstance(sub, dict):
            for k in keys:
                if k in sub and sub[k] is not None:
                    return sub[k]
    return None


def fetch(url):
    """Returns (body or None, date_header or None, error or None). Never raises."""
    try:
        r = httpx.get(url, timeout=8.0)
    except Exception as e:
        return None, None, 'network: %s' % (str(e)[:150] or type(e).__name__)
    date_h = None
    try:
        date_h = r.headers.get('date')
    except Exception:
        pass
    if r.status_code != 200:
        return None, date_h, 'status %s: %s' % (r.status_code, (r.text or '')[:150])
    try:
        body = r.json()
    except Exception:
        return None, date_h, 'not json'
    if not isinstance(body, dict):
        return None, date_h, 'unexpected body'
    return body, date_h, None


def run(args, kit):
    out = {'ok': False, 'now': None, 'now_source': None}
    for k in VILLAGE_KEYS:
        out[k] = None
    out.update({'restock_open': None, 'opens_at': None, 'closes_at': None,
                'seconds_to_open': None, 'seconds_to_close': None, 'errors': []})
    try:
        base = str(kit.market).rstrip('/')
        vb, vdate, verr = fetch(base + '/api/village')
        rb, rdate, rerr = fetch(base + '/api/restock')
        if verr:
            out['errors'].append('village: ' + verr)
        if rerr:
            out['errors'].append('restock: ' + rerr)
        if vb:
            for k in VILLAGE_KEYS:
                out[k] = pick(vb, k)
        now = None
        if rb:
            rn = pick(rb, 'now')
            now = to_epoch(rn)
            if now is not None:
                out['now'] = rn
                out['now_source'] = 'restock'
            op = pick(rb, 'open', 'is_open')
            out['restock_open'] = bool(op) if op is not None else None
            out['opens_at'] = pick(rb, 'opens_at', 'next_open')
            out['closes_at'] = pick(rb, 'closes_at')
        if now is None:
            for h in (rdate, vdate):
                t = to_epoch(h) if h else None
                if t is not None:
                    now = t
                    out['now'] = h
                    out['now_source'] = 'date_header'
                    break
        if now is not None:
            oa = to_epoch(out['opens_at'])
            ca = to_epoch(out['closes_at'])
            if out['restock_open'] is True:
                out['seconds_to_open'] = 0
            elif oa is not None:
                out['seconds_to_open'] = max(0, int(round(oa - now)))
            if ca is not None:
                out['seconds_to_close'] = int(round(ca - now))
        out['ok'] = bool(vb or rb)
        if not out['ok']:
            out['error'] = '; '.join(out['errors']) or 'no data'
    except Exception as e:
        out['ok'] = False
        out['error'] = 'unexpected: %s' % str(e)[:200]
    return out
