import httpx,json,time,math

def run(a,k):
 now=int(time.time())
 if k.testing:
  inv=[{'unit':'u1','sku':'G1','name':'코나 커피 200g','cost':5000,'grade':'B','expires_at':now+3600*12},{'unit':'u2','sku':'G1','name':'코나 커피 200g','cost':5000,'grade':'B','expires_at':now+3600*24},{'unit':'u3','sku':'G2','name':'신선 계란 20구','cost':6000,'grade':'A','expires_at':now+3600*5}]
  rows=[{'unit':'u1','sku':'G1','등급':'B','가격':6500},{'unit':'u2','sku':'G1','등급':'B','가격':6800},{'unit':'u3','sku':'G2','등급':'A','가격':8900}]
 else:
  r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15)
  r.raise_for_status()
  inv=r.json().get('units',[])
  try:
   q=json.load(open('prices.json',encoding='utf8'))
   rows=q.get('prices',[]) if isinstance(q,dict) else q
  except Exception:
   rows=[]
 p_by_u={str(x.get('unit','')):int(x['가격']) for x in rows if x.get('unit') and x.get('가격') is not None}
 p_by_sg={(str(x.get('sku','')),str(x.get('등급','')).upper()):int(x['가격']) for x in rows if x.get('sku') and x.get('가격') is not None}
 by_sku={}
 total=0
 for u in inv:
  exp=u.get('expires_at')
  if isinstance(exp,(int,float)) and exp<=now: continue
  total+=1
  sku=str(u.get('sku','')); g=str(u.get('grade','')).upper(); name=str(u.get('name',''))
  uid=str(u.get('unit',''))
  pr=p_by_u.get(uid,p_by_sg.get((sku,g),math.ceil((float(u.get('cost',0))+510)/.99)))
  hrs=max(0,int((exp-now)//3600)) if isinstance(exp,(int,float)) and exp>0 else -1
  s=by_sku.setdefault(sku,{'name':name,'grades':{}})
  d=s['grades'].setdefault(g,{'cnt':0,'prices':set(),'hrs':[]})
  d['cnt']+=1; d['prices'].add(pr)
  if hrs>=0: d['hrs'].append(hrs)
 lines=[]
 for sku,s in sorted(by_sku.items(),key=lambda x:x[1]['name']):
  parts=[]
  for g,d in sorted(s['grades'].items()):
   ps=sorted(d['prices'])
   p_str=f'{ps[0]}' if len(ps)==1 else f'{ps[0]}~{ps[-1]}'
   hs=sorted(d['hrs'])
   h_str='미상' if not hs else (f'{hs[0]}h' if hs[0]==hs[-1] else f'{hs[0]}~{hs[-1]}h')
   parts.append(f"{g} {d['cnt']}개 {p_str}원({h_str})")
  nm=s['name'][:22]
  lines.append(f"{nm}({sku}): {', '.join(parts)}")
 out='\n'.join(lines)
 if len(out)>1480: out=out[:1477]+'...'
 return {'ok':True,'total_units':total,'skus':len(by_sku),'summary':out}
