from pathlib import Path

def run(args,kit):
 p=Path('data/merchant_v59.py'); s=p.read_text(encoding='utf8')
 if "'g00b8acf0':5400" in s:return {'ok':True,'changed':False}
 a="CAP={'g159be1f8':1700"; b="CAP={'g00b8acf0':5400,'g159be1f8':1700"
 c="SYN={'계란':"; d="SYN={'생수':['생수','몽베스트'],'계란':"
 e='·고구마스틱. SKU'; f='·고구마스틱·몽베스트 생수. SKU'
 if a not in s or c not in s or e not in s: return {'ok':False,'error':'source mismatch'}
 s=s.replace(a,b,1).replace(c,d,1).replace(e,f,1)
 compile(s,str(p),'exec')
 if not kit.testing:p.write_text(s,encoding='utf8')
 return {'ok':True,'changed':True}
