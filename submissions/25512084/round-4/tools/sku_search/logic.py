import json, httpx


def _norm(items, keywords):
    kws = [k.strip() for k in (keywords or []) if k and k.strip()]
    out = []
    for it in items or []:
        name = str(it.get('name') or '')
        cat = str(it.get('category') or '')
        hay = (name + ' ' + cat)
        hits = [k for k in kws if k in hay]
        if not hits:
            continue
        out.append({
            'sku': it.get('sku'),
            'name': name,
            'category': cat,
            'kind': it.get('kind'),
            'list_price': it.get('list_price'),
            'shelf_hours': it.get('shelf_hours'),
            'matched_keywords': hits,
        })
    out.sort(key=lambda r: (min(r['matched_keywords']), r['list_price'] or 0))
    return out


def run(args, kit):
    keywords = args.get('keywords') or []
    catalog = args.get('catalog')
    demand = args.get('demand')
    errs = []
    base = (kit.market or 'https://market.ourolabs.ai').rstrip('/')
    if catalog is None:
        try:
            r = httpx.get(base + '/api/catalog', timeout=30)
            catalog = r.json()
        except Exception as e:
            errs.append('catalog: %s' % e)
            catalog = []
    if args.get('include_demand') and demand is None:
        try:
            r = httpx.get(base + '/api/demand', timeout=30)
            demand = r.json()
        except Exception as e:
            errs.append('demand: %s' % e)
            demand = []
    matched = _norm(catalog, keywords)
    demand_rows = []
    if demand:
        kws = [k.strip() for k in keywords if k and k.strip()]
        for d in demand:
            hay = str(d.get('category') or '') + ' ' + str(d.get('item') or '')
            if any(k in hay for k in kws):
                demand_rows.append({
                    'category': d.get('category'),
                    'item': d.get('item'),
                    'skus': d.get('skus'),
                    'median_price': d.get('median_price'),
                    'shelf_hours': d.get('shelf_hours'),
                })
    return {
        'keywords': keywords,
        'matched': matched,
        'demand_rows': demand_rows,
        'counts': {'catalog_total': len(catalog or []), 'matched': len(matched), 'demand_matched': len(demand_rows)},
        'errors': errs,
    }
