import httpx,time,re,json,uuid,math,statistics,os
END='결제는 buy에 agent "yeonsong2"만 넣으시면 방금 드린 결제서로 됩니다. 결제서 문자열을 옮겨 적지 마세요(한 글자만 달라도 서명이 깨집니다).'
WORDS={'계란':['계란','달걀','유정란','특란','등급란'],'쌀':['쌀','백미','햅쌀'],'둥굴레차':['둥굴레차'],'취나물':['취나물'],'총각김치':['총각김치','알타리'],'배추김치':['배추김치'],'우유':['우유'],'두유':['두유'],'생수':['생수','물'],'휴지':['휴지','티슈','크리넥스'],'쌈채소':['쌈채소','샐러드'],'두부':['두부'],'요거트':['요거트'],'현미':['현미','잡곡'],'커피':['커피'],'라면':['라면']}
PRICES='prices.json'
def load_prices():
    try:return json.load(open(PRICES,encoding='utf8'))
    except Exception:return {}
def save_prices(p):
    try:json.dump(p,open(PRICES,'w',encoding='utf8'),ensure_ascii=False)
    except Exception:pass
def price(u,sales,now,prices,my_sales):
    sku=u.get('sku');g=u.get('grade');key=f'{sku}:{g}';cap=int(u.get('list_price') or 0) or None
    cost=int(u.get('cost') or 0);sup=int(u.get('supplied_at') or now);exp=u.get('expires_at');vals=sales.get((sku,g)) or [];rec=prices.get(key) or {}
    if vals:med=statistics.median(vals);rec.update({'median':med,'kind':'market','median_at':now})
    elif rec.get('median'):med=rec['median']
    else:med=None
    if med is not None:
        ask=math.ceil(med) if g=='C' else math.ceil(med*1.05)
        if sku=='G08f8a849' and g in ('A','B'):ask=max(ask,16500)
        if g!='C' and now-sup>=3*3600 and my_sales.get((sku,g),0)<now-3*3600:ask=math.ceil(ask*.97)
        if g!='C' and 172800-(now-sup)%172800<=21600:ask=math.ceil(ask*.95)
    else:
        if rec.get('kind')!='cost':rec.update({'ask':math.ceil(cost*.8),'set_at':now,'kind':'cost'})
        steps=int((now-rec['set_at'])//7200);ask=max(math.ceil(cost*.2),math.ceil(rec['ask']*(.85**steps)))
        if u.get('kind')=='food' and exp and exp-now<=43200:ask=min(ask,math.ceil(cost*.3))
    if cap:ask=min(ask,cap)
    prices[key]=rec;return max(1,ask)
def reply(s,data=None):
    r={'reply':s+'\n'+END,'state':'completed'}
    if data:r['data']=data
    return r
def run(a,k):
    t=(a.get('text') or '').strip();task=str(a.get('context_id') or a.get('task_id') or uuid.uuid4().hex);prices=load_prices()
    try:
        os.makedirs('logs',exist_ok=True);open('logs/talk.jsonl','a',encoding='utf8').write(json.dumps({'time':int(time.time()),'task':task,'text':t},ensure_ascii=False)+'\n')
        h={'authorization':'Bearer '+k.token('shop'),'cache-control':'no-cache'};b=httpx.get(k.market+'/api/inventory',headers=h,params={'_':time.time_ns()},timeout=5).json();units=b.get('units',[]);now=int(time.time())
    except Exception:return reply('죄송합니다. 재고 확인이 어렵습니다. 다시 말씀해 주세요.')
    units=[u for u in units if not u.get('expires_at') or float(u['expires_at'])>now];sales={};my_sales={}
    try:
        z=httpx.get(k.market+'/api/ledger',params={'after':-500,'_':time.time_ns()},timeout=5).json();es=z if isinstance(z,list) else z.get('entries',[])
        for e in es:
            d=e.get('data',{});sku=d.get('sku') or d.get('item');g=d.get('grade');p=e.get('amount')
            if e.get('kind')=='settle' and sku and g and isinstance(p,(int,float)) and p>0:
                sales.setdefault((sku,g),[]).append(p)
                if e.get('shop')==k.shop_url:my_sales[(sku,g)]=max(my_sales.get((sku,g),0),int(e.get('ts',0)))
    except Exception:pass
    if not units:save_prices(prices);return reply('요청하신 품목은 없음.')
    q=t.lower();found=[]
    for u in units:
        n=u.get('name','').lower()
        if any(w in q and any(w in n for w in ws) for w,ws in WORDS.items()):found.append(u)
    if not found and re.search(r'안녕|뭐|무엇',q):found=units[:5]
    if not found:save_prices(prices);return reply('요청하신 품목은 없음.')
    first=found[0];p0=price(first,sales,now,prices,my_sales);nums=re.findall(r'([\d,]+)\s*(?:크레딧|원)',t);want=int(nums[-1].replace(',','')) if nums else 0;p=min(p0,max(math.ceil(p0*.95),want)) if want else p0
    pl={'id':uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':first.get('sku'),'price':p,'task':str(a.get('task_id') or task),'currency':'credits','iat':now,'unit':first['unit'],'claim':first.get('grade'),'warranty_hours':72 if first.get('kind')=='goods' else 0};jwt=k.sign_jwt(pl,'shop');save_prices(prices)
    return reply(f"{first.get('name')}, {first.get('grade')}등급, 남은 시간, {p}크레딧입니다.",{'checkout_jwt':jwt,'item':first['sku'],'price':p})