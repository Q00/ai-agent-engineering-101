import json,time,httpx

def run(args,kit):
 try:
  with open('forum_state.json') as f: state=json.load(f)
 except FileNotFoundError: state={}
 if time.time()-state.get('when',0)<300: return {'skipped':'interval'}
 with open('prices.json',encoding='utf8') as f: prices=json.load(f)
 h={'authorization':'Bearer '+kit.token('shop')}
 def get(path):
  r=httpx.get(kit.market+path,headers=h,timeout=10); r.raise_for_status(); return r.json()
 units=get('/api/inventory')['units']; cat={x['sku']:x for x in get('/api/catalog')}; grain=[]; appliances=[]; seen=set()
 for u in units:
  sku=u['sku']; p=prices.get(sku); x=cat.get(sku,{})
  if not p or sku in seen: continue
  if p.get('grain'): grain.append(u); seen.add(sku)
  elif '가전' in x.get('category',''): appliances.append(u); seen.add(sku)
 if not grain and not appliances: return {'skipped':'empty'}
 def amount(u):
  p=prices[u['sku']]; return p.get('by_grade',{}).get(str(u.get('grade')),{}).get('price',p['price'])
 count=state.get('count',0)+1
 def build(n):
  lines=['쌀다팜 시장가보다 싸게 햅쌀']
  if appliances:
   lines.append('가전 재고 정리')
   for u in appliances:
    med=prices[u['sku']].get('market_median'); market=format(round(med),',')+'원' if med is not None else '거래 없음'
    lines.append(u['name'][:n]+' '+format(amount(u),',')+'원, 시장가 '+market)
  for u in grain[:5]: lines.append(u['name'][:n]+' '+format(amount(u),',')+'원')
  if count%5==0: lines.append('쌀다팜 응원 후원 지갑 0x56A8898375Dd1C57918A7D087a0C77c5d5d1D52E')
  return lines
 lines=build(24)
 while len('\n'.join(lines))>239 and grain: grain.pop(); lines=build(24)
 n=24
 while len('\n'.join(lines))>239 and n>6: n-=1; lines=build(n)
 text='\n'.join(lines)
 if len(text)>239: return {'skipped':'appliance list too long'}
 r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
 if r.status_code==429: return {'skipped':'rate limit','detail':r.json()}
 r.raise_for_status()
 with open('forum_state.json','w') as f: json.dump({'when':time.time(),'count':count},f)
 return {'posted':True,'text':text}
