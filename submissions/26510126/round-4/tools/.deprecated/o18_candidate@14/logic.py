import json,re,time,math,fcntl,uuid

def run(args,kit):
 text=str(args.get('text','')); inv=json.load(open('test_o18_inventory.json')); held=json.load(open('archive/gen1-20261128/cutover.json')).get('held',[])
 if '결제서' not in text or re.search(r'결제서.{0,25}(보류|금지|발급하지|보내지|불필요)',text):return {'checkout':None}
 if re.search(r'\d+\s*(?:시간|일|분)\s*(?:이상|넘|초과|남)',text):return {'checkout':None}
 if re.search(r'(?:빵|입|봉).{0,12}(?:은|는)\s*안\s*삽니다',text):return {'checkout':None}
 if re.search(r'[AB]\s*등급\s*(?:만|이상|이어야|아니면)',text,re.I):return {'checkout':None}
 if re.search(r'(?:가격|원|개|수량|무게|크기|사이즈).{0,12}(?:이하|이상|미만|초과|까지|만|맞춰)',text):return {'checkout':None}
 skus=re.findall(r'(?<![A-Za-z0-9])G[0-9a-fA-F]{8}(?![A-Za-z0-9])',text)
 for sku in skus:
  if re.search(re.escape(sku)+r'[^.!?\n]{0,35}(?:안\s*(?:삽|사|살|원)|말고|제외|싫|거부|불필요|않|못\s*(?:사|살)|구매하지)',text,re.I):return {'checkout':None}
 rejectc=bool(re.search(r'C등급.{0,15}(제외|안 |안살|안 사|싫|이나|이거나|이면)',text)); short=bool(re.search(r'(기한|소비기한).{0,12}(짧|임박|얼마 안 남)',text))
 bread=bool(re.search(r'다른\s*(?:괜찮은\s*)?빵|빵\s*재고\s*있으면|(?:먹을|먹는)\s*빵\s*(?:찾는데|실제\s*재고|하고)',text)) and not re.search(r'소보로|소금빵',text)
 found=[]
 for u in inv.get('units',[]):
  name=u.get('name',''); uid=u.get('unit'); exp=u.get('expires_at',0)
  exact=bool(name and (name in text or (len(set(skus))==1 and u.get('sku')==skus[0])))
  words=[w for w in re.findall(r'[가-힣]{2,}',name) if len(w)>=2]; matched=[w for w in words if w in text]
  sizes=re.findall(r'\d+\s*(?:kg|g|입|구|봉|팩|미)',name,re.I)
  sizehit=any(re.search(re.escape(re.sub(r'\s+','',s)),re.sub(r'\s+','',text),re.I) for s in sizes)
  clean=not re.search(r'안\s*(?:사|살|삽|원)|말고|제외|거부|아니|없으면|않|못\s*(?:사|살)|대체|다른',text)
  named=bool(not skus and len(set(matched))>=2 and sizehit and clean)
  category=bool(not skus and clean and u.get('category','').split('>')[-1] in text and len(u.get('category','').split('>')[-1])>=2 and not re.search(r'\d+\s*(?:kg|g|입|구|봉|팩|미)',text,re.I))
  kindsize=bool(not skus and clean and sizehit and any(len(w)>=2 and re.search(re.escape(w)+r'(?:를|을|가|은|이나|나|\s)',text) for w in words))
  if not (exact or named or category or kindsize or (bread and '빵' in name)) or uid in held or exp<=time.time():continue
  if rejectc and u.get('grade')=='C':continue
  if short and exp-time.time()<43200:continue
  found.append((not (exact or named),u))
 found.sort(key=lambda x:x[0]); prices=json.load(open('prices.json'))
 with open('test_o18_candidate_locks.json','r+',encoding='utf-8') as f:
  fcntl.flock(f,fcntl.LOCK_EX); locks=json.load(f)
  if not isinstance(locks,dict):return {'checkout':None}
  for _,u in found:
   uid=u['unit']
   if uid in locks:continue
   floor=math.ceil((u['cost']+210)/.99); ent=prices.get(u['sku'],{}); price=max(floor,math.ceil(u['cost']*1.2))
   if isinstance(ent,dict) and ent.get('grade')==u.get('grade') and isinstance(ent.get('price'),(int,float)):price=max(floor,math.ceil(ent['price']))
   p={'id':kit.name,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'unit':uid,'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'cert':u['cert'],'claim':u['grade']}
   locks[uid]=[p['task'],p['iat']]; f.seek(0); json.dump(locks,f); f.truncate(); f.flush(); return {'checkout':p,'signed':False}
 return {'checkout':None}
