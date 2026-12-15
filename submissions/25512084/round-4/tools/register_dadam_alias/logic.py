from pathlib import Path
import os
P=Path('data/merchant_grade_info.py'); B=Path('data/merchant_grade_info.dadam_v5.bak'); T=Path('data/merchant_grade_info.dadam_v5.tmp')
def patch(s):
 old='된장\\s+청국장|된장찌개'
 new='된장\\s+청국장|된장|된장찌개'
 if new in s:return s
 if s.count(old)!=1:raise ValueError('anchor mismatch')
 out=s.replace(old,new);compile(out,str(P),'exec');return out
def run(args,kit):
 mode=args.get('mode','dry_run')
 if mode not in ('dry_run','apply'):raise ValueError('mode')
 s=P.read_text();out=patch(s);ns={};exec(compile(out,str(P),'exec'),ns);alias=ns['_dadam_alias']
 good=['다담 된장 양념 재고와 가격 알려주세요. 결제서는 발급하지 마세요.','다담 된장 청국장 양념 3개 골라담기 C등급 재고와 가격, 소비기한을 알려주세요. 결제서는 발급하지 마세요.']
 bad=['다담 된장 양념과 김치 재고 알려주세요. 결제서는 발급하지 마세요.','다담 된장 양념 구매하고 결제서 발급해주세요.','다른 브랜드 다담 된장 양념 재고 알려주세요.']
 checks={'single':all('G65142db1' in alias({'text':x})['text'] for x in good),'unsafe_unchanged':all(alias({'text':x})['text']==x for x in bad),'idempotent':patch(out)==out}
 if not all(checks.values()):raise ValueError(str(checks))
 changed=s!=out
 if changed and mode=='apply' and not kit.testing:
  B.write_text(s);T.write_text(out);os.replace(T,P)
 return {'ok':True,'changed':changed,'applied':changed and mode=='apply' and not kit.testing,'checks':checks}
