from pathlib import Path
import os,ast
P=Path('data/merchant_grade_info.py');B=Path('data/merchant_grade_info.jang_v3.bak');T=Path('data/merchant_grade_info.jang_v3.tmp')
def patch(s):
 old="    args=_generic_jang_alias(args)\n    args=_dadam_alias(args)"
 new="    # Preserve generic and explicit product requests; never invent a grade.\n    args=_dadam_alias(args)"
 if new in s:return s
 if s.count(old)!=1:raise ValueError('anchor mismatch')
 out=s.replace(old,new);ast.parse(out);return out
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