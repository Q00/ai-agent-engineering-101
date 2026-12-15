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
    out = dict(inv)
    out['units'] = [u for u in inv.get('units', []) if not st_stale(u)]
    return out

def run(args, kit):
    now = time.time()
    f = {'kind': 'food', 'supplied_at': now - 95 * 3600, 'expires_at': now + 3600}
    g = {'kind': 'food', 'supplied_at': now - 3600, 'expires_at': now + 95 * 3600}
    return {'stale': st_stale(f, now), 'fresh_stale': st_stale(g, now)}