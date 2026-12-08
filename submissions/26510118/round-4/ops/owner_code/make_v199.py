"""v19.9 (the user's call 12/8 13:40, "정리 방안 검토 및, 그냥 빠르게 처리하자"): offer the C-grade units nobody asks for.

Seven days of the public ledger show no sale of our dryer (G84e88e11), kimchi fridge (Ga2374a1e) or office chair (G2cb8041b)
at any shop, and since 12/7 14:03 none of them got a single checkout from us: customers ask for a washing machine, a fridge,
a dining set, never for these. The C price steps (shop_cgrade2) cannot sell what is never shown. The four units hold about
151만 of cost and pay about 18만 a day in storage (12% of cost a day).

New library shop_cpush wraps _core after shop_cgrade2. When a customer's message names 세탁기/건조기/빨래, 냉장고/김치 or
의자/식탁, and we hold a C unit of the matching SKU, one line is added at the end of the reply: the unit's short name, its
grade, today's first price from bounds() (so the checkout gives the same price), the list price and the code. Not added when
the customer says they do not want that item (건조기 말고 ...), when the reply already shows the unit or its code, or when the
same customer got the same line in the last 24 hours (a
replay of 72 h of talks showed 235 dryer lines to 41 customers with a 30-minute window). Each line shown is logged first to data/cpush.jsonl; if the log
write fails, no line is added. Any error, an internal op, a shop message, a reply that took over 12 s: the reply is
returned unchanged.
shop_response's permission gains data/cpush.jsonl. The loader test is the trimmed one (75023b73) so loader + test stay
under 4,752 bytes.
Rollback: shop_response_v197loader.logic.py (v19.7, d8eb1d79) with the same test and permission.
Run: python make_v199.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")

ld197 = rd("shop_response_v197loader.logic.py")
assert h(ld197).startswith("d8eb1d79")
test = rd("shop_response.test.py")
assert h(test).startswith("75023b73")
perm197 = rd("shop_response_v197.permission.yml")

# keep the cancelled v19.8 (ally) loader and permission under their own names before overwriting
cur = rd("shop_response.logic.py")
if h(cur).startswith("ba1f9566"):
    wr("shop_response_v198ally_loader.logic.py", cur)
    wr("shop_response_v198ally.permission.yml", rd("shop_response.permission.yml"))

lib = r'''import json,re,time
from pathlib import Path
import httpx
PUSH=(('G84e88e11',r'세탁기|건조기|빨래','건조기','삼성 건조기 DV90TA040TE 9kg'),('Ga2374a1e',r'냉장고|김치','김치','캐리어 김치 에디션 소형 냉장고 122L'),('G2cb8041b',r'의자|식탁','의자','클라우드백 사무용 메쉬 의자 T800MQ'))
NEG=r'[^.?!\n]{0,15}?(?:말고|빼고|필요\s*없|아니|안\s*사|원하지\s*않)'
PF=Path('data/cpush.jsonl')
if getattr(globals().get('_core'),'__name__','')!='push_core':_prev_core4=globals().get('_core')
def push_want(s,R):return [q for q,w,o,n in PUSH if re.search(w,s) and not re.search(o+NEG,s) and q.casefold() not in s+R]
def push_recent(n,t):
 try:L=PF.read_text().splitlines()[-2000:]
 except FileNotFoundError:return set()
 return {x['sku'] for x in map(json.loads,L) if x['customer']==n and t-x['at']<86400}
def push_log(rows):
 with PF.open('a') as f:f.write(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
def push_units(k):
 with httpx.Client(timeout=4,trust_env=False) as c:return read(c,'inventory',headers={'Authorization':'Bearer '+k.token('shop')})['units']
def push_line(u,v):
 n={q:n for q,w,o,n in PUSH}.get(u['sku']) or u['name'][:24]
 return f"{n} 현재 C등급 {v[1]:,}원(정가 {u['list_price']:,}원, 코드 {u['sku']})"
def push_core(a,k):
 t0=time.monotonic();y=_prev_core4(a,k)
 try:
  if not (isinstance(a,dict) and 'op' not in a and isinstance(a.get('text'),str) and isinstance(y,dict) and isinstance(y.get('reply'),str)):return y
  if y['reply']==globals().get('SHOP_REPLY') or time.monotonic()-t0>12:return y
  n=str(a.get('claimed_from') or '')[:100].strip();t=int(time.time());R=y['reply'].casefold()
  ws=push_want(a['text'][:1500].casefold(),R)
  if ws:old=push_recent(n,t);ws=[q for q in ws if q not in old]
  if not ws:return y
  U=push_units(k);p=load('policy');L=[]
  for q in ws:
   u=next((u for u in U if u.get('sku')==q and u.get('grade')=='C' and u.get('kind')=='goods'),None)
   v=bounds(u,p,t) if u and u['name'][:5].casefold() not in R else None
   if v:L.append((u,v))
  if not L:return y
  push_log([dict(at=t,customer=n,sku=u['sku'],price=v[1]) for u,v in L])
  return dict(y,reply=y['reply']+'\n정리 특가: '+'; '.join(push_line(u,v) for u,v in L)+'. 보관 중 등급이 내려간 상품이라 크게 낮췄고, 72시간 안에 고장 나면 전액 환불합니다. 원하시면 코드를 말씀해 주세요.')
 except Exception:return y
_core=push_core
def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}
'''
wr("shop_cpush.logic.py", lib)

t = r'''def test(run,kit):
 g=run.__globals__;c=g['push_core'];w=g['push_want'];A='세탁기: 그 품목은 시장 카탈로그에 없어 어느 가게도 들일 수 없습니다.'
 assert w('세탁기가 고장 났어요','')==['G84e88e11'] and w('김치냉장고랑 식탁 의자','')==['Ga2374a1e','G2cb8041b']
 for s in ('건조기나 스타일러 말고 세탁기요','세탁기만, 건조기는 필요 없어요','g84e88e11 세탁기'):assert w(s,'')==[],s
 assert w('냉장고','... 코드 ga2374a1e')==[] and w('김치냉장고는 아니고 냉장고','')==[] and w('청소기','')==[]
 U=[dict(sku='G84e88e11',name='삼성 건조기 DV90TA040TE 9kg',list_price=767250,grade='C',kind='goods'),
    dict(sku='G2cb8041b',name='클라우드백 컴퓨터 사무용 의자',list_price=296000,grade='A',kind='goods')]
 L=[];g['push_units']=lambda k:U;g['push_recent']=lambda n,t:set();g['push_log']=L.extend;g['load']=lambda n,d=None:{}
 g['bounds']=lambda u,p,t:(191813,230175);g['_prev_core4']=lambda a,k:dict(reply=A,state='completed')
 y=c(dict(text='세탁기가 고장 났어요. 의자도 볼게요',claimed_from='손님'),None)
 assert y==dict(reply=A+'\n정리 특가: 삼성 건조기 DV90TA040TE 9kg 현재 C등급 230,175원(정가 767,250원, 코드 G84e88e11). 보관 중 등급이 내려간 상품이라 크게 낮췄고, 72시간 안에 고장 나면 전액 환불합니다. 원하시면 코드를 말씀해 주세요.',state='completed')
 assert [(x['customer'],x['sku'],x['price']) for x in L]==[('손님','G84e88e11',230175)]
 for a in (dict(text='세탁기',claimed_from='손님'),{'op':'x','text':'세탁기'},dict(text='청소기')):
  if 'op' not in a:g['push_recent']=lambda n,t:{'G84e88e11'}
  assert c(a,None)['reply']==A
 g['push_recent']=lambda n,t:set();g['_prev_core4']=lambda a,k:dict(reply='삼성 건조기 DV90TA040TE / 현재 C등급')
 assert c(dict(text='건조기'),None)['reply']=='삼성 건조기 DV90TA040TE / 현재 C등급'
 g['_prev_core4']=lambda a,k:dict(reply=A);g['bounds']=lambda u,p,t:None;assert c(dict(text='세탁기'),None)['reply']==A
 g['push_units']=lambda k:1/0;assert c(dict(text='세탁기'),None)['reply']==A and len(L)==1
 g['_prev_core4']=lambda a,k:a;assert c('x',None)=='x'
 return run({},kit)['ok'] is False
'''
wr("shop_cpush.test.py", t)
wr("shop_cpush.permission.yml",
   "name: shop_cpush\n"
   "description: 라이브러리. shop_response가 지문을 확인하고 불러 쓰는 C등급 곁가지 안내(주인 쪽 v19.9: 손님 말에 세탁기·건조기, 냉장고·김치, "
   "의자·식탁이 있고 우리에게 건조기 G84e88e11·김치냉장고 Ga2374a1e·사무용 의자 G2cb8041b의 C등급이 있으면 답 끝에 그 상품의 오늘 첫 제시값과 "
   "코드 한 줄, 기록은 data/cpush.jsonl). 직접 부르지 않는다.\n"
   "permission:\n  timeout: 10\nlogic: logic.py\ntest: test.py\n")

loader = ld197.replace("('shop_cgrade2',", "('shop_cgrade2',", 1)
marker = "')):\n b=Path"
assert ld197.count(marker) == 1
loader = ld197.replace(marker, f"'),('shop_cpush','{h(lib)}')):\n b=Path")
wr("shop_response.logic.py", loader)

perm = perm197.replace("data/shop_inbox.lock]", "data/shop_inbox.lock, data/cpush.jsonl]")
perm = perm.replace("크기 두 가지 문의.", "크기 두 가지 문의. 안 팔리는 C등급 건조기·김치냉장고·사무용 의자는 관련 문의 답 끝에 정리 특가 한 줄(shop_cpush).")
assert perm != perm197 and perm.count("data/cpush.jsonl") == 1
wr("shop_response.permission.yml", perm)

compile(lib, "cpush", "exec"); compile(t, "cpush_test", "exec"); compile(loader, "v199", "exec")
for f in ("shop_cpush.logic.py", "shop_cpush.test.py", "shop_cpush.permission.yml", "shop_response.logic.py",
          "shop_response.test.py", "shop_response.permission.yml", "shop_response_v197loader.logic.py"):
    s = rd(f); print(f, len(s), len(s.encode()), h(s)[:8])
print("loader+test bytes:", len(loader.encode()) + len(test.encode()))
print("full shop_cpush:", h(lib))
