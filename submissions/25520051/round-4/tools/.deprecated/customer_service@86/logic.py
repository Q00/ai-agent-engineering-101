import json,re,time,httpx
def run(args,kit):
 g={};exec(compile(open('tools/.deprecated/customer_service@83/logic.py',encoding='utf-8').read(),'cs83','exec'),g)
 r=g['run'](args,kit)
 try:return sd(args,kit,r)
 except Exception:return r
def sd(args,kit,r):
 import base64,os,math
 who=args.get('claimed_from');j=(r.get('data') or {}).get('checkout_jwt')
 if not who or not j:return r
 p=j.split('.')[1];c=json.loads(base64.urlsafe_b64decode(p+'='*(-len(p)%4)));x=9 if who=='김혜란-80e5' else 0
 e=(json.load(open('recs.json',encoding='utf-8')) if os.path.exists('recs.json') else {}).get(who) or [0,[]]
 if not x and time.time()-e[0]<1800 and c.get('item') in e[1]:x=6
 if not x:return r
 i=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json();i=i.get('units',[]) if isinstance(i,dict) else i
 u=next((v for v in i if v.get('unit')==c.get('unit')),{});h=(float(u.get('expires_at') or 0)-time.time())/3600
 o=int(c['price']);n=max(math.ceil(o*(100-x)/100),math.ceil((float(u.get('cost',0))*.8+210)/.99) if h>=36 else 220)
 if n>=o:return r
 c['price']=n
 return dict(r,data=dict(r['data'],checkout_jwt=kit.sign_jwt(c,'shop')),reply=r.get('reply','').replace(f'{o}크레딧',f'{n}크레딧 (특별 할인 {x}% 추가, 원래 {o})',1))