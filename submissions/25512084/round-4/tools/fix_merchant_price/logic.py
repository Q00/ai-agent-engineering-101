import os

def run(args,kit):
 p='data/merchant_v59.py'
 if kit.testing:return {'ok':True,'testing':True}
 s=open(p,encoding='utf-8').read()
 marker="    cert=u.get('cert');name=u.get('name')"
 patch="    offered=re.search(r'([\\d,]+)\\s*(?:크레딧|원)',q)\n    if offered:\n        op=int(offered.group(1).replace(',',''))\n        if op<=p and op>=int(p*0.70) and net(op)>0 and (urgent or net(op)>=int(u.get('cost',0) or 0)):\n            p=op\n"
 if patch in s:return {'ok':True,'already':True}
 if marker not in s:raise ValueError('marker missing')
 s=s.replace(marker,patch+marker,1)
 compile(s,p,'exec')
 with open(p,'w',encoding='utf-8') as f:f.write(s)
 return {'ok':True,'patched':True}
