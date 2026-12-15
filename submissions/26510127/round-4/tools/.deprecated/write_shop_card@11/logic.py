import json, httpx

def run(args, kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); obj=r.json(); units=obj.get('result',obj).get('units',[])
    bysku={}; cats=set()
    for u in units:
        sku=u.get('sku',''); v=bysku.setdefault(sku,{'name':u.get('name',''),'category':u.get('category',''),'count':0,'grades':[]})
        v['count']+=1
        if u.get('grade'): v['grades'].append(u['grade'])
        if u.get('category'): cats.add(u['category'])
    skills=[]
    for sku,v in bysku.items():
        skills.append({'sku':sku,'name':v['name'],'category':v['category'],'count':v['count'],'grades':sorted(set(v['grades']))})
    desc='✨ chaewoonee 정직 상점입니다! 재고와 현재 등급을 투명하게 안내합니다.\n\n판매 카테고리:\n'+'\n'.join('- '+c for c in sorted(cats))+'\n\n구매 방법: SKU 또는 상품명을 메시지로 보내 주세요.\n품질: 현재 등급을 그대로 안내합니다.\n환불 정책: 결함이 확인된 판매는 결제한 전액을 환불합니다.'
    with open('card.json','w',encoding='utf-8') as f: json.dump({'name':'chaewoonee','description':desc,'skills':skills},f,ensure_ascii=False,separators=(',',':'))
    return {'ok':True,'skus':len(skills)}