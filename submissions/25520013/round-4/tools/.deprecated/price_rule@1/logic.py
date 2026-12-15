import os,json,time,math

def run(args,kit):
    f=args.get('fixture',{}); dry=args.get('dry',False)
    stock=f.get('stock') if 'stock' in f else json.load(open('data/stock.json'))
    cat=f.get('catalog') if 'catalog' in f else json.load(open('data/catalog.json'))
    trend=f.get('trend') if 'trend' in f else (json.load(open('data/trend.json')) if os.path.exists('data/trend.json') else {})
    units=stock.get('units',stock) if isinstance(stock,dict) else stock; out={}; now=time.time()
    for u in units:
        sku=u['sku']; cost=float(u['cost']); c=cat.get(sku,{})
        list_price=float(c.get('list_price',cost+800)); grade=u.get('grade','C')
        q=trend.get('prices',{}).get(sku,{}).get(grade,{})
        if q.get('n',0)>=2 and 'p25' in q:
            p=float(q['p25']); rule='market25'
        else:
            p=min(list_price*0.95,max(cost*1.25+420,cost+800)); rule='formula'
        p=min(p,list_price*0.95); p=max(p,cost*1.03+300)
        exp=u.get('expires_at')
        if exp:
            h=(float(exp)-now)/3600
            if h<=8: p=min(p,cost*0.7); rule='expiry8'
            elif h<=24: p=min(p,cost+300); rule='expiry24'
        p=round(p/10)*10
        out[u['unit']]={'sku':sku,'price':int(p),'cost':u['cost'],'rule':rule}
    if not dry:
        os.makedirs('data',exist_ok=True); json.dump(out,open('data/prices.json','w'),ensure_ascii=False)
    return out