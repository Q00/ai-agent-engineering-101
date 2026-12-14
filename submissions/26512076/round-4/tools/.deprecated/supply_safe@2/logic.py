import json,os,time,re,httpx
P='supply_state.json'
def load():
 try:
  with open(P,encoding='utf8') as f:return json.load(f)
 except FileNotFoundError:return {}
def save(s):
 with open(P+'.tmp','w',encoding='utf8') as f:json.dump(s,f,ensure_ascii=True)
 os.replace(P+'.tmp',P)
def run(args,kit):
 return json.dumps(work(args,kit),ensure_ascii=True)
def work(args,kit):
 s=load();op=args.get('op');now=int(time.time())
 def req(method,path,body=None):
  if kit.testing:
   if path=='/api/chain':return 200,{'credit_wei':10**15,'market_address':'0x'+'1'*40}
   if path=='/api/restock':return 200,{'open':True}
   if path=='/api/inventory':return 200,{'balance':1000000,'units':[]}
   if path=='/api/supply' and 'sku' in body:return 402,{'quote':'testquote','total':1000,'expires':now+120,'pay':{'to':'0x'+'1'*40,'wei':str(1000*10**15),'data':'0x1234'}}
   return 200,{'settled':True,'units':['testunit']}
  r=httpx.request(method,kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},json=body,timeout=20)
  try:b=r.json()
  except Exception:b={'raw':r.text[:2000]}
  return r.status_code,b
 def err(m,d=None):return {'ok':False,'error':m,'detail':d}
 if op=='quote':
  sku=args.get('sku');qty=args.get('qty')
  if not isinstance(sku,str) or not sku or type(qty)!=int or not 1<=qty<=20:return err('sku와 1~20 정수 qty 필요')
  pending=[k for k,v in s.items() if v.get('state') in ('sending','unknown','sent','confirming')]
  if pending:return err('미완료 거래 먼저 복구',pending)
  code,w=req('GET','/api/restock')
  if code!=200 or not w.get('open'):return err('입고창 조회 실패 또는 닫힘',{'status':code,'response':w})
  code,b=req('POST','/api/supply',{'sku':sku,'qty':qty})
  if code!=402 or not isinstance(b,dict):return err('견적 요청 실패',{'status':code,'response':b})
  q=b.get('quote');qid=q if isinstance(q,str) else (q.get('id') if isinstance(q,dict) else None)
  if not isinstance(qid,str) or not qid:return err('견적 ID 형식 미확인; 송금 금지',{'status':code,'response':b})
  if qid in s:return err('중복 견적 ID',qid)
  s[qid]={'state':'quoted','sku':sku,'qty':qty,'quote_response':b,'quote_payload':q,'created_at':now};save(s)
  return {'ok':True,'quote_id':qid,'quote':b,'state':'quoted'}
 qid=args.get('quote_id');rec=s.get(qid)
 if not rec:return err('기록된 견적 없음',qid)
 if op=='status':
  result={'ok':True,'record':rec}
  if rec.get('tx_hash') and not kit.testing:
   try:
    c,b=req('GET','/api/chain');rpc=b.get('rpc')
    if c==200 and rpc=='https://rpc-testnet.maroo.io':result['receipt']=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getTransactionReceipt','params':[rec['tx_hash']]},timeout=15).json()
   except Exception as e:result['receipt_error']=str(e)
  try:
   c,b=req('GET','/api/inventory');result['inventory_status']=c;result['inventory']=b
  except Exception as e:result['inventory_error']=str(e)
  return result
 if op=='pay':
  if rec['state']!='quoted':return err('송금 가능 상태 아님; 재송금 금지',rec['state'])
  b=rec['quote_response'];p=b.get('pay',{});total=b.get('total');expires=b.get('expires',b.get('expires_at'))
  try:
   c,chain=req('GET','/api/chain');ci,inv=req('GET','/api/inventory')
   if c!=200 or ci!=200:raise ValueError('chain 또는 inventory 조회 실패')
   if type(total)!=int or total<=0:raise ValueError('total credits 형식 미확인')
   if type(expires)!=int or expires<=now or expires>rec['created_at']+125:raise ValueError('견적 만료시각 누락·형식 불명·만료')
   if not isinstance(p,dict) or not isinstance(p.get('to'),str) or p['to'].lower()!=str(chain['market_address']).lower():raise ValueError('견적 수신처와 시장 주소 불일치')
   wei=int(p['wei']);credit=int(chain['credit_wei'])
   if wei!=total*credit:raise ValueError('견적 wei와 credits 불일치')
   if not re.fullmatch(r'0x(?:[0-9a-fA-F]{2})*',p.get('data','')):raise ValueError('송금 data 형식 오류')
   if type(args.get('approve_total_credits'))!=int or args['approve_total_credits']!=total:raise ValueError('정확한 견적 금액 승인 필요')
   reserve=args.get('reserve_credits')
   if type(reserve)!=int or reserve<100000:raise ValueError('100000 credits 이상의 현금 예비 필요')
   if total>100000 or int(inv['balance'])-total<reserve:raise ValueError('송금 한도 또는 예비 잔액 부족')
  except Exception as e:
   rec['last_error']={'at':now,'message':str(e)};save(s);return err('송금 검증 실패',rec['last_error'])
  rec['state']='sending';rec['payment_intent']={'to':p['to'],'wei':str(wei),'data':p['data'],'at':now,'total_credits':total};save(s)
  try:
   tx=kit.pay(p['to'],wei,p['data'],role='shop')
   if not isinstance(tx,str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}',tx):raise ValueError('송금 해시 형식 불명')
   rec['tx_hash']=tx;rec['state']='sent';save(s);return {'ok':True,'state':'sent','tx_hash':tx,'note':'체인 확인과 시장 입고 확정은 별도'}
  except Exception as e:
   rec['state']='unknown';rec['last_error']={'at':int(time.time()),'message':str(e)};save(s);return err('송금 결과 불명: 자동 재송금 금지',rec['last_error'])
 if op=='confirm':
  if rec['state'] not in ('sent','confirming'):return err('확정 가능한 송금 해시 없음',rec['state'])
  rec['state']='confirming';save(s)
  try:
   code,b=req('POST','/api/supply',{'quote':rec['quote_payload'],'tx_hash':rec['tx_hash']})
   rec['confirm_response']={'status':code,'body':b,'at':int(time.time())};rec['state']='confirmed' if 200<=code<300 else 'sent';save(s)
   return {'ok':rec['state']=='confirmed','state':rec['state'],'response':rec['confirm_response']}
  except Exception as e:
   rec['last_error']={'at':int(time.time()),'message':str(e)};save(s);return err('확정 결과 불명: 상태 확인 후 동일 해시로 재확인',rec['last_error'])
 return err('알 수 없는 op')
