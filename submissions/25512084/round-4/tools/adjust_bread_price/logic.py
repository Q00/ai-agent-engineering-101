from pathlib import Path
import re
def run(args,kit):
 p=Path('data/merchant_v59.py'); s=p.read_text(encoding='utf8'); price=int(args['price'])
 if not 6508<=price<=7900: raise ValueError('price outside recovery range')
 n,c=re.subn(r"('g78043c87'\s*:\s*)\d+",lambda m:m.group(1)+str(price),s,count=1)
 if c!=1: raise ValueError('price entry missing')
 compile(n,str(p),'exec')
 if not kit.testing:p.write_text(n,encoding='utf8')
 return {'ok':True,'price':price}
