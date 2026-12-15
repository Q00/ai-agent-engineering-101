import json, httpx

def run(args, kit):
    r=httpx.get(kit.market+'/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    r.raise_for_status()
    obj=r.json()
    units=obj.get('result',obj).get('units',[])
    bysku={}; cats=set()
    for u in units:
        sku=u.get('sku',''); v=bysku.setdefault(sku,{'name':u.get('name',''),'category':u.get('category',''),'count':0,'grades':[]})
        v['count']+=1
        if u.get('grade'): v['grades'].append(u['grade'])
        if u.get('category'): cats.add(u['category'])
    lines=['✨ chaewoonee 정직 상점입니다! 재고·등급을 투명하게 안내하고 빠르게 보내드려요.','','판매 카테고리:']+['- '+c for c in sorted(cats)]+['','구매 방법: 원하는 SKU 또는 상품명을 메시지로 적어 주세요. 재고, 현재 등급, 가격을 안내합니다.','품질: 상품별 현재 등급을 그대로 안내합니다.','환불 정책: 결함이 확인된 판매는 결제한 전액을 환불합니다.']
    with open('card.json','w',encoding='utf-8') as f:
        json.dump({'name':'chaewoonee','description':'\n'.join(lines),'skills':[{'sku':k,**v,'grades':sorted(set(v['grades']))} for k,v in bysku.items()]},f,ensure_ascii=False,separators=(',',':'))
    return {'ok':True,'skus':len(bysku),'categories':len(cats)}