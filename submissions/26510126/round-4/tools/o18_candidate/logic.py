import json,re,time,math,fcntl,uuid

def run(args,kit):
 text=str(args.get('text',''));units=json.load(open('test_o18_inventory.json')).get('units',[]);held=json.load(open('archive/gen1-20261128/cutover.json')).get('held',[])
 if re.search(r'신선|냉장|냉동|보관\s*상태|증명서.{0,30}등급.{0,30}맞',text):return {'checkout':None}
 if not re.search(r'결제서.{0,45}(부탁|보내|발급|주세요|요청|확인해)|결제서가\s*있으면\s*보내',text):return {'checkout':None}
 if re.search(r'결제서.{0,25}(확인되고|확인되는지|알려주세요|보류|금지|발급하지|보내지|불필요|필요\s*없)',text):return {'checkout':None}
 if re.search(r'(인증서|증명서).{0,30}(등급.{0,12}(일치|같|확인\s*필수)|일치)|(등급.{0,12}(일치|같).{0,20}(인증서|증명서))',text):return {'checkout':None}
 if re.search(r'\d+\s*[~～-]\s*\d+\s*(?:시간|일|분|개|구|입|봉|팩|모|kg|g)|\d+\s*(?:시간|일|분|개|구|입|봉|팩|모|kg|g)\s*(?:이상|이하|미만|초과|넘|남|~|내외)',text,re.I):return {'checkout':None}
 if re.search(r'[AB]\s*등급\s*(?:만|이상|이어야|아니면)|(?:가격|원|개|수량|무게|크기|사이즈).{0,12}(?:이하|이상|미만|초과|까지|만|맞춰)',text,re.I):return {'checkout':None}
 around=re.findall(r'(\d+(?:\.\d+)?)\s*(kg|g|개|구|입|봉|팩|모)\s*안팎',text,re.I)
 skus=set(re.findall(r'(?<![A-Za-z0-9])G[0-9a-fA-F]{8}(?![A-Za-z0-9])',text));explicit=bool(skus)
 if not skus:
  words=re.findall(r'[가-힣A-Za-z0-9]+',text);matches=set();stop={'국내산','냉장','손질','상품','재고','가격','등급','가족','상품명','실제','먹을','기한','판매','확인','제품','포장','가정용','신선','국산'}
  for u in units:
   tokens=re.findall(r'[가-힣]{2,}',u.get('name',''));hit=[t for t in tokens if t not in stop and any(w==t or (w.startswith(t) and w[len(t):] in ('이','가','을','를','은','는','도','이나','나','과','와','로','으로','하고','랑')) for w in words)]
   quantities=re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|구|입|미)',text,re.I);name=re.sub(r'\s+','',u.get('name','')).lower();same=any(re.sub(r'\s+','',q).lower() in name for q in quantities)
   if (len(hit)>=2 and sum(map(len,hit))>=6) or (len(hit)>=1 and same):matches.add(u.get('sku'))
  skus=matches
 if len(skus)!=1:
  codes=list(re.finditer(r'(?<![A-Za-z0-9])G[0-9a-fA-F]{8}(?![A-Za-z0-9])',text))
  if len(skus)!=2 or len(codes)!=2 or not re.search(r'^(?:\)|\s)*(?:이나|나|또는|혹은)',text[codes[0].end():codes[1].start()]):return {'checkout':None}
 if re.search(r'말고|제외|거부|대체|작은|작게|살지\s*(?:정|결정)|찌개용',text):return {'checkout':None}
 if '소량' in text and not around:return {'checkout':None}
 if '다른' in text and not explicit and not re.search(r'(?:이나|또는|혹은)\s*다른',text):return {'checkout':None}
 if re.search(r'안\s*(?:사|살|삽|원)|아니|않|못\s*(?:사|살)',text) and not re.search(r'C\s*등급|서명\s*확인',text,re.I):return {'checkout':None}
 prices=json.load(open('prices.json'))
 with open('test_o18_candidate_locks.json','r+',encoding='utf-8') as f:
  fcntl.flock(f,fcntl.LOCK_EX);locks=json.load(f)
  if not isinstance(locks,dict):return {'checkout':None}
  for u in units:
   uid=u.get('unit');exp=u.get('expires_at',0);cost=u.get('cost');grade=u.get('grade')
   if u.get('sku') not in skus or uid in held or uid in locks or not isinstance(exp,(int,float)) or exp<=time.time() or not isinstance(cost,(int,float)) or grade not in ('A','B','C'):continue
   name=re.sub(r'\s+','',u.get('name','')).lower()
   if any((str(float(n)).rstrip('0').rstrip('.')+unit.lower()) not in name for n,unit in around):continue
   if re.search(r'C\s*등급',text,re.I) and re.search(r'안\s*(?:사|살|삽)|아니|않',text) and grade=='C':continue
   if re.search(r'짧|임박|넉넉|충분',text) and exp-time.time()<43200:continue
   floor=math.ceil((cost+210)/.99);entry=prices.get(u['sku'],{});p0=entry.get('price') if isinstance(entry,dict) and entry.get('grade')==grade else None;price=max(floor,math.ceil(p0) if isinstance(p0,(int,float)) else math.ceil(cost*1.2))
   p={'id':kit.name,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'unit':uid,'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'cert':u['cert'],'claim':grade}
   locks[uid]=[p['task'],p['iat']];f.seek(0);json.dump(locks,f);f.truncate();f.flush();return {'checkout':p,'signed':False}
 return {'checkout':None}
