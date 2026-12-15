import asyncio,fcntl,hashlib,json,os,re,time,uuid
from datetime import datetime,timezone,timedelta
from pathlib import Path
import httpx
D=Path('data'); BASE='https://market.ourolabs.ai/api/'; SKU=r'g[0-9a-f]{8}'
W='냉장고 냉동고 건조기 청소기 전자레인지 tv 텔레비전 모니터 에어컨 선풍기 제습기 가습기 공기청정기 난방기 히터 온풍기 소파 매트리스 침대 침구 이불 커튼 러그 수납장 책상 테이블 식탁 의자 스피커 카메라 컴퓨터'.split()
C=('가구/침구>','생활가전>','음향/영상/카메라>','컴퓨터>','냉방/난방>')
SIZE=r'\d{1,4}\s*(?:l\b|리터|인치|kg\b)'
def out(s,state='input_required',**kw):return dict(reply=s,state=state,**kw)
def scope(u):return u['kind']=='goods' and u['category'].startswith(C)
def policy():return json.loads((D/'policy.json').read_text())
def add(file,row):
 with (D/file).open('a',encoding='utf8') as f:
  f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
async def lookup(c,q):
 async with c.stream('GET',BASE+'catalog',headers={'Accept-Encoding':'identity'}) as r:
  r.raise_for_status();b=bytearray()
  async for chunk in r.aiter_bytes():
   if len(b)+len(chunk)>4194304:raise ValueError('catalog size')
   b.extend(chunk)
 x=json.loads(b)
 if isinstance(x,dict):x=next((x[v] for v in ('items','catalog','skus','products') if isinstance(x.get(v),(list,dict))),x)
 if isinstance(x,dict):x=[{**v,'sku':v.get('sku',k)} for k,v in x.items() if isinstance(v,dict)]
 if not isinstance(x,list) or not x:raise ValueError('catalog shape')
 rows=[u for u in x if isinstance(u,dict) and str(u.get('sku',u.get('id',''))).casefold()==q]
 if len(rows)>1:raise ValueError('catalog duplicate')
 return rows[0] if rows else None
async def parse(c,s):
 p={'purpose':'parse','response_format':{'type':'json_object'},'messages':[{'role':'system','content':'자료에서 item, budget, conditions를 JSON으로 추출. item 후보: '+','.join(W)+'. budget은 정수 원. conditions는 규격 문자열 배열.'},{'role':'user','content':s}]}
 try:
  r=await asyncio.wait_for(c.post('http://127.0.0.1:9100/v1/chat/completions',json=p),8);r.raise_for_status()
  x=json.loads(r.json()['choices'][0]['message']['content']);return x if isinstance(x,dict) else {}
 except (httpx.HTTPError,asyncio.TimeoutError,ValueError,TypeError,KeyError,IndexError):return {}
def price(u,p,t,b):
 f,a=p['fixed'],p['adjustable'];r,c,at=[u[k] for k in ('list_price','cost','supplied_at')]
 if any(type(x)!=int for x in (r,c,at)) or not 0<c<=r or t<at:return None
 age=t-at;mid=age>=a['first_markdown_hours']*3600;cap=r*f['retail_cap_pct']//100
 pct=f['late_pct_of_retail'] if age>=f['late_markdown_hours']*3600 else f['first_markdown_pct_of_retail'] if mid else f['retail_cap_pct']
 ceil=lambda x,y:(x+y-1)//y
 floor=ceil(100*(c+f['fee_flat']+ceil(c*f['holding_bp_per_hour']*age,36000000)),100-f['fee_pct']-f['refund_risk_pct'])
 if age>=f['clear_before_hours']*3600 and floor>=cap:return None
 ask=max(floor,r*pct//100);low=max(floor,0 if mid else ceil(r*a['haggle_pct'],100))
 if b is not None and b<ask:
  if b<low:return None
  ask=low
 return ask if ask<=cap else None
def choose(d,p,q,b,t,intent,k,terms):
 f=p['fixed'];h=f['warranty_hours'];l=D/'checkout_locks.json';rows={}
 try:held=json.loads(l.read_text())
 except FileNotFoundError:held={}
 if not isinstance(held,dict) or any(type(v['expires_at'])!=int or v['expires_at']<=0 for v in held.values()):raise ValueError('invalid locks')
 for u in d['units']:
  sku,name=u['sku'],u['name'];x=name.casefold().replace(' ','')
  if not scope(u) or u['grade'] not in ('A','B','C') or held.get(u['unit'],{}).get('expires_at',0)>t:continue
  if (q!=sku.casefold() if re.fullmatch(SKU,q) else q not in name.casefold()) or any(y not in x for y in terms):continue
  n=price(u,p,t,b)
  if n is not None:rows.setdefault(sku,(u,n,f'{name} ({sku}) / 현재 {u["grade"]}등급 / {n:,}원 / {h}시간 보증 포함'))
 if not rows:return None
 if not intent or len(rows)!=1:return out('\n'.join(x[2] for x in list(rows.values())[:3]))
 u,n,msg=next(iter(rows.values()));i=uuid.uuid4().hex;end=t+f['checkout_unknown_order_seconds']
 held[u['unit']]={'expires_at':end,'checkout_id':i}
 with l.with_suffix('.tmp').open('w') as g:json.dump(held,g);g.flush();os.fsync(g.fileno())
 os.replace(l.with_suffix('.tmp'),l)
 jwt=k.sign_jwt(dict(id=i,task=i,shop=k.name,shop_url=k.shop_url,item=u['sku'],unit=u['unit'],cert=u['cert'],price=n,claim=u['grade'],warranty_hours=h,private=f['private_sales'],currency='credits',iat=t),'shop')
 add('checkouts.jsonl',dict(at=t,expires_at=end,id=i,unit=u['unit'],sku=u['sku'],price=n,digest=hashlib.sha256(jwt.encode()).hexdigest()))
 return out(msg,'completed',data={'checkout_jwt':jwt})
async def handle(a,k,c):
 s=str(a.get('text') or '')[:1000].strip().casefold();z=a.get('data');z=z if isinstance(z,dict) else {}
 if re.search('환불|이중.?입금|결제.?오류|받은.{0,8}고장|배송.?불만|항의|불량',s):return {'defer':True}
 codes=set(re.findall(r'(?<![a-z0-9])'+SKU+r'(?![a-z0-9])',s));code=str(z.get('sku','')).strip().casefold()
 if re.fullmatch(SKU,code):codes.add(code)
 if len(codes)>1:return out('원하시는 상품 코드 하나를 알려 주세요.')
 exact=next(iter(codes),'');q=exact or next((x for x in W if x in s),'')
 intent=bool(re.search(r'(?:구매하겠습니다|사겠습니다|살게요|구매할게요|결제서(?:를)?\s*(?:주세요|보내\s*주세요|발행해\s*주세요))[.!\s]*$',s)) or bool(exact and z.get('action')=='buy' and exact==code)
 if re.search(r'\?|않|취소|안\s*(?:살|사[겠고]|구매)|말아|보류|(?:사겠|살게|구매하겠)지만',s):intent=False
 if exact:
  u=await lookup(c,exact)
  if u is None:return out('해당 상품 코드는 시장 카탈로그에서 찾을 수 없습니다.','completed')
  if not scope(u):return out('가구·가전 전문점으로 문의하신 품목은 취급하지 않습니다.','completed')
 elif not q and re.search('계란|달걀|취나물|둥굴레|김치|쌀|우유|사과|식품',s):return out('가구·가전 전문점으로 식품은 판매하지 않습니다.','completed')
 elif not q and re.search('주전자|세탁기|다리미|스마트폰|노트북',s):return out('문의하신 품목은 취급하지 않습니다.','completed')
 m=re.search(r'(\d[\d,]*)\s*(만\s*)?원',s);b=int(m[1].replace(',',''))*(10000 if m[2] else 1) if m else None
 norm=lambda x:x.lower().replace(' ','').replace('리터','l');terms=[norm(v) for v in re.findall(SIZE,s)]
 if not q and not intent and s:
  x=await parse(c,s);q=x.get('item') if x.get('item') in W else '';v=x.get('budget');b=v if b is None and type(v)==int and 0<v<=100000000 else b
  if isinstance(x.get('conditions'),list):terms.extend(norm(v) for v in x['conditions'][:4] if isinstance(v,str) and re.fullmatch(SIZE,v.lower()))
 if not q:return out('어떤 가구나 가전이 필요하신지와 예산을 알려 주세요. 상품 코드가 있으면 함께 말씀해 주세요.')
 p=policy()
 async def inventory():
  r=await c.get(BASE+'inventory',headers={'Authorization':'Bearer '+k.token('shop')});r.raise_for_status();return r.json()
 if intent:
  with (D/'checkout_locks.lock').open('a') as l:
   fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB);d=await inventory();t=int(time.time());ans=choose(d,p,q,b,t,True,k,terms)
 else:
  d=await inventory();t=int(time.time());ans=choose(d,p,q,b,t,False,k,terms)
 if ans:return ans
 add('inquiries.jsonl',dict(at=t,item=q,budget=b,terms=terms,claimed_from=str(a.get('claimed_from') or '')[:100]))
 w=d['restock'];next_at=datetime.fromtimestamp(w['opens_at'],timezone(timedelta(hours=9))).strftime('%m/%d %H:%M KST')
 suffix='도매 창은 열려 있으나 해당 품목 입고는 미정입니다.' if w['open'] else f'다음 도매 창은 {next_at}이며 해당 품목 입고는 미정입니다.'
 return out('지금 판매 가능한 해당 품목이 없습니다. '+suffix)
async def start(a,k):
 try:
  async with httpx.AsyncClient(timeout=6,trust_env=False,follow_redirects=False) as c:return await asyncio.wait_for(handle(a,k,c),25)
 except Exception:return out('지금 재고나 결제서를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.')
def run(args,kit):return asyncio.run(start(args,kit))
