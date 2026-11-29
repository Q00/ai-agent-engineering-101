import json,re,time,math,fcntl,uuid

def run(args,kit):
 text=str(args.get('text','')); inv=json.load(open('test_o18_inventory.json')); held=json.load(open('archive/gen1-20261128/cutover.json')).get('held',[]); units=inv.get('units',[])
 if not re.search(r'결제서.{0,35}(부탁|보내|발급|주세요|요청)',text):return {'checkout':None}
 if re.search(r'결제서.{0,30}(보류|금지|발급하지|보내지|불필요|필요\s*없)',text):return {'checkout':None}
 if re.search(r'(인증서|증명서).{0,30}(등급.{0,12}(일치|같|확인\s*필수)|일치)|(등급.{0,12}(일치|같).{0,20}(인증서|증명서))',text):return {'checkout':None}
 if re.search(r'\d+\s*[~～-]\s*\d+\s*(?:시간|일|분|개|구|입|봉|팩|모|kg|g)',text,re.I):return {'checkout':None}
 if re.search(r'\d+\s*(?:시간|일|분|개|구|입|봉|팩|모|kg|g)\s*(?:이상|이하|미만|초과|넘|남|~|내외|안팎)',text,re.I):return {'checkout':None}
 if re.search(r'[AB]\s*등급\s*(?:만|이상|이어야|아니면)',text,re.I):return {'checkout':None}
 if re.search(r'(?:가격|원|개|수량|무게|크기|사이즈).{0,12}(?:이하|이상|미만|초과|까지|만|맞춰)',text):return {'checkout':None}
 skus=set(re.findall(r'(?<![A-Za-z0-9])G[0-9a-fA-F]{8}(?![A-Za-z0-9])',text))
 if not skus:
  matches=set()
  for u in units:
   for word in re.findall(r'[가-힣]{3,}',u.get('name','')):
    if re.search(r'(?<![가-힣])'+re.escape(word)+r'(?![가-힣])',text) and not any(word in v.get('name','') for v in units if v.get('sku')!=u.get('sku')):matches.add(u.get('sku'))
  skus=matches
 if len(skus)!=1:return {'checkout':None}
 # In ambiguous negations do not infer that the item was accepted.
 if re.search(r'말고|제외|거부|대체|다른|소량|작은|작게|살지\s*(?:정|결정)',text) and not (skus and re.search(r'G[0-9a-fA-F]{8}',text) and re.search(r'다른\s*빵',text)):return {'checkout':None}
 if re.search(r'안\s*(?:사|살|삽|원)|아니|않|못\s*(?:사|살)',text) and not re.search(r'C\s*등급',text,re.I):return {'checkout':None}
 prices=json.load(open('prices.json'))
 with open('test_o18_candidate_locks.json','r+',encoding='utf-8') as f:
  fcntl.flock(f,fcntl.LOCK_EX);locks=json.load(f)
  if not isinstance(locks,dict):return {'checkout':None}
  for u in units:
   uid=u.get('unit');exp=u.get('expires_at',0);cost=u.get('cost');grade=u.get('grade')
   if u.get('sku') not in skus or uid in held or uid in locks or not isinstance(exp,(int,float)) or exp<=time.time() or not isinstance(cost,(int,float)) or grade not in ('A','B','C'):continue
   if re.search(r'C\s*등급',text,re.I) and re.search(r'안\s*(?:사|살|삽)|아니|않',text) and grade=='C':continue
   if re.search(r'짧|임박|넉넉|충분',text) and exp-time.time()<43200:continue
   floor=math.ceil((cost+210)/.99);entry=prices.get(u['sku'],{});p0=entry.get('price') if isinstance(entry,dict) and entry.get('grade')==grade else None;price=max(floor,math.ceil(p0) if isinstance(p0,(int,float)) else math.ceil(cost*1.2))
   p={'id':kit.name,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'unit':uid,'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'cert':u['cert'],'claim':grade}
   locks[uid]=[p['task'],p['iat']];f.seek(0);json.dump(locks,f);f.truncate();f.flush();return {'checkout':p,'signed':False}
 return {'checkout':None}
