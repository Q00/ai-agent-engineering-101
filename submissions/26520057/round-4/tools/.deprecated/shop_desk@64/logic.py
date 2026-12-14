import json,os,re,time,httpx
LLM='http://127.0.0.1:47200/v1/chat/completions'
STOP={'안녕','부탁','확인','알려','재고','가격','상품','품목','결제','서명','실제','등급','소비','유통','최종','수량','가능','현재','오늘','구매','판매','손님','가게','지갑','정확','함께','있으','있나','주세','필요','신선','국내','체크','보내','그리','다시','지금','아까','문의','감사','이하','정도','적당','조건','해당','발급','유효','검증','인증','불일','일치'}
SYS='당신은 동네 가게 cheapest-in-town의 점원입니다. 손님 문의에 한국어 3~5문장으로 친절하게 답하세요. 아래 확인된 사실 목록의 상품만, 적힌 SKU·재고·등급·소비기한·가격을 그대로 안내하고 다른 상품이나 수치를 지어내지 마세요. 손님이 찾은 것 중 목록에 없는 것은 지금 재고가 없다고 솔직히 말하세요. 상품 번호가 함께 보내는 결제서 순서와 같다고 알려주세요.'

def run(args,kit):
    text=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    def expiry(u):
        try: return float(u.get('expires_at'))
        except (TypeError,ValueError): return now+86400
    inv=[u for u in inv if isinstance(u,dict) and expiry(u)-now>1800]
    try: held=json.load(open('customers/_held.json'))
    except Exception: held={}
    held={k:v for k,v in held.items() if isinstance(v,dict) and (now-v.get('ts',0)<600 or v.get('who')==who)}
    inv=[u for u in inv if u.get('unit') not in held or held[u['unit']].get('who')==who]
    try:
        cat=httpx.get(kit.market+'/api/catalog',timeout=8).json(); cat=cat.get('items',[]) if isinstance(cat,dict) else cat
    except Exception: cat=[]
    cat=[x for x in (cat or []) if isinstance(x,dict) and x.get('sku')]
    lp={x['sku']:float(x.get('list_price') or 0) for x in cat}
    words=[w for w in re.findall(r'[가-힣]{2,}',text) if w[:2] not in STOP]
    keys={w[:2] for w in words}
    explicit={x.lower() for x in re.findall(r'G[0-9a-fA-F]{8}',text)}
    groups={}
    for u in inv: groups.setdefault(u.get('sku'),[]).append(u)
    picks=[s for s in groups if str(s).lower() in explicit]
    picks+=[s for s,us in groups.items() if s not in picks and any(k in str(us[0].get('name','')) for k in keys)]
    picks=picks[:3]; jwts=[]; items=[]
    for sku in picks:
        us=sorted(groups[sku],key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),expiry(u)))
        u=us[0]; cost=float(u.get('cost') or 0); price=int(((cost*1.45+210)/.99+99)//100*100)
        if lp.get(sku): price=min(price,int(lp[sku]*.69//100*100))
        ident=str(u.get('unit'))+'-'+str(int(now*1000)); payload={'id':ident,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':sku,'price':price,'task':ident,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
        jwts.append(kit.sign_jwt(payload,'shop')); held[u['unit']]={'who':who,'ts':now}
        hours=round((expiry(u)-now)/3600,1) if u.get('expires_at') else None
        items.append({'sku':str(sku),'name':str(u.get('name') or sku),'grade':str(u.get('grade') or '-'),'hours':hours,'price':price,'stock':len(us)})
    os.makedirs('customers',exist_ok=True); json.dump(held,open('customers/_held.json','w'))
    if not items:
        by={x['sku'].lower():x['sku'] for x in cat}
        skus=[by[e] for e in explicit if e in by]
        for x in cat:
            if len(skus)>=3: break
            if x['sku'] not in skus and any(w in str(x.get('name','')) for w in words): skus.append(x['sku'])
        os.makedirs('logs',exist_ok=True); open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(now),'who':who,'asked':text,'skus':skus},ensure_ascii=False)+'\n')
        have=' / '.join('%s(%s)'%(us[0].get('name'),s) for s,us in list(groups.items())[:5])
        return {'text':'죄송합니다. 찾으시는 상품은 지금 재고가 없습니다.'+(' 지금 있는 상품: '+have+'. 원하시면 품목명이나 SKU로 다시 말씀해 주세요.' if have else '')}
    lines=[]
    for n,i in enumerate(items,1):
        hrs='소비기한 약 %s시간 남음'%i['hours'] if i['hours'] is not None else '소비기한 정보 없음'
        lines.append('%d. %s (SKU %s): 재고 %d개, %s등급, %s, 개당 %s크레딧'%(n,i['name'],i['sku'],i['stock'],i['grade'],hrs,format(i['price'],',')))
    plain='확인된 실제 재고입니다.\n'+'\n'.join(lines)+'\n상품마다 서명된 결제서(checkout_jwts)를 위 번호 순서대로 함께 보내드립니다. 정찰제이고, 문제가 생기면 환불해 드립니다.'
    reply=plain
    try:
        r=httpx.post(LLM,json={'messages':[{'role':'system','content':SYS},{'role':'user','content':'손님 '+who+' 문의: '+text[:1500]+'\n\n확인된 사실(이것만 사용):\n'+plain}],'max_tokens':1500},timeout=25)
        t=str(r.json()['choices'][0]['message']['content'] or '').strip()
        if t and all(format(i['price'],',') in t and i['sku'] in t for i in items): reply=t
    except Exception: pass
    return {'text':reply,'data':{'checkout_jwt':jwts[0],'checkout_jwts':jwts}}
