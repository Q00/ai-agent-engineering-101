import httpx,time,json

def num(x,d=0.0):
    try:return float(x) if x is not None else d
    except:return d

def run(args,kit):
    skus=args.get('skus',[])
    if not isinstance(skus,list) or not skus:return {'error':'invalid sku'}
    base=kit.market; h={'authorization':'Bearer '+kit.token('shop')}
    def get(p):
        r=httpx.get(base+p,headers=h,timeout=30); r.raise_for_status(); return r.json()
    def quote(s,q):
        for _ in range(4):
            r=httpx.post(base+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=40)
            if r.status_code!=429:return r
            time.sleep(min(120,max(1,num(r.json().get('wait'),10))))
        return r
    try:
        units=get('/api/inventory').get('units',[]); raw=get('/api/catalog'); cat=raw.get('items',raw.get('catalog',[])) if isinstance(raw,dict) else raw; cm={x.get('sku'):x for x in cat if isinstance(x,dict)}
        try: pol=json.load(open('agent_policy.json',encoding='utf8'))
        except: pol={}
        lim=pol.get('purchase_limits',{}) if isinstance(pol,dict) else {}
        total_cap=int(num(lim.get('total_qty'),0)); sku_cap=int(num(lim.get('per_sku_qty'),0)); cost_cap=num(lim.get('cost_total'),0); min_profit=num(pol.get('minimum_expected_profit'),1500)
        fresh=[u for u in units if num(u.get('supplied_at'))>=1795618806]; n=len(fresh); cost=sum(num(u.get('cost')) for u in fresh); out=[]; spent=0
        for sku in skus:
            if sku not in cm: out.append({'sku':sku,'skip':'카탈로그 없음'}); continue
            c=cm[sku]; own=sum(u.get('sku')==sku and num(u.get('supplied_at'))>=1795618806 for u in units); q=min(2,max(0,sku_cap-own),max(0,total_cap-n))
            if q<=0: out.append({'sku':sku,'skip':'정책 한도'}); continue
            r=quote(sku,q)
            if r.status_code!=402: out.append({'sku':sku,'status':r.status_code}); continue
            z=r.json(); us=z.get('units') or []; total=int(num(z.get('total'))); margin=num(c.get('list_price'))*.99-420-(total/q if q else 0); reason=None
            if len(us)!=q: reason='견적 수량 오류'
            elif total>cost_cap or spent+total>cost_cap: reason='원가 한도'
            elif n+q>total_cap or cost+total>cost_cap: reason='전체 한도'
            elif margin<min_profit: reason='예상 순이익 미달'
            if reason: out.append({'sku':sku,'skip':reason,'qty':q,'total':total}); continue
            p=z.get('pay') or {}; tx=kit.pay(p['to'],int(num(p.get('wei'))),p.get('data','0x'),role='shop'); d=httpx.post(base+'/api/supply',headers=h,json={'quote':z.get('quote'),'tx_hash':tx},timeout=40); out.append({'sku':sku,'status':d.status_code,'qty':q,'total':total})
            if not d.is_success: break
            spent+=total;n+=q;cost+=total
        json.dump({'results':out,'spent':spent},open('supply_audit.json','w'),ensure_ascii=False); return {'results':out,'spent':spent,'limits':lim}
    except Exception as e:return {'error':str(e)}
