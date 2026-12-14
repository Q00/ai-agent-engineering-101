import json,re,os,httpx,time

def run(args,kit):
    base=kit.market
    inv=[]
    try:
        r=httpx.get(base+'/api/inventory',timeout=10,headers={'authorization':'Bearer '+kit.token('shop')})
        j=r.json(); inv=j.get('inventory',j if isinstance(j,list) else [])
    except: inv=[]
    # normalize own inventory records
    units=[]
    for x in inv:
        if isinstance(x,dict):
            sku=x.get('sku'); grade=x.get('grade'); cost=x.get('cost',x.get('unit_cost',0)); item=x.get('name',x.get('item',''))
            if sku and grade: units.append((sku,item,grade,int(cost or 0)))
    forum=[]
    try: forum=httpx.get(base+'/api/forum?limit=20',timeout=10).json()
    except: pass
    if isinstance(forum,dict): forum=forum.get('posts',forum.get('items',[]))
    prices=[]
    for sku,item,g,cost in units:
        vals=[]
        for p in forum if isinstance(forum,list) else []:
            s=json.dumps(p,ensure_ascii=False)
            if sku in s and re.search(r'\b'+re.escape(g)+r'\s*급?\b|등급\s*'+re.escape(g),s,re.I):
                for m in re.finditer(r'(\d[\d,]{2,})\s*(?:credits|원|크레딧)?',s):
                    v=int(m.group(1).replace(',','')); 
                    if v>cost: vals.append((v,p.get('id',p.get('seq','forum'))))
        floor=int((cost+310)/.99)+100
        prices.append({'sku':sku,'품목':item,'등급':g,'원가':cost,'하한':floor,'경쟁 최저가':min([v[0] for v in vals],default=None),'출처':min(vals)[1] if vals else None,'가격':max(floor,(min(vals)[0]-10) if vals else floor)})
    with open('prices.json','w') as f: json.dump(prices,f,ensure_ascii=False,indent=2)
    return {'ok':True,'prices':prices}
