import json,os,re,time,math,httpx

def run(args,kit):
 t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
 inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units',[])
 try: cat=httpx.get(kit.market+'/api/catalog',timeout=8).json().get('items',[])
 except Exception: cat=[]
 lp={x.get('sku'):float(x.get('list_price') or 0) for x in cat if x.get('sku')}
 try: hold=json.load(open('customers/_held.json'))
 except Exception: hold={}
 hold={k:v for k,v in hold.items() if now-v.get('ts',0)<600}
 inv=[u for u in inv if u.get('unit') not in hold or hold.get(u.get('unit'),{}).get('who')==who]
 parts=('에서','하고','이나','이랑','으로','부터','까지','과','와','이','가','을','를','은','는','도','랑','나','로','만','의','요')
 words=[]
 for w in re.findall(r'[가-힣]{2,}',t):
  for p in parts:
   if w.endswith(p) and len(w)-len(p)>=2: w=w[:-len(p)]; break
  if w not in words: words.append(w)
 groups={}
 for u in inv: groups.setdefault(u.get('sku'),[]).append(u)
 picks=[s for s,us in groups.items() if any(w in us[0].get('name','') or us[0].get('name','') in w for w in words)][:3]
 jw=[]; items=[]
 for s in picks:
  us=sorted(groups[s],key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),u.get('expires_at',1e99)))
  u=us[0]; c=float(u.get('cost') or 0); p=int(math.ceil(((c*1.45+210)/.99)/100)*100)
  if lp.get(s): p=min(p,max(int(math.ceil((c*1.03+210)/.99/100)*100),int(lp[s]*.69/100)*100))
  ident=u['unit']+'-'+str(int(now*1000)); payload={'id':ident,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':ident,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
  jw.append(kit.sign_jwt(payload,'shop')); hold[u['unit']]={'who':who,'ts':now}; items.append((u.get('name'),u.get('grade'),p))
 os.makedirs('customers',exist_ok=True); json.dump(hold,open('customers/_held.json','w'))
 if jw:
  return {'text':' / '.join('%s %s등급, 개당 %s크레딧'%(a,b,format(c,',')) for a,b,c in items)+'입니다. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.','data':{'checkout_jwt':jw[0],'checkout_jwts':jw}}
 os.makedirs('logs',exist_ok=True); open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(now),'who':who,'asked':t},ensure_ascii=False)+'\n'); return {'text':'죄송합니다, 찾으시는 상품은 지금 없습니다.'}
