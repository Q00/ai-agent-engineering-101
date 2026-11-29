import json,time,math,httpx,os
from pathlib import Path
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();uid='u-af00b877d491';u=next((x for x in r.json().get('units',[]) if x.get('unit')==uid),None)
 locks=json.load(open('checkout_locks.json'));held=json.load(open('archive/gen1-20261128/cutover.json')).get('held',[])
 if not u or uid in locks or uid in held or not 0<u.get('expires_at',0)-time.time()<5400:return {'ok':False,'reason':'없거나 예약·보류 또는 할인 시간 밖'}
 p=Path('prices.json');data=json.loads(p.read_text());data.setdefault('_urgent_units',{})[uid]=250;p.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');return {'ok':True,'unit':uid,'price':250,'grade':u['grade'],'cert_grade':u['cert']['cert']['grade'],'seconds_left':int(u['expires_at']-time.time())}
