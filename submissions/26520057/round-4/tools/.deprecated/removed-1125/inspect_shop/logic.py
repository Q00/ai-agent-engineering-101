import json,math,time,httpx
def pr(c):
    return int(math.ceil((float(c or 0)*1.45+210)/0.99/100)*100)
def run(args,kit):
    path=args.get('path') or '/api/inventory'
    h={'authorization':'Bearer '+kit.token('shop')} if args.get('auth',True) else {}
    r=httpx.get(kit.market+path,headers=h,timeout=20)
    if args.get('summary'):
        d=r.json(); now=d.get('now') or time.time(); g={}
        for u in d.get('units') or []:
            x=g.setdefault(u['sku'],{'sku':u['sku'],'name':u['name'][:40],'kind':u.get('kind'),'n':0,'grades':[],'hours_left':[],'costs':[],'list':u.get('list_price')})
            x['n']+=1; x['grades'].append(u.get('grade')); x['costs'].append(float(u.get('cost') or 0))
            if u.get('expires_at'): x['hours_left'].append(round((float(u['expires_at'])-time.time())/3600,1))
        items=[]
        for x in g.values():
            c=x.pop('costs'); x['avg_cost']=int(sum(c)/len(c)); x['our_price']=pr(c[0])
            hl=x.pop('hours_left'); x['hours_left']=[min(hl),max(hl)] if hl else None
            x['grades']=sorted(set(str(v) for v in x['grades']))
            items.append(x)
        return {'status':r.status_code,'balance':d.get('balance'),'restock':d.get('restock'),'items':items}
    o=int(args.get('offset',0)); n=int(args.get('length',5000))
    return {'status':r.status_code,'total':len(r.text),'text':r.text[o:o+n]}
