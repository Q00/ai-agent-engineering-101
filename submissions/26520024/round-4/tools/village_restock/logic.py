import httpx
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

VILLAGE_KEYS = ['day', 'part', 'weather', 'market_day', 'payday', 'households', 'in_town']


def to_epoch(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        x = float(v)
        if x > 1e12:
            x = x / 1000.0
        return int(x)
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
            return int(d.timestamp())
        except Exception:
            return None
    return None


def date_header_epoch(resp):
    try:
        h = resp.headers.get('date')
        if not h:
            return None
        return int(parsedate_to_datetime(h).timestamp())
    except Exception:
        return None


def fetch(client, url):
    try:
        r = client.get(url)
    except Exception as e:
        return None, None, 'network: %s' % (str(e)[:150],)
    if r.status_code != 200:
        return None, r, 'status %s: %s' % (r.status_code, (r.text or '')[:150])
    try:
        body = r.json()
    except Exception:
        return None, r, 'bad json'
    if not isinstance(body, dict):
        return None, r, 'unexpected body'
    return body, r, None


def compute(village_body, restock_body, date_now):
    errors = []
    now, src = None, None
    if restock_body is not None:
        now = to_epoch(restock_body.get('now'))
        if now is not None:
            src = 'restock'
    if now is None and date_now is not None:
        now, src = date_now, 'date_header'
    village = None
    if village_body is not None:
        v = village_body.get('village') if isinstance(village_body.get('village'), dict) else village_body
        village = {k: v.get(k) for k in VILLAGE_KEYS}
    restock = None
    if restock_body is not None:
        r = restock_body.get('restock') if isinstance(restock_body.get('restock'), dict) else restock_body
        op = r.get('open')
        op = bool(op) if isinstance(op, bool) else None
        opens_raw = r.get('opens_at') if r.get('opens_at') is not None else r.get('next_open')
        closes_raw = r.get('closes_at')
        oe, ce = to_epoch(opens_raw), to_epoch(closes_raw)
        if op is None and now is not None and oe is not None and ce is not None:
            op = oe <= now < ce
        sto = None
        if op:
            sto = 0
        elif oe is not None and now is not None:
            sto = max(0, oe - now)
        restock = {'open': op, 'opens_at': opens_raw, 'closes_at': closes_raw, 'seconds_to_open': sto}
    return now, src, village, restock, errors


def run(args, kit):
    base = str(kit.market).rstrip('/')
    errors = []
    vb = rb = None
    date_now = None
    try:
        with httpx.Client(timeout=8.0) as c:
            vb, vr, ve = fetch(c, base + '/api/village')
            rb, rr, re_ = fetch(c, base + '/api/restock')
    except Exception as e:
        ve = re_ = None
        vr = rr = None
        errors.append('client: %s' % (str(e)[:150],))
    if ve:
        errors.append('village ' + ve)
    if re_:
        errors.append('restock ' + re_)
    for resp in (rr, vr):
        if resp is not None and date_now is None:
            date_now = date_header_epoch(resp)
    now, src, village, restock, _ = compute(vb, rb, date_now)
    out = {'ok': not errors and village is not None and restock is not None,
           'now': now, 'now_source': src, 'village': village, 'restock': restock}
    if errors:
        out['error'] = '; '.join(errors)
    out['errors'] = errors
    return out
