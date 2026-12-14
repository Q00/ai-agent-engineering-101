import re,runpy

CODE=re.compile(r'(?<![a-z0-9_])G[0-9a-f]{8}(?![a-z0-9_])',re.I)
TV=re.compile(r'(?<![a-z0-9])(?:메가\s*)?(?:tv(?![a-z0-9])|티비|텔레비전)|(?<![0-9])40\s*(?:인치|inch\b)',re.I)
STOP=re.compile(r'^(?:은|는|을|를|이|가)?\s*(?:말고|제외|필요\s*없|이미\s*샀|샀|산\s*뒤|구매했)')
SPLIT=re.compile(r'[\n,;](?!\d)|[.!?。](?!\d)|(?:이랑|하고|및|와|(?<!사)과|랑)\s+')
FRESH_FISH=re.compile(r'생선|생물\s*생선|손질\s*해산물')
DRIED_FISH=re.compile(r'멸치|건어물|마른\s*생선')
FISH_PRIMARY=('G045659e8','G82c2dc86')
SMALL=re.compile(r'소포장|소량|작은\s*(?:것|포장|단위)|적은\s*(?:양|수량)|(?:혼자|두\s*식구).{0,9}(?:먹|쓸)')
PACK_LIMIT=re.compile(r'\d+(?:\.\d+)?\s*(?:kg|g|ml|L|구|개)\s*(?:이하|미만|넘지)',re.I)
STAPLE=(
    (r'계란|달걀|유정란|한계란|난각번호',r'계란|달걀|유정란|등급란|한계란', '계란'),
    (r'김치|알타리',r'김치(?!\s*용)|알타리','김치'), (r'실큰\s*두부|두부',r'두부','두부'),
    (r'콩나물',r'콩나물','콩나물'), (r'취나물',r'취나물','취나물'),
    (r'시금치',r'시금치','시금치'), (r'쌈\s*채소',r'쌈\s*채소','쌈채소'),
    (r'두절(?:\s*손질)?\s*가자미',r'두절|4\s*미','두절 가자미'),
    (r'가자미',r'가자미','가자미'), (r'자반\s*고등어|고등어',r'고등어','고등어'),
    (r'믹스\s*커피|카페\s*라떼',r'믹스커피|카페라떼|카페 라떼|커피믹스','커피'),
    (r'파스타|스파게티',r'파스타|스파게티','파스타'),
    (r'암돼지\s*목살|목살\s*구이용',r'목살','목살 구이용'),
    (r'칼국수',r'칼국수','칼국수'), (r'칼집\s*삼겹살',r'칼집.*삼겹살','칼집 삼겹살'),
)

def mention(pattern,text):
    return any(not STOP.match(text[m.end():]) for m in (pattern.finditer(text) if isinstance(pattern,re.Pattern) else re.finditer(pattern,text,re.I)))

MILK=re.compile(r'(?<!두)우유')
MILK_FOOD=re.compile(r'빵|베이커리|쿠키|과자|케이크|아이스크림|빙과')
MILK_CATEGORY=re.compile(r'우유|멸균유|유음료|유제품')


def milk_product(row):
    name=str(row.get('name') or '')
    category=str(row.get('category') or '')
    if not re.search(r'우유|멸균유',name) or MILK_FOOD.search(name+' '+category):return False
    return bool(MILK_CATEGORY.search(category) or re.search(r'(?:우유|멸균유).{0,12}\d+(?:\.\d+)?\s*(?:ml|l)\b',name,re.I))


def milk_request(text):
    return mention(MILK,text) and not MILK_FOOD.search(text)


def ordered(groups):
    result={}
    for label,skus in groups:
        if skus and any(set(skus)&set(old) for old in result.values()):continue
        if label in result:continue
        result[label]=skus
    return result

def name_key(value):
    return re.sub(r'[^가-힣a-z0-9]', '', str(value or '').casefold())


FISH_SPECIES=re.compile(r'가자미|고등어|갈치|연어|도미|광어|조기|삼치|대구|명태|꽁치|우럭')
FISH_ALT='대신 가능한 생선'
FISH_EXACT=re.compile(r'그\s*(?:상품|제품)만|이\s*(?:상품|제품)만|다른\s*(?:건|것|생선).{0,8}(?:안\s*사|필요\s*없|제외)')

def fresh_fish(unit):
    area=str(unit.get('category') or '')
    name=str(unit.get('name') or '')
    return unit.get('kind')=='food' and ('신선생선' in area or '생선' in area and FISH_SPECIES.search(name)) and not DRIED_FISH.search(name+' '+area)


def fish_request(line, rows, matcher):
    targets=[m[0] for m in FISH_SPECIES.finditer(line) if not STOP.match(line[m.end():])]
    if not targets or DRIED_FISH.search(line) or re.search(r'통조림|어묵|생선\s*캔',line):
        return None
    fish=[u for u in rows if fresh_fish(u)]
    if len(set(targets))>1:
        fits=matcher.get('stock_name_fits',lambda *_:True)
        options=[(name,sorted({u['sku'] for u in fish if name in str(u.get('name') or '') and fits(u,line)}))
                 for name in dict.fromkeys(targets)]
        if any(skus for _,skus in options):
            return options
        fallback=fresh_candidates(fish) if not (FISH_EXACT.search(line) or PACK_LIMIT.search(line)) else []
        return [*options,(FISH_ALT,fallback)] if fallback else options
    target=targets[0]
    same=[u for u in fish if target in str(u.get('name') or '')]
    cuts=[('두절',r'두절'),('특대',r'특대'),('자반',r'자반')]
    cut=next(((label,pattern) for label,pattern in cuts if re.search(pattern,line)),None)
    if cut:
        same=[u for u in same if re.search(cut[1],str(u.get('name') or ''))]
    label=f'{cut[0]} {target}' if cut else target
    fits=matcher.get('stock_name_fits',lambda *_:True)
    skus=sorted({u['sku'] for u in same if fits(u,line)})
    if skus:
        return [(label,skus)]
    exact_only=FISH_EXACT.search(line) or PACK_LIMIT.search(line)
    options=fresh_candidates([u for u in fish if u not in same]) if not exact_only else []
    return [(label,[]),(FISH_ALT,options)] if options else [(label,[])]


def fresh_candidates(rows):
    live=[u for u in rows if u.get('status','stock')=='stock' and u.get('grade') in ('A','B')
          and fresh_fish(u)]
    grade_rows={u['sku'] for u in live if u['sku'] in FISH_PRIMARY}
    if not grade_rows:
        grade_rows={u['sku'] for u in live if '신선생선' in str(u.get('category') or '')}
    return sorted(grade_rows,key=lambda sku:(sku not in FISH_PRIMARY,sku))

def fresh_meal(text):
    return runpy.run_path('tools/shop_query_guard_core/logic.py')['fresh_meal'](text)

def choose(text,rows,matcher,catalog=()):
    intent=runpy.run_path('tools/shop_checkout_intent_filter/logic.py')
    contracts=intent.get('checkout_contract',lambda _:())(text)
    if contracts:
        groups=intent['contract_groups'](rows,contracts)
        allowed={sku for skus in groups.values() for sku in skus}
        for label,sku in (('산과들에 원데이 그래놀라 30봉','G0600a710'),
                          ('오뚜기밥 210g 6개','Gc8e4e488')):
            if label in groups and not groups[label]:
                groups[label]=[sku]
        return set(allowed),allowed,groups
    guard=runpy.run_path('tools/shop_query_guard_core/logic.py')
    if guard['anchovy_clarification'](text):
        found=fresh_candidates(rows)
        return set(found),set(found),{'손질 생선':found}
    focus=runpy.run_path('tools/shop_named_focus/logic.py')
    target=focus['current_focus'](text,[*catalog,*rows])
    focused_subjects = ()
    if target:
        scope = intent['turn_checkout_scope'](text) or intent['turn_checkout_scope_base'](text, force=True)
        approved = (scope or {}).get('allowed', {})
        # Alias mentions of one product do not turn a single-item order into a basket.
        requested = [frozenset(row['sku'] for row in (*catalog, *rows)
                               if intent['turn_item_matches'](row, subject))
                     for subject in approved]
        focused = {target['sku']}
        if not any(skus and skus.isdisjoint(focused) for skus in requested):
            sku=target['sku']
            return {sku},{sku},{sku:[sku]}
        focused_subjects = intent['turn_mentions'](target['label'])
    by_key={u['sku'].casefold():u['sku'] for u in [*catalog,*rows]}
    fixed=set();parts=[]
    named=matcher.get('stock_names',lambda *_:set())
    fits=matcher.get('stock_name_fits',lambda *_:True)
    pack=matcher.get('pack_size',lambda _:None)
    for raw in SPLIT.split(text):
        line=raw.strip()
        if not line:continue
        ids=[by_key.get(m[0].casefold(),m[0]) for m in CODE.finditer(line) if not STOP.match(line[m.end():])]
        if ids:
            for sku in ids:
                parts.append((sku,[sku]));fixed.add(sku)
            continue
        fish=fish_request(line,rows,matcher)
        if fish is not None:
            parts.extend(fish)
            fixed.update(sku for _,skus in fish for sku in skus)
            continue
        if guard['fresh_meal'](line):
            options=fresh_candidates(rows)
            parts.append(('손질 생선',options))
            fixed.update(options)
            continue
        if mention(TV,line):
            sku='G7f82f04e';parts.append(('TV',[sku]));fixed.add(sku);continue
        pool=[u for u in rows if not MILK.search(str(u.get('name') or '')) or milk_product(u)] if milk_request(line) else rows
        line_key=name_key(line)
        exact={u['sku'] for u in pool if len(full:=name_key(u.get('name')))>8 and full in line_key}
        if exact:
            for sku in sorted(exact):
                parts.append((sku,[sku]));fixed.add(sku)
            continue
        names=named(line,pool)
        items=matcher['analyze'](line).get('items',[])
        for query,product,label in STAPLE:
            if not mention(query,line):continue
            stock=[u for u in pool if re.search(product,str(u.get('name','')),re.I)
                   and (label!='두절 가자미' or '가자미' in u.get('name',''))]
            if label=='김치':
                stock=[u for u in stock if not u.get('category') or str(u['category']).split('>')[-1]=='김치']
                if not re.search(r'배추김치|포기김치|볶음김치|백김치|깍두기|열무김치',line) and not SMALL.search(line):
                    main=[u for u in stock if u['sku']=='G02f9f99c']
                    if main:stock=main
            if label=='커피' and re.search(r'원두\s*커피',line) and not re.search(r'믹스|라떼',line):continue
            if label=='가자미' and re.search(r'두절(?:\s*손질)?\s*가자미',line):continue
            specific=[u for u in stock if u['sku'] in names]
            if specific:stock=specific
            stock=[u for u in stock if fits(u,line)]
            if not stock and not PACK_LIMIT.search(line):continue
            if SMALL.search(line) and not PACK_LIMIT.search(line):
                sized=[(n,u) for u in stock if (n:=pack(u))]
                if sized:
                    smallest=min(n for n,_ in sized)
                    stock=[u for n,u in sized if n==smallest]
            skus=sorted({u['sku'] for u in stock})
            if skus:parts.append((label,skus));fixed.update(skus)
        by_name=sorted({u['sku'] for u in pool if u['sku'] in names and fits(u,line)
                        and (not mention(r'김치',line) or not re.search(r'김치\s*용',u.get('name','')))})
        for sku in by_name:
            if sku not in fixed:
                # Generic words naming several units form one request, not one per variant.
                parts.append((by_name[0],by_name));fixed.update(by_name)
                break
        for item in items:
            label=item['label']
            if not mention(re.escape(label),line) and re.search(re.escape(label),line):continue
            candidates=[u for u in pool if matcher['matches'](u,item) and fits(u,line)
                        and (not milk_request(line) or not re.search(r'우유|두유',label) or milk_product(u))]
            if re.search(r'가공육|햄\s*류|소시지',line):
                candidates=[u for u in candidates if re.search(r'가공육|햄류|소시지|베이컨|육가공',
                                                               str(u.get('category') or ''))]
            if SMALL.search(line) and not PACK_LIMIT.search(line):
                sizes=[(amount,u) for u in candidates if (amount:=pack(u))]
                if sizes:
                    low=min(amount for amount,_ in sizes);candidates=[u for amount,u in sizes if amount==low]
            skus=sorted({u['sku'] for u in candidates})
            if any(set(skus)&set(other) for _,other in parts):continue
            if any(key==label for key,_ in parts):continue
            parts.append((label,skus))
    species={m[0] for m in FISH_SPECIES.finditer(text) if not STOP.match(text[m.end():])}
    named_fish={label for label,_ in parts if label in species}
    if len(named_fish)>1:
        parts=[pair for pair in parts if pair[0]!='손질 생선']
    if intent['FLEX_GREENS'].search(text):
        greens=sorted({row['sku'] for row in rows if row.get('kind')=='food' and
                      (str(row.get('category') or '').split('>')[-1].startswith('신선야채')
                       or '나물' in str(row.get('name') or '')
                       and str(row.get('category') or '').split('>')[-1]=='반찬/젓갈')})
        if greens:
            labels={'채소','야채','나물','제철 나물'}
            parts=[pair for pair in parts if pair[0] not in labels or pair[1]]
            if not any(set(skus)&set(greens) for _,skus in parts):
                parts.append(('나물·채소',greens))
            fixed.update(greens)

    narrow=intent.get('narrow_drink_groups')
    if narrow:
        parts,fixed=narrow(text,rows,parts,fixed)
    if focused_subjects:
        sku = target['sku']
        for index,(label,skus) in enumerate(parts):
            if sku in skus or set(intent['turn_mentions'](label)).intersection(focused_subjects):
                parts[index] = (target['label'], [sku])
        allowed = {item for _,skus in parts for item in skus}
        fixed = (fixed & allowed) | {sku}
    groups=ordered(parts)
    return fixed,{s for group in groups.values() for s in group},groups

def run(args,kit):
    return {'requires':'authenticated inventory, catalog and shop_match'}
