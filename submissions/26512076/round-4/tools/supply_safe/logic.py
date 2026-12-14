import json,os,time,re,httpx
P='supply_state.json'
def load():
 try:
  with open(P,encoding='utf8') as f:return json.load(f)
 except:return {}
def save(x):
 with open(P+'.tmp','w',encoding='utf8') as f:json.dump(x,f,ensure_ascii=True)
 os.replace(P+'.tmp',P)
def run(a,k):
 s=load();op=a.get('op');now=int(time.time())
 def req(m,p,b=None):
  if k.testing:
   if p=='/api/restock':return 200,{'open':True}
   if p=='/api/chain':return 200,{'credit_wei':10**15,'market_address':'0x'+'1'*40}
   if p=='/api/inventory':return 200,{'balance':1000000,'units':[]}
   if p=='/api/supply' and m=='POST' and b and 'sku' in b:return 402,{'quote':'testq','total':1000,'expires_in':120,'pay':{'to':'0x'+'1'*40,'wei':str(10**18),'data':'0x12'}}
   return 200,{'ok':True}
  r=httpx.request(m,k.market+p,headers={'authorization':'Bearer '+k.token('shop')},json=b,timeout=20)
  try:return r.status_code,r.json()
  except:return r.status_code,{}
 def bad(x,d=None):return {'ok':False,'error':x,'detail':d}
 if op=='quote':
  if not isinstance(a.get('sku'),str) or type(a.get('qty')) is not int or not 1<=a['qty']<=20:return bad('invalid sku/qty')
  c,_=req('GET','/api/restock')
  if c!=200:return bad('restock unavailable')
  c,b=req('POST','/api/supply',{'sku':a['sku'],'qty':a['qty']})
  if c!=402:return bad('quote failed',b)
  q=b.get('quote'); qid=q if isinstance(q,str) else None
  if not qid:return bad('quote id invalid')
  s[qid]={'state':'quoted','quote_response':b,'quote_payload':q,'created_at':now,'sku':a['sku'],'qty':a['qty']};save(s)
  return {'ok':True,'quote_id':qid,'quote':b,'state':'quoted'}
 q=s.get(a.get('quote_id'))
 if not q:return bad('quote not found')
 if op=='status':return {'ok':True,'record':q}
 if op=='pay':
  if q['state']!='quoted':return bad('not payable',q['state'])
  b=q['quote_response']; exp=b.get('expires',b.get('expires_at'))
  if exp is None and type(b.get('expires_in')) is int:exp=q['created_at']+b['expires_in']
  try:
   c,ch=req('GET','/api/chain');ci,iv=req('GET','/api/inventory');p=b['pay'];total=b['total']
   if c!=200 or ci!=200 or type(exp) is not int or exp<=now:raise ValueError('invalid or expired expiry')
   if p['to'].lower()!=ch['market_address'].lower() or int(p['wei'])!=total*ch['credit_wei']:raise ValueError('payment mismatch')
   if a.get('approve_total_credits')!=total or type(a.get('reserve_credits')) is not int or a['reserve_credits']<100000 or iv['balance']-total<a['reserve_credits']:raise ValueError('approval/reserve failure')
  except Exception as e:q['last_error']=str(e);save(s);return bad('payment validation failed',str(e))
  q['state']='sending';save(s)
  try:
   tx=k.pay(p['to'],int(p['wei']),p['data'],role='shop')
   if not re.fullmatch(r'0x[0-9a-fA-F]{64}',tx):raise ValueError('invalid tx hash')
   q.update(state='sent',tx_hash=tx);save(s);return {'ok':True,'state':'sent','tx_hash':tx}
  except Exception as e:q.update(state='unknown',last_error=str(e));save(s);return bad('unknown payment; no retry',str(e))
 if op=='confirm' and q.get('state')=='sent':
  c,b=req('POST','/api/supply',{'quote':q['quote_payload'],'tx_hash':q['tx_hash']});q['state']='confirmed' if c<300 else 'sent';save(s);return {'ok':q['state']=='confirmed','state':q['state'],'response':b}
 return bad('unsupported operation')
