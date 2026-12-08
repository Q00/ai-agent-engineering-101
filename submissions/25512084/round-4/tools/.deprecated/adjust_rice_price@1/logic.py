def run(args,kit):
 p='data/merchant_v59.py'
 s=open(p,encoding='utf8').read()
 old="'g08f8a849':15500"; new="'g08f8a849':13500"
 if new in s:return {'ok':True,'changed':False,'price':13500}
 if s.count(old)!=1:return {'ok':False,'error':'expected price not found uniquely'}
 s=s.replace(old,new,1)
 if not kit.testing:open(p,'w',encoding='utf8').write(s)
 return {'ok':True,'changed':True,'price':13500}
