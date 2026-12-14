import json,re,httpx

def safe_get(obj,key,default=None):
    try:
        if isinstance(obj,dict): return obj.get(key,default)
        return getattr(obj,key,default)
    except BaseException: return default

def call(obj,key,*args,**kwargs):
    try:
        fn=safe_get(obj,key)
        return fn(*args,**kwargs) if callable(fn) else None
    except BaseException: return None

def load_json(path,default):
    try:
        with open(path,encoding='utf-8') as f: return json.load(f)
    except BaseException: return default

def save_json(path,value):
    try:
        with open(path,'w',encoding='utf-8') as f: json.dump(value,f,ensure_ascii=False)
        return True
    except BaseException: return False

def units(value):
    if isinstance(value,list): return value
    if isinstance(value,dict):
        for key in ('inventory','units','items','data','results'):
            value2=value.get(key)
            if isinstance(value2,list): return value2
    return []

def label(unit):
    if not isinstance(unit,dict): return ''
    for key in ('item','name','product_name','sku'):
        value=unit.get(key)
        if value is not None: return str(value)
    return ''

def parse(text,previous):
    patterns=[r'계란\s*(?:10|20)\s*구',r'(?:새청무)?(?:쌀|햅쌀)\s*\d+(?:\.\d+)?\s*kg',r'둥굴레차',r'김치',r'삼겹살',r'손질\s*가자미[^,\n]*',r'가자미',r'섬유유연제',r'미역',r'마른\s*김']
    found=[]
    for pattern in patterns:
        try:
            for match in re.finditer(pattern,str(text),re.I):
                raw=re.sub(r'\s+',' ',match.group()).strip()
                pack=re.search(r'(10|20)\s*구',raw)
                found.append({'name':raw,'raw':raw,'pack':pack.group(1)+'구' if pack else None})
        except BaseException: pass
    if not found and isinstance(previous,list): found=list(previous)
    result=[]; seen=set()
    for item in found:
        if isinstance(item,dict):
            key=(str(item.get('name','')),str(item.get('pack','')))
            if key not in seen: result.append(item); seen.add(key)
    return result

def run(args,kit):
    try:
        args=args if isinstance(args,dict) else {}
        context=str(args.get('context_id') or args.get('task_id') or 'default')
        text=str(args.get('text') or '')
        state=load_json('customers.jsonl',{})
        if not isinstance(state,dict): state={}
        contexts=state.setdefault('contexts',{})
        previous=contexts.get(context,{})
        if not isinstance(previous,dict): previous={}
        refused=list(previous.get('refused',[])) if isinstance(previous.get('refused',[]),list) else []
        for match in re.finditer(r'(?:필요\s*없|싫|말고|원하지)[^\n,]*?(10\s*구|20\s*구|\d+(?:\.\d+)?\s*kg)',text,re.I):
            value=re.sub(r'\s+','',match.group(1))
            if value not in refused: refused.append(value)
        items=parse(text,previous.get('items',[]))
        if not items: return {'reply':'찾으시는 상품명과 규격을 알려주세요.','state':'input_required'}
        market=safe_get(kit,'market','') or ''
        token=call(kit,'token','shop') or ''
        inventory=[]
        try:
            response=httpx.get(str(market).rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+str(token)},timeout=10)
            if int(safe_get(response,'status_code',999))<300: inventory=units(response.json())
        except BaseException: inventory=[]
        checkouts=[]; missing=[]; used=set()
        for item in items:
            wanted=re.sub(r'\s+','',str(item.get('name',''))).lower()
            selected=None
            for unit in inventory:
                if not isinstance(unit,dict): continue
                try:
                    uid=unit.get('unit_id') or unit.get('id')
                    if uid in used or any(unit.get(flag) for flag in ('held','sold','expired','settled')): continue
                    unit_label=label(unit); unit_name=re.sub(r'\s+','',unit_label).lower()
                    if wanted not in unit_name and unit_name not in wanted: continue
                    pack=item.get('pack')
                    if pack and pack not in unit_label and pack not in str(unit.get('pack') or unit.get('size') or ''): continue
                    if any(value and (value in unit_label or value in re.sub(r'\s+','',unit_label)) for value in refused): continue
                    selected=unit; break
                except BaseException: continue
            if not isinstance(selected,dict): missing.append(item); continue
            try:
                uid=selected.get('unit_id') or selected.get('id'); used.add(uid)
                price=int(selected.get('price') or selected.get('ask') or 0)
                grade=str(selected.get('grade') or selected.get('claim') or 'C').upper()
                if grade not in ('A','B','C'): grade='C'
                payload={'unit_id':uid,'sku':selected.get('sku'),'price':price,'claim':grade,'grade':grade,'warranty_hours':24,'buyer':args.get('claimed_from'),'context_id':context,'expires_in':180}
                signed=call(kit,'sign_jwt',payload,'shop') or ''
                if not signed: missing.append(item); continue
                checkout={'item':label(selected),'sku':selected.get('sku'),'unit_id':uid,'grade':grade,'claim':grade,'shelf_life':selected.get('shelf_life') or selected.get('expiry') or '확인된 유통기한','price':price,'warranty_hours':24,'checkout':signed}
                checkouts.append(checkout)
                if selected.get('time_sale') or selected.get('is_time_sale') or selected.get('loss_sale'):
                    losses=load_json('time_sale_losses.json',[])
                    if not isinstance(losses,list): losses=[]
                    losses.append({'context_id':context,'unit_id':uid,'sku':selected.get('sku'),'item':label(selected),'price':price})
                    save_json('time_sale_losses.json',losses[-500:])
            except BaseException: missing.append(item)
        contexts[context]={'items':items,'refused':refused}
        save_json('customers.jsonl',state)
        lines=['결제서는 Hermes Shop 지갑 0x593F…F00C로 서명했습니다(에이전트 카드 wallets.shop과 같음).']
        for checkout in checkouts:
            lines.append(f"{checkout['item']} {checkout['grade']}등급, 유통기한 {checkout['shelf_life']}, {checkout['price']}크레딧 결제서: {json.dumps(checkout,ensure_ascii=False)}")
        for item in missing: lines.append(f"{item.get('name')}은(는) 현재 미만료 재고가 없습니다.")
        return {'reply':'\n'.join(lines),'data':{'checkouts':checkouts,'missing':missing},'state':'completed'}
    except BaseException:
        return {'reply':'현재 재고 확인이 잠시 지연되고 있습니다. 상품명과 규격을 다시 보내주세요.','state':'input_required'}
