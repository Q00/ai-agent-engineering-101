from pathlib import Path
from hashlib import sha256

src=Path('data/response_v13_logic.py').read_bytes()
if sha256(src).hexdigest()!='9a8e7ddb703abcf13ead1cf1f00f3a72d09fdd31154fd6be7aa2edfea27acf31':raise ValueError('v13 archive mismatch')
exec(compile(src,'<reviewed-v13>','exec'),globals())
SIGN_ERR=r'(?:서명|\bsignature\b).{0,35}(?:오류|실패|유효하지\s*않|(?:확인|검증).{0,6}(?:안\s*되|안\s*됩|않|못|불가)|invalid|failed|failure|mismatch)|(?:invalid|failed|failure).{0,25}\bsignature\b'
s=patched();anchor=" if h('report') or h('broken')"
if s.count(anchor)!=1:raise ValueError('retry anchor mismatch')
s=s.replace(anchor," sig_problem=bool(re.search(SIGN_ERR,s,re.I))\n again=again or sig_problem\n if (h('report') and not sig_problem) or (sig_problem and re.search(r'환불|반품|고장|정산|입금|송금',s)) or h('broken')",1)
exec(compile(s,'<reviewed-signature-retry>','exec'),globals())

def run(args,kit):
 return _core(args,kit)