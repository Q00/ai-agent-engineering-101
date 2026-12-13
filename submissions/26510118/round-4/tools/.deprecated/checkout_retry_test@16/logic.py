from pathlib import Path
from hashlib import sha256
BASE='45aed7dfe803eba838b1c6cb19e7048853f03ed9980c3613dbb9b75054b9858b'
ARCH={9:'29be65946b12372bc1a34a06e3c49e085c212a0baed32d28d4098e493b210243',13:'b89c1d0a2791f88f045070d5b656cf1a5e39df1c6b8ace78d2966fc267c100ed',15:'d4d889bc42844e2b3c7ce3a398489a3b67a150ebda31a0943cf6bbc54b5d5428'}
OPS=('samsung_298','zinus_queen','topper_payment','seller_address','signature_rejected','pickup_122','address_only','chair_excludes_sofa')
PATCH=r"""
PICKUP=r'(?:기존|헌|쓰던|폐가전|폐기).{0,24}수거|수거.{0,20}(?:가능|비용|된다|안 되)'
EXCLUSIONS={'소파':r'소파(?:는|를|가)?\s*(?:말고|제외|필요\s*없|아니)', '토퍼':r'토퍼(?:나\s*침대\s*세트)?(?:는|를|가)?\s*(?:말고|제외|필요\s*없|아니)', '침대 세트':r'침대\s*세트(?:는|를|가)?\s*(?:말고|제외|아니)'}
REJECT=r'가게\s*지갑\s*서명(?:이|은)?\s*아니|서명.{0,35}(?:거절|불일치|검증.{0,8}되지)|결제서.{0,26}서명.{0,12}(?:없|확인되지)'
WAIT=r'조건.{0,10}확인\s*후\s*(?:결정|고르)|확인.{0,5}전.{0,12}(?:구매|결정).{0,5}(?:않|안)|답.{0,16}전.{0,15}(?:결정하지|구매하지)'
change(' sig_problem=bool(re.search(SIGN_ERR,s,re.I))',r''' sig_problem=bool(re.search(SIGN_ERR+'|'+REJECT,s,re.I))
 pickup=bool(re.search(PICKUP,s));ex=tuple(w for w,pat in EXCLUSIONS.items() if re.search(pat,s));hold=pickup or bool(re.search(WAIT,s))
 if '소파' in ex and '의자' in s and not codes:q='의자'
 if '토퍼' in ex and '매트리스' in s and not codes:q='매트리스'
 current=refs(s);prior=m.get('pickup_refs')
 if pickup and any(current):m['pickup_refs']=[sorted(v) for v in current]
 elif not pickup:m.pop('pickup_refs',None)
 required=current if any(current) else tuple(set(map(tuple,v)) if j==1 else set(v) for j,v in enumerate(prior)) if pickup and prior else (set(),set(),set())
 def allowed(u):
  title=u['name'].casefold();return not any(w.replace(' ','') in re.sub(r'\s+','',title) for w in ex) and (not pickup or all(a<=b for a,b in zip(required,refs(title))))
''')
change(' again=again or sig_problem',' again=(again or sig_problem) and (not hold or sig_problem)')
change(" F=''.join(v+'\\n' for v in faq.values());yes="," F=('기존 제품의 수거 가능 여부와 비용은 확인되지 않았습니다.\\n' if pickup else '')+''.join(v+'\\n' for v in faq.values());yes=")
change("and not blocked)\n if mixed and (buy or again)","and not blocked and not hold and not sig_problem)\n if mixed and (buy or again)")
change(' if follow and not blocked',' if follow and not hold and not blocked')
change('if not u or not isinstance(pp,dict)','if not u or not allowed(u) or not isinstance(pp,dict)')
change(' def match(u):return scope(u)',' def match(u):return allowed(u) and scope(u)')
change("return respond(M['unavailable'].format(window=v),True)","return respond((F if pickup else '')+M['unavailable'].format(window=v),True)")
change("return respond(('' if detail else F)","return respond(('' if detail and not pickup else F)")
exec(compile(s,'<isolated-candidate-response>','exec'),globals())
"""
LOAD="src=Path('tools/shop_response/logic.py').read_bytes()"
def checked(path,wanted):
 b=Path(path).read_bytes()
 if sha256(b).hexdigest()!=wanted:raise ValueError('pinned source mismatch')
 return b

def run(a,k):
 if set(a)-{'op','candidate'} or type(a.get('candidate',False)) is not bool:raise ValueError('invalid args')
 op=a.get('op')
 if op not in (None,*OPS,'competition','expiry','suite'):raise ValueError('invalid op')
 src=checked('tools/shop_response/logic.py',BASE);candidate=a.get('candidate',False)
 if candidate:src+=b'\n'+PATCH.encode()
 def replay(v,args):
  b=checked(f'data/retry_v{v}_logic.py',ARCH[v]).decode()
  if b.count(LOAD)!=1:raise ValueError('response load anchor mismatch')
  b=b.replace(LOAD,'src=response_bytes',1)
  if v in (15,13):
   inner,ns=(13,'h') if v==15 else (9,'g')
   old=f"{ns}={{}};exec(compile(b,'<retry-v{inner}>','exec'),{ns});return {ns}['run'](a,k)"
   if b.count(old)!=1:raise ValueError('archive anchor mismatch')
   b=b.replace(old,f'return replay({inner},a)',1)
  g=dict(response_bytes=src,replay=replay);exec(compile(b,'<pinned-fixture>','exec'),g);return g['run'](args,k)
 if op=='suite':
  rows={o:replay(15,{'op':o}) for o in OPS};verdict={o:rows[o]['regression_pass'] for o in OPS}
  return dict(ok=True,candidate=candidate,passes=verdict,failures={o:rows[o] for o in OPS if not verdict[o]},regression_pass=all(verdict.values()),deploy_ready=False)
 return dict(replay(15,{'op':op} if op else {}),candidate=candidate,deploy_ready=False)
