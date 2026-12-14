import httpx,json,re,time,os

def get(d,*ks,default=''):
    for k in ks:
        if isinstance(d,dict) and d.get(k) is not None:return d[k]
    return default

def run(args,kit):
    text=str(args.get('text',''))
    if any(x in text for x in ('흥정','할인','깎아','비싸','환불','반품','불만')): return {'defer':True}
    prices={('생수','A'):5550,('생수','B'):4280,('생수','C'):3120,('햅쌀','A'):17920,('햅쌀','C'):9160,('계란','A'):10180,('계란','B'):7550,('계란','C'):4560,('부추','A'):9300,('부추','B'):6640,('쌈채소','B'):7870,('사과','B'):6450,('사과','C'):4800}
    try:
        if kit.testing: inv=[{'sku':'W','item':'생수','unit':'u1','claim':'B'},{'sku':'E','item':'계란','unit':'u2','claim':'A'}]
        else:
            z=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json()
            inv=z if isinstance(z,list) else z.get('inventory',z.get('items',[]))
    except Exception: inv=[]
    try:r=json.load(open('reservations.json',encoding='utf8'))
    except Exception:r={}
    avail=[]
    for d in inv:
        unit=str(get(d,'unit','unit_id','id'))
        try:q=float(get(d,'qty','quantity','available',default=1) or 0)
        except:q=0
        if unit not in r and q>0: avail.append(d)
    grade=None
    m=re.search(r'\b([ABC])\s*(?:등급|급)\b|([ABC])등',text,re.I)
    if m: grade=next(x for x in m.groups() if x).upper()
    def item(d):return str(get(d,'item','name','product'))
    chosen=next((d for d in avail if item(d) in text and (not grade or str(get(d,'claim','grade')).upper()==grade)),None)
    if not chosen:
        lines=[]
        for n in sorted(set(item(d) for d in avail)):
            q=[]
            for d in avail:
                g=str(get(d,'claim','grade')).upper(); p=prices.get((n,g))
                if item(d)==n and p and g not in [x[0] for x in q]:q.append((g,str(p)+' credits'))
            if q and (not any(c in text for c in '가격얼마얼마예요있나요있어')) and n not in text: continue
            if q:lines.append(n+': '+', '.join(g+'등급 '+p for g,p in q))
        return {'reply':('현재 가격은 '+'; '.join(lines)+'입니다.') if lines else '현재 요청하신 상품 재고가 없습니다.','state':'input_required'}
    n=item(chosen); g=str(get(chosen,'claim','grade')).upper(); p=prices.get((n,g))
    if not p:return {'reply':f'{n} {g}등급은 가격을 확인 중입니다.','state':'input_required'}
    buy=bool(re.search(r'주문|구매|살게|사고 싶|주세요|구입|예약',text))
    if not buy:return {'reply':f'{n} {g}등급 가격은 {p} credits입니다. 구매하시려면 주문 의사를 말씀해 주세요.','state':'input_required'}
    unit=str(get(chosen,'unit','unit_id','id')); sku=str(get(chosen,'sku','id')); now=int(time.time())
    payload={'id':sku+str(now*1000),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':args.get('task_id','a2a'),'currency':'credits','iat':now,'unit':unit,'warranty_hours':0,'claim':g}
    jwt=kit.sign_jwt(payload,'shop'); r[unit]=now
    if not kit.testing: json.dump(r,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
    return {'reply':f'{n} {g}등급 가격은 {p} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':p,'item':n,'claim':g,'unit':unit},'state':'completed'}
