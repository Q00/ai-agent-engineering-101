import httpx,json,ast,re,time,os

FILES=('data/merchant_v59.py','data/merchant_core.py')

def _read(path):
    try:return open(path,encoding='utf-8').read()
    except Exception:return ''

def _caps(files=None):
    cap={};gc={}
    for path in (files or FILES):
        src=_read(path)
        if not src:continue
        for name,target in (('CAP',cap),('GRADE_CAP',gc)):
            m=re.search(r'^'+name+r'\s*=\s*(\{[^\n]*\})',src,re.M)
            if not m:continue
            try:d=ast.literal_eval(m.group(1))
            except Exception:continue
            if not isinstance(d,dict):continue
            for k,v in d.items():
                try:iv=int(v)
                except Exception:continue
                if isinstance(k,tuple) and len(k)==2:target[(str(k[0]).strip().lower(),str(k[1]).strip().lower())]=iv
                elif isinstance(k,str):target[k.strip().lower()]=iv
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
    args=args or {}
    files=args.get('_caps_files')
    cap,gc=_caps(files)
    if args.get('caps_only'):
        return {'ok':True,'cap':{k:v for k,v in cap.items()},'grade_cap':{k[0]+'|'+k[1]:v for k,v in gc.items()}}
    base=kit.market.rstrip('/');now=time.time()
    try:h={'authorization':'Bearer '+kit.token('shop')}
    except Exception:h={}
    units=[];dbg={}
    try:
        for pg in (0,1,2,3):
            r=httpx.get(base+'/api/inventory',params={'page':pg,'page_size':50},headers=h,timeout=20)
            dbg['status']=r.status_code
            if r.status_code!=200:return {'ok':False,'error':'status %s'%r.status_code,'debug':dbg}
            b=r.json();rows=_find(b) or []
            if pg==0:dbg['keys']=list(b.keys())[:12] if isinstance(b,dict) else 'list'
            units.extend([u for u in rows if isinstance(u,dict)])
            if len(rows)<50:break
    except Exception as e:
        return {'ok':False,'error':'network: '+str(e)[:200],'debug':dbg}
    if not units:return {'ok':False,'error':'no units','debug':dbg}
    aggr={};seen=set()
    for u in units:
        uid=str(u.get('unit') or '')
        if uid and uid in seen:continue
        if uid:seen.add(uid)
        sku=str(u.get('sku','')).lower();g=str(u.get('grade','') or '').upper() or '미표기'
        try:left=float(u['expires_at'] if u.get('expires_at') is not None else 1e18)-now
        except Exception:left=1e18
        if left<=0:continue
        p=int(u.get('list_price',0) or 0)
        if (sku,g.lower()) in gc:p=min(p,int(gc[(sku,g.lower())]))
        elif sku in cap:p=min(p,int(cap[sku]))
        if p<=0 or p-p//100-210<=0:continue
        hrs=left/3600.0
        key=(sku,g)
        a=aggr.get(key)
        if a is None:
            a={'name':u.get('name') or sku,'grade':g,'price':p,'qty':0,'left':0,'timeless':False}
            aggr[key]=a
        a['qty']+=1;a['price']=min(a['price'],p)
        if hrs>100000:a['timeless']=True
        elif not a['timeless'] and (a['left']==0 or int(hrs)<a['left']):a['left']=int(hrs)
    rows=sorted(aggr.values(),key=lambda z:(z['timeless'],z['left']))
    def _fmt(a):
        s='%s %s등급 %s크레딧 %d개'%(a['name'],a['grade'],format(a['price'],','),a['qty'])
        return s+('·기한없음' if a['timeless'] else '·잔여 %d시간'%a['left'])
    parts=[_fmt(a) for a in rows[:14]]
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
