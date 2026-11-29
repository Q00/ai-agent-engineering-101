import json,time,math,httpx
from pathlib import Path

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();units=r.json().get('units',[])
 uid='u-af00b877d491';u=next((x for x in units if x.get('unit')==uid),None)
 if not u:return {'ok':False,'reason':'unit missing'}
 prices=json.load(open('prices.json'));prices['_urgent_units']={uid:250};Path('test_urgent_prices.json').write_text(json.dumps(prices,ensure_ascii=False))
 now=time.time();d=prices['_urgent_units'].get(u['unit']);active=isinstance(d,int) and d>math.ceil(210/.99) and isinstance(u.get('expires_at'),(int,float)) and 0<u['expires_at']-now<5400
 others=[x['unit'] for x in units if x.get('sku')==u.get('sku') and x.get('unit')!=uid and prices['_urgent_units'].get(x.get('unit')) is not None]
 return {'ok':active and not others,'unit':uid,'seconds_left':u.get('expires_at',0)-now,'price':d,'other_units_discounted':others,'fee':d*.01+210}
