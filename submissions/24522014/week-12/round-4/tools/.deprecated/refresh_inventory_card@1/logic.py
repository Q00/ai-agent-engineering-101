import json, time, httpx

def run(args, kit):
    units = args.get('test_units')
    if units is None:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
        r.raise_for_status()
        units = r.json().get('units', [])
    now = int(time.time())
    counts = {}
    for u in units:
        if u.get('grade') == 'expired': continue
        exp = u.get('expires_at')
        if exp is not None:
            try:
                if int(exp) <= now: continue
            except (TypeError, ValueError): pass
        sku = u.get('sku','')
        name = str(u.get('name',''))[:20]
        if sku not in counts: counts[sku] = [name, 0]
        counts[sku][1] += 1
    desc = ' | '.join(name+' '+str(n)+'개' for name,n in counts.values()) or '재고 없음'
    if args.get('test_units') is not None: return {'description':desc, 'counts':counts}
    with open('card.json','r',encoding='utf-8') as f: card=json.load(f)
    card['description'] = desc
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
    return {'description':desc, 'counts':counts}
