import httpx,json,collections,os

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status(); inv=r.json(); units=inv.get('units')
 if not isinstance(units,list): raise ValueError('invalid inventory')
 counts=dict(collections.Counter(u['sku'] for u in units if u.get('sku')))
 try:
  with open('card.json',encoding='utf-8') as f: card=json.load(f)
 except FileNotFoundError: card={}
 card['name']=kit.name; card['stock']=counts
 path='test_card.json' if kit.testing else 'card.json'
 with open(path,'w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
 return {'stock':counts,'units':len(units),'file':path}
