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
        left = _t(u['expires_at']) - now
        if str(u.get('grade', '')).upper() != 'C':
            return left < 3 * 3600
        life = _t(u['expires_at']) - _t(u.get('supplied_at') or now)
        if left < 86400:
            return True
        return life > 0 and left < 0.25 * life
    except Exception:
        return False

def st_inventory(kit):
    inv = _inv_base(kit)
    if os.environ.get('A2A_STALE_OK') == '1' or not isinstance(inv, dict):
        return inv
    out = dict(inv); keep = []; sc = []; now = time.time()
    for u in inv.get('units', []) or []:
        if not isinstance(u, dict) or not st_stale(u, now):
            keep.append(u)
        elif str(u.get('grade', '')).upper() == 'C':
            try:
                if _t(u['expires_at']) > now + 600: sc.append(u)
            except Exception: pass
    out['units'] = keep; out['stale_c'] = sc
    return out

def run(args, kit):
    now = time.time(); h = 3600
    def u(g, left, life=96):
        return {'kind': 'food', 'grade': g, 'supplied_at': now - (life * h - left), 'expires_at': now + left}
    return {'A20': st_stale(u('A', 20 * h), now), 'C10': st_stale(u('C', 10 * h), now),
            'B30': st_stale(u('B', 30 * h), now), 'C26': st_stale(u('C', 26 * h, 168), now),
            'B2': st_stale(u('B', 2 * h), now), 'goods': st_stale({'kind': 'goods', 'grade': 'C'}, now),
            'old': st_stale({'kind': 'food', 'expires_at': now + 20 * h}, now)}