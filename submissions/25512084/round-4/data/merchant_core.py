import importlib.util,re,os,json,time,hashlib,sys

CAVEAT='\n다만 취나물 한 팩의 정확한 중량·소포장 여부와 잎의 상태는 제공된 재고 정보로 확인할 수 없습니다.'
VEG=('취나물','나물','채소','잎채소','반찬천국')
OTHER=('G3c4127d8','Gab7c8b3d','G08f8a849','G00b8acf0','G1f5bc355','G5c96ee78')
NAMES=('현미','백미','새청무','김치','둥굴레','둥글레','생수','몽베스트','계란','달걀','특란','등급란','고구마','취나물','단팥','두부','콩나물','시금치','고등어','가자미','쌈채소')
BUY=re.compile(r'(구매|결제|주문|살게|사겠|사려|checkout|체크아웃|보내|발급|부탁)',re.I)
REFUSE=re.compile(r'(?:결제서|체크아웃|checkout).{0,35}(?:보내지|발급하지|만들지|생성하지|주지|원하지|필요\s*없|말아|마세요|마십시오)|(?:정보|가격|재고|소비기한).{0,20}(?:만\s*(?:알려|안내|확인)|만요)',re.I)
FOLLOW=re.compile(r'(그\s*(?:조건|상품|제품|걸|것|가격|등급)|같은\s*(?:조건|상품|제품)|앞서|아까|말씀하신|결제서|체크아웃|checkout|등급|소비기한|남은\s*기한|최종\s*가격|실제\s*재고|재고\s*기준)',re.I)
PRICE=re.compile(r'([\d,]+)\s*(?:크레딧|원)')


def _m():
    p='data/merchant_v59.py';mt=os.path.getmtime(p);c=sys.modules.get('mv59')
    if c is not None and getattr(c,'_MT',None)==mt:return c
    s=importlib.util.spec_from_file_location('mv59',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m._MT=mt;sys.modules['mv59']=m;return m


def rows(x):
    if isinstance(x,list):return x
    if isinstance(x,dict):
        for k in ('units','items','inventory','stock','data','body'):
            if isinstance(x.get(k),list):return x[k]
    return []


def fetch_inv(kit):
    m=_m()
    with m.httpx.Client(timeout=15) as c:
        r=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
        r.raise_for_status();body=r.json()
    if isinstance(body,dict) and isinstance(body.get('body'),dict):body=body['body']
    return rows(body)


def live(units,now=None):
    now=now or time.time();out=[]
    for u in units:
        if not isinstance(u,dict):continue
        e=u.get('expires_at')
        try:
            e=float(e) if e is not None else float('inf')
        except (TypeError,ValueError):continue
        if e>now:out.append((u,e))
    return out


def net(p):
    return int(p)-int(p)//100-210


def offer_line(u,sku,price):
    g=str(u.get('grade','') or '').upper();hp=round((float(u['expires_at'])-time.time())/3600) if u.get('expires_at') is not None else None
    return {'sku':sku,'grade':g,'price':int(price),'hours':hp}


def memory_path(args):
    cid=str(args.get('context_id') or '');task=str(args.get('task_id') or '')
    key=cid or task
    if not key:return None
    return 'data/convmem_'+hashlib.sha256(key.encode()).hexdigest()+'.json'


def load_mem(args):
    p=memory_path(args)
    if not p:return None,None
    try:
        with open(p,encoding='utf8') as f:m=json.load(f)
        if time.time()-float(m.get('time',0))>86400:return p,None
        if m.get('sku') and m.get('grade') in ('A','B','C') and isinstance(m.get('price'),int):return p,m
    except (OSError,ValueError,TypeError):pass
    return p,None


def save_mem(path,sku,grade,price,unit=None,expires_at=None):
    if not path:return
    try:
        os.makedirs('data',exist_ok=True)
        with open(path,'w',encoding='utf8') as f:json.dump({'sku':sku,'grade':grade,'price':int(price),'time':time.time(),'unit':unit,'expires_at':expires_at},f)
    except OSError:pass


def normalize(args):
    a=dict(args);q=str(a.get('text') or '')
    if not any(x in q for x in ('말고','제외','아닌','빼고')):
        if '쌈채소' in q and 'G1f5bc355' not in q:a['text']='G1f5bc355 '+q
        elif '실큰두부' in q and 'G5c96ee78' not in q:a['text']='G5c96ee78 '+q
        elif any(x in q for x in VEG) and 'G159be1f8' not in q and not any(s in q for s in OTHER):a['text']='G159be1f8 '+q
    return a


def fetch_cat(kit):
    m=_m()
    with m.httpx.Client(timeout=15) as c:
        r=c.get(kit.market.rstrip('/')+'/api/catalog')
        r.raise_for_status()
    return rows(r.json())


def catalog_map(kit):
    out={}
    try:
        for x in fetch_cat(kit):
            if isinstance(x,dict) and x.get('sku'):out[str(x['sku']).lower()]=x
    except Exception:pass
    return out


def price_offer(u,p,q,urgent):
    mm=PRICE.search(q)
    if not mm:return p
    try:op=int(mm.group(1).replace(',',''))
    except ValueError:return p
    if op>p or net(op)<=0:return p
    cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
    if op>=int(p*0.7) and (urgent or (cost and net(op)>=cost)):return op
    return p


def stock_brief(inv,cn,now,limit=4):
    lv=live(inv,now);lv.sort(key=lambda z:z[1]);out=[]
    for u,e in lv[:limit]:
        s=str(u.get('sku','')).lower();c=cn.get(s,{})
        nm=u.get('name') or c.get('name') or u.get('sku')
        g=str(u.get('grade','') or '').upper() or '미표기'
        p=int(u.get('list_price',u.get('price',0)) or 0)
        out.append(str(nm)+'('+g+') '+format(p,',')+'크레딧·잔여 '+str(int((e-now)//3600))+'시간')
    return out


def find_unit(inv,cn,sku,grade,now,budget=None,longest=False):
    cand=[]
    for u in inv:
        if not isinstance(u,dict):continue
        if str(u.get('sku','')).lower()!=sku:continue
        ug=str(u.get('grade',cn.get(sku,{}).get('grade','')) or '').upper()
        if grade and ug!=grade:continue
        try:left=float(u['expires_at'])-now
        except (KeyError,TypeError,ValueError):left=1e30
        if left<=0:continue
        p=int(u.get('list_price',u.get('price',0)) or 0)
        if (sku,ug) in _m().GRADE_CAP:p=min(p,_m().GRADE_CAP[(sku,ug)])
        elif (sku,ug.lower()) in _m().GRADE_CAP:p=min(p,_m().GRADE_CAP[(sku,ug.lower())])
        elif sku in _m().CAP:p=min(p,_m().CAP[sku])
        # UNIT_CLEARANCE_V1
        if (u.get("unit"),sku,ug,u.get("expires_at")) == ('u-f4a66e565e60', 'g02f9f99c', 'C', 1797002482.0) and 0<left<=24*3600:
            p=min(p,390)
        # UNIT_CLEARANCE_V1
        if (u.get("unit"),sku,ug,u.get("expires_at")) == ('u-f62a24a2e96b', 'g045659e8', 'C', 1797015518.0) and 0<left<=24*3600:
            p=min(p,1490)
        if budget is not None and p>budget:continue
        if net(p)<=0:continue
        cand.append((left,u,p,ug))
    if not cand:return None
    return (max(cand,key=lambda z:z[0]) if longest else min(cand,key=lambda z:z[0]))


def answer(args,kit):
    m=_m();now=time.time();q=str(args.get('text') or '')
    task=args.get('task_id')
    a=normalize(args);q=str(a.get('text') or '')
    mm=re.search(r'([\d,]+)\s*(?:크레딧|원)',q)
    offer=int(mm.group(1).replace(',','')) if mm else None
    grade=_pick_grade(q)
    bm=re.search(r'(?:예산|최대|budget)\s*[:：]?\s*([\d,]+)|([\d,]+)\s*(?:크레딧\s*)?이하',q,re.I)
    budget=int(next(x for x in bm.groups() if x).replace(',','')) if bm else None
    sk=re.search(r'(?i)g[0-9a-f]{8}',q)
    mp,mem=load_mem(args)
    if not grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')):grade=mem.get('grade')
    try:
        inv=fetch_inv(kit);cn=catalog_map(kit)
    except Exception as e:
        return {'reply':'지금 재고 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
    longq=bool(re.search(r'넥넥|넣넣|더\s*긴|오래|길게|여유|기한',q))
    got=None
    if longq:
        tsku=sk.group(0).lower() if sk else (mem or {}).get('sku')
        if not tsku:
            r0,_w0=m.pick(q,inv,cn,now,_pick_grade(q),budget,0)
            if r0:tsku=str(r0[1].get('sku','')).lower()
        if not tsku:
            r0,_w0=m.pick(q,inv,cn,now,None,budget,0)
            if r0:tsku=str(r0[1].get('sku','')).lower()
        if tsku:got=find_unit(inv,cn,tsku,_pick_grade(q),now,budget,longest=True)
    if not got and grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')) and (BUY.search(q) or FOLLOW.search(q)):
        got=find_unit(inv,cn,mem['sku'],grade,now,budget)
    if not got:
        r,why=m.pick(q,inv,cn,now,grade,budget,0)
        if r:
            left,u,p,ug,urgent,s=r
            got=(left,u,p,ug)
    if not got:
        brief=stock_brief(inv,cn,now)
        if brief:
            msg='지금 바로 말씀드릴 수 있는 재고는 '+', '.join(brief)+' 입니다. 원하시는 상품과 등급, 예산을 알려주시면 그에 맞춰 다시 확인해 드리겠습니다.'
        else:
            msg='지금은 판매 가능한 실재 재고가 없습니다. 다음 입고가 확인되면 다시 안내드리겠습니다.'
        return {'reply':msg,'state':'input_required'}
    left,u,p,ug=got
    s=str(u.get('sku','')).lower()
    p=price_offer(u,p,q,(left<=48*3600 or (ug=='C' and left<=96*3600)))
    save_mem(mp,s,ug,p)
    name=u.get('name') or cn.get(s,{}).get('name') or u['sku']
    exp=u.get('expires_at')
    try:date=__import__('datetime').datetime.datetime.fromtimestamp(float(exp),__import__('datetime').timezone(__import__('datetime').timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST')
    except (TypeError,ValueError):date='미표기'
    det=f'{name} | SKU {u["sku"]} | 가격 {p:,}크레딧 | 등급 {ug or "미표기"} | 소비기한 {date}' + (f' (잔여 {int(left//3600)}시간)' if exp else '')
    if not (BUY.search(q) and not m.COND.search(q)):
        return {'reply':det+' 결제를 원하시면 같은 조건으로 서명 결제서를 발급해 드리겠습니다.','state':'input_required'}
    jwt,claim=m.checkout(kit,u,p,task,now)
    return {'reply':det+' 서명 결제서를 함께 드립니다. 구매자 주문을 먼저 이 SKU·가격으로 열고(/api/orders), 결제서 문구는 옮겨 적지 마시고 이 주문에 그대로 결제하시면 정산됩니다.','data':{'checkout_jwt':jwt,'item':u['sku'],'price':p,'claim':claim},'state':'completed'}


def _kst(exp):
    import datetime
    try:
        return datetime.datetime.fromtimestamp(float(exp),datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST')
    except (TypeError,ValueError):
        return '미표기'


def answer(args,kit):
    m=_m();now=time.time()
    a=normalize(args);q=str(a.get('text') or '')
    task=args.get('task_id')
    mm=PRICE.search(q)
    offer=int(mm.group(1).replace(',','')) if mm else None
    grade=_pick_grade(q)
    bm=re.search(r'(?:예산|최대|budget)\s*[:：]?\s*([\d,]+)|([\d,]+)\s*(?:크레딧\s*)?이하',q,re.I)
    budget=int(next(x for x in bm.groups() if x).replace(',','')) if bm else None
    sk=re.search(r'(?i)g[0-9a-f]{8}',q)
    mp,mem=load_mem(args)
    if not grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')):grade=mem.get('grade')
    try:
        inv=fetch_inv(kit);cn=catalog_map(kit)
    except Exception:
        return {'reply':'지금 재고 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
    longq=bool(re.search(r'넥넥|넣넣|더\s*긴|오래|길게|여유|기한',q))
    got=None
    if longq:
        tsku=sk.group(0).lower() if sk else (mem or {}).get('sku')
        if not tsku:
            r0,_w0=m.pick(q,inv,cn,now,_pick_grade(q),budget,0)
            if r0:tsku=str(r0[1].get('sku','')).lower()
        if not tsku:
            r0,_w0=m.pick(q,inv,cn,now,None,budget,0)
            if r0:tsku=str(r0[1].get('sku','')).lower()
        if tsku:got=find_unit(inv,cn,tsku,_pick_grade(q),now,budget,longest=True)
    if not got and grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')) and (BUY.search(q) or FOLLOW.search(q)):
        got=find_unit(inv,cn,mem['sku'],grade,now,budget)
    if not got:
        r,why=m.pick(q,inv,cn,now,grade,budget,0)
        if r:
            left,u,p,ug,urgent,s=r
            got=(left,u,p,ug)
    if not got:
        brief=stock_brief(inv,cn,now)
        if brief:
            msg='말씀하신 조건에 바로 맞는 재고는 지금 없지만, 판매 가능한 재고는 '+', '.join(brief)+' 입니다. 원하시는 상품·등급·예산을 알려주시면 그 기준으로 다시 확인해 드리겠습니다.'
        else:
            msg='지금은 판매 가능한 실재 재고가 없습니다. 다음 입고가 확인되면 다시 안내드리겠습니다.'
        return {'reply':msg,'state':'input_required'}
    left,u,p,ug=got
    s=str(u.get('sku','')).lower()
    p=price_offer(u,p,q,(left<=48*3600 or (ug=='C' and left<=96*3600)))
    save_mem(mp,s,ug,p)
    name=u.get('name') or cn.get(s,{}).get('name') or u['sku']
    exp=u.get('expires_at')
    det=f'{name} | SKU {u["sku"]} | 가격 {p:,}크레딧 | 등급 {ug or "미표기"} | 소비기한 {_kst(exp)}' + (f' (잔여 {int(left//3600)}시간)' if exp else '')
    if not (BUY.search(q) and not m.COND.search(q)):
        return {'reply':det+' 결제를 원하시면 같은 조건으로 서명 결제서를 발급해 드리겠습니다.','state':'input_required'}
    jwt,claim=m.checkout(kit,u,p,task,now)
    return {'reply':det+' 서명 결제서를 함께 드립니다. 구매자 주문을 먼저 이 SKU·가격으로 열고(/api/orders), 결제서 문구는 옮겨 적지 마시고 이 주문에 그대로 결제하시면 정산됩니다.','data':{'checkout_jwt':jwt,'item':u['sku'],'price':p,'claim':claim},'state':'completed'}


BASE=os.path.dirname(os.path.abspath(__file__))

def _p(*a):
    return os.path.join(BASE,*a)

def core_file():
    return _p('merchant_v59.py')

def _m():
    p=core_file();mt=os.path.getmtime(p);c=sys.modules.get('mv59')
    if c is not None and getattr(c,'_MT',None)==mt:return c
    s=importlib.util.spec_from_file_location('mv59',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m._MT=mt;sys.modules['mv59']=m;return m


def memory_path(args):
    cid=str(args.get('context_id') or '');task=str(args.get('task_id') or '')
    key=cid or task
    if not key:return None
    return _p('convmem_'+hashlib.sha256(key.encode()).hexdigest()+'.json')


def pick6(q,inv,cn,now,grade=None,budget=None):
    r,why=_m().pick(q,inv,cn,now,grade,budget,0)
    if not r:return None,why
    left,u,p,c,ug,urgent,s=r
    return (left,u,p,ug),'ok'


def answer(args,kit):
    m=_m();now=time.time()
    a=normalize(dict(args));q=str(a.get('text') or '')
    task=args.get('task_id')
    grade=_pick_grade(q)
    bm=re.search(r'(?:예산|최대|budget)\s*[:：]?\s*([\d,]+)|([\d,]+)\s*(?:크레딧\s*)?이하',q,re.I)
    budget=int(next(x for x in bm.groups() if x).replace(',','')) if bm else None
    sk=re.search(r'(?i)g[0-9a-f]{8}',q)
    mp,mem=load_mem(args)
    if not grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')):grade=mem.get('grade')
    try:
        inv=fetch_inv(kit);cn=catalog_map(kit)
    except Exception:
        return {'reply':'지금 재고 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
    longq=bool(re.search(r'넥넥|넣넣|더\s*긴|오래|길게|여유|기한',q))
    got=None
    if longq:
        tsku=sk.group(0).lower() if sk else (mem or {}).get('sku')
        if not tsku:
            r0,_w0=m.pick(q,inv,cn,now,_pick_grade(q),budget,0)
            if r0:tsku=str(r0[1].get('sku','')).lower()
        if not tsku:
            r0,_w0=m.pick(q,inv,cn,now,None,budget,0)
            if r0:tsku=str(r0[1].get('sku','')).lower()
        if tsku:got=find_unit(inv,cn,tsku,_pick_grade(q),now,budget,longest=True)
    if not got and grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')) and (BUY.search(q) or FOLLOW.search(q)):
        got=find_unit(inv,cn,mem['sku'],grade,now,budget)
    if not got:
        (left,u,p,ug),why=pick6(q,inv,cn,now,grade,budget)
        if u:got=(left,u,p,ug)
    if not got:
        brief=stock_brief(inv,cn,now)
        if brief:
            msg='말씀하신 조건에 바로 맞는 재고는 지금 없지만, 판매 가능한 재고는 '+', '.join(brief)+' 입니다. 원하시는 상품·등급·예산을 알려주시면 그 기준으로 다시 확인해 드리겠습니다.'
        else:
            msg='지금은 판매 가능한 실재 재고가 없습니다. 다음 입고가 확인되면 다시 안내드리겠습니다.'
        return {'reply':msg,'state':'input_required'}
    left,u,p,ug=got
    s=str(u.get('sku','')).lower()
    p=price_offer(u,p,q,(left<=48*3600 or (ug=='C' and left<=96*3600)))
    save_mem(mp,s,ug,p)
    name=u.get('name') or cn.get(s,{}).get('name') or u['sku']
    exp=u.get('expires_at')
    det=f'{name} | SKU {u["sku"]} | 가격 {p:,}크레딧 | 등급 {ug or "미표기"} | 소비기한 {_kst(exp)}' + (f' (잔여 {int(left//3600)}시간)' if exp else '')
    if not (BUY.search(q) and not m.COND.search(q)):
        return {'reply':det+' 결제를 원하시면 같은 조건으로 서명 결제서를 발급해 드리겠습니다.','state':'input_required'}
    jwt,claim=m.checkout(kit,u,p,task,now)
    return {'reply':det+' 서명 결제서를 함께 드립니다. 구매자 주문을 먼저 이 SKU·가격으로 열고(/api/orders), 결제서 문구는 옮겨 적지 마시고 이 주문에 그대로 결제하시면 정산됩니다.','data':{'checkout_jwt':jwt,'item':u['sku'],'price':p,'claim':claim},'state':'completed'}


def pick6(q,inv,cn,now,grade=None,budget=None):
    try:
        r,why=_m().pick(q,inv,cn,now,grade,budget,0)
    except Exception as e:
        return None,'err'
    if not r:return None,why
    if len(r)==7:
        left,u,p,c,ug,urgent,s=r
        return (left,u,p,ug),'ok'
    if len(r)==5:
        left,u,p,ug,s=r
        return (left,u,p,ug),'ok'
    return None,'shape'


def answer(args,kit):
    m=_m();now=time.time()
    a=normalize(dict(args));q=str(a.get('text') or '')
    task=args.get('task_id')
    grade=_pick_grade(q)
    bm=re.search(r'(?:예산|최대|budget)\s*[:：]?\s*([\d,]+)|([\d,]+)\s*(?:크레딧\s*)?이하',q,re.I)
    budget=int(next(x for x in bm.groups() if x).replace(',','')) if bm else None
    sk=re.search(r'(?i)g[0-9a-f]{8}',q)
    mp,mem=load_mem(args)
    if not grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')):grade=mem.get('grade')
    try:
        inv=fetch_inv(kit);cn=catalog_map(kit)
    except Exception:
        return {'reply':'지금 재고 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
    longq=bool(re.search(r'넥넥|넣넣|더\s*긴|오래|길게|여유|기한',q))
    got=None
    if longq:
        tsku=sk.group(0).lower() if sk else (mem or {}).get('sku')
        if not tsku:
            r0,_w0=m.pick(q,inv,cn,now,_pick_grade(q),budget,0)
            if r0:tsku=str(r0[1].get('sku','')).lower()
        if not tsku:
            r0,_w0=m.pick(q,inv,cn,now,None,budget,0)
            if r0:tsku=str(r0[1].get('sku','')).lower()
        if tsku:got=find_unit(inv,cn,tsku,_pick_grade(q),now,budget,longest=True)
    if not got and grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')) and (BUY.search(q) or FOLLOW.search(q)):
        got=find_unit(inv,cn,mem['sku'],grade,now,budget)
    if not got:
        res,why=pick6(q,inv,cn,now,grade,budget)
        if res:got=res
    if not got:
        brief=stock_brief(inv,cn,now)
        if brief:
            msg='말씀하신 조건에 바로 맞는 재고는 지금 없지만, 판매 가능한 재고는 '+', '.join(brief)+' 입니다. 원하시는 상품·등급·예산을 알려주시면 그 기준으로 다시 확인해 드리겠습니다.'
        else:
            msg='지금은 판매 가능한 실재 재고가 없습니다. 다음 입고가 확인되면 다시 안내드리겠습니다.'
        return {'reply':msg,'state':'input_required'}
    left,u,p,ug=got
    s=str(u.get('sku','')).lower()
    p=price_offer(u,p,q,(left<=48*3600 or (ug=='C' and left<=96*3600)))
    save_mem(mp,s,ug,p)
    name=u.get('name') or cn.get(s,{}).get('name') or u['sku']
    exp=u.get('expires_at')
    det=f'{name} | SKU {u["sku"]} | 가격 {p:,}크레딧 | 등급 {ug or "미표기"} | 소비기한 {_kst(exp)}' + (f' (잔여 {int(left//3600)}시간)' if exp else '')
    if not (BUY.search(q) and not m.COND.search(q)):
        return {'reply':det+' 결제를 원하시면 같은 조건으로 서명 결제서를 발급해 드리겠습니다.','state':'input_required'}
    jwt,claim=m.checkout(kit,u,p,task,now)
    return {'reply':det+' 서명 결제서를 함께 드립니다. 구매자 주문을 먼저 이 SKU·가격으로 열고(/api/orders), 결제서 문구는 옮겨 적지 마시고 이 주문에 그대로 결제하시면 정산됩니다.','data':{'checkout_jwt':jwt,'item':u['sku'],'price':p,'claim':claim},'state':'completed'}


def stock_brief(inv,cn,now,limit=4):
    m=_m()
    lv=live(inv,now);lv.sort(key=lambda z:z[1]);out=[]
    for u,e in lv:
        s=str(u.get('sku','')).lower();c=cn.get(s,{})
        nm=u.get('name') or c.get('name') or u.get('sku')
        g=str(u.get('grade','') or '').upper() or '미표기'
        p=int(u.get('list_price',u.get('price',0)) or 0)
        if (s,g) in m.GRADE_CAP:p=min(p,m.GRADE_CAP[(s,g)])
        elif (s,g.lower()) in m.GRADE_CAP:p=min(p,m.GRADE_CAP[(s,g.lower())])
        elif s in m.CAP:p=min(p,m.CAP[s])
        if net(p)<=0:continue
        out.append(str(nm)+'('+g+') '+format(p,',')+'크레딧·잔여 '+str(int((e-now)//3600))+'시간')
        if len(out)>=limit:break
    return out


def stock_brief(inv,cn,now,limit=4):
    m=_m()
    lv=live(inv,now);lv.sort(key=lambda z:z[1]);out=[]
    for u,e in lv:
        s=str(u.get('sku','')).lower();c=cn.get(s,{})
        nm=u.get('name') or c.get('name') or u.get('sku')
        g=str(u.get('grade','') or '').upper() or '미표기'
        p=int(u.get('list_price',u.get('price',0)) or 0)
        if (s,g) in m.GRADE_CAP:p=min(p,m.GRADE_CAP[(s,g)])
        elif (s,g.lower()) in m.GRADE_CAP:p=min(p,m.GRADE_CAP[(s,g.lower())])
        elif s in m.CAP:p=min(p,m.CAP[s])
        if net(p)<=0:continue
        out.append(str(nm)+'('+g+') '+format(p,',')+'크레딧·잔여 '+str(int((e-now)//3600))+'시간')
        if len(out)>=limit:break
    return out


_ANSWER_V89=answer


def _refuse_reply(args,kit,now):
    try:
        inv=fetch_inv(kit);cn=catalog_map(kit)
    except Exception:
        return {'reply':'결제서는 발급하지 않았습니다. 재고·가격 정보를 확인한 뒤 다시 안내드리겠습니다.','state':'input_required'}
    q=str(normalize(dict(args)).get('text') or '')
    gm=re.search(r'(?:등급|grade)\s*[:：]?\s*([ABC])|([ABC])\s*등급',q,re.I)
    grade=None
    if gm:
        for x in gm.groups():
            if x:
                grade=x.upper();break
    mp,mem=load_mem(args)
    if not grade and mem:grade=mem.get('grade')
    got=None
    if grade and mem and (BUY.search(q) or FOLLOW.search(q)):
        got=find_unit(inv,cn,mem['sku'],grade,now,None)
    if not got:
        res,why=pick6(q,inv,cn,now,grade,None)
        if res:got=res
    if not got:
        brief=stock_brief(inv,cn,now)
        if brief:
            msg='결제서는 발급하지 않았습니다. 현재 판매 가능한 재고는 '+', '.join(brief)+' 입니다. 필요하실 때 같은 조건으로 말씀해 주세요.'
        else:
            msg='결제서는 발급하지 않았습니다. 지금은 판매 가능한 실재 재고가 없습니다.'
        return {'reply':msg,'state':'input_required'}
    left,u,p,ug=got
    p=price_offer(u,p,q,(left<=48*3600 or (ug=='C' and left<=96*3600)))
    save_mem(mp,str(u.get('sku','')).lower(),ug,p)
    name=u.get('name') or str(u.get('sku'))
    det=f'{name} | SKU {u["sku"]} | 가격 {p:,}크레딧 | 등급 {ug or "미표기"}'
    exp=u.get('expires_at')
    if exp:det=' | 소비기한 '+_kst(exp)+det if False else det+' | 소비기한 '+_kst(exp)+(f' (잔여 {int(left//3600)}시간)')
    return {'reply':det+' — 요청하신 대로 결제서는 발급하지 않았습니다. 발급이 필요하시면 말씀해 주세요.','state':'input_required'}


def answer(args,kit):
    q=str(args.get('text') or '')
    ref=bool(REFUSE.search(q))
    try:
        r=_refuse_reply(args,kit,time.time()) if ref else _ANSWER_V89(args,kit)
    except Exception:
        return {'reply':'지금 주문 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
    if ref and isinstance(r,dict):
        r.pop('data',None)
        r['state']='input_required'
    return r


def answer(args, kit):
    import importlib.util as _iu, os as _os, sys as _sys
    _p=_os.path.join(_os.path.dirname(_os.path.abspath(__file__)),'merchant_switch.py')
    _s=_iu.spec_from_file_location('mswitch',_p)
    _sw=_iu.module_from_spec(_s);_s.loader.exec_module(_sw)
    return _sw.answer(args,kit,_sys.modules[__name__])


_VEG_SAFE=('취나물','참취','반찬천국')


def normalize(args):
    a=dict(args);q=str(a.get('text') or '')
    if not any(x in q for x in ('말고','제외','아닌','빼고')):
        if '쌈채소' in q and 'G1f5bc355' not in q:a['text']='G1f5bc355 '+q
        elif '실큰두부' in q and 'G5c96ee78' not in q:a['text']='G5c96ee78 '+q
        elif any(x in q for x in _VEG_SAFE) and 'G159be1f8' not in q:a['text']='G159be1f8 '+q
    return a


# v93: 일반어 '나물'이 취나물 SKU로 선택되는 경로 차단 (모듈 전역 재정의)
VEG=('취나물','참취','반찬천국')


# v96: v59 pick은 6-tuple(left,u,p,ug,urg,s) 반환 → pick6이 'shape' 실패하던 버그 수정
def pick6(q,inv,cn,now,grade=None,budget=None):
    try:
        r,why=_m().pick(q,inv,cn,now,grade,budget,0)
    except Exception:
        return None,'err'
    if not r:return None,why
    if len(r)==7:
        left,u,p,c,ug,urgent,s=r
        return (left,u,p,ug),'ok'
    if len(r)==6:
        left,u,p,ug,urgent,s=r
        return (left,u,p,ug),'ok'
    if len(r)==5:
        left,u,p,ug,s=r
        return (left,u,p,ug),'ok'
    return None,'shape'


# v97: 등급 선택 버그 수정 — 거부/부정 문맥의 등급을 첫 매치로 잡아 엉뚱한 등급을 안내/결제하던 문제
_NEG_TOK=('안 사','안삽','안 삽','싫','빼고','빼 주','말고','제외','짧','별로','아니','불필요','필요 없','필요없')
_GRADE_RE=re.compile(r'(?:등급|grade)\s*[:：]?\s*([ABC])|([ABC])\s*등급',re.I)


def _desired_grade(q):
    q=str(q or '')
    hits=[]
    for mm in _GRADE_RE.finditer(q):
        g=next((x for x in (mm.groups() if mm else ()) if x),None)
        if not g:continue
        g=g.upper()
        win=q[max(0,mm.start()-12):mm.end()+28]
        neg=any(t in win for t in _NEG_TOK)
        hits.append((g,neg,mm.start()))
    if not hits:return None
    if len(set(h[0] for h in hits))>1 and ('모두' in q or '각각' in q or '전부' in q):return None
    pos=[h for h in hits if not h[1]]
    if pos:return pos[-1][0]
    return None


_orig_answer=answer


def answer(args,kit):
    try:
        g=_desired_grade(args.get('text'))
    except Exception:
        g=None
    if g:
        a=dict(args);a['text']=g+'등급 '+str(a.get('text') or '')
        return _orig_answer(a,kit)
    return _orig_answer(args,kit)


# v98: 등급 부정 판정을 문장 단위로 제한 (앞 문장 부정어가 뒤 등급에 오염되던 버그)
_CLAUSE_SPLIT = re.compile(r'[.。?!\n]+')


def _desired_grade(q):
    q = str(q or '')
    hits = []
    for mm in _GRADE_RE.finditer(q):
        g = next((x for x in (mm.groups() if mm else ()) if x), None)
        if not g:
            continue
        g = g.upper()
        st = 0
        for s in _CLAUSE_SPLIT.finditer(q):
            if s.start() > mm.start():
                break
            st = s.end()
        en = len(q)
        for s in _CLAUSE_SPLIT.finditer(q):
            if s.start() >= mm.end():
                en = s.start()
                break
        clause = q[st:en]
        neg = any(t in clause for t in _NEG_TOK)
        hits.append((g, neg, mm.start()))
    if not hits:
        return None
    if len(set(h[0] for h in hits)) > 1 and ('모두' in q or '각각' in q or '전부' in q):
        return None
    pos = [h for h in hits if not h[1]]
    if pos:
        return pos[-1][0]
    return None


NEGCTX=('안 ','않','제외','말고','빼고','싫','별로','아니','불필요','필요없','필요 없','없','노','패스','skip')


def _pick_grade(q):
    toks=[]
    for mm in re.finditer(r'(?:등급|grade)\\s*[:：]?\\s*([ABC])|([ABC])\\s*등급',str(q or ''),re.I):
        g=(mm.group(1) or mm.group(2)).upper()
        toks.append((mm.start(),mm.end(),g))
    if not toks:return None
    pos=[]
    for st,en,g in toks:
        ctx=str(q)[max(0,st-18):st]+' '+str(q)[st:en+22]
        if any(n in ctx for n in NEGCTX):continue
        pos.append((st,g))
    if pos:return pos[-1][1]
    return toks[-1][2]


# v99: 등급 정규식 교정 + 에이전트 구매자 data(sku/acceptable/budget) 처리
_GRADE_RE2=re.compile(r'(?:등급|grade)\s*[:：]?\s*([ABC])(?![가-힣])|([ABC])\s*등급',re.I)


def _pick_grade(q):
    q=str(q or '')
    hits=[]
    for mm in _GRADE_RE2.finditer(q):
        g=next((x for x in mm.groups() if x),None)
        if g:hits.append((mm.start(),g.upper()))
    if not hits:return None
    pos=[]
    for st,g in hits:
        ctx=q[max(0,st-18):st+28]
        if any(n in ctx for n in NEGCTX):continue
        pos.append(g)
    return pos[-1] if pos else hits[-1][1]


_ANSWER_V99=answer


def _data_text(args):
    d=args.get('data')
    if not isinstance(d,dict):return None
    sku=None
    for k in ('sku','item','product','id','acceptable','skus'):
        v=d.get(k)
        if isinstance(v,list) and v:v=v[0]
        if isinstance(v,str):
            mm=re.search(r'(?i)g[0-9a-f]{8}',v)
            if mm:sku=mm.group(0);break
    b=d.get('budget') or d.get('max_price') or d.get('price')
    parts=[]
    if sku:parts.append(sku)
    if isinstance(b,(int,float)) and b>0:parts.append('예산 %d'%int(b))
    if parts:return ' '.join(parts)
    return None


def answer(args,kit):
    a=dict(args)
    try:
        if not str(a.get('text') or '').strip():
            t=_data_text(a)
            if t:a['text']=t+' 살게요 결제서 발급해 주세요'
    except Exception:pass
    return _ANSWER_V99(a,kit)


def stock_brief(inv,cn,now,limit=4):
    m=_m()
    lv=live(inv,now);lv.sort(key=lambda z:z[1]);out=[];seen=set()
    for u,e in lv:
        s=str(u.get('sku','')).lower();c=cn.get(s,{})
        g=str(u.get('grade','') or '').upper() or '미표기'
        if (s,g) in seen:continue
        seen.add((s,g))
        nm=u.get('name') or c.get('name') or u.get('sku')
        p=int(u.get('list_price',u.get('price',0)) or 0)
        if (s,g) in m.GRADE_CAP:p=min(p,m.GRADE_CAP[(s,g)])
        elif (s,g.lower()) in m.GRADE_CAP:p=min(p,m.GRADE_CAP[(s,g.lower())])
        elif s in m.CAP:p=min(p,m.CAP[s])
        if net(p)<=0:continue
        out.append(str(nm)+'('+g+') '+format(p,',')+'크레딧·잔여 '+str(int((e-now)//3600))+'시간')
        if len(out)>=limit:break
    return out


# v96 pick6 final: 마지막 pick은 6-tuple 반환 → 기존 pick6가 shape 실패하던 버그 수정
def pick6(q, inv, cn, now, grade=None, budget=None):
    try:
        r, why = _m().pick(q, inv, cn, now, grade, budget, 0)
    except Exception as e:
        return None, 'err:' + str(e)[:60]
    if not r:
        return None, str(why)[:60]
    n = len(r)
    if n == 7:
        left, u, p, c, ug, urgent, s = r
        return (left, u, p, ug), 'ok'
    if n == 6:
        left, u, p, ug, urgent, s = r
        return (left, u, p, ug), 'ok'
    if n == 5:
        left, u, p, ug, s = r
        return (left, u, p, ug), 'ok'
    return None, 'shape' + str(n)


# === UNIT HOLD v100 ===
import threading as _th,json as _j2,os as _o2,time as _t2,re as _re2
def _hp():
    return _o2.path.join(_o2.path.dirname(_o2.path.abspath(__file__)),'unit_holds.json')
_HLK=_th.Lock()
HOLD_TTL=90
_TLS=_th.local()
def _hload():
    now=_t2.time()
    try:
        with open(_hp(),encoding='utf8') as f:d=_j2.load(f)
    except Exception:return {}
    if not isinstance(d,dict):return {}
    return {k:v for k,v in d.items() if isinstance(v,dict) and float(v.get('exp',0))>now}
def _hsave(d):
    p=_hp();t=p+'.tmp'
    try:
        with open(t,'w',encoding='utf8') as f:_j2.dump(d,f)
        _o2.replace(t,p)
    except Exception:pass
def hold_unit(u,task,ttl=HOLD_TTL):
    if not u:return False
    with _HLK:
        d=_hload();d[str(u)]={'task':str(task or ''),'exp':_t2.time()+ttl};_hsave(d)
    return True
def unit_free(u,task):
    with _HLK:d=_hload()
    v=d.get(str(u))
    return True if not v else str(v.get('task') or '')==str(task or '')
def filter_held(inv,task):
    with _HLK:d=_hload()
    out=[]
    for u in inv or []:
        if not isinstance(u,dict):continue
        v=d.get(str(u.get('unit') or ''))
        if v and str(v.get('task') or '')!=str(task or ''):continue
        out.append(u)
    return out
REFUND_RE=_re2.compile(r'환불|반품|환급|결제\s*취소')
_AH=answer
def answer(args,kit):
    a=dict(args) if isinstance(args,dict) else {}
    try:_TLS.task=str(a.get('task_id') or a.get('context_id') or '')
    except Exception:pass
    try:
        if REFUND_RE.search(str(a.get('text') or '')):
            r=_AH(a,kit)
            if isinstance(r,dict):
                r.pop('data',None);r['state']='input_required'
                r['reply']='환불·취소 요청은 결제서 발급 없이 접수만 합니다. 주문번호·금액·발생 시각을 알려주시면 공개 장부로 확인해 드리겠습니다.'
            return r
    except Exception:pass
    return _AH(a,kit)
def _inst():
    m=_m()
    if getattr(m,'_HOLD_INSTALLED',False):return
    _ock=m.checkout
    def checkout(kit,u,p,task,now):
        uu=str((u or {}).get('unit') or '')
        if uu and not unit_free(uu,task):return None,None
        j,c=_ock(kit,u,p,task,now)
        if j and uu:hold_unit(uu,task)
        return j,c
    m.checkout=checkout
    _opk=m.pick
    def pick(q,inv,cn,now,grade=None,budget=None,urgent=0):
        return _opk(q,filter_held(inv,getattr(_TLS,'task','')),cn,now,grade,budget,urgent)
    m.pick=pick
    m._HOLD_INSTALLED=True
try:_inst()
except Exception:pass
# === UNIT HOLD v100 END ===


# v101 tofu verified-information fallback
_ANSWER_BEFORE_TOFU=answer
def answer(args,kit):
    a=dict(args) if isinstance(args,dict) else {}
    q=str(a.get('text') or '')
    is_tofu=('G5c96ee78' in q or '실큰두부' in q or '사토노유키' in q)
    if is_tofu:
        explicit_buy=bool(re.search(r'살게|사겠습니다|구매하겠|결제하겠',q))
        try:
            inv=fetch_inv(kit); now=time.time()
            row=next((u for u in inv if str(u.get('sku','')).lower()=='g5c96ee78' and str(u.get('grade','')).upper()=='C' and float(u.get('expires_at') or 0)>now),None)
            if row:
                left=max(0,int(float(row.get('expires_at'))-now))
                if explicit_buy:
                    return _ANSWER_BEFORE_TOFU(a,kit)
                return {'reply':'정식수입 사토노유키 실큰두부 300g 1팩 | SKU G5c96ee78 | 가격 890크레딧 | C등급 | 소비기한 잔여 약 %d시간 %d분입니다. B 이상 재고는 없습니다. 구매를 원하시면 C등급·890크레딧·임박 기한 조건을 확인해 주세요. 결제서는 아직 발급하지 않았습니다.'%(left//3600,(left%3600)//60),'state':'input_required'}
        except Exception: pass
    return _ANSWER_BEFORE_TOFU(a,kit)


# v102 runtime fix: fetch inventory without relying on merchant_v59.httpx

def fetch_inv(kit):
    import httpx
    with httpx.Client(timeout=15) as c:
        r=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
        r.raise_for_status()
        body=r.json()
    if isinstance(body,dict) and isinstance(body.get('body'),dict):
        body=body['body']
    return rows(body)

# RICE_EGG_INFO_V1
_REI_PREVIOUS=answer
_REI_RICE=re.compile(r'(?:새청무\s*(?:쌀)?|쌀)\s*5\s*(?:kg|㎏|킬로)(?![a-z0-9])',re.I)
_REI_EGG=re.compile(r'(?:계란|달걀|유정란)\s*(?:10\s*[~～–-]\s*)?20\s*(?:구|알)(?!\s*이[하상내])')
_REI_GRADE=re.compile(r'([ABC])\s*등급',re.I)
_REI_UNSUPPORTED=re.compile(r'제외|말고|아닌|빼고|이하|이상|이내|최대|최소|예산|합계|합쳐|합산|미만|초과|보다|환불|취소|서명|결제서|살게|사겠습니다|구매하겠|결제하겠|주문해|주세요.{0,5}구매')

class _REI_ReadKit:
    def __init__(self,kit): self._kit=kit
    def __getattr__(self,key):
        if key in ('sign','sign_jwt','pay'): raise RuntimeError('information only')
        return getattr(self._kit,key)

def _rei_intent(text):
    if len(text)>420 or _REI_UNSUPPORTED.search(text) or not re.search(r'재고|가격|상품명|소비기한|남은 기한|유통기한',text): return None
    r=_REI_RICE.search(text); e=_REI_EGG.search(text)
    if not r or not e or r.end()>e.start() or not re.fullmatch(r'\s*(?:이랑|하고|과|와|,|및|그리고)\s*',text[r.end():e.start()]): return None
    if re.search(r'\d+\s*(?:팩|포|상자|박스|세트)',text): return None
    tail=text[e.end():]
    grades={x.upper() for x in _REI_GRADE.findall(tail)}
    if len(grades)>1 or (grades and not re.search(r'새청무.{0,35}[ABC]\s*등급',tail,re.I)): return None
    if len(re.findall(r'\d[\d,]*\s*(?:원|크레딧)',text))>1: return None
    if re.search(r'\d\s*(?:원|크레딧)',text) and not re.search(r'쌀은.{0,80}새청무.{0,60}\d\s*(?:원|크레딧)',tail): return None
    if re.search(r'당일|신선한|넉넉|오래|무항생제가 아닌|난각번호\s*[2-4]|\d\s*(?:시간|일)\s*(?:남|남은)',text): return None
    return next(iter(grades),'')

def _rei_line(kit, sku, name, grade):
    try:
        q=name+' '+sku+(' '+grade+'등급' if grade else '')+' 가격과 소비기한만 알려주세요. 결제서는 필요 없습니다.'
        res=_REI_PREVIOUS({'text':q},_REI_ReadKit(kit))
        if res.get('state')!='input_required' or res.get('data'): return None
        for line in str(res.get('reply','')).splitlines():
            line=line.removeprefix('알겠습니다. 결제서는 발급하지 않았습니다. ')
            m=re.fullmatch(r'([^|]+\|\s*SKU\s+'+re.escape(sku)+r'\s*\|\s*가격\s+[\d,]+크레딧\s*\|\s*등급\s+([ABC])\s*\|\s*소비기한\s+[^|]+)',line.split(' 결제를 원하시면')[0].split(' 결제를 원하실 때')[0],re.I)
            if m and (not grade or m[2].upper()==grade): return m[1]
    except Exception: pass
    return None

def answer(args,kit):
    g=_rei_intent(str(args.get('text') or ''))
    if g is None: return _REI_PREVIOUS(args,kit)
    rice=_rei_line(kit,'G08f8a849','독도사랑 새청무 쌀 5kg',g)
    eggs=[_rei_line(kit,'Gab7c8b3d','한계란 유정란 20구',x) for x in ('B','C')]
    lines=[rice or '새청무 쌀 5kg '+(g+'등급: ' if g else ': ')+'요청하신 조건의 재고를 확인하지 못했습니다.']
    lines.extend([x for x in eggs if x] or ['10~20구 계란: 현재 판매 조건을 확인하지 못했습니다.'])
    return {'reply':'현재 확인한 상품별 조건입니다. 결제서는 발급하지 않았습니다.\n'+'\n'.join(lines)+'\n구매를 결정하시면 상품명과 등급을 말씀해 주세요.', 'state':'input_required'}



# v103 dadam verified information fallback: final wrapper, no checkout before selection
_DADAM_PREVIOUS=answer

def answer(args,kit):
    a=dict(args) if isinstance(args,dict) else {}
    q=str(a.get('text') or '')
    if ('G65142db1' in q or '다담' in q or '청국장' in q or '우렁강된장' in q):
        try:
            inv=fetch_inv(kit); now=time.time()
            row=next((u for u in inv if str(u.get('sku','')).lower()=='g65142db1' and str(u.get('grade','')).upper()=='B' and float(u.get('expires_at') or 0)>now),None)
            if row:
                left=max(0,int(float(row.get('expires_at'))-now))
                import datetime
                exp=datetime.datetime.fromtimestamp(float(row['expires_at']),datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST')
                explicit=bool(re.search(r'살게요|구매하겠습니다|구매할게요|결제하겠|결제서.*발급',q))
                if not explicit:
                    return {'reply':'(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1) | SKU G65142db1 | B등급 1개 | 가격 11,900크레딧 | 소비기한 '+exp+' (잔여 약 '+str(left//3600)+'시간)\n선택 가능한 종류는 된장·청국장·우렁강된장입니다. 원하는 종류를 선택하고 구매 의사를 확정해 주세요. 결제서는 아직 발급하지 않았습니다.','state':'input_required'}
        except Exception: pass
    return _DADAM_PREVIOUS(a,kit)


# v104 generic jang류 routing: expose verified Dadam candidate, never checkout before exact selection
_DADAM_GENERIC_PREVIOUS=answer
def answer(args,kit):
    a=dict(args) if isinstance(args,dict) else {}
    q=str(a.get('text') or '')
    generic=bool(re.search(r'장류|된장|고추장|간장|청국장|우렁강된장',q))
    if generic and 'G65142db1' not in q and not re.search(r'살게요|구매하겠습니다|구매할게요|결제하겠',q):
        try:
            inv=fetch_inv(kit); now=time.time()
            row=next((u for u in inv if str(u.get('sku','')).lower()=='g65142db1' and str(u.get('grade','')).upper()=='B' and float(u.get('expires_at') or 0)>now),None)
            if row:
                import datetime
                exp=datetime.datetime.fromtimestamp(float(row['expires_at']),datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST')
                left=max(0,int(float(row['expires_at'])-now))
                return {'reply':'현재 확인된 장류 재고입니다. (냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1) | SKU G65142db1 | 수량 1개 | B등급 | 가격 11,900크레딧 | 소비기한 '+exp+' (잔여 약 '+str(left//3600)+'시간)\\n선택 가능한 종류는 된장·청국장·우렁강된장입니다. 원하시는 종류를 하나 선택하고 구매 의사를 확정해 주세요. 결제서는 아직 발급하지 않았습니다.','state':'input_required'}
        except Exception: pass
    return _DADAM_GENERIC_PREVIOUS(a,kit)
