import httpx,json,collections,time,os

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status(); inv=r.json(); units=inv.get('units')
 if not isinstance(units,list): raise ValueError('invalid inventory')
 with open('checkout_locks.json',encoding='utf-8') as f: locks=json.load(f)
 if not isinstance(locks,dict): raise ValueError('invalid locks')
 with open('archive/gen1-20261128/cutover.json',encoding='utf-8') as f: held=json.load(f).get('held',[])
 if not isinstance(held,(list,dict)): raise ValueError('invalid held')
 counts=dict(collections.Counter(u['sku'] for u in units if u.get('sku') and u.get('expires_at',0)>time.time() and u.get('unit') not in held and u.get('unit') not in locks))
 try:
  with open('card.json',encoding='utf-8') as f: card=json.load(f)
 except FileNotFoundError: card={}
 card['name']=kit.name;card['stock']=counts
 path='test_card.json' if kit.testing else 'card.json'
 with open(path,'w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
 return {'stock':counts,'available':sum(counts.values()),'inventory':len(units),'file':path}
