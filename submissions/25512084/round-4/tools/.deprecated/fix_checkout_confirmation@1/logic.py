import re
P='data/merchant_v59.py'
def patch(s):
 old="q=str(args.get('text') or '');task=args.get('task_id');now=time.time()"
 new="q=str(args.get('text') or '');task=args.get('task_id');now=time.time()\n    if re.search(r'(?:결제서|checkout|체크아웃).{0,40}(?:보내|발급|주세요|부탁)',q,re.I):\n        q=re.sub(r'확인\\s*(?:하고|후)\\s*(?=결제)', '검토하고 ', q)"
 if old not in s: raise ValueError('expected source not found')
 return s.replace(old,new,1)
def run(args,kit):
 s=open(P,encoding='utf8').read();n=patch(s)
 if not kit.testing: open(P,'w',encoding='utf8').write(n)
 return {'ok':True,'changed':s!=n}
