from pathlib import Path
def run(args,kit):
 p=Path('data/merchant_v59.py'); s=p.read_text(encoding='utf8')
 if "'g78043c87':7900" in s:return {'ok':True,'changed':False}
 if 'CAP={' not in s or 'SYN={' not in s:return {'ok':False,'error':'source mismatch'}
 s=s.replace('CAP={',"CAP={'g78043c87':7900,",1).replace('SYN={',"SYN={'단팥빵':['단팥빵','신라명과'],",1).replace('·몽베스트 생수. SKU','·몽베스트 생수·단팥빵. SKU',1)
 compile(s,str(p),'exec')
 if not kit.testing:p.write_text(s,encoding='utf8')
 return {'ok':True,'changed':True}
