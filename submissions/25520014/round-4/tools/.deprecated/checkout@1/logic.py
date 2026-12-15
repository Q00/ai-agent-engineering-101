import httpx,json,time,uuid,re,os,math

def run(args,kit):
    text=args.get('text',''); data=args.get('data') or {}; who=(data.get('metadata') or {}).get('from') or args.get('claimed_from') or ''
    try:
        inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8); inv.raise_for_status(); units=inv.json().get('units',[])
        with open('prices.json',encoding='utf8') as f: prices=json.load(f)
    except Exception:
        return {'reply':'지금 확인 가능한 가격이 없습니다. 잠시 뒤 다시 말씀해 주세요.','state':'completed'}
    try:
        with open('customers.json',encoding='utf8') as f: customers=json.load(f)
    except (FileNotFoundError,ValueError): customers={}
    customer=customers.get(who,{}) if who else {}; terms=['현미','찹쌀','귀리','보리','잡곡','새청무','씻어나온','백미','햅쌀','쌀']
    term=next((x for x in terms if x in text),None); kg=re.search(r'(\d+(?:\.\d+)?)\s*kg',text,re.I)
    if not term and not kg: return {'defer':True}
    def price(u):
        p=prices.get(u['sku']); p=p.get('price') if isinstance(p,dict) else p
        if not isinstance(p,(int,float)): return None
        if customer.get('count',0)>0: p=math.floor(p*.97)
        floor=math.ceil((u['cost']*1.05+210)/.99)
        return max(int(p),floor)
    eligible=[u for u in units if price(u) is not None and any(x in u.get('name','') for x in ['쌀','현미','찹쌀','귀리','보리','잡곡'])]
    matching=[u for u in eligible if (not term or term in u.get('name','') or term in ['햅쌀','쌀'] and '쌀' in u.get('name','')) and (not kg or re.search(r'(?<!\d)'+re.escape(kg.group(1))+r'\s*kg',u.get('name',''),re.I))]
    if not matching:
        if term:
            with open('missing.jsonl','a',encoding='utf8') as f: f.write(json.dumps({'what':text,'term':term,'when':int(time.time())},ensure_ascii=False)+'\n')
        names=list(dict.fromkeys(u.get('name','') for u in eligible))[:3]
        return {'reply':'찾으시는 곡물은 현재 없습니다. '+('지금은 '+', '.join(names)+'가 있습니다.' if names else '현재 확인되는 곡물 재고가 없습니다.'),'state':'completed'}
    if customer.get('last_sku'): matching.sort(key=lambda u:u['sku']!=customer['last_sku'])
    chosen=[matching[0]]; chosen += [u for u in eligible if u['sku']!=chosen[0]['sku']][:1]
    options=[]; lines=[]
    for u in chosen:
        p=price(u); now=int(time.time()); payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'cert':u.get('cert'),'claim':u['grade'],'private':True}
        options.append({'checkout_jwt':kit.sign_jwt(payload,'shop'),'item':u['sku'],'price':p})
        lines.append(u['name']+' '+format(p,',')+'원, '+str(u['grade'])+'등급, 소비기한 '+str(u.get('expires_at','확인 필요')))
    if who:
        old=customers.get(who,{}); old.update({'what':text,'kg':kg.group(1) if kg else None,'when':int(time.time()),'count':old.get('count',0)}); customers[who]=old
        with open('customers.json','w',encoding='utf8') as f: json.dump(customers,f,ensure_ascii=False)
    greeting=(who+'님, 다시 오셔서 반갑습니다. ' if who and customer.get('count',0)>0 else '')
    return {'reply':greeting+'있습니다. '+' / '.join(lines)+'입니다.','data':{'checkout_jwt':options[0]['checkout_jwt'],'options':options},'state':'completed'}
