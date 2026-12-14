import httpx
import re,runpy

FAMILIES = {
    'meat': r'삼겹살|돼지고기|목살|쇠고기|소고기|신선육류|닭고기',
    'fish': r'가자미|고등어|갈치|연어|도미|광어|조기|삼치|대구|명태|꽁치|우럭|생선|해산물',
    'side': r'나물|시금치|취나물|콩나물|부추|반찬|김치|깍두기|젓갈|상추|채소|야채',
    'dairy': r'우유|멸균유|두유|요구르트|요거트|유음료|유제품',
    'rice': r'쌀|백미|현미|잡곡|곡물|햇반|즉석밥|찹쌀',
    'tea': r'둥굴레|허브차|녹차|보리차|유자차|홍차|티백|차(?:\s|$)',
    'drink': r'음료|주스|생수|샘물|커피|카페라떼',
    'egg': r'계란|달걀|유정란|난각번호|특란',
    'tofu': r'두부|순두부',
    'fruit': r'과일|사과|포도|복숭아|딸기|귤|바나나',
    'bread': r'빵|치아바타|베이커리',
    'ricecake': r'떡볶이|인절미|가래떡|떡국떡|떡',
    'noodle': r'메밀소바|소바|국수|칼국수|라면|파스타|스파게티',
    'paper': r'화장지|휴지|티슈',
}
FISH_PRIMARY = ('G045659e8','G82c2dc86','G0d8316fb')
DENY_FOOD = re.compile(r'식빵|빵|베이커리|쿠키|과자|아이스크림|케이크|치즈|버터|분유')
ALCOHOL = re.compile(r'소주|맥주(?!\s*효모)|주류|막걸리|와인')
DRIED = re.compile(r'멸치|건어물|마른\s*생선|건조|육수|어포|젓갈')
STRICT = re.compile(r'(?:이|그)\s*(?:상품|품목|제조사|브랜드)\s*만|'
                    r'다른\s*(?:건|것|품목|상품|생선|대안).{0,14}(?:안\s*사|제외|필요\s*없|원하지\s*않)|'
                    r'(?:[ABC]\s*등급|G[0-9a-f]{8}|[가-힣]{2,12})\s*만\s*(?:사|구매|필요|찾|주세요|원해|원합|보내)|'
                    r'(?:가자미|고등어|반찬|우유|두유|생선|포장|취나물|쌀|김치|두부|계란)만(?:\s|[,.;!?]|$)',re.I)
GRADE = re.compile(r'(?<![A-Za-z])([ABC])\s*등급',re.I)
LIFE_WISH = re.compile(r'기한.{0,16}(?:충분|넉넉)|(?:소비|유통)기한.{0,8}긴|먹을\s*기간.{0,8}충분')
SMALL_REQUEST = re.compile(r'소량|소포장|소용량|1\s*인용|한\s*사람(?:이|용)|작은\s*(?:포장|팩|용량|묶음)|혼자\s*(?:먹|쓸)')
BULK_ALTERNATIVE = re.compile(
    r'대용량|대포장|업소용|벌크|묶음|선물\s*세트|(?<![\d.,])(?:[6-9]|[1-9]\d+)\s*(?:팩|봉|병|통|세트)'
)


def pack_compatible(row,text):
    label=f"{row.get('name') or ''} {row.get('category') or ''}"
    return not SMALL_REQUEST.search(text) or not BULK_ALTERNATIVE.search(label)


EXACT_PRICE = re.compile(r'(?<!\d)([\d,]+)\s*(?:원|credits)\s*(?:이하|미만|안팎|만|이내|정도|까지)',re.I)


def tool(name):
    return runpy.run_path('tools/'+name+'/logic.py')


def families(label,category=''):
    full=' '.join((label,category))
    if ALCOHOL.search(full):
        return set()
    found={k for k,pattern in FAMILIES.items() if re.search(pattern,full,re.I)}
    if 'dairy' in found and DENY_FOOD.search(full):
        found.discard('dairy')
    if DRIED.search(full):
        found.discard('fish')
    if 'tea' in found:
        found.discard('drink')
    return found


def alternate_scope(subjects,text,by_name):
    scope=set()
    for word in subjects:
        row=by_name.get(word) or {}
        seen=families(word,str(row.get('category') or ''))
        if seen:
            scope.update(seen)
    if not scope and any(re.search(r'재고|품목|상품',s) for s in subjects):
        scope=families(text)
    if 'fish' in scope and not any(re.search(r'나물|김치|채소|야채|\b반찬\b.{0,8}(?:도|따로)',s) for s in subjects):
        scope.discard('side')
    return scope


def family_member(row,scope):
    hits=families(str(row.get('name') or ''),str(row.get('category') or ''))
    if row.get('kind')!='food':
        return 'paper' in scope and 'paper' in hits
    if 'fish' in scope and 'fish' in hits:
        return tool('shop_named_scope')['fresh_fish'](row)
    return bool((scope-{'fish','paper'}) & hits)


BAG_COFFEE = re.compile(r'봉지\s*(?:믹스\s*)?커피|믹스\s*커피')
COFFEE_FORMAT = re.compile(r'분말|스틱|믹스|인스턴트|(?:\d+)\s*T\b',re.I)
LIQUID_COFFEE = re.compile(r'캔(?:커피)?|병커피|액상|\d+\s*(?:ml|mL)\b',re.I)
MILK_FORM = re.compile(r'요거트|요구르트')
NO_SUBSTITUTES = re.compile(r'대체(?:품|재|안)?(?:은|는|도|을)?\s*(?:사(?:지|지는)\s*않|안\s*사|권하지\s*않|필요\s*없|제외|추천하지\s*(?:말|않))')
EXACT_ONLY = re.compile(r'그\s*상품에\s*한정|그\s*상품만|정확히\s*맞는\s*실제')
SPINACH = re.compile(r'시금치')
COFFEE_REFERENCES = re.compile(r'(?:커피|차|티백|음료)')
SHOULD_NOT_OFFER = re.compile(r'대신\s+|같은 범주 대안:')
PRODUCE_WEIGHT = re.compile(r'(\d+(?:\.\d+)?)\s*(kg|g)\s*(미만|이하)\s*(?:신선\s*)?(?:채소|야채|나물)',re.I)
PACKAGE_WEIGHT = re.compile(r'(?<![0-9.])(\d+(?:\.\d+)?)\s*(kg|g)\b',re.I)


def form_ok(row,text):
    name=str(row.get('name') or '')
    category=str(row.get('category') or '')
    if BAG_COFFEE.search(text) and COFFEE_REFERENCES.search(name+' '+category):
        return bool(re.search('커피|카페라떼',name) and COFFEE_FORMAT.search(name)
                    and not LIQUID_COFFEE.search(name))
    plain=bool(re.search(r'(?:플레인|무가당).{0,30}(?:요거트|요구르트)|(?:요거트|요구르트).{0,30}(?:플레인|무가당)',text))
    if plain and MILK_FORM.search(name):
        return bool(re.search(r'플레인|무가당',name))
    if SPINACH.search(text) and (NO_SUBSTITUTES.search(text) or EXACT_ONLY.search(text)):
        if re.search(r'채소|야채|나물|시금치|총각김치|견과|참치',name+' '+category):
            return bool(SPINACH.search(name))
    if (limit:=PRODUCE_WEIGHT.search(text)) and 'side' in families(name,category):
        upper=float(limit[1])*(1000 if limit[2].lower()=='kg' else 1)
        known=[float(w)*(1000 if u.lower()=='kg' else 1) for w,u in PACKAGE_WEIGHT.findall(name)]
        return bool(known and (max(known)<upper if limit[3]=='미만' else max(known)<=upper))
    return True


def alternative_member(row,scope,subject,text):
    family=families(str(row.get('name') or ''),str(row.get('category') or ''))
    name=str(row.get('name') or '')
    category=str(row.get('category') or '')
    if not form_ok(row,text):
        return False
    if MILK_FORM.search(subject) and not (MILK_FORM.search(name) and 'dairy' in family):
        return False
    if scope=={'side'} and not re.search(r'신선야채|신선채소|반찬/젓갈|>김치(?:>|$)',category):
        return False
    return family_member(row,scope)


def current(kit,root,task,text,now,skus,card,*,recommendation=False,include_task_hold=False,evidence=None):
    if not skus:
        return []
    policy,quote,bargain,fulfill,matcher,cards,intent=map(tool,(
        'shop_checkout_pricing','shop_quote','shop_bargain','shop_fulfill','shop_match',
        'shop_waiting_options','shop_checkout_intent_filter'))
    with httpx.Client(base_url=kit.market,timeout=2,trust_env=False,follow_redirects=False) as client:
        def get(path):
            headers={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
            response=client.get(path,headers=headers)
            response.raise_for_status()
            return response.json()
        chain=get('/api/chain')
        current_rows=get('/api/inventory')['units']
        source=[r for r in current_rows if r.get('sku') in skus and r.get('grade') in ('A','B')
                and r.get('status','stock')=='stock' and r.get('unit')]
        attached=tool('shop_checkout_fulfill_kernel').get('attach_food_certificates')
        if attached:
            source=attached(source,get)
    read=cards['read']
    if evidence is not None:
        evidence['observed']=True
    holds=read(root/'checkout-reservations.json',{})
    wording=re.sub(r'안\s*(?:산(?:다|다고|대요)|살(?:게요|래요|겁니다))','안 사요',text)
    wording=re.sub(r'빼\s*(?:주세요|주이소|달라|고)','제외해',wording)
    deny=intent['denied_skus'](wording,task,root,now,current_rows)
    refusals=re.findall(r'(?<![A-Za-z0-9가-힣])([가-힣]{2,12}|G[0-9a-f]{8})(?:은|는|을|를|도)?\s*'
                        r'(?:제외해|안\s*사요|말고|필요\s*없|사지\s*않)',wording,re.I)
    keys={re.sub(r'[은는을를도]$','',word).casefold() for word in refusals}
    deny.update(r['sku'] for r in current_rows if r.get('sku') and any(
        len(key)>=2 and key in (str(r.get('name') or '')+' '+str(r.get('category') or '')+' '+r['sku']).casefold() for key in keys))
    avoid=(card.get('comment') or {}).get('avoid') or [] if card else []
    if isinstance(avoid,str):
        avoid=[avoid]
    fees={'now':now,'market_fee_bps':int(chain['market_fee_bps']),
          'network_fee_credits':(int(chain['network_fee_credits'])+1)//2}
    book=read(root/'prices.json',{})
    sold=set(read(root/'market-sold-skus.json',{}).get('skus',[]))
    parsed=matcher['parse']({'text':text},{},{},now)
    request={'text':text,'qty':1}
    for key in ('need_hours','deadline'):
        if parsed.get(key) is not None:
            request[key]=parsed[key]
    if LIFE_WISH.search(text) or '임박' in avoid:
        request['need_hours']=max(12,request.get('need_hours') or 0)
    explicit=GRADE.search(text)
    if (explicit and explicit[1].upper() not in intent.get('rejected_grades',lambda _:set())(text)
            and '가능하면' not in text and '선호' not in text and not recommendation):
        request['grade']=explicit[1].upper()
    cap=parsed.get('budget')
    amount=EXACT_PRICE.search(text)
    if not recommendation and amount:
        stated=int(amount[1].replace(',',''))
        cap=min(stated,cap) if type(cap) is int else stated
    if recommendation and type(card.get('median_price')) in (int,float):
        typical=int(card['median_price'])*2
        cap=min(typical,cap) if type(cap) is int else typical
    if evidence is None:
        prices={}
        candidates=[]
        for row in source:
            uid=row['unit']
            hold=holds.get(uid,{})
            reserved=hold.get('until',0)>now and not (include_task_hold and hold.get('task')==task)
            if (not form_ok(row,text) or not pack_compatible(row,text) or not row.get('cert') or row['sku'] in deny or reserved
                    or not matcher['stock_name_fits'](row,text) or not cards['permitted'](row,avoid,matcher,now)
                    or not intent.get('unit_intent_ok',lambda *_:True)(row,text,now) or not fulfill['sale_life'](row,text,now) or not policy['allowed'](row,request,now)):
                continue
            q=policy['final_price'](row,request,book,fees,quote['price'],bargain['decide'],None,sold)
            if not q or q.get('near_disposal_45'):
                continue
            prices[uid]=q
            candidates.append(row)
        observations={}
    else:
        observations={}
        prices={}
        candidates=[]
        for row in source:
            uid=row['unit']
            if evidence is not None and not (row.get('expires_at') or now+1)>now:
                continue
            hold=holds.get(uid,{})
            reserved=hold.get('until',0)>now and not (include_task_hold and hold.get('task')==task)
            if reserved:
                reason='reserved'
            elif (not form_ok(row,text) or not pack_compatible(row,text)
                    or not fulfill['sale_life'](row,text,now) or not policy['allowed'](row,request,now)):
                reason='grade_life_or_pack'
            elif (not row.get('cert') or row['sku'] in deny or not cards['permitted'](row,avoid,matcher,now)
                    or not intent.get('unit_intent_ok',lambda *_:True)(row,text,now)):
                reason='other_condition'
            elif not matcher['stock_name_fits'](row,text):
                reason='name_mismatch'
            else:
                q=policy['final_price'](row,request,book,fees,quote['price'],bargain['decide'],None,sold)
                if q and not q.get('near_disposal_45'):
                    prices[uid]=q
                    candidates.append(row)
                    reason=None
                else:
                    reason='price_none' if q is None else 'other_condition'
            if evidence is not None:
                observations.setdefault(row['sku'],[]).append([row,reason])
    policy['monotonic_prices'](candidates,prices)
    results=[]
    for row in candidates:
        q=prices.get(row['unit'])
        if not q or type(q.get('price')) is not int or q['price']<=0 or type(cap) is int and q['price']>cap:
            continue
        results.append({'unit':row['unit'],'sku':row['sku'],'name':' '.join(row['name'].split())[:64],
                        'grade':row['grade'],'price':q['price'],'expiry':row.get('expires_at')})
    if evidence is not None:
        observed_skus={row['sku'] for row in results}
        for sku, entries in observations.items():
            reasons=[why or ('price_none' if prices.get(row['unit']) is None else 'grade_life_or_pack') for row,why in entries]
            available=[]
            if sku not in observed_skus:
                # Recheck only the identified SKU that failed the name test after the other conditions passed.
                alternative_prices={}
                physical=[]
                for row,why in entries:
                    if why!='name_mismatch':
                        continue
                    q=policy['final_price'](row,request,book,fees,quote['price'],bargain['decide'],None,sold)
                    if q and not q.get('near_disposal_45'):
                        physical.append(row)
                        alternative_prices[row['unit']]=q
                policy['monotonic_prices'](physical,alternative_prices)
                for row in physical:
                    q=alternative_prices.get(row['unit'])
                    if (q and type(q.get('price')) is int and q['price']>0
                            and (type(cap) is not int or q['price']<=cap)):
                        available.append({**row,'price':q['price'],'expiry':row.get('expires_at')})
            evidence.setdefault('skus',{})[sku]={'ab_count':len(entries),'reasons':reasons,'available':available}
    if getattr(kit, "checkout_turn", None) is not None and not recommendation:
        from checkout_native_providers import record_quotes
        observed_prices = {row["unit"]: {"price": row["price"]} for row in results}
        requested = set(skus)
        inspected = [row for row in current_rows if row.get("sku") in requested and row.get("status") == "stock"]
        record_quotes(kit, inspected, observed_prices, holds, requested, task, now)
    return sorted(results,key=lambda row:(skus.index(row['sku']),row['grade'],row['price'],row['expiry'] or float('inf')))


def run(args,kit):
    return {'mode':'same-family verified A/B stock alternatives without payments or reservations'}
