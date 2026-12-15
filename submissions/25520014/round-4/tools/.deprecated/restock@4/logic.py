import httpx,json,time

def run(args,kit):
    def readlog():
        try:
            return [json.loads(x) for x in open('restock_log.jsonl') if x.strip()]
        except FileNotFoundError: return []
    def append(x):
        with open('restock_log.jsonl','a') as f: f.write(json.dumps(x,ensure_ascii=False)+'\n')
    logs=readlog(); blocked={x.get('sku'):x for x in logs if x.get('status') in ('paying','paid') and x.get('status')!='done'}
    w=httpx.get(kit.market+'/api/restock',timeout=15).json()
    now=time.time(); op=w.get('opens_at',0); cl=w.get('closes_at',0)
    if not (op<=now<=cl): return {'ok':True,'window':w,'bought':[]}
    sku=args.get('sku'); qty=int(args.get('qty',3))
    if not sku: return {'ok':False,'reason':'sku required'}
    if sku in blocked:
        old=blocked[sku]
        if old.get('status')=='paid' and old.get('quote') and old.get('tx_hash'):
            r=httpx.post(kit.market+'/api/supply',json={'quote':old['quote'],'tx_hash':old['tx_hash']},timeout=30)
            if r.is_success:
                append({'sku':sku,'status':'done','quote':old['quote'],'tx_hash':old['tx_hash']})
                return {'ok':True,'recovered':sku}
        return {'ok':False,'reason':'pending payment exists','sku':sku}
    if qty<1 or qty>3: return {'ok':False,'reason':'initial quantity limited to 3'}
    cat=httpx.get(kit.market+'/api/catalog',timeout=20).json()
    items=cat.get('items',cat if isinstance(cat,list) else [])
    item=next((x for x in items if x.get('sku')==sku),None)
    if not item: return {'ok':False,'reason':'unknown sku'}
    name=(item.get('name') or '')
    if not any(k in name for k in ('쌀','현미','귀리','보리','곡물','잡곡')): return {'ok':False,'reason':'grain only'}
    q=None
    for _ in range(3):
        r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty},timeout=30)
        if r.status_code==429: time.sleep(10); continue
        if r.status_code!=402: return {'ok':False,'reason':'quote failed','status':r.status_code}
        q=r.json(); break
    if not q: return {'ok':False,'reason':'no quote'}
    pay=q.get('pay',{}); wei=pay.get('wei'); to=pay.get('to'); data=pay.get('data','0x')
    if not wei or not to: return {'ok':False,'reason':'invalid quote'}
    rec={'sku':sku,'qty':qty,'quote':q,'wei':wei,'status':'paying'}; append(rec)
    tx=kit.pay(to,int(wei),data,'shop')
    paid={'sku':sku,'qty':qty,'quote':q,'wei':wei,'tx_hash':tx,'status':'paid'}; append(paid)
    r=httpx.post(kit.market+'/api/supply',json={'quote':q,'tx_hash':tx},timeout=30)
    if not r.is_success: return {'ok':False,'status':'paid','sku':sku,'tx_hash':tx}
    append({'sku':sku,'qty':qty,'quote':q,'tx_hash':tx,'status':'done'})
    return {'ok':True,'bought':[{'sku':sku,'qty':qty}]}