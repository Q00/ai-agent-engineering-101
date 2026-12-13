from pathlib import Path
from hashlib import sha256

SEL=r'''
def refs(s):
 pat=r'(?<![a-z0-9.])(\d+(?:\.\d+)?)\s*(리터|인치|inch|kg|l)(?![a-z0-9])'
 units={'리터':'l','인치':'inch'}
 sizes={(n,units.get(u,u)) for n,u in re.findall(pat,s)}
 models={w for w in re.findall(r'(?<![a-z0-9])[a-z0-9][a-z0-9-]{4,31}(?![a-z0-9])',re.sub(pat,' ',s)) if re.search('[a-z]',w) and re.search(r'\d',w) and not re.fullmatch(S,w)}
 brands={w for w in ('삼성','캐리어','위니아','다이슨','쿠쿠','쿠첸','코웨이','필립스','샤오미') if w in s}
 if '엘지' in s or re.search(r'(?<![a-z0-9])lg(?![a-z0-9])',s):brands.add('lg')
 return models,sizes,brands

def select_item(U,s,scope,min_price,t,kind,options,norm):
 all_refs=refs(s);o=set();exact=set();ns=norm(s)
 for u in U.values():
  if not scope(u) or u['list_price']<min_price or (u.get('expires_at') or t+1)<=t:continue
  title=u['name'].casefold();sku=u['sku'].casefold()
  if len(norm(title))>=5 and norm(title) in ns:exact.add(sku)
  if any(all_refs) and (not kind or kind in title) and all(a<=b for a,b in zip(all_refs,refs(title))):o.add(sku)
 if exact:o=o & exact if any(all_refs) else exact
 return (o & options if options else o) if exact or any(all_refs) else None
'''
PATCH='''
 if selecting:
  choices=select_item(U,s,scope,p['adjustable']['inquiry_min_retail'],t,next((w for w in r['words'] if w in s),''),{code} if code else set(),norm)
  if choices is not None:
   if len(choices)!=1:
    if not choices and not code:
     w=d['restock'];v=M['window_open'] if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));return out(F+M['unavailable'].format(window=v),True)
    return out(F+M['one'])
   q=choices.pop();o=q if m.get('offer')==q else None;b=given_budget or (m.get('budget') if o else None)
   terms=re.findall(r['patterns']['constraints'],s) or (m.get('terms',[]) if o else [])
 if not (q or again):
  old=m.get('asked');m['asked']=True;return out((F if old else F+r['faq_item']) if F else M['wait' if old else 'ask'])
'''

def patched():
 b=Path('data/response_v10_logic.py').read_bytes()
 if sha256(b).hexdigest()!='00c3649ecc9797eddb04ec913029edc4ddd7260590fed7652bbe6ffe080416da':raise ValueError('v10 logic fingerprint mismatch')
 s=b.decode()
 def edit(a,v):
  nonlocal s
  if s.count(a)!=1:raise ValueError('patch anchor mismatch: '+a[:48])
  s=s.replace(a,v,1)
 edit('def decide(',SEL+'\ndef decide(')
 edit('\n detail=bool','\n need=need or '+r"re.search(r'(?<![a-z])checkout(?![a-z])\s*(?:을?\s*)?(?:보내\s*주|주세|부탁|발급)',s)"+'\n detail=bool')
 edit(' q=code or (o if',' given_budget=b;q=code or (o if')
 edit(" if not (q or again):\n  old=m.get('asked');m['asked']=True;return out((F if old else F+r['faq_item']) if F else M['wait' if old else 'ask'])", " selecting=bool(buy or again) and not h('negative')\n if not (q or again or selecting):\n  old=m.get('asked');m['asked']=True;return out((F if old else F+r['faq_item']) if F else M['wait' if old else 'ask'])")
 edit(' def match(u):',PATCH+' def match(u):')
 edit(' if buy or again:\n  A=[]'," if (buy or again) and not h('negative'):\n  A=[]")
 edit('def run(a,k):','def _run_v10(a,k):')
 return s
exec(compile(patched(),'<pinned-shop-response-v10-with-selection>','exec'),globals())

def run(args,kit):
 return _run_v10(args,kit)
