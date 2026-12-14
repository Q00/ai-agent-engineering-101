import re
from collections import defaultdict

WINDOW=21600
MANUAL_SAMPLE='G6e208aec'
SKU=re.compile(r'(?<![a-z0-9])G[0-9a-f]{8}(?![a-z0-9])',re.I)
NEGATIVE=re.compile(r'(?:필요|구매|주문|찾지)\s*(?:없|않|안)|사지\s*않|안\s*살|취소')
STOP=frozenset({'품목','상품','식품','물건','지금','재고','목록','가능','판매','조건','가격','할인','예약','등급','결제서','리스트','소비기한','유통기한','남은','오늘','내일','모레','기한','기간','수량','포장','가격대','실제','가능한','기준','바로','정확한','가게','바랍니다','구매','처리','확인','배달','행사','시세','시장','게시판','같은','다른','등급별','원산지','여부','보증','상태'})


def compact(text):
    return re.sub(r'[^0-9a-z가-힣]','',str(text).casefold())


def demand_rows(rows,now):
    latest={}
    for row in rows:
        at=row.get('ts',0)
        if type(at) not in (int,float) or not now-WINDOW<=at<=now:continue
        text=str(row.get('text') or '').strip()
        if not text:continue
        key=(row.get('task') or row.get('customer'),at,text)
        if key not in latest or row.get('structure_version',0)>latest[key].get('structure_version',0):
            latest[key]=row
    return [row for row in latest.values()
            if row.get('status') in ('missing','unavailable','deadend')]


def offers(rows,catalog,sold,sales,owners,live,experiments,now,excluded=()):
    eligible={r['sku']:r for r in catalog if r.get('kind')=='food' and r.get('shelf_hours',0)>=72
              and r['sku'] in sold and sales.get(r['sku'],0)>=1 and r['sku'] not in owners
              and r['sku'] not in live and r['sku'] not in excluded and r['sku']!=MANUAL_SAMPLE}
    owner_names=[compact(r.get('name')) for r in catalog if r['sku'] in owners]
    lookup={s.casefold():s for s in eligible}
    names={s:compact(row.get('name')) for s,row in eligible.items()}
    # A single conversation can support several distinct SKU/keyword signals, once per signal.
    signals=defaultdict(set)
    for row in demand_rows(rows,now):
        text=row['text']
        if NEGATIVE.search(text):continue
        identity=str(row.get('task') or row.get('customer') or row.get('id') or text)
        at=row['ts']
        for match in SKU.findall(text):
            if sku:=lookup.get(match.casefold()):
                signals[('sku',sku)].add((identity,at))
        normalized=compact(text)
        found=set()
        for item in (*(row.get('rule_items') or ()),*(row.get('model_items') or ())):
            if not isinstance(item,dict):continue
            value=compact(item.get('label') or item.get('item') or item.get('category') or '')
            if len(value)>=2 and value not in STOP and value in normalized and not SKU.fullmatch(value):
                found.add(value)
        if not found:
            for token in re.findall(r'([가-힣]{2,10})(?=\s*(?:재고|찾|있나요|있습니까|주세|삽니다))',text):
                word=re.sub(r'(?:으로|에서|이라면|이랑|하고|에는|이며|[론과와의이를을은는도])$','',token)
                if len(word)>=2 and word not in STOP and any(word in name for name in names.values()):
                    found.add(word)
        for word in found:
            signals[('keyword',word)].add((identity,at))
    histories=defaultdict(list)
    for row in experiments.values():
        histories[row['sku']].append(row)
    candidates={}
    for (source,needle),observations in signals.items():
        if source=='keyword' and any(needle in name for name in owner_names):continue
        matches=[needle] if source=='sku' else [s for s,name in names.items() if needle in name]
        if not matches:continue
        if source=='keyword' and needle in ('계란','달걀'):
            matches=[s for s in matches if not re.search(r'구운|훈제|삶은|반숙',names[s])]
        if not matches:continue
        sku=max(matches,key=lambda s:(sales.get(s,0),s))
        closed=max((x['ended_at'] for x in histories[sku] if x.get('ended_at')),default=0)
        fresh=len({who for who,at in observations if at>closed})
        if fresh<3 or any(r['status'] in ('pending','active','retain_candidate') for r in histories[sku]):
            continue
        need={'sku':sku,'qty':2,'signal':source,'keyword':needle if source=='keyword' else None,
              'distinct_conversations':fresh,'market_sales_6h':sales.get(sku,0)}
        old=candidates.get(sku,{})
        if (source=='sku',fresh)>(old.get('signal')=='sku',old.get('distinct_conversations',0)):
            candidates[sku]=need
    ordered=sorted(candidates.values(),key=lambda r:(r['signal']!='sku',-r['distinct_conversations'],
                                                    -r['market_sales_6h'],r['sku']))
    return ordered


def run(args,kit):
    return {'mode':'recent-sale and SKU-first candidate matcher'}
