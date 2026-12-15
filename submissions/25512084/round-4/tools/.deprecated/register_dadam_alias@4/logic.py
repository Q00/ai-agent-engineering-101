from pathlib import Path
import os
P=Path('data/merchant_grade_info.py'); B=Path('data/merchant_grade_info.dadam_v4.bak'); T=Path('data/merchant_grade_info.dadam_v4.tmp')
def patch(s):
 old="|알려\\s*주세요|있나요|부탁드립니다|아직\\s*구매하지\\s*않습니다)*')"
 new="|을|를|알려\\s*주세요|있나요|부탁드립니다|아직\\s*구매하지\\s*않습니다|결제서는\\s*발급하지\\s*(?:마세요|말아\\s*주세요))*')"
 if new in s:return s
 if s.count(old)!=1:raise ValueError('anchor mismatch')
 out=s.replace(old,new);compile(out,str(P),'exec');return out
def run(args,kit):
 mode=args.get('mode','dry_run')
 if mode not in ('dry_run','apply'):raise ValueError('mode')
 s=P.read_text();out=patch(s);changed=out!=s
 ns={};exec(compile(out,str(P),'exec'),ns)
 alias=ns['_dadam_alias']
 good='다담 된장 청국장 양념 3개 골라담기 C등급 재고와 가격, 소비기한을 알려주세요. 결제서는 발급하지 마세요.'
 bad=['다담 된장 청국장 양념과 김치 재고 알려주세요. 결제서는 발급하지 마세요.','다담 된장 청국장 양념 구매하고 결제서 발급해주세요.','다른 브랜드 다담 된장 청국장 양념 재고 알려주세요.']
 checks={'single':'G65142db1' in alias({'text':good})['text'],'unsafe_unchanged':all(alias({'text':x})['text']==x for x in bad)}
 if not all(checks.values()):raise ValueError(str(checks))
 if changed and mode=='apply' and not kit.testing:
  if B.exists() and B.read_text()!=s:raise ValueError('backup conflict')
  if not B.exists():B.write_text(s)
  T.write_text(out);os.replace(T,P)
 return {'ok':True,'changed':changed,'applied':changed and mode=='apply' and not kit.testing,'checks':checks}
