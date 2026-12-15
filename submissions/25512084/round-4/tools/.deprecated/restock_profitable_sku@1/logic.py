import httpx, time

def run(args, kit):
    sku = str(args.get('sku',''))
    sale = int(args.get('sale_price',0))
    min_profit = int(args.get('min_profit',500))
    min_shelf = float(args.get('min_shelf_hours',24))
    if not sku or sale <= 0 or min_profit < 0 or min_shelf < 0:
        return {'ok':False,'reason':'invalid_args'}
    base = kit.market.rstrip('/')
    headers = {'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    try:
        window = httpx.get(base+'/api/restock', timeout=8).json()
        if not window.get('open'):
            return {'ok':False,'reason':'window_closed','opens_at':window.get('opens_at'),'closes_at':window.get('closes_at')}
        r = httpx.post(base+'/api/supply', headers=headers, json={'sku':sku,'qty':1}, timeout=8)
        if r.status_code != 402:
            return {'ok':False,'reason':'quote_failed','status':r.status_code,'body':r.text[:500]}
        q = r.json()
        units = q.get('units') or []
        total = int(q.get('total',0))
        if len(units) != 1 or total <= 0:
            return {'ok':False,'reason':'unexpected_quote','total':total,'unit_count':len(units)}
        unit = units[0]
        exp = unit.get('expires_at')
        now = time.time()
        remaining = (float(exp)-now)/3600 if exp else -1
        max_cost = int(sale*0.99)-210-min_profit
        if remaining < min_shelf:
            return {'ok':False,'reason':'shelf_life_too_short','remaining_hours':remaining,'quote_total':total}
        if total > max_cost:
            return {'ok':False,'reason':'not_profitable','quote_total':total,'max_cost':max_cost,'remaining_hours':remaining}
        pay = q.get('pay') or {}
        if not all(k in pay for k in ('to','wei','data')) or not q.get('quote'):
            return {'ok':False,'reason':'invalid_payment_quote'}
        tx = kit.pay(pay['to'], str(pay['wei']), pay['data'], role='shop')
        tx_hash = tx[0] if isinstance(tx,(tuple,list)) else tx
        confirm = httpx.post(base+'/api/supply', headers=headers, json={'quote':q['quote'],'tx_hash':tx_hash}, timeout=10)
        if confirm.status_code >= 400:
            return {'ok':False,'reason':'confirmation_failed','status':confirm.status_code,'body':confirm.text[:500],'tx_hash':tx_hash}
        return {'ok':True,'total':total,'unit':unit,'remaining_hours':remaining,'tx_hash':tx_hash,'result':confirm.json()}
    except Exception as e:
        return {'ok':False,'reason':'exception','detail':str(e)[:300]}
