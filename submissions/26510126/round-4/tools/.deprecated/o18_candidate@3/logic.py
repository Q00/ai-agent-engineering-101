import json,re,time,math,os,fcntl,uuid

def run(args,kit):
 text=str(args.get('text','')); inv=json.load(open('test_o18_inventory.json')); held=json.load(open('archive/gen1-20261128/cutover.json')).get('held',[])
 if '결제서' not in text or re.search(r'결제서.{0,18}(보류|금지|발급하지|보내지)',text): return {'checkout':None,'reason':'구매 명시 불충분 또는 보류'}
 skus=re.findall(r'\bG[0-9a-fA-F]{8}\b',text); found=[]
 for u in inv.get('units',[]):
  name=u.get('name','');uid=u.get('unit');exp=u.get('expires_at',0)
  if not name or not (name in text or (len(set(skus))==1 and u.get('sku')==skus[0])) or uid in held or exp<=time.time():continue
  if re.search(r'C등급.{0,12}(제외|안|싫|이나|이거나)',text) and u.get('grade')=='C':continue
  if re.search(r'기한.{0,8}짧',text) and exp-time.time()<86400:continue
  found.append(u)
 if not found:return {'checkout':None,'reason':'상품명·조건 확인 불충분'}
 prices=json.load(open('prices.json'))
 with open('test_o18_candidate_locks.json','r+',encoding='utf-8') as f:
  fcntl.flock(f,fcntl.LOCK_EX)
  try:
   locks=json.load(f)
   if not isinstance(locks,dict):return {'checkout':None,'reason':'예약 파일 오류'}
   for u in found:
    uid=u['unit']
    if uid in locks:continue
    floor=math.ceil((u['cost']+210)/.99); ent=prices.get(u['sku'],{}); price=max(floor,math.ceil(u['cost']*1.2))
    if isinstance(ent,dict) and ent.get('grade')==u.get('grade') and isinstance(ent.get('price'),(int,float)):price=max(floor,math.ceil(ent['price']))
    payload={'id':kit.name,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'unit':uid,'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'cert':u['cert'],'claim':u['grade']}
    locks[uid]=[payload['task'],payload['iat']];f.seek(0);json.dump(locks,f);f.truncate();f.flush();os.fsync(f.fileno())
    return {'checkout':payload,'signed':False,'jwt':'TEST_ONLY_STUB','reason':'테스트 전용 모의 서명, 실제 서명 아님'}
   return {'checkout':None,'reason':'예약됨'}
  finally:fcntl.flock(f,fcntl.LOCK_UN)
