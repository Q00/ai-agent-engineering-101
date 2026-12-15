from pathlib import Path

def change(s):
 if "'가자미':['가자미']" in s:return s
 if 'SYN={' not in s:raise ValueError('source mismatch')
 t=s.replace('SYN={',"SYN={'가자미':['가자미'],",1)
 compile(t,'merchant_v59.py','exec')
 return t

def run(args,kit):
 p=Path('data/merchant_v59.py');s=p.read_text(encoding='utf8');t=change(s)
 if not kit.testing and s!=t:p.write_text(t,encoding='utf8')
 return {'ok':True,'changed':s!=t}
