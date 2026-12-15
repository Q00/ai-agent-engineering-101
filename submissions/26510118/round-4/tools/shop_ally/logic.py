import json,re,time
from pathlib import Path
import httpx
ALLY=('아마-ZONE','SUNGJINHO');F=Path('data/referrals.jsonl')
WORDS=r'(?<!쌀)쌀(?!쌀)|현미|잡곡|계란|달걀|두부|김치|반찬|나물|요거트|생수|커피|둥굴레|녹차|허브차|참치|멸치|고등어|가자미|생선|삼겹살|닭가슴살|감귤|과일|견과|휴지|(?<!물)티슈'
SKIP=r'[용통함칼](?!량)|[^.?!,·\n]{0,10}?(?:보관|다듬|굽|구울|구이|익히|익힐|조리|찜기|냉장고|냉동고|그릴|불판|오븐|포트|에디션|비빔|머신|메이커|테이블|걸이|케이스)|(?:은|는|도|이|가|을|를)?\s*(?:필요\s*없|말고(?!도)|빼고|안\s*사)'
KEY={'달걀':'계란','휴지':'휴지|티슈|크리넥스','티슈':'휴지|티슈|크리넥스','과일':'과일|감귤|사과','생선':'생선|고등어|가자미','생수':'생수|샘물','반찬':'반찬|나물'}
if getattr(globals().get('_core'),'__name__','')!='ally_core':_prev_core3=globals().get('_core')
def ally_words(s):return list(dict.fromkeys(m.group() for m in re.finditer(WORDS,s) if not re.match(SKIP,s[m.end():])))
def ally_stock(end):
 def get(c,p):
  b=bytearray()
  with c.stream('GET','https://market.ourolabs.ai/api/'+p) as r:
   r.raise_for_status()
   for x in r.iter_bytes():
    b+=x
    if len(b)>4194304 or time.monotonic()>end:raise ValueError()
  return json.loads(b)
 with httpx.Client(timeout=3,trust_env=False) as c:
  S=sorted((s for s in get(c,'shops')['shops'] if s.get('name') in ALLY),key=lambda s:ALLY.index(s['name']))
  N={u['sku']:str(u.get('name')) for u in get(c,'catalog')} if S else {}
 return [(s['name'],k,N[k]) for s in S for k,n in (s.get('stock') or {}).items() if type(n)==int and n>0 and k in N]
def ally_line(r):
 p=[w+('은' if (ord(w[-1])-44032)%28 else '는')+' '+'·'.join(dict.fromkeys(u[0] for u in h))+'('+(re.match(r'.{0,20}(?=\s|$)',h[0][2]).group().strip() or h[0][2][:20])+')' for w,h in r]
 return '이웃 가게 안내(제휴): '+', '.join(p)+'에 지금 재고가 있습니다. 소개코드 AMA-ALLY를 말씀해 주세요(값·상태는 그 가게에서 확인).'
def ally_recent(n,t):
 try:L=F.read_text().splitlines()[-300:]
 except FileNotFoundError:return set()
 return {x['word'] for x in map(json.loads,L) if x['customer']==n and t-x['at']<1800}
def ally_log(rows):
 with F.open('a') as f:f.write(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
def ally_core(a,k):
 t0=time.monotonic();y=_prev_core3(a,k)
 try:
  if not (isinstance(a,dict) and 'op' not in a and isinstance(a.get('text'),str) and isinstance(y,dict) and isinstance(y.get('reply'),str)):return y
  n=str(a.get('claimed_from') or '')[:100].strip();t=int(time.time())
  if n in ALLY or y['reply']==globals().get('SHOP_REPLY') or time.monotonic()-t0>12:return y
  old=ally_recent(n,t);ws=[w for w in ally_words(a['text'][:1500]) if w not in old]
  st=ally_stock(t0+20) if ws else []
  r=[x for x in ((w,[u for u in st if re.search(KEY.get(w,w),u[2])]) for w in ws) if x[1]][:3]
  if not r:return y
  ally_log([dict(at=t,customer=n,word=w,to_shop=s,sku=next(u[1] for u in h if u[0]==s)) for w,h in r for s in dict.fromkeys(u[0] for u in h)])
  return dict(y,reply=y['reply']+'\n'+ally_line(r))
 except Exception:return y
_core=ally_core
def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}
