import re,os
def run(args,kit):
 p=int(args['price'])
 if not 4700<=p<=8400: raise ValueError('price out of bounds')
 path='data/merchant_v59.py'
 s=open(path,encoding='utf8').read()
 pat=r"('g02f9f99c':)\d+"
 new,n=re.subn(pat,lambda m:m.group(1)+str(p),s,count=1)
 if n!=1: raise ValueError('price entry missing')
 open(path,'w',encoding='utf8').write(new)
 return {'price':p,'updated':new!=s}
