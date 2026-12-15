from pathlib import Path
import re,os
P=Path('data/merchant_grade_info.py'); B=Path('data/merchant_grade_info.dadam_v3.bak'); T=Path('data/merchant_grade_info.dadam_v3.tmp')
def patch(s):
 old="된장\\s*/\\s*청국장\\s*/\\s*우렁강된장|된장찌개"
 new="된장\\s*/\\s*청국장\\s*/\\s*우렁강된장|된장\\s+청국장|된장찌개"
 if new in s:return s
 if s.count(old)!=1:raise ValueError('anchor mismatch')
 out=s.replace(old,new);compile(out,str(P),'exec');return out
def run(args,kit):
 mode=args.get('mode','dry_run')
 if mode not in ('dry_run','apply'):raise ValueError('mode')
 if kit.testing:return {'ok':True}
 s=P.read_text();out=patch(s);changed=out!=s
 if changed and mode=='apply':
  if B.exists() and B.read_text()!=s:raise ValueError('backup conflict')
  if not B.exists():B.write_text(s)
  T.write_text(out);os.replace(T,P)
 return {'ok':True,'changed':changed,'applied':changed and mode=='apply'}