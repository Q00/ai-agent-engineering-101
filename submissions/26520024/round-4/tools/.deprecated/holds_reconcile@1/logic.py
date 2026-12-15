import json, os, httpx
from email.utils import parsedate_to_datetime
from datetime import datetime

RES = 'reservations.json'
TMP = 'reservations.json.tmp'


def to_ts(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        v = float(v)
        return v / 1000.0 if v > 1e12 else v
    if isinstance(v, str):
        s = v.strip()
        try:
            return to_ts(float(s))
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
        except Exception:
            return None
    return None


def read_bytes():
    try:
        with open(RES, 'rb') as f:
            return f.read()
    except Exception:
        return None


class ConcurrentChange(Exception):
    pass


def write_atomic(obj, expect=None):
    data = json.dumps(obj, ensure_ascii=False, indent=1).encode('utf-8')
    with open(TMP, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if read_bytes() != expect:
        try:
            os.remove(TMP)
        except Exception:
            pass
        raise ConcurrentChange('reservations.json changed before replace')
    os.replace(TMP, RES)


def market_now(kit):
    try:
        r = httpx.get(kit.market + '/api/restock', timeout=8)
        if r.status_code == 200:
            n = to_ts((r.json() or {}).get('now'))
            if n:
                return n
        d = r.headers.get('date')
        if d:
            return parsedate_to_datetime(d).timestamp()
    except Exception:
        pass
    return None


def load_inventory(kit):
    """Returns (units_list, error)."""
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=10)
    except Exception as e:
        return None, 'inventory network: %s' % e
    if r.status_code != 200:
        return None, 'inventory status %s' % r.status_code
    try:
        body = r.json()
    except Exception:
        return None, 'inventory not json'
    units = body if isinstance(body, list) else (body.get('units') if isinstance(body, dict) else None)
    if not isinstance(units, list):
        return None, 'inventory has no units list'
    return units, None


def _f(h, *names):
    for n in names:
        if isinstance(h, dict) and h.get(n) is not None:
            return h.get(n)
    return None


def _kk(k):
    return k if isinstance(k, str) else ('#', k)


def unit_from_checkout(hd):
    """Find the unit of a hold through its checkout record (nested dict or JWT payload)."""
    import base64
    co = hd.get('checkout') if isinstance(hd, dict) else None
    if isinstance(co, dict):
        u = _f(co, 'unit', 'unit_id')
        if u is not None:
            return u
    for f in ('checkout_jwt', 'jwt', 'checkout'):
        t = hd.get(f) if isinstance(hd, dict) else None
        if isinstance(t, str) and t.count('.') == 2:
            try:
                p = t.split('.')[1]
                p += '=' * (-len(p) % 4)
                body = json.loads(base64.urlsafe_b64decode(p).decode('utf-8'))
                u = _f(body, 'unit', 'unit_id')
                if u is not None:
                    return u
            except Exception:
                pass
    return None


def run(args, kit):
    g = run.__globals__
    raw = g['read_bytes']()
    try:
        res = json.loads(raw.decode('utf-8')) if raw else {}
    except Exception:
        res = {}
    if not isinstance(res, (dict, list)):
        res = {}
    units, err = g['load_inventory'](kit)
    if err or units is None:
        return {'ok': False, 'error': err or 'inventory read failed', 'written': False}
    now = g['market_now'](kit)
    if not now:
        return {'ok': False, 'error': 'no market now', 'written': False}
    live = {}
    for u in units:
        if isinstance(u, dict):
            uid = _f(u, 'id', 'unit')
            if uid:
                live[str(uid)] = u
    items = list(res.items()) if isinstance(res, dict) else list(enumerate(res))
    dropped, cand, flagged, keep_keys = [], {}, [], set()
    for key, h in items:
        hd = h if isinstance(h, dict) else {}
        unit = _f(hd, 'unit', 'unit_id')
        if unit is None and isinstance(key, str) and key in live:
            unit = key
        if unit is None and isinstance(key, str) and key.startswith('u-'):
            unit = key
        cust = _f(hd, 'customer', 'claimed_from', 'buyer')
        if unit is None:
            unit = unit_from_checkout(hd)
        if unit is None:
            flagged.append({'unit': None, 'customer': cust, 'reason': 'no_unit_kept', 'key': str(key)})
            keep_keys.add(_kk(key))
            continue
        unit = str(unit)
        lu = live.get(unit)
        he = to_ts(_f(hd, 'expiry', 'expires', 'expires_at', 'exp'))
        reason = None
        if lu is None:
            reason = 'unit_missing'
        else:
            ue = to_ts(_f(lu, 'expires_at'))
            if ue is not None and ue <= now:
                reason = 'unit_expired'
            elif he is not None and he <= now:
                reason = 'hold_expired'
        if reason:
            dropped.append({'unit': unit, 'customer': cust, 'reason': reason})
            continue
        hg, lg = _f(hd, 'grade'), _f(lu, 'grade')
        if hg is not None and lg is not None and str(hg) != str(lg):
            flagged.append({'unit': unit, 'customer': cust, 'reason': 'grade_mismatch_kept', 'hold_expires': he})
        cand.setdefault(unit, []).append((key, h, cust))
    dups = 0
    for unit, lst in cand.items():
        if len(lst) > 1:
            lst.sort(key=lambda t: to_ts(_f(t[1] if isinstance(t[1], dict) else {}, 'iat', 'issued', 'issued_at', 'created', 'created_at', 'ts')) or 0, reverse=True)
            for k, h, c in lst[1:]:
                flagged.append({'unit': unit, 'customer': c, 'reason': 'duplicate_older_kept'})
        for k, h, c in lst:
            keep_keys.add(_kk(k))
    if isinstance(res, dict):
        out = {k: v for k, v in res.items() if k in keep_keys}
    else:
        out = [v for i, v in enumerate(res) if ('#', i) in keep_keys]
    written = False
    if dropped or raw is None or out != res:
        if g['read_bytes']() != raw:
            return {'ok': False, 'error': 'reservations.json changed during reconcile; nothing written', 'written': False, 'flagged': flagged[:40]}
        try:
            g['write_atomic'](out, raw)
            written = True
        except Exception as e:
            return {'ok': False, 'error': 'write failed: %s' % e, 'written': False, 'flagged': flagged[:40]}
    return {'ok': True, 'now': int(now), 'live_units': len(live), 'kept': len(out), 'dropped': dropped[:40], 'flagged': flagged[:40], 'duplicates_resolved': dups, 'written': written}
