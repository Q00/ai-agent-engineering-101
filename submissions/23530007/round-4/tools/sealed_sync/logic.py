import json, os, httpx

F = 'state/sales_private.jsonl'
S = 'state/sales_private_seq.json'

def _ours(d, kit):
    s = str((d or {}).get('shop') or '')
    return bool(s) and (s == kit.shop_url or s.rstrip('/') in kit.shop_url or kit.name in s)

def _have():
    h = set()
    try:
        for ln in open(F, encoding='utf-8'):
            try:
                r = json.loads(ln); h.add((r.get('seq'), r.get('kind')))
            except Exception:
                pass
    except Exception:
        pass
    return h

def _wr(path, text, kit, append=False):
    if kit.testing:
        return
    if append:
        with open(path, 'a', encoding='utf-8') as f:
            f.write(text)
        return
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(text)
    os.replace(tmp, path)

def run(args, kit):
    H = {'authorization': 'Bearer ' + kit.token('shop')}
    try:
        after = int(json.load(open(S)).get('seq'))
    except Exception:
        after = -500
    added, errs, last = 0, [], after
    have = _have()
    for _ in range(6):
        r = httpx.get(kit.market + '/api/ledger', params={'after': after}, timeout=15)
        rows = r.json()
        if isinstance(rows, dict):
            rows = rows.get('rows') or rows.get('ledger') or []
        if not rows:
            break
        out = []
        for row in rows:
            sq = row.get('seq')
            if isinstance(sq, int):
                last = max(last, sq)
            d = row.get('data') or {}
            if not isinstance(d, dict) or 'sealed' not in d or not _ours(d, kit):
                continue
            if (sq, row.get('kind')) in have:
                continue
            try:
                g = httpx.get(kit.market + '/api/ledger/sealed', params={'seq': sq}, headers=H, timeout=10)
                j = g.json()
                if g.status_code != 200:
                    errs.append([sq, g.status_code]); continue
                det = j.get('data') if isinstance(j, dict) and isinstance(j.get('data'), dict) else j
                full = dict(det) if isinstance(det, dict) else {'raw': det}
                for k in ('order', 'shop', 'hours_after_sale'):
                    if k in d and k not in full:
                        full[k] = d[k]
                out.append(json.dumps({'seq': sq, 'ts': row.get('ts'), 'kind': row.get('kind'), 'sealed': True, 'data': full}, ensure_ascii=False) + '\n')
                have.add((sq, row.get('kind')))
            except Exception as e:
                errs.append([sq, str(e)[:80]])
        if out:
            _wr(F, ''.join(out), kit, append=True); added += len(out)
        if last == after or len(rows) < 500:
            after = last
            break
        after = last
    if last > -500:
        _wr(S, json.dumps({'seq': last}), kit)
    return {'added': added, 'last_seq': last, 'errors': errs[:5]}
