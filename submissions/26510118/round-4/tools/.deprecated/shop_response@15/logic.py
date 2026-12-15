from pathlib import Path
from hashlib import sha256

src=Path('data/response_v13_logic.py').read_bytes()
if sha256(src).hexdigest()!='9a8e7ddb703abcf13ead1cf1f00f3a72d09fdd31154fd6be7aa2edfea27acf31':raise ValueError('v13 archive mismatch')
exec(compile(src,'<reviewed-v13>','exec'),globals())
SIGN_ERR=r'(?:서명|\bsignature\b).{0,35}(?:오류|실패|유효하지\s*않|(?:확인|검증).{0,6}(?:안\s*되|안\s*됩|않|못|불가)|invalid|failed|failure|mismatch)|(?:invalid|failed|failure).{0,25}\bsignature\b'
DESK_SKUS=frozenset(('g02a83f63','g1f5b4f3b','g872a6c14','g0a6afe01'))
CHAIR_PHRASE=r'책상\s*의자'
DESK_ONLY=r'책상\s*(?:자체|만|을?\s*교체)|의자(?:는|가|를)?\s*(?:말고|필요\s*없|아니)'
s=patched()
def change(a,b):
 global s
 if s.count(a)!=1:raise ValueError('response anchor mismatch')
 s=s.replace(a,b,1)
change(" if h('report') or h('broken')"," sig_problem=bool(re.search(SIGN_ERR,s,re.I))\n again=again or sig_problem\n if (h('report') and not sig_problem) or (sig_problem and re.search(r'환불|반품|고장|정산|입금|송금',s)) or h('broken')")
change(' detail=bool'," chair_named=bool(re.search(CHAIR_PHRASE,s));desk_now=bool(not codes and '책상' in s and (re.search(DESK_ONLY,s) or not chair_named and q in (None,'','책상','의자')))\n if not codes and (desk_now or chair_named):q='책상' if desk_now else '의자'\n detail=bool")
change(" direct=b;q=code or (o if", " if desk_now and o and o not in DESK_SKUS:o=None\n direct=b;q=code or (o if")
change("and (not q or q==u['sku'].casefold() or not code and q in u['name'].casefold())", "and ((u['sku'].casefold() in DESK_SKUS) if not code and (desk_now or q=='책상') else (not q or q==u['sku'].casefold() or not code and q in u['name'].casefold()))")
exec(compile(s,'<reviewed-desk-and-retry>','exec'),globals())

def run(args,kit):
 return _core(args,kit)