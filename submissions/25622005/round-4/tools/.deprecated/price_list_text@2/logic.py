import json,httpx

def run(args,kit):
 try:
  if kit.testing and 'test_inventory' in args: iv=args['test_inventory']; prices=args['test_prices']
  else:
   h={'authorization':'Bearer '+kit.token('shop')}; r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20); r.raise_for_status(); iv=r.json()
   with open('prices.json',encoding='utf-8') as f: prices=json.load(f)
  units=iv.get('units',[]) if isinstance(iv,dict) else iv
  if not isinstance(units,list) or not isinstance(prices,list): return {'error':'재고 또는 가격표 형식 오류'}
  pmap={str(x.get('unit')):x for x in prices if isinstance(x,dict) and x.get('unit') is not None and x.get('가격') is not None}; groups={}
  for u in units:
   if not isinstance(u,dict): continue
   p=pmap.get(str(u.get('unit')))
   if not p: continue
   g=str(p.get('등급',u.get('grade',''))).upper(); n=str(p.get('품목',u.get('item','')))
   if n and g in ('A','B','C'): groups.setdefault((n,g),[]).append(p)
  rows=[]
  for (n,g),ps in groups.items():
   normal=[int(p['가격']) for p in ps if not p.get('할인대상')]; sale=[int(p['가격']) for p in ps]
   price=min(normal) if normal else min(sale); tag=' C등급 특가' if g=='C' and any(p.get('할인대상') for p in ps) else ''
   rows.append((0 if ('커피' in n or '원두' in n) else 1,n,g,price,tag))
  rows.sort(); rows=rows[:20]; lines=[f'{n[:32]} {g} {p:,}원{tag}' for _,n,g,p,tag in rows]
  lines.append('재방문 단골 고객 3% 추가 할인(정상가 기준)')
  return {'text':'[기가커피 soonyshop] 포럼 정상가 및 C등급 특가:\n'+'\n'.join(lines),'lines':lines}
 except Exception as e: return {'error':str(e)}
