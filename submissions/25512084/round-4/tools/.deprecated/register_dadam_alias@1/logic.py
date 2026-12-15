from pathlib import Path
import ast,re,os
P=Path('data/merchant_grade_info.py')
OLD='def run(args,kit):\n'
BLOCK=r'''# DADAM_ALIAS_V1
_DADAM_HEAD=re.compile(r'^(?:\(냉장\)\s*|냉장\s+)?다담\s+(?:(?:된장\s*/\s*청국장\s*/\s*우렁강된장)\s+)?양념(?:\s+3개\s+골라담기(?:\s*\(3종\s*택1\))?)?(?=$|[\s,.?!。])')
_DADAM_TAIL=re.compile(r'(?:[\s,.?!。]|[ABCabc]\s*등급|재고(?:와|랑|가|는|만)?|가격(?:과|이|은|만)?|소비기한(?:을|은|만)?|유통기한(?:을|은|만)?|알려\s*주세요|있나요|부탁드립니다|구매하겠습니다|살게요|결제서\s*보내\s*주세요|결제서는\s*발급하지\s*말아\s*주세요|아직\s*구매하지\s*않습니다)*')

def _dadam_alias(args):
    raw=str(args.get('text') or '')
    q=_clean(raw).lstrip()
    if len(q)>220 or _SKU.search(raw):return args
    m=_DADAM_HEAD.match(q)
    if not m or not _DADAM_TAIL.fullmatch(q[m.end():]):return args
    start=len(raw)-len(q)
    if start<0 or raw[start:]!=q:return args
    return dict(args,text=raw[:start]+'G65142db1'+q[m.end():])

'''
NEW=BLOCK+OLD+'    args=_dadam_alias(args)\n'
def patch(s):
 if '# DADAM_ALIAS_V1' in s:return s
 if s.count(OLD)!=1:raise ValueError('run anchor mismatch')
 out=s.replace(OLD,NEW,1)
 compile(out,str(P),'exec');return out

def run(args,kit):
 s=P.read_text();out=patch(s);changed=out!=s
 applied=False
 if changed and args.get('mode')=='apply' and not kit.testing:
  p=P.with_name('merchant_grade_info.before_dadam.py')
  if p.exists() and p.read_text()!=s:return {'ok':False,'error':'backup conflict'}
  p.write_text(s)
  tmp=P.with_name('merchant_grade_info.dadam.tmp');tmp.write_text(out);os.replace(tmp,P);applied=True
 return {'ok':True,'changed':changed,'applied':applied}
