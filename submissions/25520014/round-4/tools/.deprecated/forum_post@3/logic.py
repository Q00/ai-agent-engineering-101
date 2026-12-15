import json,time,httpx

def run(args,kit):
    try:
        with open('forum_state.json') as f: state=json.load(f)
    except FileNotFoundError: state={}
    if time.time()-state.get('when',0)<300: return {'skipped':'interval'}
    with open('prices.json',encoding='utf8') as f: prices=json.load(f)
    h={'authorization':'Bearer '+kit.token('shop')}; r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=10); r.raise_for_status(); units=r.json()['units']
    grain=[]; goods=[]; seen=set()
    for u in units:
        p=prices.get(u['sku']); key=u['sku']
        if not p or key in seen: continue
        if p.get('grain'): grain.append(u); seen.add(key)
        elif u.get('kind')=='goods': goods.append(u); seen.add(key)
    if not grain and not goods: return {'skipped':'empty'}
    def amount(u):
        row=prices[u['sku']]; return row.get('by_grade',{}).get(str(u.get('grade')),{}).get('price',row['price'])
    lines=['쌀다팜 시장가보다 싸게 햅쌀']
    if goods:
        lines.append('가전 재고 정리')
        for u in goods:
            row=prices[u['sku']]; med=row.get('market_median'); market=format(round(med),',')+'원' if med is not None else '거래 없음'
            lines.append(u['name'][:24]+' '+format(amount(u),',')+'원, 시장가 '+market)
    for u in grain[:5]: lines.append(u['name'][:24]+' '+format(amount(u),',')+'원')
    count=state.get('count',0)+1
    if count%5==0: lines.append('쌀다팜 응원 후원 지갑 0x56A8898375Dd1C57918A7D087a0C77c5d5d1D52E')
    while len('\n'.join(lines))>239 and grain:
        grain.pop(); lines.pop(-2 if count%5==0 else -1)
    text='\n'.join(lines)
    if len(text)>239: return {'skipped':'appliance list too long'}
    r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
    if r.status_code==429: return {'skipped':'rate limit','detail':r.json()}
    r.raise_for_status()
    with open('forum_state.json','w') as f: json.dump({'when':time.time(),'count':count},f)
    return {'posted':True,'text':text}
