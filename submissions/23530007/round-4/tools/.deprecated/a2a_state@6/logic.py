import os, time
from datetime import datetime
exec(open('state/a2a_state_base.py', encoding='utf-8').read(), globals())
_inv_base = st_inventory

def _t(x):
    try:
        return float(x)
    except Exception:
        return datetime.fromisoformat(str(x).replace('Z', '+00:00')).timestamp()

def st_stale(u, now=None):
    try:
        if u.get('kind') == 'goods' or not u.get('expires_at'):
            return False
        now = now or time.time()
        return _t(u['expires_at']) - now < 6 * 3600
    except Exception:
        return False

def st_inventory(kit):
    inv = _inv_base(kit)
    if not isinstance(inv, dict):
        return inv
    noc = os.environ.get('A2A_NO_C') == '1'
    if os.environ.get('A2A_STALE_OK') == '1' and not noc:
        return inv
    out = dict(inv); keep = []; now = time.time()
    for u in inv.get('units', []) or []:
        g = str(u.get('grade', '')).upper() if isinstance(u, dict) else ''
        if noc and g == 'C':
            continue
        if os.environ.get('A2A_STALE_OK') == '1' or not isinstance(u, dict) or not st_stale(u, now):
            keep.append(u)
    out['units'] = keep; out['stale_c'] = []
    return out

def run(args, kit):
    now = time.time(); h = 3600
    def u(g, left, life=96):
        return {'kind': 'food', 'grade': g, 'supplied_at': now - (life * h - left), 'expires_at': now + left}
    return {'A20': st_stale(u('A', 20 * h), now), 'A5': st_stale(u('A', 5 * h), now),
            'A7': st_stale(u('A', 7 * h), now), 'goods': st_stale({'kind': 'goods', 'grade': 'C'}, now)}