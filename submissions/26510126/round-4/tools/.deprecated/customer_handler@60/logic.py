import json,re,time

def load(p,d):
 try:return json.load(open(p,encoding='utf-8'))
 except:return d

def toks(s): return set(re.findall(r'[가-힣A-Za-z0-9]+',str(s).lower()))
def flat(x):
 if isinstance(x,list):
  z=[]
  for a in x:z+=flat(a)
  return z
 if isinstance(x,dict):
  if any(k in x for k in ('sku','unit','unit_id','product_id','code')): return [x]
  z=[]
  for v in x.values():
   if isinstance(v,(dict,list)):z+=flat(v)
  return z
 return []
def sid(x): return str(next((x.get(k) for k in ('sku','sku_id','product_id','code','id') if x.get(k)!=None),''))
def run(a,kit):
 if a.get('audit'):
  after=int(a.get('after',0)); lines=[]
  try:
   for raw in open('logs/talk.jsonl',encoding='utf-8'):
    try:
     x=json.loads(raw)
     if float(x.get('ts',0))>=after: lines.append(x)
    except: pass
  except Exception as e:return {'ok':False,'error':str(e)}
  card=load('test_card.json',load('card.json',{})); names=[]
  for v in flat(card.get('stock',card.get('inventory',card))):
   n=v.get('name') or v.get('title') or v.get('item') or v.get('product_name')
   if n:names.append(n)
  wrong=[];missing=0;details=[]
  for x in lines:
   text=x.get('text') or x.get('message') or x.get('content') or ''
   hits=[n for n in names if any(len(t)>=2 and t in toks(n) for t in toks(text))]
   expected=hits[0] if hits else None
   out=x.get('checkout_item') or x.get('item') or x.get('sku')
   if isinstance(x.get('data'),dict):out=x['data'].get('item') or x['data'].get('sku') or out
   wants=any(k in text for k in ('결제서','구매','사고','서명','살게','사겠'))
   if expected and out and str(out) not in expected and not any(str(out)==str(n) for n in hits): wrong.append({'line':text,'expected':expected,'checkout':out})
   elif expected and wants and not out: missing+=1
   details.append({'text':text,'found':expected or '없음','checkout':out or '없음'})
  return {'ok':True,'lines':len(lines),'different_checkout_lines':len(wrong),'inventory_without_checkout_lines':missing,'wrong':wrong,'details':details}
 text=str(a.get('text','')); card=load('test_card.json' if kit.testing else 'card.json',{}); rows=flat(card.get('stock',card.get('inventory',card))); q=toks(text)-{'구매','사고싶어요','사고','주세요','원해요','상품','문의','신선한','국내산','가정용','특','대','중','소','소량','kg','등급','결제서','없이','보내지','마'}
 cand=[]
 for r in rows:
  n=r.get('name') or r.get('title') or r.get('item') or r.get('product_name') or ''
  if any(len(t)>=2 and (t in toks(n) or any(t in y or y in t for y in toks(n))) for t in q):cand.append((n,r))
 if not cand:return {'reply':'요청하신 품목은 현재 재고가 없습니다.','state':'completed'}
 n,r=cand[0];sku=sid(r);unit=r.get('unit') or r.get('unit_id');cost=float(r.get('cost') or r.get('unit_cost') or 0);price=max(int((cost+210)/.99)+1,0);now=int(time.time())
 if any(z in text for z in ('결제서 보내지 마','결제서 없이','예약하지 마','잠금하지 마')):return {'reply':f'{n} 재고가 있습니다. 결제서와 예약은 보내지 않았습니다.','state':'completed'}
 p='test_checkout_locks.json' if kit.testing else 'checkout_locks.json';locks=load(p,{})
 if a.get('claimed_from') and unit: locks[unit]={'time':now,'customer':a['claimed_from'],'sku':sku};json.dump(locks,open(p,'w'),ensure_ascii=False)
 pay={'id':sku+'-'+str(now),'shop':'thisjonghoon','shop_url':kit.shop_url,'item':sku,'unit':unit,'price':price,'task':'settle','currency':'credits','iat':now,'claim':{'sku':sku,'quantity':1}}
 return {'reply':f'{n} {price}크레딧입니다. 등급 {r.get("grade") or "미확인"}, 인증서 등급 미확인, 잔여시간 {r.get("expiry") or "미확인"}입니다.','data':{'checkout_jwt':kit.sign_jwt(pay,'shop'),'item':sku,'unit':unit,'price':price,'floor':price},'state':'completed'}