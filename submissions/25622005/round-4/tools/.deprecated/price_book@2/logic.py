import json,re,httpx

def run(args,kit):
    base=kit.market; units=[]
    try:
        r=httpx.get(base+'/api/inventory',timeout=10,headers={'authorization':'Bearer '+kit.token('shop')})
        j=r.json()
        raw=j.get('units',j.get('inventory',j if isinstance(j,list) else []))
        for x in raw:
            if isinstance(x,dict) and x.get('sku') and x.get('grade'):
                units.append((x['sku'],x.get('name',x.get('item','')),x['grade'],int(x.get('cost',x.get('unit_cost',0)) or 0)))
    except Exception: pass
    try: forum=httpx.get(base+'/api/forum?limit=20',timeout=10).json()
    except Exception: forum=[]
    if isinstance(forum,dict): forum=forum.get('posts',forum.get('items',[]))
    out=[]
    for sku,item,g,cost in units:
        vals=[]
        for p in forum if isinstance(forum,list) else []:
            s=json.dumps(p,ensure_ascii=False)
            if sku in s and (re.search(r'등급\\s*'+re.escape(g),s) or re.search(r'\\b'+re.escape(g)+r'급\\b',s)):
                for m in re.finditer(r'(\\d[\\d,]{2,})',s):
                    v=int(m.group(1).replace(',',''))
                    if v>cost: vals.append((v,p.get('id',p.get('seq','forum'))))
        floor=int((cost+310)/.99)+100
        comp=min(vals)[0] if vals else None
        out.append({'sku':sku,'품목':item,'등급':g,'원가':cost,'하한':floor,'경쟁 최저가':comp,'출처':min(vals)[1] if vals else None,'가격':max(floor,comp-10 if comp else floor)})
    with open('prices.json','w',encoding='utf-8') as f: json.dump(out,f,ensure_ascii=False,indent=2)
    return {'ok':True,'prices':out}
