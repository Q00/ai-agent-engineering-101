from pathlib import Path
import bisect,hashlib,json,re,time,math
from datetime import datetime,timezone,timedelta
BUY=re.compile(r'사겠|구매하겠|하겠습니다|살게요|구매할게요|(?:결제서|checkout)(?:을|를|도)?\s*(?:보내|부탁|주세|발급)',re.I)
NEG=re.compile(r'안\s*(?:사겠|살게)|사지\s*않|구매하지\s*않|결제서.{0,14}(?:보내지\s*마|필요\s*없)|(?:구매|주문)\s*취소')
ISSUED=re.compile(r'결제서.{0,12}(?:보내\s*드렸|보내\s*드립니다|발급했|재전송했)')
NO=re.compile(r'재고.{0,10}(?:없|품절)|품절|지금은.{0,18}(?:없습니다|없어요)|현재.{0,18}(?:없습니다|없어요)')
PROBLEM=re.compile(r'(?:결제|서명|입금|송금|환불|정산|checkout).{0,25}(?:오류|실패|안\s*(?:됐|돼|됩|되)|못\s*했|만료|중복|누락|거절)|(?:이중|중복)\s*(?:입금|결제|송금)|환불.{0,8}(?:해\s*주|요청|받고\s*싶)|(?:입금|송금|결제).{0,18}(?:했|보냈).{0,25}(?:미정산|확인.{0,5}안)|고장.{0,25}환불',re.I)
QUESTION=re.compile(r'(?:어떤|무엇|뭐가|얼마|어느|예산|품목|모델|용량|알려|골라|선택|말씀)')
SKU=re.compile(r'(?<![a-z0-9])g[0-9a-f]{8}(?![a-z0-9])',re.I)
LABELS=('purchase_no_checkout_signal','purchase_checkout_unlinked','out_of_stock_needs_history','repeated_question','payment_signature_refund_problem')
INTENT=re.compile(r'구매\s*(?:를?\s*결정했|하겠|할게|하려고)|사겠습니다|살게요|(?:결제서|checkout)(?:을|를|도)?\s*(?:보내|부탁|주세|발급)',re.I)
HOLD=re.compile(r'확인\s*(?:되면|후\s*(?:에\s*)?결정|하기\s*전|전에는)|듣기\s*전|검토\s*후\s*결정|주소만|결제서\s*다시')
HEX=re.compile(r'[a-f0-9]{64}');ORDER=re.compile(r'o-[a-f0-9]{12}')

def load(path):
 p=Path(path)
 if p.resolve()!=Path.cwd()/p or not p.is_file():return [],{'available':False}
 bad=0;out=[];cap=1048576
 with p.open('rb') as f:
  cut=f.seek(0,2)>cap;f.seek(-cap,2) if cut else f.seek(0)
  if cut:f.readline()
  for line in f.read(cap).splitlines():
   try:
    a=json.loads(line)
    if not isinstance(a,dict):raise ValueError()
    out.append(a)
   except (ValueError,UnicodeError):bad+=1
 return out,{'available':True,'tail_only':cut,'bad_rows':bad}

def questions(reply):
 return {re.sub(r'[^\w]+','',q) for q in re.findall(r'[^.?!\n]{2,180}\?',reply) if QUESTION.search(q)}

def scan(talk,checkout,now,meta):
 lo=now-1920;hi=now-120
 R=sorted([(x['ts'],x['from'],x['text'][:1500],x['reply'][:3000]) for x in talk if type(x.get('ts')) in (int,float) and now-3720<=x['ts']<=now+1 and all(isinstance(x.get(k),str) for k in ('from','text','reply')) and x['from']],key=lambda z:z[0]);C=sorted((x['at'],str(x.get('sku','')).lower()) for x in checkout if type(x.get('at')) is int);T=[x[0] for x in C]
 replies={}
 for t,f,s,r in R:
  if ISSUED.search(r):replies.setdefault(f,[]).append(t)
 seen={};cases={k:{} for k in LABELS};events={k:0 for k in LABELS}
 def mark(k,t,f,skus=()):
  events[k]+=1;tag=hashlib.sha256(f.encode()).hexdigest()[:12];cases[k][tag]={'at':int(t),'buyer_ref':tag,'sku':sorted(skus)[:3]}
 for t,f,s,r in R:
  keys=questions(r);repeat=any(0<=t-seen.get((f,q),-10000)<=1800 for q in keys)
  for q in keys:seen[f,q]=t
  if not lo<t<=hi:continue
  skus={m.lower() for m in SKU.findall(s)}
  if repeat:mark('repeated_question',t,f,skus)
  problem=bool(PROBLEM.search(s))
  if problem:mark('payment_signature_refund_problem',t,f,skus)
  if NO.search(r) and not re.search(r'재고를 확인할 수 없',r):mark('out_of_stock_needs_history',t,f,skus)
  if BUY.search(s) and not NEG.search(s) and not problem and not ISSUED.search(r):
   j=bisect.bisect_left(T,int(t));e=bisect.bisect_right(T,t+120);near=any(not skus or sku in skus for _,sku in C[j:e]);later=any(t<=u<=t+120 for u in replies.get(f,[]))
   if later or near or not meta['checkout']['available'] or meta['checkout']['bad_rows']:mark('purchase_checkout_unlinked',t,f,skus)
   else:mark('purchase_no_checkout_signal',t,f,skus)
 return {'window':{'from_exclusive':lo,'to_inclusive':hi,'grace_seconds':120},'distinct_claimed_buyers':{k:len(v) for k,v in cases.items()},'events':events,'examples':{k:list(v.values())[-3:] for k,v in cases.items()},'confirmed_historical_stock_mismatches':None,'coverage':meta,'caveat':'대화·결제서에 공통 ID 및 과거 재고가 없어 확정 누락·품절 오답은 미판정. 손님 이름은 미인증이며 같은 이름의 여러 대화가 합쳐질 수 있음.'}

def timed(t):return type(t) in (int,float) and 0<t<4102444800

def unique(rows,key,pat):
 out={};bad=dup=0
 for r in rows:
  x=r.get(key);t=r.get('at')
  if not timed(t) or not isinstance(x,str) or not pat.fullmatch(x):bad+=1;continue
  if x in out:dup+=1
  out[x]=min(t,out.get(x,t))
 return out.values(),bad,dup

def hourly(talk,checkout,settled,now,hours,meta):
 head=now//3600*3600;lo=head-3600*(hours-1);tz=timezone(timedelta(hours=9));bins={s:dict(hour_kst=datetime.fromtimestamp(s,tz).isoformat(timespec='minutes'),partial=s==head,intent_messages=0,distinct_issues=0,verified_orders=0) for s in range(lo,head+1,3600)}
 def add(t,k):
  if lo<=t<=now:bins[int(t)//3600*3600][k]+=1
 bad=0
 for r in talk:
  t=r.get('ts');x=r.get('text')
  if not timed(t) or not isinstance(x,str):bad+=1;continue
  x=x[:1500]
  if INTENT.search(x) and not any(p.search(x) for p in (NEG,PROBLEM,HOLD)):add(t,'intent_messages')
 meta['talk'].update(invalid_schema_rows=bad)
 for rows,key,pat,column,source in [(checkout,'digest',HEX,'distinct_issues','checkout'),(settled,'order',ORDER,'verified_orders','verified_customer_ledger')]:
  ts,bad,dup=unique(rows,key,pat);meta[source].update(invalid_schema_rows=bad,duplicate_rows=dup)
  for t in ts:add(t,column)
 for source,column in [('talk','intent_messages'),('checkout','distinct_issues'),('verified_customer_ledger','verified_orders')]:
  if not meta[source]['available']:
   for row in bins.values():row[column]=None
 return dict(from_inclusive=lo,through_inclusive=now,hourly=list(bins.values()),coverage=meta,caveat='구매 의사는 보류·결제 문제 일부를 제외한 문구 후보(메시지 수)입니다. 발급은 최초 기록 시각과 지문, 실입금 검증 정산은 고객 장부의 정산 시각과 주문으로 독립 집계합니다. 검증 장부에 없는 정산은 미포함입니다. 전환율이 아니며 절단·오류·동기화 지연으로 과소 집계될 수 있습니다.')

def run(args,kit):
 op=args.get('op');now=args.get('now',int(time.time()))
 if type(now) is not int or not timed(now):raise ValueError('invalid timestamp')
 if op=='hourly':
  hours=args.get('hours',6)
  if set(args)-{'op','now','hours'} or type(hours) is not int or not 1<=hours<=24:raise ValueError('invalid hourly arguments')
 elif op is not None or set(args)-{'now'}:raise ValueError('unexpected arguments')
 t,a=load('logs/talk.jsonl');c,b=load('data/checkouts.jsonl');b.setdefault('bad_rows',0);meta={'talk':a,'checkout':b}
 if op is None:return scan(t,c,now,meta)
 s,d=load('data/customers.jsonl');meta['verified_customer_ledger']=d
 return hourly(t,c,s,now,hours,meta)
