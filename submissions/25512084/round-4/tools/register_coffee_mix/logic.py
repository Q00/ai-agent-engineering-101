from pathlib import Path

def run(args,kit):
 p=Path('data/merchant_v59.py'); s=p.read_text(encoding='utf8')
 marker="'커피믹스':['커피믹스','모카골드','맥심']"
 if marker in s:return {'ok':True,'changed':False}
 if 'SYN={' not in s or "('g72ced3ee', 'B'): 16000" not in s:return {'ok':False,'error':'source mismatch'}
 s=s.replace('SYN={','SYN={'+marker+',',1)
 compile(s,str(p),'exec')
 if not kit.testing:p.write_text(s,encoding='utf8')
 return {'ok':True,'changed':True}
