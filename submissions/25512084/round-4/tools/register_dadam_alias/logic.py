from pathlib import Path
import re, os
P=Path('data/merchant_grade_info.py')
B=P.with_name('merchant_grade_info.before_dadam_v2.py')
T=P.with_name('merchant_grade_info.dadam_v2.tmp')
MARK='# DADAM_ALIAS_V2'
BLOCK=r'''# DADAM_ALIAS_V2
_DADAM_HEAD=re.compile(r'^(?:\(냉장\)\s*|냉장\s+)?다담\s+(?:(?:된장\s*/\s*청국장\s*/\s*우렁강된장|된장찌개)\s+)?양념(?:\s+3개\s+골라담기(?:\s*\(3종\s*택\s*1\))?)?(?=$|[\s,.?!。])')
_DADAM_PREFIX=re.compile(r'^(?:정보 조회만 합니다|결제서는 발급하지 마세요|결제서는 발급하지 말아 주세요)[.!?。]\s*')
_DADAM_TAIL=re.compile(r'(?:[\s,.?!。]|현재|판매|[ABCabc]\s*등급|등급(?:과|은|만)?|재고(?:와|랑|가|는|만)?|가격(?:과|이|은|만)?|소비기한(?:을|은|만)?|유통기한(?:을|은|만)?|알려\s*주세요|있나요|부탁드립니다|아직\s*구매하지\s*않습니다)*')

def _dadam_alias(args):
    raw=str(args.get('text') or '')
    if len(raw)>300 or _SKU.search(raw):return args
    q=_clean(raw).lstrip()
    for _ in range(4):
        v=_DADAM_PREFIX.sub('',q,count=1)
        if v==q:break
        q=v
    m=_DADAM_HEAD.match(q)
    if not m or not _DADAM_TAIL.fullmatch(q[m.end():]):return args
    start=len(raw)-len(q)
    if start<0 or raw[start:]!=q:return args
    return dict(args,text=raw[:start]+'G65142db1'+q[m.end():])

'''
def patch(s):
    if MARK in s:return s
    start='# DADAM_ALIAS_V1\n';end='\ndef run(args,kit):\n'
    if s.count(start)!=1 or s.count(end)!=1:raise ValueError('anchor mismatch')
    i=s.index(start);j=s.index(end,i)
    out=s[:i]+BLOCK+s[j:];compile(out,str(P),'exec');return out

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply','rollback'):raise ValueError('unknown mode')
    if kit.testing:return {'ok':True,'changed':False,'applied':False}
    s=P.read_text();out=patch(s)
    if mode=='rollback':
        if not B.exists():return {'ok':False,'error':'backup missing'}
        out=B.read_text()
        if patch(out)!=s:return {'ok':False,'error':'running file changed'}
    changed=out!=s
    if changed and mode in ('apply','rollback'):
        if mode=='apply':
            if B.exists() and B.read_text()!=s:return {'ok':False,'error':'backup conflict'}
            if not B.exists():B.write_text(s)
        compile(out,str(P),'exec');T.write_text(out);os.replace(T,P)
    return {'ok':True,'changed':changed,'applied':changed and mode!='dry_run'}