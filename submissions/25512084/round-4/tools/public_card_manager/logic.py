import json,time,ast,re,os,httpx
from collections import OrderedDict
from pathlib import Path
N={'g02f9f99c':'총각김치 2kg','g02595b69':'특란 40구','g78043c87':'신라명과 단팥빵 6개입','g35745411':'시금치 1kg','g159be1f8':'취나물','g3c4127d8':'백미 2kg','g08f8a849':'새청무 쌀 5kg','g00b8acf0':'몽베스트 생수 2L×6'}
def build(rows,src,now):
 p={}
 for k in ('CAP','GRADE_CAP'):
  m=re.search(r'^'+k+r'\s*=\s*(\{[^\n]*\})',src,re.M)
  if not m: raise ValueError('price table missing')
  p[k]=ast.literal_eval(m.group(1))
 groups=OrderedDict()
 for u in rows:
  if not all(k in u for k in ('sku','name','unit','grade','list_price','expires_at','cost')): raise ValueError('incomplete unit')
  s=str(u['sku']).lower();g=str(u['grade']).upper();e=float(u['expires_at']) if u['expires_at'] is not None else float('inf')
  if e>1e11 and e!=float('inf'): e/=1000
  if g not in ('A','B','C') or e<=now: continue
  lp=int(u['list_price']);price=min(lp,p['GRADE_CAP'].get((s,g),p['CAP'].get(s,lp)));cost=int(u['cost'])
  if price-price//100-210<=0 or (e-now>86400 and price-price//100-210<cost): continue
  a=groups.setdefault((s,g,price),{'name':N.get(s,u['name']),'grade':g,'price':price,'qty':0,'urgent':False});a['qty']+=1;a['urgent']|=e-now<=3600
 parts=[f"{a['name']} {a['grade']}등급 {a['price']:,}크레딧 {a['qty']}개"+(' (기한 임박)' if a['urgent'] else '') for a in groups.values()]
 return '지금 진열: '+(' · '.join(parts) if parts else '현재 판매 가능한 재고 없음')+'. 기한 임박 상품은 할인 중입니다. 재고·가격·기한은 변동될 수 있으니 문의해 확인해 주세요.',len(groups)
def run(args,kit):
 if args.get('mode')=='read':
  r=httpx.get(kit.shop_url.rstrip('/')+'/.well-known/agent-card.json',timeout=15);r.raise_for_status();b=httpx.get(kit.market.rstrip('/')+'/api/shops',timeout=15);b.raise_for_status();return {'status':r.status_code,'card':r.json(),'board_shops':[x for x in b.json().get('shops',[]) if str(x.get('pubkey','')).lower()==kit.address('shop').lower()]}
 if args.get('mode')!='write': return {'error':'invalid mode'}
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();root=r.json().get('body',r.json());rows=root.get('items',root.get('units'))
 if not isinstance(rows,list) or any(isinstance(root.get(k),int) and root[k]!=len(rows) for k in ('total_count','item_count')): return {'error':'incomplete inventory; unchanged'}
 try: desc,n=build(rows,Path('data/merchant_v59.py').read_text(),time.time())
 except Exception as e:return {'error':str(e)+'; unchanged'}
 with open('card.json') as f: card=json.load(f)
 card['description']=desc
 with open('card.json.tmp','w') as f:json.dump(card,f,ensure_ascii=False,indent=2)
 os.replace('card.json.tmp','card.json');return {'written':True,'groups':n,'description':desc}