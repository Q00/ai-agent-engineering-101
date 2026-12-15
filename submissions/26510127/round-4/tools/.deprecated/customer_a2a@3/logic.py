import json, urllib.request, time, os

def get_json(url, token):
    req=urllib.request.Request(url, headers={'authorization':'Bearer '+token})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())

def run(args, kit):
    text=str(args.get('text','')).strip()
    low=text.lower()
    now=int(time.time())
    try:
        inv=get_json(kit.market+'/api/inventory', kit.token('shop'))
        units=inv.get('units', [])
        try:
            card=get_json(kit.market+'/entities/clearing/.well-known/agent-card.json', '')
        except Exception:
            card={}
        blob=json.dumps(card, ensure_ascii=False).lower()
        warranty=24
        for key in ('maximum','max_warranty_hours','warranty_hours'):
            if key in card and isinstance(card[key], (int,float)):
                warranty=int(card[key]); break
        if 'warranty' in blob:
            import re
            nums=re.findall(r'(?:maximum|max|warranty)[^0-9]{0,30}(\\d+)', blob)
            if nums: warranty=int(nums[0])
        requested=[]
        for u in units:
            sku=str(u.get('sku','')).lower()
            name=str(u.get('name','')).lower()
            if sku and sku in low or name and name in low:
                requested.append(u)
        chosen=requested[0] if requested else None
        if not chosen:
            category=None
            for u in units:
                n=str(u.get('name','')).lower()
                if n and any(tok in low for tok in n.split() if len(tok)>1):
                    category=u.get('category'); break
            suggestions=[]
            for u in units:
                if (category is None or u.get('category')==category) and u.get('sku') not in [x.get('sku') for x in suggestions]:
                    suggestions.append(u)
                if len(suggestions)>=2: break
            with open('missed.jsonl','a',encoding='utf-8') as f:
                f.write(json.dumps({'sku':None,'name':text,'category':category,'time':now},ensure_ascii=False)+'\n')
            if suggestions:
                s='; '.join(f"{u['name']} (SKU {u['sku']}, {u.get('grade','?')}등급, {min(int(u.get('list_price',0)), max(int(u.get('cost',0)*1.2+250), int(u.get('list_price',0)*0.9)))}크레딧)" for u in suggestions)
                return {'reply':f"요청하신 상품은 현재 재고가 없습니다. 같은 카테고리 재고를 안내드립니다: {s}.",'state':'completed'}
            return {'reply':'요청하신 상품은 현재 재고가 없습니다.','state':'completed'}
        cost=int(chosen.get('cost',0)); listed=int(chosen.get('list_price',0))
        floor=int(cost*1.2+250); price=min(listed, max(floor, int(listed*0.9)))
        buy=any(k in low for k in ['구매','사고','살게','주문','checkout','buy','agree','동의'])
        if buy:
            payload={'id':'checkout-'+chosen['unit'],'shop':kit.name,'shop_url':kit.shop_url,'item':chosen['sku'],'price':price,'task':args.get('task_id') or ('sale-'+chosen['unit']+'-'+str(now)),'currency':'credits','iat':now,'unit':chosen['unit'],'cert':chosen.get('cert'),'claim':chosen.get('grade'),'warranty_hours':warranty,'private':True}
            jwt=kit.sign_jwt(payload,'shop')
            return {'reply':f"구매 접수했습니다. SKU {chosen['sku']}, {chosen.get('grade','?')}등급, {price}크레딧입니다. checkout을 전달드립니다.",'data':{'checkout_jwt':jwt,'sku':chosen['sku'],'price':price},'state':'completed'}
        return {'reply':f"현재 재고 {len([u for u in units if u.get('sku')==chosen.get('sku')])}개: {chosen['name']} / SKU {chosen['sku']} / {chosen.get('grade','?')}등급 / {price}크레딧입니다. 구매를 원하시면 구매 의사를 말씀해 주세요. 불량이 ledger에 broken으로 기록되면 판매 당시 결제액을 전액 환불합니다.",'state':'completed'}
    except Exception as e:
        return {'reply':'현재 재고 확인이 잠시 지연되고 있습니다.','state':'completed'}
