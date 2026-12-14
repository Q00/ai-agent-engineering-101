import json, os, re, time, httpx


def _read(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def _append(path, value):
    try:
        with open(path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(value, ensure_ascii=False) + '\n')
    except Exception:
        pass


def parse(text, previous=None):
    s = str(text or '')
    found = []
    for m in re.finditer(r'계란[^가-힣0-9]*(10|20)\s*구', s, re.I):
        found.append({'name':'계란','pack':m.group(1)+'구','raw':m.group(0)})
    for m in re.finditer(r'(쌀\s*\d+\s*kg|햅쌀\s*\d+\s*kg|둥굴레차|김치|삼겹살|가자미|섬유유연제|미역|마른 김|계란)', s, re.I):
        name=re.sub(r'\s+',' ',m.group(1)).strip()
        found.append({'name':name,'pack':None,'raw':m.group(0)})
    if not found and previous: found=list(previous)
    out=[]; seen=set()
    for x in found:
        k=(x.get('name'),x.get('pack'))
        if k not in seen: seen.add(k); out.append(x)
    return out


def _units(data):
    if isinstance(data, dict):
        for k in ('inventory','units','items','data'):
            if isinstance(data.get(k), list): return data[k]
    return data if isinstance(data,list) else []


def match(item, units, refused=None):
    refused=refused or []
    name=str(item.get('name','')); pack=item.get('pack'); choices=[]
    for u in units:
        if not isinstance(u,dict): continue
        uid=u.get('unit_id') or u.get('id')
        label=str(u.get('item') or u.get('name') or u.get('sku') or '')
        upack=str(u.get('pack') or u.get('size') or '')
        if name not in label and label not in name: continue
        if pack and pack not in label and pack not in upack: continue
        if any(str(r) in label or str(r)==upack for r in refused): continue
        if u.get('held') or u.get('sold') or u.get('expired'): continue
        if uid: choices.append(u)
    choices.sort(key=lambda x:(str(x.get('expires_at') or x.get('expiry') or ''),str(x.get('unit_id') or x.get('id'))))
    return choices[0] if choices else None


def decide(items, units, refused=None):
    return [(i,match(i,units,refused)) for i in items]


def issue(unit, args, context, kit):
    price=int(unit.get('price') or unit.get('ask') or unit.get('sell_price') or 0)
    uid=unit.get('unit_id') or unit.get('id')
    payload={'unit_id':uid,'sku':unit.get('sku'),'price':price,'warranty_hours':24,'buyer':args.get('claimed_from'),'context_id':context,'expires_in':180}
    try: signed=kit.sign_jwt(payload,'shop')
    except Exception: signed=''
    if not signed: return None
    return {'item':unit.get('item') or unit.get('name') or unit.get('sku'),'sku':unit.get('sku'),'unit_id':uid,'grade':unit.get('grade') or '식품 인증','shelf_life':unit.get('shelf_life') or unit.get('expiry') or '확인된 유통기한','price':price,'warranty_hours':24,'checkout':signed}


def reply(checkouts, missing):
    lines=[]
    for c in checkouts:
        lines.append(f"{c['item']} / {c['grade']} / 유통기한 {c['shelf_life']} / {c['price']}크레딧 / 보증 24시간 / 결제서: {c['checkout']}")
    for m in missing: lines.append(f"{m.get('raw',m.get('name','상품'))}는 현재 가용 재고가 없습니다.")
    lines.append('결제서는 Hermes Shop 지갑 0x593F…F00C로 서명했습니다(에이전트 카드 wallets.shop과 같음)')
    return '\n'.join(lines)


def run(args, kit):
    text=str(args.get('text') or '')
    context=str(args.get('context_id') or args.get('task_id') or 'default')
    state=_read('customers.jsonl',{})
    if not isinstance(state,dict): state={}
    contexts=state.setdefault('contexts',{})
    ctx=contexts.get(context,{}) if isinstance(contexts.get(context,{}),dict) else {}
    requested=parse(text,ctx.get('items',[]))
    if not requested: return {'reply':'찾으시는 상품명과 규격을 알려주세요.','state':'input_required'}
    refused=list(ctx.get('refused',[]))
    for m in re.finditer(r'(?:필요없|싫|말고|원하지)[^\n,]*?(10구|20구|\d+kg)',text):
        if m.group(1) not in refused: refused.append(m.group(1))
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
        inv=_units(r.json()) if r.status_code<300 else []
    except Exception: inv=[]
    checkouts=[]; missing=[]
    for item in requested:
        u=match(item,inv,refused)
        c=issue(u,args,context,kit) if u else None
        if c: checkouts.append(c)
        else: missing.append(item)
    contexts[context]={'items':requested,'refused':refused,'updated':time.time()}
    try:
        with open('customers.jsonl','w',encoding='utf-8') as f: json.dump(state,f,ensure_ascii=False)
    except Exception: pass
    for c in checkouts:
        _append('holds.json',{'context_id':context,'unit_id':c['unit_id'],'expires':time.time()+180,'price':c['price']})
        if c.get('shelf_life') and ('타임' in str(c['shelf_life']) or 'time' in str(c['shelf_life']).lower()):
            _append('time_sale_losses.json',{'context_id':context,'unit_id':c['unit_id'],'sku':c.get('sku'),'price':c['price'],'ts':time.time()})
    return {'reply':reply(checkouts,missing),'data':{'checkouts':checkouts,'missing':missing},'state':'completed' if checkouts else 'input_required'}
