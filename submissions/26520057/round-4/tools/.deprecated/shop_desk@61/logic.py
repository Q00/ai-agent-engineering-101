import json,re,os,time,math,httpx
LLM='http://127.0.0.1:47200/v1/chat/completions'
STOP={'안녕하세요','있나요','재고','가격','등급','소비기한','부탁','주세요','부탁드려요','영수증','서명','국내산','가정용','필요','합니다','확인','다시','지금','실제','결제','상태','표시','미개봉','사려고','알려주세요','있으면','오늘','현재','정확한','각각','상품','품목','가게','지갑','손님','유통기한','가능','판매','구매','신선','적당한','먼저','함께','같은','정도','찾고','찾습니다','있어요'}
PART=('에서','하고','이나','이랑','으로','부터','까지','과','와','이','가','을','를','은','는','도','랑','나','로','만','의','요')
GR={'A':0,'B':1,'C':2}
CLEAR={'G000f6cda'}
HOLD='customers/_held.json'
def hl(u):
 try:return (float(u.get('expires_at'))-time.time())/3600
 except:return None
def rnd(x):return int(math.ceil(x/100.0)*100)
def pr(u,lp=0):
 c=float(u.get('cost') or 0)
 if u.get('sku') in CLEAR:return rnd(c*0.6)
 p=rnd((c*1.45+210)/0.99);fl=rnd((c*1.03+210)/0.99)
 if lp:p=min(p,max(fl,rnd(lp*0.69)))
 h=hl(u)
 if h is not None and h<12:p=max(fl,rnd(p*0.85))
 return p
def norm(w):
 for x in PART:
  if w.endswith(x) and len(w)-len(x)>=2:return w[:-len(x)]
 return w
def book(who,rec=None):
 p='customers/'+re.sub(r'[^\w-]','_',who)[:40]+'.json'
 try:d=json.load(open(p))
 except:d={'visits':[]}
 if rec:os.makedirs('customers',exist_ok=True);d['visits']=(d['visits']+[rec])[-20:];json.dump(d,open(p,'w'),ensure_ascii=False)
 return d['visits']
def run(args,kit):
 t=str(args.get('text') or '');who=str(args.get('claimed_from') or '손님');now=time.time()
 us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
 us=[u for u in us if hl(u) is None or hl(u)>0.5]
 try:H=json.load(open(HOLD))
 except:H={}
 H={k:v for k,v in H.items() if isinstance(v,dict) and now-v.get('ts',0)<600}
 us=[u for u in us if u.get('unit') not in H or H[u['unit']].get('who')==who]
 try:
  cat=httpx.get(kit.market+'/api/catalog',timeout=8).json();cat=cat.get('items',cat) if isinstance(cat,dict) else cat;LP={x['sku']:float(x.get('list_price') or 0) for x in cat if isinstance(x,dict) and x.get('sku')}
 except:LP={}
 sk={'G'+x[1:].lower() for x in re.findall(r'(?i)G[0-9a-f]{8}',t)};ws=[]
 for w in re.findall(r'[가-힣]{2,}',t):
  w=norm(w)
  if w not in STOP and w not in ws:ws.append(w)
 G={}
 for u in us:G.setdefault(u['sku'],[]).append(u)
 sc=lambda s:sum(1 for w in ws if w in G[s][0]['name']);picks=[s for s in G if s in sk]
 if not picks:
  for w in ws:
   c=[s for s in G if w in G[s][0]['name']]
   if c:
    b=max(c,key=lambda s:(sc(s),len(G[s])));picks += [b] if b not in picks else []
   if len(picks)>=3:break
 past=book(who);js=[];items=[]
 for s in picks[:3]:
  g=sorted(G[s],key=lambda u:(GR.get(u.get('grade'),3),-(hl(u) if hl(u) is not None else 1e9)));p=pr(g[0],LP.get(s,0));u=g[0];k=u['unit']+'-'+str(int(time.time()*1000));js.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'));H[u['unit']]={'who':who,'ts':int(now)};items.append({'상품':u['name'],'SKU':s,'개수':1,'개당':p,'등급':u.get('grade'),'소비기한_시간':int(hl(u)) if hl(u) is not None else None})
 if items:
  plain=' / '.join(x['상품']+' '+str(x['개당'])+'크레딧, '+str(x['등급'])+'등급' for x in items)+'입니다. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.';json.dump(H,open(HOLD,'w'))
 else:plain='죄송합니다, 찾으시는 상품은 지금 없습니다.'
 out={'text':plain}
 if js:out['data']={'checkout_jwt':js[0],'checkout_jwts':js}
 return out