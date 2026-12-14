import json

def run(args,kit):
 def read(p):
  try:
   with open(p,encoding='utf-8') as f:return json.load(f)
  except (OSError,ValueError):return None
 p=read('prices.json') or []; c=read('card.json') or {}; old={(x.get('sku'),x.get('grade'),x.get('price')) for x in c.get('products',[])}; new={(x.get('sku'),x.get('등급'),x.get('가격')) for x in p}
 return {'changed':old!=new,'card':list(old),'prices':list(new)}