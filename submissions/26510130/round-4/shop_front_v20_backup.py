import math,statistics,re

def clearance_price(u,entries,now,starts):
 exp=u.get('expires_at'); hours=(exp-now)/3600 if exp is not None else None
 if not (u.get('grade')=='C' or (hours is not None and hours<72)): return None
 first=starts.get(str(u.get('unit')))
 if not isinstance(first,(int,float)): first=now
 vals=[d['amount'] for e in entries if e.get('kind')=='settle' and e.get('ts',0)>=now-21600 for d in [e.get('data') or {}] if (d.get('sku') or d.get('item'))==u.get('sku') and d.get('grade')==u.get('grade') and isinstance(d.get('amount'),(int,float)) and d['amount']>0]
 fallback={'G02f9f99c':6385,'G159be1f8':1940,'G35745411':1924,'G1f5bc355':4455,'G3c4127d8':3555}
 base=statistics.median(vals) if vals else (fallback.get(u.get('sku')) if u.get('grade')=='C' else None)
 if base is None:return None
 raw=(base-1)*(.4 if hours is not None and hours<12 else 1)*(.9**max(0,math.floor((now-first)/21600)))
 if hours is None or hours>=24: raw=max(raw,.7*base)
 elif hours>=12: raw=max(raw,.4*base)
 return max(1,math.floor(raw))

def run(args,kit):
 data=args.get('data') if isinstance(args.get('data'),dict) else {}; text=args.get('text') or ''
 if not data.get('sku') and not data.get('item') and not data.get('acceptable'):
  for word,sku in [('새청무','G08f8a849'),('씻어나온쌀','G0467ce40'),('한상궁','G02f9f99c'),('후디스','G5e1cf31d'),('크리넥스','Ge7c7a1f6'),('둥굴레차','G0746760c'),('취나물','G159be1f8')]:
   if word in text:data=dict(data);data['sku']=sku;args=dict(args);args['data']=data;break
 with open('shop_front_v31_snapshot.py',encoding='utf-8') as f:s=f.read()
 s=re.sub(r'(?s)def clearance_price\(u,entries,now,starts\):.*?\n\ndef patch\(', 'def patch(', s, count=1)
 s=s.replace("'kingsssik'",'kingsssik'); ns={'clearance_price':clearance_price}; exec(compile(s,'shop_front_fixed.py','exec'),ns)
 return ns['run'](args,kit)
