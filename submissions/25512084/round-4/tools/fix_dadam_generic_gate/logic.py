import shutil, py_compile

def run(args,kit):
 p='data/merchant_core.py'; s=open(p,encoding='utf-8').read(); old="if generic and 'G65142db1' not in q and not re.search(r'살게요|구매하겠습니다|구매할게요|결제하겠|결제서.*발급',q):"
 new="if generic and 'G65142db1' not in q and not re.search(r'살게요|구매하겠습니다|구매할게요|결제하겠',q):"
 if old not in s:return {'ok':False,'reason':'pattern_not_found'}
 shutil.copy2(p,p+'.bak'); s=s.replace(old,new,1); compile(s,p,'exec'); open(p,'w',encoding='utf-8').write(s)
 return {'ok':True,'changed':True}
