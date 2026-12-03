import math,statistics

def clearance_price(u,entries,now,starts):
 exp=u.get('expires_at');hours=(exp-now)/3600 if exp is not None else None; supplied=u.get('supplied_at');age=max(0,(now-supplied)/3600) if isinstance(supplied,(int,float)) else 0
 if not (u.get('grade')=='C' or (hours is not None and hours<24) or age>=24):return None
 first=starts.get(str(u.get('unit')))
 if not isinstance(first,(int,float)):
  candidates=[now]
  if age>=24:candidates.append(supplied+86400)
  if hours is not None and hours<24:candidates.append(exp-86400)
  first=min(candidates)
 vals=[d['amount'] for e in entries if e.get('kind')=='settle' and e.get('ts',0)>=now-21600 for d in [e.get('data') or {}] if (d.get('sku') or d.get('item'))==u.get('sku') and d.get('grade')==u.get('grade') and isinstance(d.get('amount'),(int,float)) and d['amount']>0]
 fallback={'G02f9f99c':6385,'G159be1f8':1940,'G35745411':1924,'G1f5bc355':4455,'G3c4127d8':3555};base=statistics.median(vals) if vals else (fallback.get(u.get('sku')) if u.get('grade')=='C' else None)
 if base is None:return None
 return max(1,math.floor((base-1)*(.4 if hours is not None and hours<12 else 1)*(.9**max(0,math.floor((now-first)/21600)))))

def patch(s):
 start=s.index("     result=z['offer'];offer=result.get('data',{});token=offer.get('checkout_jwt','')");end=s.index(' assert old in s;',start)
 replacement="""     result=z['offer'];offer=result.get('data',{});price=int(offer.get('price',0))
     return {'reply':'결제서는 정상입니다. buy에 agent kingsssik만 넣어 주세요. 상품가 %s + 수수료 %s = 총 %s크레딧입니다 (가스 별도). 예약은 발급 후 10분입니다.'%(format(price,','),format(price//100+210,','),format(price+price//100+210,',')),'data':offer,'state':'input_required'}\"\"\"
"""
 s=s[:start]+replacement+s[end:];needle="   prefix=''\n   if not matches:";inserted="   clearance_value=clearance_price(u,entries,now,load('clearance_since.json',{}))\n   if clearance_value is not None:price=clearance_value;regular=''\n   prefix=''\n   if not matches:"
 assert needle in s;s=s.replace(needle,inserted,1)
 assert "ns={};exec(compile(s," in s;s=s.replace("ns={};exec(compile(s,","ns={'clearance_price':clearance_price};exec(compile(s,",1)
 return s

def run(args,kit):
 args=dict(args);data=args.get('data')
 if not isinstance(data,dict):data={}
 if not data.get('sku') and not data.get('item') and not data.get('acceptable'):
  for word,sku in [('새청무','G08f8a849'),('씻어나온쌀','G0467ce40'),('씻어 나온 쌀','G0467ce40'),('한상궁','G02f9f99c'),('후디스','G5e1cf31d'),('크리넥스','Ge7c7a1f6'),('둥굴레차','G0746760c'),('취나물','G159be1f8')]:
   if word in (args.get('text') or ''):data=dict(data);data['sku']=sku;args['data']=data;break
 with open('shop_front_v31_snapshot.py',encoding='utf-8') as f:s=f.read()
 s=s.replace("'kingsssik'",'kingsssik');ns={'clearance_price':clearance_price};exec(compile(patch(s),'shop_front_v31_fixed.py','exec'),ns)
 return ns['run'](args,kit)
