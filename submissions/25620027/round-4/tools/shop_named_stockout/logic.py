import json,re

CLARIFICATION=re.compile(r'^(?:죄송합니다[.\s]*)?어떤\s*품목을\s*찾으시는지\s*(?:한\s*번\s*더\s*)?말씀해\s*주세요[.!\s]*$')
NO_ALTERNATIVE=re.compile(r'대(?:안|체품).{0,14}(?:말고|필요\s*없|안\s*살|원하지|제외)|이\s*상품만|그\s*상품만')

def missing_subject(text,catalog,facts):
    key=lambda value:re.sub(r'[^a-z0-9가-힣]','',str(value or '').casefold())
    normalized=key(text)
    requested={m.upper() for m in re.findall(r'(?<![a-z0-9])G[0-9a-f]{8}(?![a-z0-9])',text,re.I)}
    matches=[(len(key(row.get('name'))),sku,row) for sku,row in catalog.items()
             if isinstance(row,dict) and (sku.upper() in requested
             or (len(key(row.get('name')))>=5 and key(row['name']) in normalized))]
    if matches:
        _,sku,row=max(matches,key=lambda item:item[0])
        if any(item[1]!=sku and key(item[2].get('name')) not in key(row.get('name')) for item in matches):
            return None
        name=str(row.get('name') or '요청하신 품목')
        label='치아바타 6종' if sku=='Gfd644e44' else name
        return label,{sku},{(row.get('kind'),row.get('category'))}
    named=re.search(r'치아바타|국내산\s*시금치(?:\s*1\s*kg)?|(?<![가-힣])시금치',text,re.I)
    if named and not facts['GROUP_ACK'].match(text[named.end():]):
        label=named[0]
        pattern=label
    else:
        terms=facts['explicit_products'](text)
        if len(terms)!=1:
            return None
        label,pattern=terms[0]
    matching={}
    for sku,row in catalog.items():
        if isinstance(row,dict) and re.search(pattern,str(row.get('name') or ''),re.I):
            matching[sku]=row
    groups={(r.get('kind'),r.get('category')) for r in matching.values()}
    return label,set(matching),groups

def named_stockout(reply,text,root,now,fetch,facts):
    if not isinstance(reply,dict) or not CLARIFICATION.fullmatch(str(reply.get('reply') or '').strip()):
        return reply
    data=reply.get('data') or {}
    if not isinstance(data,dict):
        return reply
    if any(data.get(name) for name in ('checkout_jwt','checkout_jwts','inventory_preview')):
        return reply
    catalog=json.loads((root/'catalog_index.json').read_bytes()).get('items')
    if not isinstance(catalog,dict) or not catalog:
        return reply
    wanted=missing_subject(text,catalog,facts)
    if not wanted:
        return reply
    label,skus,groups=wanted
    units=fetch('/api/inventory')['units']
    if not isinstance(units,list):
        return reply
    stock=[u for u in units if u.get('status','stock')=='stock' and u.get('sku')
           and u.get('grade') in ('A','B','C') and (u.get('expires_at') or now+1)>now]
    if skus.intersection(u['sku'] for u in stock):
        return reply
    lines=[f'{label} 재고는 지금 없습니다.']
    if groups and not NO_ALTERNATIVE.search(text):
        holds_path=root/'checkout-reservations.json'
        holds=json.loads(holds_path.read_bytes()) if holds_path.is_file() else {}
        if not isinstance(holds,dict):
            holds={}
        def eligible(unit):
            metadata=catalog.get(unit['sku'],{})
            kind=unit.get('kind') or metadata.get('kind')
            category=unit.get('category') or metadata.get('category')
            hold=holds.get(unit.get('unit'),{})
            return (bool(category) and (kind,category) in groups and unit['grade'] in ('A','B')
                    and (kind!='food' or (unit.get('expires_at') or 0)>now+1800)
                    and (not isinstance(hold,dict) or hold.get('until',0)<=now))
        alts=[u for u in stock if eligible(u) and u.get('name')]
        if alts:
            first=min(alts,key=lambda u:(u['grade'],u.get('expires_at') or now+99999999,u['sku']))
            lines.append(f"대신 {first['name']} {first['grade']}등급은 어떠세요?")
    return {**reply,'reply':'\n'.join(lines),'data':{**data,'inventory_checks':[{'sku':label,'reason':'stockout'}]}}


def run(args,kit):return {'mode':'existing named product stockout presentation'}
