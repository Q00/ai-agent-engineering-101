from pathlib import Path
from hashlib import sha256

ADD=r'''
ABSENT='그 품목은 시장 카탈로그에 없어 어느 가게도 들일 수 없습니다.'
BRAND='A등급만 들이는 Kiro Select입니다. 가구·가전이 필요할 때 다시 찾아 주세요. 72시간 보증, 배송·설치비 없음.'
MISS=r'세탁기|다리미|휴대\s*(?:전화|폰)|스마트폰|핸드폰|노트북|제습기'
EXTRA_SCOPE=r'세제|계란|달걀|모종|주전자'
EXPLICIT=r'살\s*게요|사\s*겠(?:습니다|어요)|구매\s*(?:할\s*게요|하겠습니다|하겠어요)|(?:으)?로\s*하겠습니다'
STOP=r'안\s*(?:살|사|구매)|사지\s*않|구매\s*(?:안|하지\s*않)|결제서.{0,10}(?:말아|보내지\s*마)'

def catalog_missing(c,s):
 x=read(c,'catalog')
 if isinstance(x,dict):x=next((x[z] for z in ('items','catalog','skus','products') if z in x),x)
 if isinstance(x,dict):x=list(x.values())
 if not isinstance(x,list) or not x or any(not isinstance(v,dict) or not isinstance(v.get('name'),str) for v in x):raise ValueError('catalog unavailable')
 norm=lambda v:re.sub(r'\s+','',v.casefold());names=[norm(v['name']) for v in x];result=[]
 for q in dict.fromkeys(re.findall(MISS,s)):
  phones=('휴대전화','휴대폰','스마트폰','핸드폰');words=phones if norm(q) in phones else (norm(q),)
  result.append(q+(': 해당 품목은 현재 판매하지 않습니다.' if any(w in n for w in words for n in names) else ': '+ABSENT))
 return result

def refs(s):
 pat=r'(?<![a-z0-9.])(\d+(?:\.\d+)?)\s*(리터|인치|inch|kg|mm|cm|l)(?![a-z0-9])'
 units={'리터':'l','인치':'inch'}
 sizes={(n,units.get(u,u)) for n,u in re.findall(pat,s)} | {(re.sub(r'\s+','',w),'bed') for w in re.findall(r'슈퍼\s*싱글|라지\s*킹|퀸|킹|더블|싱글',s)}
 models={w for w in re.findall(r'(?<![a-z0-9])[a-z0-9][a-z0-9-]{2,31}(?![a-z0-9])',re.sub(pat,' ',s)) if re.search('[a-z]',w) and re.search(r'\d',w) and not re.fullmatch(S,w)}
 brands={w for w in ('삼성','캐리어','위니아','다이슨','쿠쿠','쿠첸','코웨이','필립스','샤오미','지누스','한샘','이케아','일룸','시몬스','에이스','위닉스','소니','로보락','테팔','발뮤다','에몬스','애플') if w in s}
 if '엘지' in s or re.search(r'(?<![a-z0-9])lg(?![a-z0-9])',s):brands.add('lg')
 return models,sizes,brands

def select_item(U,s,scope,min_price,t,kind,norm,code):
 R=refs(s);ns=norm(s);exact=set();matches=set()
 for u in U.values():
  if not scope(u) or u['list_price']<min_price or (u.get('expires_at') or t+1)<=t:continue
  title=u['name'].casefold();sku=u['sku'].casefold()
  if len(norm(title))>=5 and norm(title) in ns:exact.add(sku)
  if any(R) and (not kind or kind in title) and all(a<=b for a,b in zip(R,refs(title))):matches.add(sku)
 v=(exact & matches if any(R) else exact) if exact else matches if any(R) else None
 return v & {code} if code and v is not None else v
'''

def patched():
 b=Path('data/response_v10_logic.py').read_bytes()
 if sha256(b).hexdigest()!='00c3649ecc9797eddb04ec913029edc4ddd7260590fed7652bbe6ffe080416da':raise ValueError('base mismatch')
 s=b.decode()
 def e(a,b):
  nonlocal s
  if s.count(a)!=1:raise ValueError('patch anchor '+a)
  s=s.replace(a,b,1)
 e('def decide(',ADD+'\ndef decide(')
 e(' if re.search(NO,s):return out(no,True)',r''' wanted=next((w for w in r['words'] if w in s and not re.search(MISS+'|'+EXTRA_SCOPE,w)), '')
 outside=list(dict.fromkeys(re.findall(EXTRA_SCOPE,s)))
 tail=catalog_missing(c,s) if re.search(MISS,s) else []
 if outside:tail.append(', '.join(outside)+'은(는) 취급하지 않습니다.')
 mixed=bool(wanted or codes) and bool(tail or h('scope'))
 if tail and not mixed:return out('\n'.join(tail),True)
 if mixed and wanted:q=wanted
 def respond(text,end=False,j=None):return out('\n'.join([text,*tail]),end,j)''')
 e(" elif h('scope'):return out(M['scope'],True)"," elif h('scope') and not mixed:return out(M['scope'],True)")
 e(' detail=bool',r''' need=need or re.search(r'(?<![a-z])checkout(?![a-z])\s*(?:을?\s*)?(?:보내\s*주|주세|부탁|발급)',s)
 detail=bool''')
 e(" buy=bool((order or need or yes and (yes[0].strip('.! ') not in r['affirmations'] or m.get('offer'))) and not h('negative'))",r''' explicit=any(re.search(EXPLICIT,v) for v in re.findall(r'[^.?!\n]+[.?!]?',s) if not v.endswith('?'))
 blocked=bool(h('negative') or re.search(STOP,s))
 buy=bool((order or need or explicit or yes and (yes[0].strip('.! ') not in r['affirmations'] or m.get('offer'))) and not blocked)
 if mixed and (buy or again):return respond((wanted or '상품코드')+' 한 품목만 지정해 구매 의사를 다시 말씀해 주세요.')''')
 e(' q=code or (o if',' direct=b;q=code or (o if')
 e(' if not (q or again):',' if not (q or again or buy):')
 e(' def match(u):',''' if (buy or again) and not blocked:
  chosen=select_item(U,s,scope,p['adjustable']['inquiry_min_retail'],t,wanted,norm,code)
  if chosen is not None:
   if len(chosen)!=1:
    if chosen or code:return respond(F+M['one'])
    w=d['restock'];v=M['window_open'] if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));return respond(F+M['unavailable'].format(window=v),True)
   q=chosen.pop();o=q if m.get('offer')==q else None;b=direct or (m.get('budget') if o else None)
   terms=re.findall(r['patterns']['constraints'],s) or (m.get('terms',[]) if o else [])
  elif buy and not (code or wanted or o or m.get('item')):return respond(F+M['one'])
 def match(u):''')
 e(" def send(u,n,j,retry=False):return out(label(u,n)+'\\n'+(F+r['faq_invoice'] if F else M['invoice_retry' if retry else 'invoice']),True,j)"," def send(u,n,j,retry=False):return respond(label(u,n)+'\\n'+(F+r['faq_invoice'] if F else M['invoice_retry' if retry else 'invoice'])+'\\n'+BRAND,True,j)")
 e(' if buy or again:\n  A=[]',' if (buy or again) and not blocked:\n  A=[]')
 e("   if l.get('key')==key and u","   if l.get('key')==key and l['expires_at']>t and u")
 e("  if below:return out(F+'그 예산으로는 어렵습니다.')","  if below:return respond(F+'그 예산으로는 어렵습니다.')")
 e("return out(M['unavailable'].format(window=v),True)","return respond(M['unavailable'].format(window=v),True)")
 e(" return out(('' if detail else F)"," return respond(('' if detail else F)")
 e('def run(a,k):','def _core(a,k):')
 return s
exec(compile(patched(),'<reviewed-response>','exec'),globals())

def run(args,kit):
 return _core(args,kit)
