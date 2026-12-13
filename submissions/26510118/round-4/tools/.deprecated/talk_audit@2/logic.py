from pathlib import Path
import bisect,hashlib,json,re,time
BUY=re.compile(r'사겠|구매하겠|하겠습니다|살게요|구매할게요|(?:결제서|checkout)(?:을|를|도)?\s*(?:보내|부탁|주세|발급)',re.I)
NEG=re.compile(r'안\s*(?:사겠|살게)|사지\s*않|구매하지\s*않|결제서.{0,14}(?:보내지\s*마|필요\s*없)|(?:구매|주문)\s*취소')
ISSUED=re.compile(r'결제서.{0,12}(?:보내\s*드렸|보내\s*드립니다|발급했|재전송했)')
NO=re.compile(r'재고.{0,10}(?:없|품절)|품절|지금은.{0,18}(?:없습니다|없어요)|현재.{0,18}(?:없습니다|없어요)')
PROBLEM=re.compile(r'(?:결제|서명|입금|송금|환불|정산|checkout).{0,25}(?:오류|실패|안\s*(?:됐|돼|됩|되)|못\s*했|만료|중복|누락|거절)|(?:이중|중복)\s*(?:입금|결제|송금)|환불.{0,8}(?:해\s*주|요청|받고\s*싶)|(?:입금|송금|결제).{0,18}(?:했|보냈).{0,25}(?:미정산|확인.{0,5}안)|고장.{0,25}환불',re.I)
QUESTION=re.compile(r'(?:어떤|무엇|뭐가|얼마|어느|예산|품목|모델|용량|알려|골라|선택|말씀)')
SKU=re.compile(r'(?<![a-z0-9])g[0-9a-f]{8}(?![a-z0-9])',re.I)
LABELS=('purchase_no_checkout_signal','purchase_checkout_unlinked','out_of_stock_needs_history','repeated_question','payment_signature_refund_problem')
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
def run(args,kit):
 if set(args)-{'now'}:raise ValueError('unexpected arguments')
 now=args.get('now',int(time.time()))
 if type(now) is not int or now<=0:raise ValueError('invalid timestamp')
 t,a=load('logs/talk.jsonl');c,b=load('data/checkouts.jsonl');b.setdefault('bad_rows',0)
 return scan(t,c,now,{'talk':a,'checkout':b})
