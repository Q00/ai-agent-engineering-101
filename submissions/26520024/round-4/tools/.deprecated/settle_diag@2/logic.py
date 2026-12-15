import httpx, json, base64

def _ents(b):
    if isinstance(b, list):
        return b
    if isinstance(b, dict):
        for k in ('entries', 'ledger', 'items'):
            if isinstance(b.get(k), list):
                return b[k]
    return []

def run(args, kit):
    try:
        base = kit.market.rstrip('/')
        tok = kit.token('shop')
        with httpx.Client(timeout=20) as c:
            now = None
            try:
                now = float(c.get(base + '/api/restock').json().get('now'))
            except Exception:
                pass
            lb = c.get(base + '/api/ledger?after=-3000').json()
            ents = _ents(lb)
            if now is None:
                now = float(lb.get('now')) if isinstance(lb, dict) and lb.get('now') else 0.0
            ours = set()
            try:
                inv = c.get(base + '/api/inventory', headers={'authorization': 'Bearer ' + tok}).json()
                for u in inv.get('units', []):
                    if isinstance(u, dict) and u.get('unit'):
                        ours.add(u['unit'])
            except Exception:
                pass
            def d(e):
                x = e.get('data')
                return x if isinstance(x, dict) else e
            for e in ents:
                if e.get('kind') == 'supply' and d(e).get('shop') == kit.name:
                    for u in d(e).get('units', []) or []:
                        ours.add(u if isinstance(u, str) else (u.get('unit') or u.get('id')))
            settles = [e for e in ents if e.get('kind') == 'settle']
            rec = [e for e in settles if (e.get('ts') or 0) >= now - 7200]
            foreign = [e for e in settles if d(e).get('shop') != kit.name][:2]
            mine = [e for e in settles if d(e).get('unit') in ours]
            bad = ('refused', 'reject', 'rejected', 'error', 'broken', 'expire')
            flagged = [e for e in ents if e.get('kind') in bad and (d(e).get('shop') == kit.name or d(e).get('unit') in ours)][:15]
            newest = max([e.get('ts') or 0 for e in ents] or [0])
            payload = None
            drift = None
            try:
                ol = json.load(open('offers_log.json'))
                lst = ol.get('log', []) if isinstance(ol, dict) else ol
                for en in reversed(lst):
                    det = en.get('detail') or {}
                    j = en.get('checkout_jwt') or en.get('jwt') or det.get('jwt') or (en.get('data') or {}).get('checkout_jwt')
                    if j:
                        p = j.split('.')[1]
                        p += '=' * (-len(p) % 4)
                        payload = json.loads(base64.urlsafe_b64decode(p))
                        drift = payload.get('iat', 0) - now
                        break
            except Exception:
                pass
            return {'ok': True, 'now': now, 'newest_entry_age_s': now - newest, 'our_unit_count': len(ours), 'market_settles_2h': len(rec), 'foreign_samples': foreign, 'our_settles': mine[:15], 'flagged': flagged, 'our_jwt_payload': payload, 'iat_drift': drift}
    except Exception as ex:
        return {'ok': False, 'error': str(ex)}
