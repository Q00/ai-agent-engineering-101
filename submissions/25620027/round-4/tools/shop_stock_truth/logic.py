import json,re,runpy
from pathlib import Path

import httpx

SKU=re.compile(r'(?<![a-z0-9])G[0-9a-f]{8}(?![a-z0-9])',re.I)
ABSENT=re.compile(r'^(.{1,95}?)(?:은|는|이|가|:)\s+(?:지금(?:은)?\s+(?:재고가\s+)?없습니다|현재\s+(?:품절입니다|재고가\s+없습니다))')
MEMORY=re.compile(r'지난번\s+(?:찾으셨던|찾으신)\s+(.+?)(?:도\s+(?:지금\s+)?있습니다|이\s+지금\s+있습니다|도\s+들어왔어요|\s+찾으셨죠)')
NEG=re.compile(r'(?:은|는|을|를|이|가)?(?:말고|제외|필요없|됐|안사|사지않|이미샀)')
PRICE='판매 조건을 확인 중입니다.'
ORPHAN_PRICE=re.compile(r'\(\s*[ABC]\s*등급\s+[0-9][0-9,]*\s*(?:원|credits?|크레딧)\s*\)(?:[.。](?=\s*$))?',re.I)
MINIMUM_GRADE=re.compile(r'(?<![a-z0-9])([AB])\s*등급\s*(이상|만)',re.I)
RICE=re.compile(r'현미|잡곡|쌀|백미')
WEIGHT=re.compile(r'(?<!\d)(\d+(?:\.\d+)?)\s*(kg|g)(?![a-z])',re.I)
KIMCHI=(re.compile(r'총각김치|알타리김치|알타리무김치'),re.compile(r'배추김치|포기김치'))

def key(value):
    return re.sub(r'[^가-힣a-z0-9]','',str(value or '').casefold())

def valid(rows,now):
    return [u for u in rows if u.get('unit') and u.get('sku') and u.get('grade') in ('A','B','C')
            and u.get('status','stock')=='stock' and (u.get('kind')!='food' or (u.get('expires_at') or 0)>now)]

def exact(label,rows):
    explicit={s.casefold() for s in SKU.findall(label)}
    if explicit:return [u for u in rows if u['sku'].casefold() in explicit]
    term=key(label)
    return [u for u in rows if term and (name:=key(u.get('name'))) and
            (term==name or len(term)>=4 and term in name)]

def subject(label,rows,matcher):
    same=exact(label,rows)
    if same or SKU.search(label):return same
    items=matcher['analyze'](label).get('items',[])
    return [u for u in rows if any(matcher['matches'](u,item) for item in items)]

def relevant(rows,text,matcher):
    message=key(text)
    specs=matcher['analyze'](text).get('items',[])
    explicit={s.casefold() for s in SKU.findall(text)}
    varieties=[pattern for pattern in KIMCHI if pattern.search(message)]
    return [u for u in rows if u['sku'].casefold() in explicit or
            any(matcher['matches'](u,item) and
                (item['label']!='김치' or not varieties or any(p.search(key(u.get('name'))) for p in varieties)) and
                any(not NEG.match(message[m.end():]) for m in re.finditer(re.escape(key(item['label'])),message))
                for item in specs if key(item.get('label')))]

def memory_ok(label,rows,quoted,text):
    message=key(text)
    for u in exact(label,rows):
        if u['sku'].casefold() not in quoted:continue
        for name in (key(u['sku']),key(u.get('name'))):
            if name and any(not NEG.match(message[m.end():]) for m in re.finditer(re.escape(name),message)):
                return True
    return False

def listing(rows,now,quote):
    by_grade={}
    for u in rows:
        data=quote(u)
        p=data.get('price')
        floor=data.get('floor')
        if type(p) is not int or type(floor) is not int or not data.get('grade_eligible',True) or not 0<floor<=p<=u['list_price']:
            p=None
        by_grade.setdefault(u['grade'],[]).append((u,p))
    result=[]
    for grade,choices in sorted(by_grade.items()):
        priced=[(u,p) for u,p in choices if p is not None and (u.get('kind')!='food' or u['expires_at']-now>1800)]
        if not priced:
            result.append(f'{grade}등급 {len(choices)}개 · {PRICE}')
            continue
        u,p=min(priced,key=lambda item:item[1])
        life=''
        if u.get('expires_at'):
            left=max(0,int(u['expires_at']-now))
            life=f' · 남은 기한 {left//3600}시간 {left//60%60}분'
        result.append(f'{grade}등급 {len(choices)}개 · {p:,}원{life}')
    return result

def clean_prices(message):
    return '\n'.join(part for line in message.splitlines()
                     if (part:=ORPHAN_PRICE.sub('',line).strip()))

def rice_rows(rows,text):
    word=RICE.search(text)
    if not word:return []
    term=word[0]
    pack=WEIGHT.search(text)
    target=float(pack[1])*(1000 if pack[2].lower()=='kg' else 1) if pack else None
    def matches(unit):
        name=str(unit.get('name') or '')
        if not (term in name if term in ('현미','잡곡') else RICE.search(name)):return False
        if target is None:return True
        return any(float(m[1])*(1000 if m[2].lower()=='kg' else 1)==target for m in WEIGHT.finditer(name))
    return [u for u in rows if u.get('kind')=='food' and matches(u)]

def rice_conditions(rows,question,quote,now,holds,task):
    grade,relation=question[1].upper(),question[2]
    needed=grade+'등급 '+relation
    if not rows:
        return [f'{needed} 조건으로 지금 배정 가능한 쌀은 없습니다. 현재 확인된 쌀 재고도 없습니다.'],[
                {'reason':'stockout','category':'쌀'}]
    graded=[u for u in rows if (u['grade']<=grade if relation=='이상' else u['grade']==grade)
            and u['expires_at']>now+1800]
    free=[u for u in graded if holds.get(u['unit'],{}).get('until',0)<=now
          or task and holds.get(u['unit'],{}).get('task')==task]
    reason='reserved' if graded and not free else 'conditions'
    head=(f'{needed} 쌀은 현재 다른 결제에서 보류 중입니다.' if reason=='reserved' else
          f'{needed}으로 지금 배정 가능한 쌀은 없습니다.' if not graded else
          f'{needed} 조건의 결제서는 발급되지 않았습니다. 현재 확인한 쌀 재고입니다.')
    grouped={}
    for u in rows:grouped.setdefault(u['sku'],[]).append(u)
    lines=[head]; checks=[]
    for sku,units in list(grouped.items())[:3]:
        group=[f"{units[0].get('name') or '쌀'} ({sku})",*listing(units,now,quote)]
        lines.append(' · '.join(group))
        checks.append({'sku':sku,'reason':reason})
    return lines,checks

def correct(result,text,rows,matcher,quote,now,holds=None,task=None):
    if not isinstance(result,dict):return result
    original=str(result.get('reply') or '')
    message=clean_prices(original)
    data=result.get('data') or {}
    if not isinstance(data,dict):return result
    quoted={str(row.get('sku','')).casefold() for row in data.get('checkout_jwts') or [] if isinstance(row,dict)}
    if isinstance(data.get('quote'),dict):quoted.add(str(data['quote'].get('sku','')).casefold())
    lines=[];checks=list(data.get('inventory_checks') or []);present=set()
    for line in message.splitlines():
        if (memo:=MEMORY.search(line)) and not memory_ok(memo[1],rows,quoted,text):
            line=clean_prices(line[:memo.start()]+line[memo.end():]).strip(' .,!\t')
            if not line:continue
        match=ABSENT.match(line)
        ask=MINIMUM_GRADE.search(text)
        if match and ask and key(match[1]) in ('곡물','쌀','현미','잡곡','백미') and RICE.search(text):
            facts=rice_rows(rows,text)
            if facts and {u['sku'].casefold() for u in facts}&quoted:continue
            descriptions,details=rice_conditions(facts,ask,quote,now,holds or {},task)
            lines.extend(descriptions);checks.extend(details)
            continue
        live=subject(match[1],rows,matcher) if match else []
        if not live:
            lines.append(line)
            continue
        ids={u['sku'].casefold() for u in live}
        if ids & (quoted|present):continue
        by_sku={}
        for row in live:by_sku.setdefault(row['sku'],[]).append(row)
        for sku,group in list(by_sku.items())[:3]:
            lines.extend([f"{group[0].get('name') or match[1]} ({sku}) 재고가 있습니다. 문의 조건의 결제서는 발급하지 않았습니다.",*listing(group,now,quote)])
            checks.append({'sku':sku,'reason':'conditions'})
        present.update(ids)
    reply='\n'.join(lines).strip()
    if not reply and message:reply='현재 문의하신 상품과 결제 조건을 다시 확인해 주세요.'
    if reply==original:return result
    return {**result,'reply':reply,'data':{**data,'inventory_checks':checks}}

def finalize(result,kit,text,root,now,task=None):
    if not isinstance(result,dict):return result
    message=str(result.get('reply') or '')
    if not (any(ABSENT.match(line) for line in message.splitlines()) or MEMORY.search(message)):
        return {**result,'reply':clean_prices(message)} if ORPHAN_PRICE.search(message) else result
    matcher=runpy.run_path('tools/shop_match/logic.py')
    try:
        with httpx.Client(base_url=kit.market,timeout=3,trust_env=False,follow_redirects=False) as client:
            inv=client.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')})
            inv.raise_for_status()
            inventory=valid(inv.json()['units'],now)
            rows=relevant(inventory,text,matcher)
            if MINIMUM_GRADE.search(text) and RICE.search(text):
                matches={u['unit']:u for u in rows+rice_rows(inventory,text)}
                rows=list(matches.values())
            chain=client.get('/api/chain')
            chain.raise_for_status()
            chain=chain.json()
        book_path=root/'prices.json'
        book=json.loads(book_path.read_bytes()) if book_path.is_file() else {}
        fees={'now':now,'market_fee_bps':int(chain['market_fee_bps']),
              'network_fee_credits':(int(chain['network_fee_credits'])+1)//2}
        price=runpy.run_path('tools/shop_quote/logic.py')['price']
        def quote(u):
            try:return price(u,book,fees,None,True)
            except (TypeError,ValueError,KeyError,OSError):return {}
        hold_path=root/'checkout-reservations.json'
        holds=json.loads(hold_path.read_bytes()) if hold_path.is_file() else {}
        return correct(result,text,rows,matcher,quote,now,holds,task)
    except (httpx.HTTPError,OSError,ValueError,TypeError,KeyError):
        lines=[]
        for line in clean_prices(message).splitlines():
            if (memo:=MEMORY.search(line)):line=(line[:memo.start()]+line[memo.end():]).strip(' .,!\t')
            if (absence:=ABSENT.match(line)):line=f'{absence[1]}의 현재 재고를 확인하지 못했습니다.'
            if line:lines.append(line)
        return {**result,'reply':'\n'.join(lines) or '현재 문의하신 상품을 다시 확인해 주세요.'}

def run(args,kit):
    return {'purpose':'authenticated stock and final reply consistency'}
