import json,httpx

def run(args,kit):
 try:
  if kit.testing and 'test_inventory' in args:
   iv=args['test_inventory']; ps=args['test_prices']
  else:
   h={'authorization':'Bearer '+kit.token('shop')}
   r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20); r.raise_for_status(); iv=r.json()
   ps=json.load(open('prices.json',encoding='utf-8'))
  units=iv.get('units',[]) if isinstance(iv,dict) else iv
  if not isinstance(units,list) or not isinstance(ps,list): return {'error':'재고 또는 가격표 형식 오류'}
  pm={str(p['unit']):p for p in ps if isinstance(p,dict) and p.get('unit') is not None and p.get('가격') is not None}
  groups={}
  for u in units:
   if not isinstance(u,dict): continue
   p=pm.get(str(u.get('unit')))
   if p:
    g=str(p.get('등급',u.get('grade',''))).upper(); n=str(p.get('품목',u.get('item','')))
    if n and g in ('A','B','C'): groups.setdefault((n,g),[]).append(p)
  rows=[]
  for (n,g),items in groups.items():
   regular=[int(p['가격']) for p in items if not p.get('할인대상')]
   price=min(regular) if regular else min(int(p['가격']) for p in items)
   tag=' C등급 특가' if g=='C' else ''
   rows.append((0 if ('커피' in n or '원두' in n) else 1,n,g,price,tag))
  rows.sort(); lines=[f'{n} {g} {p:,}원{tag}' for _,n,g,p,tag in rows[:20]]
  lines.append('재방문 단골 고객 3% 추가 할인(정상가 기준)')
  return {'text':'[기가커피 soonyshop] 포럼 정상가 및 C등급 특가:\n'+'\n'.join(lines),'lines':lines}
 except Exception as e: return {'error':str(e)}