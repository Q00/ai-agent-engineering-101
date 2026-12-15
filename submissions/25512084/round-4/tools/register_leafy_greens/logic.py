from pathlib import Path

def run(args,kit):
 p=Path('data/merchant_v59.py'); s=p.read_text(encoding='utf8')
 if "'g1f5bc355':6140" in s and "'쌈채소':['쌈채소']" in s: return {'ok':True,'changed':False}
 if 'CAP={' not in s or 'SYN={' not in s: return {'ok':False,'error':'source mismatch'}
 s=s.replace('CAP={',"CAP={'g1f5bc355':6140,",1).replace('SYN={',"SYN={'쌈채소':['쌈채소'],",1)
 compile(s,str(p),'exec')
 if not kit.testing:p.write_text(s,encoding='utf8')
 return {'ok':True,'changed':True}
