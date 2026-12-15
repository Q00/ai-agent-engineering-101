import httpx,json,ast,re,time,os

def _caps():
    cap={};gc={}
    try:src=open('data/merchant_v59.py',encoding='utf-8').read()
    except Exception:return cap,gc
    m=re.search(r'^CAP=(\{[^\n]*\})',src,re.M)
    if m:
        try:cap=ast.literal_eval(m.group(1))
        except Exception:cap={}
    m=re.search(r'^GRADE_CAP=(\{[^\n]*\})',src,re.M)
    if m:
        try:gc=ast.literal_eval(m.group(1))
        except Exception:gc={}
    return cap,gc

def _find(x):
    if isinstance(x,list):
        if x and all(isinstance(a,dict) for a in x) and any('sku' in a for a in x):return x
        for a in x:
            y=_find(a)
            if y is not None:return y
        return None
    if isinstance(x,dict):
        for k in ('items','units','inventory','stock','products','data','body'):
            if k in x:
                y=_find(x[k])
                if y is not None:return y
        for v in x.values():
            y=_find(v)
            if y is not None:return y
    return None

def run(args,kit):
    base=kit.market.rstrip('/');now=time.time()
    try:h={'authorization':'Bearer '+kit.token('shop')}
    except Exception:h={}
    units=[];dbg={}
    try:
        for pg in (0,1,2,3):
            r=httpx.get(base+'/api/inventory',params={'page':pg,'page_size':50},headers=h,timeout=20)
            dbg['status']=r.status_code
            if r.status_code!=200:return {'ok':False,'error':'status %s'%r.status_code}
            b=r.json();rows=_find(b) or []
            if pg==0:dbg['keys']=list(b.keys())[:12] if isinstance(b,dict) else 'list'
            units.extend([u for u in rows if isinstance(u,dict)])
            if len(rows)<50:break
    except Exception as e:
        return {'ok':False,'error':'network: '+str(e)[:200],'debug':dbg}
    if not units:return {'ok':False,'error':'no units','debug':dbg}
    cap,gc=_caps();aggr={}
    for u in units:
        sku=str(u.get('sku','')).lower();g=str(u.get('grade','') or '').upper() or '미표기'
        try:left=float(u['expires_at'])-now
        except (KeyError,TypeError,ValueError):left=1e30
        if left<=0:continue
        p=int(u.get('list_price',0) or 0)
        if (sku,g.lower()) in gc:p=min(p,int(gc[(sku,g.lower())]))
        elif sku in cap:p=min(p,int(cap[sku]))
        if p-p//100-210<=0:continue
        a=aggr.setdefault((sku,g),{'name':u.get('name') or sku,'grade':g,'price':p,'qty':0,'left':0})
        a['qty']+=1;a['left']=int(left//3600);a['price']=min(a['price'],p)
    rows=sorted(aggr.values(),key=lambda z:z['left'])
    parts=['%s %s등급 %s크레딧 %d개·잔여 %d시간'%(a['name'],a['grade'],format(a['price'],','),a['qty'],a['left']) for a in rows[:14]]
    desc='지금 진열: '+(' · '.join(parts))+' . 기한 임박 상품부터 할인 중이며 재고·가격·기한은 수시로 변동됩니다. 원하시는 상품의 SKU·등급·수량을 말씀해 주시면 실제 재고와 소비기한을 확인해 서명 결제서를 드립니다.'
    p='card.json';c={}
    if os.path.exists(p):
        try:c=json.load(open(p,encoding='utf-8'))
        except Exception:c={}
    c['description']=desc
    c.setdefault('name','다리아클트 신선식품점')
    c.setdefault('skills',[{'name':'재고 안내','description':'실재 재고 SKU·등급·잔여 유통기한·가격을 안내합니다.'},{'name':'서명 결제서 발급','description':'지정 SKU·등급·수량·가격에 대해 상점 지갑 서명 checkout JWT를 발급합니다.'}])
    c.setdefault('capabilities',{'streaming':False})
    c.setdefault('defaultInputModes',['text/plain'])
    c.setdefault('defaultOutputModes',['text/plain','application/json'])
    json.dump(c,open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=2)
    return {'ok':True,'units':len(units),'items':len(rows),'description':desc}
