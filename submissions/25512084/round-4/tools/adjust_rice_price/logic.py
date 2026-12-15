import re
def run(args,kit):
 p='data/merchant_v59.py'; price=int(args['price'])
 if not 1000<=price<=20900:return {'ok':False,'error':'price out of bounds'}
 s=open(p,encoding='utf8').read(); pattern=r"('g08f8a849':)(\d+)"; matches=list(re.finditer(pattern,s))
 if len(matches)!=1:return {'ok':False,'error':'price entry not unique','count':len(matches)}
 old=int(matches[0].group(2)); updated=s[:matches[0].start(2)]+str(price)+s[matches[0].end(2):]
 if not kit.testing and old!=price:open(p,'w',encoding='utf8').write(updated)
 return {'ok':True,'old':old,'price':price,'changed':old!=price}
