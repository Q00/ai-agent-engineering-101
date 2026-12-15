from pathlib import Path

def run(args,kit):
 if args.get('mode')!='spinach':return {'ok':False,'error':'unsupported mode'}
 p=Path('data/merchant_v59.py');s=p.read_text(encoding='utf8')
 if "'g35745411':6352" in s and "'시금치':['시금치']" in s:return {'ok':True,'changed':False}
 if 'CAP={' not in s or 'SYN={' not in s:return {'ok':False,'error':'source mismatch'}
 s=s.replace('CAP={',"CAP={'g35745411':6352,",1).replace('SYN={',"SYN={'시금치':['시금치'],",1)
 compile(s,str(p),'exec')
 if not kit.testing:p.write_text(s,encoding='utf8')
 return {'ok':True,'changed':True}
