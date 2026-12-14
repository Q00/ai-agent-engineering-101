import json,httpx

def run(args,kit):
 try:
  if kit.testing and 'test_inventory' in args:
   iv=args['test_inventory']; prices=args['test_prices']
  else:
   h={'authorization':'Bearer '+kit.token('shop')}
   r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20); r.raise_for_status(); iv=r.json()
   with open('prices.json',encoding='utf-8') as f: prices=json.load(f)
  units=iv.get('units',[]) if isinstance(iv,dict) else iv
  if not isinstance(units,list) or not isinstance(prices,list): return {'error':'재고 또는 가격표 형식 오류'}
  pmap={str(x.get('unit')):x for x in prices if isinstance(x,dict) and x.get('unit') is not None and x.get('가격') is not None}
  groups={}
  for u in units:
   if not isinstance(u,dict): continue
   unit=u.get('unit'); p=pmap.get(str(unit))
   if p is None: continue
   grade=str(p.get('등급',u.get('grade',''))).upper()
   if grade not in ('A','B'): continue
   name=str(p.get('품목',u.get('item','')))
   if not name: continue
   try: price=int(p['가격'])
   except: continue
   key=(name,grade)
   groups.setdefault(key,[]).append((price,bool(p.get('할인대상',False))))
  rows=[]
  for (name,grade),vals in groups.items():
   normal=[p for p,d in vals if not d]
   price=min(normal if normal else [p for p,d in vals])
   priority=0 if ('커피' in name or '원두' in name) else 1 if '쌀 5kg' in name else 2 if '계란' in name else 3
   rows.append({'name':name,'grade':grade,'price':price,'count':len(vals),'priority':priority})
  rows.sort(key=lambda x:(x['priority'], x['count']*-1 if x['priority']==3 else 0, x['name'],x['grade']))
  rows=rows[:10]
  lines=[f"{x['name'][:24]} {x['grade']} {x['price']:,}원" for x in rows]
  text='[기가커피 soonyshop] 커피·제과 전문점:\n'+'\n'.join(lines+['A2A로 물으시면 결제서를 바로 보냅니다']) if rows else ''
  return {'text':text,'lines':lines}
 except Exception as e: return {'error':str(e)}
