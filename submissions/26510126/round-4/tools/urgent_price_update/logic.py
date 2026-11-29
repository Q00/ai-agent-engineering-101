import json,time,math,httpx
from pathlib import Path
def run(args,kit):
 uid=args['unit']; price=int(args['price'])
 if price<=math.ceil(210/.99): return {'ok':False,'reason':'수수료 이하'}
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status()
 u=next((x for x in r.json().get('units',[]) if x.get('unit')==uid),None)
 locks=json.loads(Path('checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text()).get('held',[])
 if not u or uid in locks or uid in held or not isinstance(u.get('expires_at'),(int,float)) or not 0<u['expires_at']-time.time()<43200: return {'ok':False,'reason':'없거나 예약·보류 또는 12시간 밖'}
 p=Path('test_urgent_prices.json' if kit.testing else 'prices.json'); data=json.loads(Path('prices.json').read_text());data.setdefault('_urgent_units',{})[uid]=price;p.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
 return {'ok':True,'unit':uid,'name':u['name'],'price':price,'grade':u['grade'],'cert_grade':(u.get('cert') or {}).get('cert',{}).get('grade'),'seconds_left':int(u['expires_at']-time.time())}
