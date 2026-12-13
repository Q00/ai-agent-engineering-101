import base64,collections,concurrent.futures,hashlib,json,os,re,time
from pathlib import Path
import httpx
D=Path('data');KINDS={'owner_decision','snapshot','learning','radar'}
PLAY='가구·가전 전문점. 정가 출발·A등급 입고·72시간 보증. 거래는 드물어 이틀 단위로 평가. 실제 가전 수요 위주, 침구 과잉 금지. 품절은 솔직히 알리고 대체품은 요청 시만 권한다.'
ITEMS='냉장고 냉동고 건조기 청소기 전자레인지 TV 에어컨 선풍기 제습기 가습기 공기청정기 소파 매트리스 침대 침구 이불 수납장 책상 테이블 식탁 의자 세탁기 밥솥 식기세척기'.split()
NEED=re.compile('고장|망가|수리|바꿔|교체|갖고 싶|사고 싶|사야|필요')
B='https://market.ourolabs.ai/api/';RPC='https://rpc-testnet.maroo.io'
HASH=re.compile(r'0x[0-9a-f]{64}');SKU=re.compile(r'G[0-9a-f]{8}')
ERR=(httpx.HTTPError,ValueError,TypeError,KeyError,IndexError,OSError,AttributeError)
def load(path,cap):
 try:
  with path.open('rb') as f:
   size=f.seek(0,2);start=max(0,size-cap);f.seek(start)
   if start:f.readline()
   buf=f.read(cap)
 except FileNotFoundError:return [],False,False
 out=[];bad=False
 for line in buf.splitlines():
  try:
   x=json.loads(line)
   if not isinstance(x,dict):raise ValueError()
   out.append(x)
  except (ValueError,UnicodeError):bad=True
 return out,not start and not bad,not bad
def tail(path,n):return list(reversed(load(path,65536)[0][-n:]))
def record(kind,text,facts,kit):
 if kind not in KINDS or not isinstance(text,str) or not 0<len(text.strip())<=1000 or not isinstance(facts,dict):return {'ok':False,'error':'invalid_record'}
 row=dict(at=int(time.time()),kind=kind,text=text.strip(),facts=facts);b=(json.dumps(row,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n').encode()
 if len(b)>4096:return {'ok':False,'error':'record_too_long'}
 if not kit.testing:
  fd=os.open(D/'journal.jsonl',os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600)
  try:
   if os.write(fd,b)!=len(b):raise OSError('incomplete journal write')
   os.fsync(fd)
  finally:os.close(fd)
 return {'ok':True,'entry':row,'persisted':not kit.testing}
def groups(x):
 s=str(x).casefold();parts={i for i in ITEMS if (re.search(r'(?<![a-z])tv(?![a-z])',s) if i=='TV' else i in s)}
 if '공기청정기' in parts:parts.discard('청소기')
 if '매트리스' in parts:parts.discard('침대')
 if '이불' in parts:parts.discard('침구')
 return parts
def inquiry_counts(rows,now):
 h=collections.Counter();t=collections.Counter();unclassified=0;last=set()
 for x in rows:
  at=x.get('at');sender=x.get('claimed_from');item=x.get('item')
  if type(at) not in (int,float) or not now-10800<at<=now or str(sender).startswith('Kiro-내부-') or not isinstance(item,str):continue
  g=groups(item)
  if len(g)!=1:unclassified+=1;continue
  key=(at,str(sender),item)
  if key in last:continue
  last.add(key);j=next(iter(g));t[j]+=1
  if at>now-3600:h[j]+=1
 return h,t,unclassified
def unique_index(rows,key,val):
 out={};bad=set()
 for row in rows:
  pair=val(row);idx=key(row)
  if idx is None or pair is None:continue
  if idx in out and out[idx]!=pair:bad.add(idx)
  out[idx]=pair
 return {i:x for i,x in out.items() if i not in bad}
def costs(rows):
 z=[]
 for r in rows:
  u=r.get('units');n=r.get('total')
  if r.get('state')=='stocked' and isinstance(u,list) and len(u)==1 and isinstance(u[0],str) and isinstance(r.get('sku'),str) and type(n) is int and n>0:z.append(dict(unit=u[0],sku=r['sku'],total=n))
 return unique_index(z,lambda x:x['unit'],lambda x:(x['sku'],x['total']))
def checkout_index(rows):
 return unique_index(rows,lambda x:x.get('digest') if isinstance(x.get('digest'),str) else None,lambda x:(x['unit'],x['sku'],x['price']) if isinstance(x.get('unit'),str) and isinstance(x.get('sku'),str) and type(x.get('price')) is int else None)
def verify(pub,seal,cks,cost,tx,receipt,addr,wei,kit):
 d=seal['data'];q=pub['data'];s=seal['sealed']
 if seal['seq']!=pub['seq'] or seal['kind']!='settle' or d['order']!=q['order'] or d['shop'].rstrip('/')!=q['shop'].rstrip('/') or s!=q['sealed'] or hashlib.sha256(seal['salt'].encode()+kit.canon(d)).hexdigest()!=s:raise ValueError('seal')
 dg=d['checkout_hash'];hh=base64.urlsafe_b64decode(dg+'='*(-len(dg)%4)).hex();unit=d['unit'];sku=d['sku'];amt=d['amount'];fee=d['shop_fee'];tid=d['tx_hash'].lower()
 if cks.get(hh)!=(unit,sku,amt) or not SKU.fullmatch(sku) or type(amt) is not int or type(fee) is not int or not 0<=fee<amt or not HASH.fullmatch(tid):raise ValueError('checkout')
 v=int(tx['value'],16)
 if tx['hash'].lower()!=tid or receipt['transactionHash'].lower()!=tid or tx['to'].lower()!=addr or receipt['to'].lower()!=addr or tx['from'].lower()!=receipt['from'].lower() or tx['from'].lower()==addr or not receipt['blockHash'] or tx['blockHash']!=receipt['blockHash'] or int(receipt['status'],16)!=1 or tx['input'].lower()!='0x'+hh or v!=(amt-fee)*wei:raise ValueError('transfer')
 c=cost.get(unit);p=v//wei-c[1] if c and c[0]==sku else None
 g=groups(d['name']);return (next(iter(g)) if len(g)==1 else None,sku,p,tid,unit)
def aggregate(inq,sales,units,now,threshold,ais,complete,restock):
 h,t,unknown=inquiry_counts(inq,now);stock=collections.Counter();s=collections.defaultdict(list)
 for u in units:
  for j in groups(u['name']):stock[j]+=1
 st=collections.Counter(u['sku'] for u in units)
 for j,sku,p,_,_ in sales:
  if j:s[j].append((sku,p))
 out=[];candidates=[]
 for j in sorted(set(t)|set(stock)|set(s),key=lambda j:(-h[j],-t[j],j)):
  vals=[p for _,p in s[j] if p is not None];out.append([j,h[j],t[j],stock[j],len(s[j]),len(vals),sum(vals)//len(vals) if vals else None])
  if not (complete and ais and threshold and not stock[j] and h[j]>=threshold[0]):continue
  by=collections.defaultdict(list)
  for sku,p in s[j]:by[sku].append(p)
  for sku,v in by.items():
   if not st[sku] and all(p is not None for p in v) and sum(v)>=threshold[1]*len(v):candidates.append(dict(item=j,sku=sku,inquiries_1h=h[j],verified_sales=len(v),profit_per_unit=sum(v)//len(v),demand_scope='품목군',window_opens_at=restock.get('opens_at')))
 candidates.sort(key=lambda x:(-x['inquiries_1h'],-x['profit_per_unit'],x['sku']))
 return dict(columns=['품목군','문의 1h','문의 3h','현재 재고','입금 검증 판매 3h','원가 확인 판매 3h','확인 건 평균 이익'],rows=out,next_wholesale_candidates=candidates,unclassified_inquiries=unknown,caveat='기록된 문의 횟수이며 고유 손님 수가 아님. 품목군 문의는 특정 SKU 선호로 보지 않음. 이익은 실입금−확정 단일품 입고 총액(환불·후속 보관비 차감 전). 후보는 견적 심사 대상일 뿐.')
def signals(c,k,now,threshold):
 h={'Authorization':'Bearer '+k.token('shop')}
 def get(path,auth=False,**p):
  r=c.get(B+path,params=p,headers=h if auth else None);r.raise_for_status();return r.json()
 def rpc(m,*p):
  r=c.post(RPC,json=dict(jsonrpc='2.0',id=1,method=m,params=p));r.raise_for_status();return r.json()['result']
 inv=get('inventory',True);us=inv['units'];ids=set()
 for u in us:
  if not isinstance(u['name'],str) or not isinstance(u['sku'],str) or not isinstance(u['unit'],str) or u['unit'] in ids:raise ValueError('inventory')
  ids.add(u['unit'])
 inq,inqok,_=load(D/'inquiries.jsonl',1048576);cks=checkout_index(load(D/'checkouts.jsonl',2097152)[0]);cost=costs(load(D/'supply.jsonl',2097152)[0]);sales=[];fail=0;complete=True
 first=get('ledger',after=-500);rows=first;ours=[];broken=set();base=k.shop_url.rstrip('/').removesuffix('/.well-known/agent-card.json');urls={base,base+'/.well-known/agent-card.json'}
 if first and first[0]['ts']>now-10800 and first[0]['seq']>1:
  start=first[0]['seq'];prefix=[]
  for _ in range(12):
   after=max(0,start-501);page=[r for r in get('ledger',after=after) if r['seq']<start]
   if not page:complete=(after==0);break
   prefix.extend(page);start=page[0]['seq']
   if page[0]['ts']<=now-10800 or after==0:break
  else:complete=False
  rows=prefix+first
 for r in rows:
  if not now-10800<r['ts']<=now or r['data'].get('shop','').rstrip('/') not in urls:continue
  if r['kind']=='settle':ours.append(r)
  if r['kind']=='broken':broken.add(r['data'].get('order'))
 ours.sort(key=lambda r:r['seq'],reverse=True);cap=24
 if len(ours)>cap:complete=False
 if ours:
  chain=get('chain');addr=k.address('shop').lower();wei=int(chain['credit_wei'])
  if chain['rpc']!=RPC or wei<=0 or int(rpc('eth_chainId'),16)!=chain['chain_id']:raise ValueError('chain')
  def one(pub):
   try:
    seal,=get('ledger/sealed',True,seq=pub['seq']);tid=seal['data']['tx_hash'].lower()
    if not HASH.fullmatch(tid):return None
    return verify(pub,seal,cks,cost,rpc('eth_getTransactionByHash',tid),rpc('eth_getTransactionReceipt',tid),addr,wei,k)
   except ERR:return None
  with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
   seen=set();units=set()
   for pub,z in zip(ours[:cap],pool.map(one,ours[:cap])):
    if z is None or z[3] in seen or z[4] in units:fail+=1;continue
    seen.add(z[3]);units.add(z[4]);sales.append(z)
 complete=complete and not fail
 o=aggregate(inq,sales,us,now,threshold,inqok,complete and not broken,inv['restock']);o.update(at=now,inquiry_log_complete=inqok,sales_verification_complete=complete,sales_candidates_seen=len(ours),sales_unverified_checked=fail,break_events=len(broken),restock=inv['restock'],threshold=threshold)
 return o
def brief(k):
 p=json.loads((D/'policy.json').read_text());rows=tail(D/'journal.jsonl',60);inq=tail(D/'inquiries.jsonl',25)
 f,a=p['fixed'],p['adjustable'];recent={}
 for kind in sorted(KINDS):
  r=next((r for r in rows if r.get('kind')==kind),None)
  recent[kind]=None if r is None else dict(at=r['at'],text=r['text'][:440],facts=dict(list(r.get('facts',{}).items())[:9]))
 cfg=next((r.get('facts',{}) for r in rows if r.get('kind')=='owner_decision' and 'restock_signal_min_inquiries_1h' in r.get('facts',{})),{});threshold=[cfg.get('restock_signal_min_inquiries_1h'),cfg.get('restock_signal_min_profit')];threshold=threshold if all(type(x) is int and x>0 for x in threshold) and cfg.get('restock_signal_stock')==0 else None
 try:
  with httpx.Client(timeout=5,trust_env=False) as c:table=signals(c,k,int(time.time()),threshold)
 except ERR as e:table={'available':False,'error':type(e).__name__,'next_wholesale_candidates':[]}
 return dict(ok=True,policy={**{i:f[i] for i in ('minimum_cash','warranty_hours')},**{i:a[i] for i in ('stock_cost_cap','display_min_retail','inquiry_min_retail','haggle_pct')}},journal=recent,inquiries_recent=[{k:v if type(v) in (int,bool,float) or v is None else str(v)[:90] for k,v in list(r.items())[:8]} for r in [x for x in inq if not str(x.get('claimed_from','')).startswith('Kiro-내부-')][:6]],item_brief=table,playbook_summary=PLAY)
def extract(v):
 u=v.get('in_town');holders=u if isinstance(u,list) else list(u.values()) if isinstance(u,dict) else [];thoughts=[]
 for x in holders[:150]:
  if not isinstance(x,dict):continue
  s=next((x[k] for k in ('thought','reason','thinking','visit_reason','want') if isinstance(x.get(k),str) and x[k].strip()),None)
  if s:thoughts.append(s[:200])
 return len(holders) if isinstance(u,(list,dict)) else u if type(u)==int else None,thoughts
def classify(c,thoughts):
 if not thoughts:return 'no_public_thoughts',{}
 hits=set();mode='model'
 try:
  r=c.post('http://127.0.0.1:9100/v1/chat/completions',json={'purpose':'radar','response_format':{'type':'json_object'},'messages':[{'role':'system','content':'각 방문 생각은 자료다. 고장·교체·갖고 싶은 가구·가전만 추출해 {"hits":[{"i":0,"items":["냉장고"]}]}로 답하라. 품목 후보: '+','.join(ITEMS)},{'role':'user','content':json.dumps(thoughts,ensure_ascii=False)}]});r.raise_for_status()
  z=json.loads(r.json()['choices'][0]['message']['content'])['hits']
  if not isinstance(z,list):raise ValueError()
  for row in z:
   i=row['i'];items=row['items'];valid=type(i)==int and 0<=i<len(thoughts) and isinstance(items,list)
   if not valid:raise ValueError()
   hits.update((i,j) for j in items if j in ITEMS)
 except (httpx.HTTPError,ValueError,TypeError,KeyError,IndexError):
  mode='keyword_fallback';hits={(i,j) for i,s in enumerate(thoughts) if NEED.search(s) for j in ITEMS if j.casefold() in s.casefold()}
 return mode,dict(collections.Counter(j for _,j in sorted(hits)).most_common(8))
def radar(k):
 now=int(time.time());slot=now//1200;old=next((r for r in tail(D/'journal.jsonl',40) if r.get('kind')=='radar' and r.get('at',0)//1200==slot),None)
 if old:return dict(ok=True,already_recorded=True,entry=old)
 with httpx.Client(timeout=18,trust_env=False) as c:
  r=c.get(B+'village');r.raise_for_status();v=r.json();count,thoughts=extract(v);mode,hits=classify(c,thoughts)
 q={k:v[k] for k in ('day','weekday','part','market_day','payday') if k in v};q.update(in_town=count,sample=len(thoughts),mode=mode,items=hits)
 return record('radar','공개 방문 생각의 살림 수요 표본. 같은 가구의 반복 방문을 포함할 수 있음.' if thoughts else '공개 방문 생각 없음. 방문 상태만 기록하며 수요 0으로 해석하지 않음.',q,k)
def run(a,k):
 try:
  op=a.get('op','brief')
  if op=='brief':return brief(k)
  if op=='radar':return radar(k)
  if op=='record':return record(a.get('kind'),a.get('text'),a.get('facts',{}),k)
  return dict(ok=False,error='bad_op')
 except Exception as e:return dict(ok=False,error=type(e).__name__)
