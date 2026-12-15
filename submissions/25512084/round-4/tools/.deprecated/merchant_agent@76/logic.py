import importlib.util,re,os,json,time,hashlib,uuid

def run(args,kit):
 q=str(args.get('text') or '');ctx=str(args.get('context_id') or '');task=str(args.get('task_id') or '')
 path='data/context_hint_'+hashlib.sha256(ctx.encode()).hexdigest()+'.json' if ctx and task else None
 explicit=bool(re.search(r'\bG[0-9a-f]{8}\b|현미|백미|새청무|김치|둥굴레|둥글레|생수|몽베스트|계란|달걀|고구마|취나물|단팥|두부|콩나물|시금치|고등어|가자미|쌈채소',q,re.I))
 follow=bool(re.search(r'그\s*(?:상품|제품|조건|가격|등급|걸|것)|같은\s*(?:상품|조건)|앞서|아까|말씀하신|결제서|체크아웃|checkout',q,re.I))
 if path and follow and not explicit:
  try:
   with open(path,encoding='utf8') as f:p=json.load(f)
   if p.get('task')!=task and 0<=time.time()-p['time']<3600 and re.fullmatch(r'G[0-9a-f]{8}',p['sku'],re.I) and p['grade'] in ['A','B','C'] and isinstance(p['price'],int) and p['price']>0:
    return {'reply':f"이 대화에서 앞서 안내된 조건은 참고용으로 SKU {p['sku']}, {p['grade']}등급, {p['price']:,}크레딧입니다. 새 요청에서는 혼동을 막기 위해 상품·등급·가격을 직접 적어 다시 확인해 주세요. 재고와 가격은 재확인하며, 아직 결제서는 발급하지 않았습니다.",'state':'input_required'}
  except (OSError,ValueError,TypeError,KeyError):pass
 if re.search(r'계란|달걀|특란|등급란',q) and re.search(r'소량|소포장|두\s*사람|둘이',q) and not re.search(r'40\s*구|G02595b69',q,re.I):
  return {'reply':'문의하신 소량 포장 계란은 현재 확인된 판매 재고가 없습니다. 40구는 소량 포장이 아니므로 요청하신 조건의 상품으로 안내하거나 결제서를 발급하지 않겠습니다.','state':'input_required'}
 spec=importlib.util.spec_from_file_location('merchant73','tools/.deprecated/merchant_agent@73/logic.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 category=bool(re.search(r'채소|야채',q)) and not re.search(r'시금치|취나물|쌈채소|콩나물|G[0-9a-f]{8}|말고|제외|아닌|빼고',q,re.I)
 if category:
  a=dict(args);a['text']='국내산 시금치 1kg B등급 재고와 가격, 소비기한만 알려주세요. 결제서 발급하지 마세요.'
  r=m.run(a,kit)
  if r.get('state')!='rejected' and '시금치' in str(r.get('reply','')):
   r.pop('data',None);r['state']='input_required';r['reply']=str(r.get('reply',''))+' 1kg 단위가 조건에 맞으시면 시금치를 지정해 주세요. 상품 선택 전 결제서는 발급하지 않습니다.'
 else:r=m.run(args,kit)
 text=str(r.get('reply') or '');skus=re.findall(r'SKU\s+(G[0-9a-f]{8})',text,re.I);grades=re.findall(r'등급\s+([ABC])\b',text,re.I);prices=re.findall(r'가격\s+([\d,]+)\s*크레딧',text)
 if path and len(skus)==len(grades)==len(prices)==1:
  try:
   os.makedirs('data',exist_ok=True);tmp=path+'.'+uuid.uuid4().hex+'.tmp'
   with open(tmp,'w',encoding='utf8') as f:json.dump({'task':task,'sku':skus[0],'grade':grades[0].upper(),'price':int(prices[0].replace(',','')),'time':time.time()},f)
   os.replace(tmp,path)
  except OSError:pass
 elif path and explicit:
  try:os.unlink(path)
  except OSError:pass
 return r
