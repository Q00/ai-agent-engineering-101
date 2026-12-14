import re
PACK=re.compile(r'\d+(?:\.\d+)?\s*(?:kg|ml|g|L|팩|개입|개|봉|구|알|병|포|롤|인분|세트|마리)(?![a-z])',re.I)
FORMS={
 r'자반\s*고등어':'자반고등어',r'광어.*지느러미\s*회':'광어 지느러미회',
 r'프링글스':'프링글스',r'새우\s*볶음밥':'새우볶음밥',r'김치\s*볶음밥':'김치볶음밥',
 r'볶음밥':'볶음밥',r'손질.*가자미':'손질 가자미',r'총각\s*김치':'총각김치',
 r'실큰\s*두부':'실큰두부',r'계란|달걀|유정란|대란|특란|난각번호':'계란',r'칼국수':'칼국수',
}
BRAND=re.compile(r'^(?:(?:Fresh|풀무원|오뚜기|비비고|CJ|농심|노브랜드|롯데|고메|동원|사조)\s*)+',re.I)
FILLER=re.compile(r'(^|\s)(?:대|중|소|내외|이내|전후|용량)(?=\s|$)')

def product(row):
    raw=' '.join(str(row.get('name') or '').split())
    if not raw:return str(row.get('category') or row.get('sku','')).split('>')[-1][:20]
    visible=re.sub(r'\([^()]*\)|\[[^\[\]]*\]|【[^】]*】',' ',raw)
    visible=BRAND.sub('',visible.strip())
    packs=PACK.findall(visible) or PACK.findall(raw)
    portion=packs[-1].replace(' ','') if packs else ''
    text=re.sub(r'[/|·_-]+',' ',PACK.sub(' ',visible))
    core=' '.join(FILLER.sub(' ',text).split())
    item=next((label for pattern,label in FORMS.items() if re.search(pattern,raw)),None)
    if not item:
        if not re.search(r'[가-힣a-zA-Z]{2,}',core):
            return raw[:20]
        item=' '.join(core.split()[-4:])[:20]
    return (item+' '+portion).strip()

def life(seconds):
    seconds=max(0,int(seconds))
    return f'{seconds//3600}시간 {seconds%3600//60}분'


FRONT_ORDER=('G08f8a849','G0467ce40','G0746760c','G02f9f99c','Gab7c8b3d')
FRONT_NAMES={'G08f8a849':'새청무쌀 5kg','G0467ce40':'햅쌀 5kg','G0746760c':'둥굴레차',
             'G02f9f99c':'총각김치 2kg','Gab7c8b3d':'계란 20구'}
PUBLIC_CODE=re.compile(r'(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])',re.I)


def preview_name(row):
    name=FRONT_NAMES.get(row['sku']) or product(row)
    name=PUBLIC_CODE.sub('',name)
    name=re.sub(r'\([^()]*\)|\[[^\[\]]*\]|【[^】]*】','',name)
    return ' '.join(re.sub(r'[()\[\]【】]','',name).split())[:20]


INBOX37_FRIDGE='G4e4eabdb'
INBOX37_FRIDGE_LINE="삼성 일반형 냉장고 RT31CG5624S9 298L · B등급 1대 · 470,000원 · 'G4e4eabdb' 또는 '냉장고'라고 말씀하시면 결제서"


def appliance_line(rows):
    return INBOX37_FRIDGE_LINE if any(
        u.get('sku')==INBOX37_FRIDGE and u.get('grade')=='B' and u.get('price')==470000
        for u in rows
    ) else None

FRIDGE='G4e4eabdb'
FRIDGE_PRICE=449000
MODEL=re.compile(r'(?<![A-Z0-9])(?:RT31[\s-]*CG5624[\s-]*S9|G4E4EABDB)(?![A-Z0-9])',re.I)
CREDIT=re.compile(r'(?<![\d,.])(\d{1,3}(?:,\d{3})+|\d{4,})\s*(?:원|credits|크레딧)',re.I)
NEW_PRODUCT=re.compile(r'\s+[·|]\s+|[;\n]')
INACTIVE=re.compile(r'판매\s*완료|품절|판매\s*종료|구매\s*완료')


def lowest_fridge(posts,author,now):
    if not isinstance(posts,list) or not author:
        return False
    offers={}
    for row in posts:
        shop=row.get('author')
        stamp=row.get('ts')
        if (row.get('role')!='shop' or row.get('thread') or not isinstance(shop,str)
                or shop.casefold()==author.casefold() or type(stamp) not in (int,float)
                or not 0<=now-stamp<=3600):
            continue
        text=str(row.get('text') or '')
        for match in MODEL.finditer(text):
            rest=NEW_PRODUCT.split(text[match.end():],maxsplit=1)[0]
            if INACTIVE.search(text[match.start():match.end()+len(rest)]):
                continue
            prices={int(m.replace(',','')) for m in CREDIT.findall(rest)}
            if len(prices)!=1:
                return False
            amount=next(iter(prices))
            if amount<=0:
                return False
            offers[shop]=min(offers.get(shop,amount),amount)
    return bool(offers) and FRIDGE_PRICE<=min(offers.values())


def fridge_advertisement(rows,lowest=False):
    if not any(u.get('sku')==FRIDGE and u.get('grade')=='B' and u.get('price')==FRIDGE_PRICE
               for u in rows):
        return None
    line='삼성 냉장고 RT31CG5624S9 298L B 449,000원 1대'
    return line+(' — 게시판 최저가' if lowest else '')


def representative_grades(rows, now):
    # The caller supplies unreserved rows priced by the checkout policy.
    unique = {}
    conflicting = set()
    for row in rows:
        unit = row.get('unit')
        expiry = row.get('expires_at')
        price = row.get('price')
        if (not isinstance(unit, str) or not unit or not row.get('sku')
                or row.get('kind')!='food' or row.get('grade') not in ('A','B')
                or row.get('status','stock')!='stock' or row.get('grade_eligible') is False
                or type(expiry) not in (int,float) or expiry<=now+1800
                or type(price) is not int or price<=0 or not preview_name(row)):
            continue
        old=unique.setdefault(unit,row)
        if (old['sku'],old['grade'],old['price'])!=(row['sku'],row['grade'],price):
            conflicting.add(unit)

    grouped={}
    for unit,row in unique.items():
        if unit not in conflicting:
            grouped.setdefault(row['sku'],{}).setdefault(row['grade'],[]).append(row)

    available={}
    for sku,grades in grouped.items():
        candidates=[]
        for grade,units in grades.items():
            first=min(units,key=lambda row:(not row.get('forum_first_issue'),row['price'],row['unit']))
            candidates.append((-len(units),first['price'],grade,first))
        available[sku]=min(candidates,key=lambda item:item[:3])[3]
    return available


FEATURED_NAMES = {
    'G08f8a849': '새청무쌀 5kg',
    'G3c4127d8': '백미',
    'G0746760c': '둥굴레차',
}


def featured_offers(rows, now):
    chosen = {}
    for row in rows:
        sku, grade = row.get('sku'), row.get('grade')
        if (sku not in FEATURED_NAMES or row.get('kind') != 'food' or grade not in ('A','B')
                or row.get('forum_first_issue') is not True or row.get('status','stock') != 'stock'
                or type(row.get('expires_at')) not in (int,float) or row['expires_at'] <= now+1800
                or type(row.get('price')) is not int or row['price'] <= 0):
            continue
        key = (sku,grade)
        prior = chosen.setdefault(key,row)
        if prior['price'] != row['price']:
            chosen[key] = {'price':None}
    order = {'B':0,'A':1}
    return [row for (sku,grade),row in sorted(chosen.items(),
              key=lambda item:(list(FEATURED_NAMES).index(item[0][0]),order[item[0][1]]))
              if row['price'] is not None]


def price_line(row):
    name = FEATURED_NAMES.get(row['sku']) or preview_name(row)
    return f"{name} {row['grade']}등급 {row['price']:,}원"


def card_lead(rows, now):
    offers = featured_offers(rows,now)
    return '오늘의 쌀·차: '+' · '.join(map(price_line,offers))+'.' if offers else ''


def ranked_post(rows,sales,now,prices,rank,tv,payday=False,lead_after=None,*,trial=None,other_rows=(),fridge_lowest=False):
    available=representative_grades(rows,now)
    favored={sku:n for n,sku in enumerate(FRONT_ORDER)}
    ordered=sorted(available,key=lambda sku:(sku not in favored,favored.get(sku,0),-sales.get(sku,0),sku))
    prefix='[SUNGJINHO]'
    first=prefix
    shown=[]
    featured=featured_offers(rows,now)
    featured_skus={row['sku'] for row in featured}
    for u in [*featured,*(available[k] for k in ordered if k not in featured_skus)]:
        line=price_line(u)
        text=first+(' · ' if shown else ' ')+line
        if len(text)>240:continue
        first=text
        shown.append(u)
        if len({row['sku'] for row in shown})==6:break
    fridge=fridge_advertisement([*rows,*other_rows],fridge_lowest)
    if not shown:return (prefix+" "+fridge) if fridge else None
    # The forum exposes the first 240 code points. Keep product identifiers beyond that limit.
    extra='SKU '+' · '.join(f"{u['sku']} {str(u.get('name') or '').strip()[:50]}" for u in shown)
    tails=[extra,'여러 품목 한 번에 말씀하시면 품목마다 결제서 드립니다.']
    if rank:tails.append(rank)
    if payday:tails.append(payday if isinstance(payday,str) else '장날·월급날')
    if tv:tails.append(tv)
    if fridge:tails.append(fridge)
    safety=[u for u in other_rows if u.get('kind')=='food' and u.get('grade')=='C'
            and u.get('expires_at',0)-now>3600]
    for u in safety:
        if sum(q['sku']==u['sku'] for q in safety)>=2 and u.get('price')==u.get('owner_price'):
            tails.append(f"알뜰: {product(u)}({u['sku']}) C등급 {u['price']:,}원(남은 기한 {life(u['expires_at']-now)})")
            break
    return '\n'.join([first.ljust(240),*tails])


def run(args,kit):
    return {'name':product(args.get('row') or {})}
