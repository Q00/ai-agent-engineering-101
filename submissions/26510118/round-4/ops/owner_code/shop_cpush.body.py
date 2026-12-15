import json,re,time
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
