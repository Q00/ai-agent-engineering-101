import json,os,httpx

def run(args,kit):
 path='data/customer_history.json'
 if args.get('mode')=='summary':
  if not os.path.exists(path): return {'status':'not_synced'}
  with open(path,encoding='utf8') as f: x=json.load(f)
  return {'last_seq':x['last_seq'],'count':len(x['sales']),'sales':x['sales'][-20:],'notice':'장부의 buyer 이름은 현재 발신자 신원 증명이 아닙니다.'}
 c=httpx.Client(timeout=25); after=0; entries=[]
 for _ in range(1000):
  r=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':after}); r.raise_for_status(); x=r.json()
  b=x if isinstance(x,list) else next((x[k] for k in ('entries','ledger','items','results') if isinstance(x.get(k),list)),[])
  if not b: break
  entries.extend(b); n=max(int(e['seq']) for e in b if 'seq' in e)
  if n<=after: raise ValueError('pagination stalled')
  after=n
  if len(b)<200: break
 else: raise ValueError('pagination limit')
 wallet=kit.address('shop').lower(); urls={kit.shop_url.rstrip('/')}
 for e in entries:
  d=e.get('data') or {}
  if e.get('kind')=='join' and str(d.get('pubkey','')).lower()==wallet and d.get('url'): urls.add(d['url'].rstrip('/'))
 sales=[]
 for e in entries:
  d=e.get('data') or {}
  if 'settle' not in str(e.get('kind','')).lower() or str(d.get('shop','')).rstrip('/') not in urls: continue
  sales.append({'seq':e.get('seq'),'buyer_label_unverified':d.get('buyer'),'order':d.get('order'),'sku':d.get('sku'),'grade':d.get('grade'),'amount':d.get('amount'),'tx_hash':d.get('tx_hash'),'checkout_hash':d.get('checkout_hash'),'sealed':bool(d.get('sealed'))})
 os.makedirs('data',exist_ok=True)
 with open(path,'w',encoding='utf8') as f: json.dump({'last_seq':after,'sales':sales},f,ensure_ascii=False)
 return {'last_seq':after,'count':len(sales),'sealed_count':sum(s['sealed'] for s in sales),'notice':'구매자 이름은 발신자 신원 증명이 아닙니다.'}
