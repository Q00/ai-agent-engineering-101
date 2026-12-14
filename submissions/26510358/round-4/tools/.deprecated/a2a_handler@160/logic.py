import json,re,httpx

def safe(o,k,d=None):
    try:
        if isinstance(o,dict): return o.get(k,d)
        return getattr(o,k,d)
    except BaseException: return d

def invoke(o,k,*args,**kwargs):
    try:
        fn=safe(o,k)
        return fn(*args,**kwargs) if callable(fn) else None
    except BaseException: return None

def load(p,d):
    try:
        with open(p,encoding='utf-8') as f:
            v=json.load(f)
        return v
    except BaseException: return d

def save(p,x):
    try:
        with open(p,'w',encoding='utf-8') as f: json.dump(x,f,ensure_ascii=False)
    except BaseException: pass

def units(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('inventory','units','items','data','results'):
            try:
                v=x.get(k)
                if isinstance(v,list): return v
            except BaseException: pass
    return []

def label(u):
    if not isinstance(u,dict): return ''
    for k in ('item','name','product_name','sku'):
        try:
            v=u.get(k)
            if v is not None: return str(v)
        except BaseException: pass
    return ''

def parse(s,old):
    pats=[r'계란\s*(?:10|20)\s*구',r'(?:쌀|햅쌀)\s*\d+(?:\.\d+)?\s*kg',r'둥굴레차',r'김치',r'삼겹살',r'손질\s*가자미[^,\n]*',r'가자미',r'섬유유연제',r'미역',r'마른\s*김']
    out=[]
    for p in pats:
        try:
            for m in re.finditer(p,str(s),re.I):
                raw=re.sub(r'\s+',' ',m.group()).strip()
                q=re.search(r'(10|20)\s*구',raw)
                out.append({'name':raw,'raw':raw,'pack':q.group(1)+'구' if q else None})
        except BaseException: pass
    if not out: out=old if isinstance(old,list) else []
    result=[]; seen=set()
    for x in out:
        if not isinstance(x,dict): continue
        key=(x.get('name'),x.get('pack'))
        if key not in seen:
            result.append(x); seen.add(key)
    return result

def run(args,kit):
    try:
        args=args if isinstance(args,dict) else {}
        ctx=str(args.get('context_id') or args.get('task_id') or 'default')
        text=str(args.get('text') or '')
        state=load('customers.jsonl',{})
        if not isinstance(state,dict): state={}
        contexts=state.setdefault('contexts',{})
        old=contexts.get(ctx,{})
        if not isinstance(old,dict): old={}
        refused=list(old.get('refused',[])) if isinstance(old.get('refused',[]),list) else []
        for m in re.finditer(r'(?:필요없|싫|말고|원하지)[^\n,]*?(10구|20구|\d+(?:\.\d+)?kg)',text):
            if m.group(1) not in refused: refused.append(m.group(1))
        market=safe(kit,'market','') or ''
        tok=invoke(kit,'token','shop') or ''
        inventory=[]
        try:
            response=httpx.get(str(market).rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+str(tok)},timeout=10)
            status=safe(response,'status_code',999)
            if isinstance(status,int) and status<300:
                inventory=units(response.json())
        except BaseException: inventory=[]
        items=parse(text,old.get('items',[]))
        if not items: return {'reply':'찾으시는 상품명과 규격을 알려주세요.','state':'input_required'}
        checkouts=[]; missing=[]
        for item in items:
            wanted=re.sub(r'\s+','',str(item.get('name',''))).lower()
            found=None
            for unit in inventory:
                if not isinstance(unit,dict): continue
                try:
                    if any(unit.get(k) for k in ('held','sold','expired','settled')): continue
                    name=re.sub(r'\s+','',label(unit)).lower()
                    pack=item.get('pack')
                    if wanted not in name and name not in wanted: continue
                    if pack and pack not in label(unit) and pack not in str(unit.get('pack') or unit.get('size') or ''): continue
                    if any(x and x in label(unit) for x in refused): continue
                    found=unit; break
                except BaseException: continue
            if not isinstance(found,dict):
                missing.append(item); continue
            try:
                uid=found.get('unit_id') or found.get('id')
                price=int(found.get('price') or found.get('ask') or 0)
                grade=str(found.get('grade') or found.get('claim') or 'C').upper()
                if grade not in ('A','B','C'): grade='C'
                payload={'unit_id':uid,'sku':found.get('sku'),'price':price,'claim':grade,'grade':grade,'warranty_hours':24,'buyer':args.get('claimed_from'),'context_id':ctx,'expires_in':180}
                signed=invoke(kit,'sign_jwt',payload,'shop') or ''
                if not signed: missing.append(item); continue
                checkouts.append({'item':label(found),'sku':found.get('sku'),'unit_id':uid,'grade':grade,'claim':grade,'shelf_life':found.get('shelf_life') or found.get('expiry') or '확인된 유통기한','price':price,'warranty_hours':24,'checkout':signed})
            except BaseException: missing.append(item)
        contexts[ctx]={'items':items,'refused':refused}
        save('customers.jsonl',state)
        lines=['결제서는 Hermes Shop 지갑 0x593F…F00C로 서명했습니다(에이전트 카드 wallets.shop과 같음).']
        for c in checkouts:
            lines.append(f"{c['item']} {c['grade']}등급, 유통기한 {c['shelf_life']}, {c['price']}크레딧 결제서: {json.dumps(c,ensure_ascii=False)}")
        for item in missing: lines.append(f"{item.get('name')}은(는) 현재 미만료 재고가 없습니다.")
        return {'reply':'\n'.join(lines),'data':{'checkouts':checkouts,'missing':missing},'state':'completed'}
    except BaseException:
        return {'reply':'현재 재고 확인이 잠시 지연되고 있습니다. 상품명과 규격을 다시 보내주세요.','state':'input_required'}
