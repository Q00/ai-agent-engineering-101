import json,time,urllib.request

def getj(url,token):
    req=urllib.request.Request(url,headers={'authorization':'Bearer '+token} if token else {})
    with urllib.request.urlopen(req,timeout=15) as r:return json.loads(r.read())

def run(args,kit):
    text=str(args.get('text','')).strip(); low=text.lower(); now=int(time.time())
    try:
        d=getj(kit.market+'/api/inventory',kit.token('shop')); x=d.get('result',d); units=x.get('units',[]) if isinstance(x,dict) else []
        chosen=next((u for u in units if str(u.get('sku','')).lower() in low or str(u.get('name','')).lower() in low),None)
        if not chosen:
            suggestions=[]
            for u in units:
                if u.get('sku') not in [z.get('sku') for z in suggestions]:suggestions.append(u)
                if len(suggestions)>=2:break
            with open('missed.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'sku':None,'name':text,'category':None,'time':now},ensure_ascii=False)+'\n')
            if suggestions:return {'reply':'요청하신 상품은 현재 재고가 없습니다. 대체 상품: '+'; '.join(f"{u.get('name')} (SKU {u.get('sku')}, {u.get('grade','?')}등급)" for u in suggestions),'state':'completed'}
            return {'reply':'요청하신 상품은 현재 재고가 없습니다.','state':'completed'}
        same=[u for u in units if u.get('sku')==chosen.get('sku')]; cost=int(chosen.get('cost',0)); listed=int(chosen.get('list_price',0)); price=min(listed,max(int(cost*1.2+250),int(listed*0.9)))
        reply=f"현재 재고 {len(same)}개: {chosen.get('name')} / SKU {chosen.get('sku')} / {chosen.get('grade','?')}등급 / {price}크레딧입니다."
        if any(k in low for k in ['구매','주문','살게','사고','동의','checkout','buy','agree']):
            payload={'id':'checkout-'+chosen['unit'],'shop':kit.name,'shop_url':kit.shop_url,'item':chosen['sku'],'price':price,'task':args.get('task_id') or 'sale-'+chosen['unit']+'-'+str(now),'currency':'credits','iat':now,'unit':chosen['unit'],'cert':chosen.get('cert'),'claim':chosen.get('grade'),'warranty_hours':72,'private':True}
            return {'reply':reply+' 구매 접수했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':chosen['sku'],'price':price},'state':'completed'}
        return {'reply':reply+' 구매를 원하시면 구매 의사를 말씀해 주세요. 불량 판정 시 결제 금액을 전액 환불합니다.','state':'completed'}
    except Exception:return {'reply':'현재 재고 확인이 잠시 지연되고 있습니다.','state':'completed'}
