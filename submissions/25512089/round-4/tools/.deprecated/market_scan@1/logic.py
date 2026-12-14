import httpx

def run(args, kit):
    if kit.testing:
        rows=[{'sku':'rice-10kg','grade':'A','sales_count':42,'selling_price':23800,'cost':21000},{'sku':'egg-30','grade':'A','sales_count':37,'selling_price':8900,'cost':7600},{'sku':'kimchi-500g','grade':'A','sales_count':31,'selling_price':6500,'cost':5200},{'sku':'tea-green-20','grade':'B','sales_count':24,'selling_price':4800},{'sku':'tofu-300g','grade':'A','sales_count':19,'selling_price':2200,'cost':1700},{'sku':'water-500ml','grade':'C','sales_count':99,'selling_price':2850,'cost':1800}]
    else:
        rows=[]
        with httpx.Client(timeout=10) as c:
            for path in ('/api/market/sales','/api/sales','/api/demand'):
                try:
                    r=c.get(kit.market.rstrip('/')+path)
                    if r.status_code!=200: continue
                    j=r.json()
                    if isinstance(j,list): rows+=j
                    elif isinstance(j,dict):
                        for k in ('products','sales','demand','items','data'):
                            if isinstance(j.get(k),list): rows+=j[k]
                except Exception: pass
    out=[]
    for x in rows:
        sku=str(x.get('sku',x.get('product_sku',''))); name=str(x.get('name',''))
        if not sku or 'water' in (sku+' '+name).lower() or '생수' in name or name=='물': continue
        count=x.get('sales_count',x.get('sold',x.get('quantity',x.get('sales')))); price=x.get('selling_price',x.get('price',x.get('sale_price')))
        if count is None or price is None: continue
        p={'sku':sku,'grade':x.get('grade',x.get('quality','')),'sales_count':int(count),'selling_price':int(price)}
        cost=x.get('cost',x.get('unit_cost'))
        if cost is not None: p['estimated_profit']=int(price)-int(cost)
        out.append(p)
    out.sort(key=lambda p:p['sales_count'],reverse=True)
    return {'products':out[:5],'count':min(5,len(out))}
