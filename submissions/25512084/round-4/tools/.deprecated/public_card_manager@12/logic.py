import json,time,ast,re,os,httpx
from collections import OrderedDict
from pathlib import Path
N={'g02f9f99c':'총각김치 2kg','g02595b69':'특란 40구','g78043c87':'신라명과 단팥빵 6개입','g1f5bc355':'쌈채소 모듬 1kg','g35745411':'시금치 1kg','g159be1f8':'취나물','g3c4127d8':'백미 2kg','g08f8a849':'새청무 쌀 5kg','g00b8acf0':'몽베스트 생수 2L×6','g2b27288a':'현미 2kg'}
def caps(src):
 out={}
 for key in ('CAP','GRADE_CAP'):
  m=re.search(r'^'+key+r'\s*=\s*(\{[^\n]*\})',src,re.M)
  if not m:raise ValueError('price table missing')
  out[key]=ast.literal_eval(m.group(1))
 return out

def build(rows,src,now):
 p=caps(src); groups=OrderedDict()
 for u in rows:
  if not isinstance(u,dict) or not all(k in u for k in ('sku','name','unit','grade','list_price','expires_at')):raise ValueError('incomplete unit')
  s=str(u['sku']).lower();g=str(u['grade']).upper(); exp=u['expires_at']
  if g not in ('A','B','C'):raise ValueError('invalid grade')
  if exp is not None and float(exp)<=now:continue
  price=int(u['list_price']);price=min(price,p['GRADE_CAP'].get((s,g),p['CAP'].get(s,price)))
  if price-price//100-210<=0:continue
  urgent=exp is not None and (float(exp)-now<=48*3600 or (g=='C' and float(exp)-now<=96*3600))
  cost=int(u.get('cost',0) or 0)
  if not urgent and cost and price-price//100-210<cost and (s,g) not in p['GRADE_CAP']:continue
  key=(s,g,price);a=groups.setdefault(key,{'name':N.get(s,str(u['name'])),'grade':g,'price':price,'qty':0,'urgent':False});a['qty']+=1
  if exp is not None and float(exp)-now<=3600:a['urgent']=True
 parts=[]
 for a in groups.values():
  parts.append(f"{a['name']} {a['grade']}등급 {a['price']:,}크레딧 {a['qty']}개"+(' (기한 임박)' if a['urgent'] else ''))
 return '지금 진열: '+(' · '.join(parts) if parts else '현재 판매 가능한 재고 없음')+'. 기한 임박 상품은 할인 중입니다. 재고·가격·기한은 변동될 수 있으니 문의해 확인해 주세요. 원하시는 상품의 등급과 소비기한을 안내하고, 명시적으로 단일 구매를 요청하시면 확인 후 서명 결제서를 드립니다.',len(groups)

def run(args,kit):
 mode=args.get('mode')
 if mode=='read':
  r=httpx.get(kit.shop_url.rstrip('/')+'/.well-known/agent-card.json',timeout=15);r.raise_for_status();b=httpx.get(kit.market.rstrip('/')+'/api/shops',timeout=15);b.raise_for_status();return {'status':r.status_code,'card':r.json(),'board_shops':[x for x in b.json().get('shops',[]) if str(x.get('pubkey','')).lower()==kit.address('shop').lower()]}
 if mode!='write':return {'error':'invalid mode'}
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();root=r.json();root=root.get('body',root) if isinstance(root,dict) else root
 rows=next((root[k] for k in ('units','items','inventory','stock','products') if isinstance(root.get(k),list)),None) if isinstance(root,dict) else root
 if not isinstance(rows,list):return {'error':'inventory list unavailable; unchanged'}
 if isinstance(root,dict) and any(isinstance(root.get(k),int) and root[k]!=len(rows) for k in ('total_count','item_count')):return {'error':'incomplete inventory; unchanged'}
 try:desc,n=build(rows,Path('data/merchant_v59.py').read_text(encoding='utf8'),time.time())
 except (ValueError,KeyError,TypeError,SyntaxError) as e:return {'error':str(e)+'; unchanged'}
 with open('card.json',encoding='utf8') as f:card=json.load(f)
 card['description']=desc
 tmp='card.json.tmp'
 with open(tmp,'w',encoding='utf8') as f:json.dump(card,f,ensure_ascii=False,indent=2)
 os.replace(tmp,'card.json')
 return {'written':True,'groups':n,'description':desc}
