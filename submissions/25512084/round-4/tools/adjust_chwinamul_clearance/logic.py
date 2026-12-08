from pathlib import Path
def run(args,kit):
 p=Path('data/merchant_v59.py')
 s=p.read_text(encoding='utf8')
 old="'g159be1f8':1700"; new="'g159be1f8':1100"
 if new in s:return {'ok':True,'changed':False,'price':1100}
 if s.count(old)!=1:return {'ok':False,'error':'unexpected source'}
 if not kit.testing:p.write_text(s.replace(old,new),encoding='utf8')
 return {'ok':True,'changed':True,'price':1100}
