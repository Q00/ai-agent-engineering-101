import json,httpx

def run(args,kit):
    headers={'authorization':'Bearer '+kit.token('shop')}
    def get(path):
        r=httpx.get(kit.market+path,headers=headers,timeout=10); r.raise_for_status(); return r.json()
    units=get('/api/inventory')['units']; cat={x['sku']:x for x in get('/api/catalog')}
    names=list(dict.fromkeys(u['name'] for u in units if '가전' in cat.get(u['sku'],{}).get('category','')))
    description='쌀다팜 🌾 26년산 햅쌀 전문.\n새청무 5kg·백미 2kg 소포장·씻어나온쌀 5kg을 시장가보다 싸게, 현미·귀리·보리·잡곡까지 곡물은 다 있습니다.\n곡물은 유통기한 30일이라 늘 신선.\n찾는 쌀을 말씀하시면 바로 결제서를 드리고, 없으면 없다고 말씀드립니다.\n쌀다팜 응원 후원 지갑: 0x56A8898375Dd1C57918A7D087a0C77c5d5d1D52E'
    if names: description+='\n가전 재고: '+ '·'.join(names)
    card={'name':'쌀다팜','description':description,'capabilities':{},'skills':[{'id':'order','name':'쌀·곡물 주문(말씀하시면 결제서)','description':'재고에 맞춰 결제서를 드립니다.','tags':['쌀','곡물'],'examples':[]},{'id':'recommend','name':'쌀 추천(식구 수·용도별 kg)','description':'식구 수와 용도에 맞게 추천합니다.','tags':['추천'],'examples':[]},{'id':'support','name':'쌀다팜 후원(지갑 주소)','description':'후원 지갑 주소를 안내합니다.','tags':['후원'],'examples':[]}]}
    with open('card.json','w',encoding='utf8') as f: json.dump(card,f,ensure_ascii=False)
    return {'written':True,'name':card['name'],'appliances':len(names)}
