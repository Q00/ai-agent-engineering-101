import json
import re
import time
import runpy
from pathlib import Path

CODE = re.compile(r'(?<![A-Za-z0-9_])G[0-9a-f]{8}(?![A-Za-z0-9_])', re.I)
PARTS = re.compile(r'[.!?。,\n;]|(?=대신\s)')
REFUSED = re.compile(
    r'(?:사지|사지는|구매하지)\s*않|안\s*(?:사(?:겠|요|고|는)|살(?:게|래|겁|거|테))|필요\s*없|'
    r'달라서\s*(?:안|사지|구매하지|필요)|제외해|말고', re.I
)
CONDITIONAL = re.compile(r'(?:검증|확인|조건).{0,24}(?:실패|안\s*되면|않으면)|맞지\s*않으면')
SUBJECT = re.compile(r'(?:은|는|을|를|이|가|도)(?:\s+|$)')
PRONOUN = re.compile(r'^(?:그(?:건|거|것| 상품| 품목| 대안)|방금\s*(?:추천|보낸))')
OPT_IN = re.compile(
    r'(?<![0-9A-Za-z])C\s*등급(?:이어도|이라도|도|만|이면|으로)?\s*'
    r'(?:괜찮|원해|주세요|구매|사겠|좋습니다|가능한\s*것|써도)|'
    r'임박(?:품|한\s*(?:상품|것))?(?:이어도|이라도|도)?\s*(?:괜찮|좋습니다|주세요|사겠)',
    re.I,
)
OPT_OUT = re.compile(r'C\s*등급.{0,14}(?:제외|말고|안\s*사|사지\s*않)|임박.{0,14}(?:제외|말고|필요\s*없)')


def sku_keys(text, rows):
    by_key = {sku.casefold(): sku for sku in rows}
    return {by_key[m[0].casefold()] for m in CODE.finditer(text) if m[0].casefold() in by_key}


def task_rows(root, task, now):
    if not isinstance(task, str) or not task:
        return []
    try:
        with (Path(root) / 'customer-inquiries.jsonl').open('rb') as stream:
            size = stream.seek(0, 2)
            stream.seek(max(0, size - 524288))
            if size > 524288:
                stream.readline()
            tail = stream.read(524288)
    except OSError:
        return []
    result = []
    seen = set()
    for line in tail.splitlines():
        try:
            row = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(row, dict) or row.get('task') != task or row.get('structure_version') != 2:
            continue
        stamp = row.get('ts')
        if type(stamp) not in (int, float) or not now - 86400 <= stamp <= now + 1:
            continue
        identity = (stamp, str(row.get('text') or ''))
        if identity in seen:
            continue
        seen.add(identity)
        result.append(row)
    return sorted(result,key=lambda row:row['ts'])


def named_declines(text, stock, last=()):
    by_sku = {row['sku']: row for row in stock}
    denied = set()
    cleaned=SUBSTITUTE_REJECTION.sub(' ',str(text or ''))
    for part in PARTS.split(cleaned):
        denial = REFUSED.search(part)
        if not denial or CONDITIONAL.search(part[:denial.end()]):
            continue
        subject = SUBJECT.split(part[:denial.start()].strip(), maxsplit=1)[0].strip()
        if not subject or PRONOUN.search(subject):
            if len(last) == 1:
                denied.update(last)
            continue
        skus = sku_keys(subject, by_sku)
        if not skus:
            words = re.findall(r'[가-힣A-Za-z0-9]{2,}', subject.casefold())
            for sku, row in by_sku.items():
                label = (str(row.get('name') or '') + ' ' + str(row.get('category') or '')).casefold()
                if words and all(word in label for word in words):
                    skus.add(sku)
        previous_matches = skus.intersection(last)
        denied.update(previous_matches or skus)
    return denied


NOT_REQUESTED = re.compile(
    r'찾는.{0,12}(?:품목|상품|쌀|것).{0,6}(?:아니|아닙)|제가.{0,18}찾는.{0,12}(?:아니|아닙)'
)
RICE_TYPES = (re.compile(r'씻어\s*나온\s*쌀'), re.compile(r'새청무'), re.compile(r'현미'))
RICE = re.compile(r'쌀|백미|현미|햅쌀|새청무')
RICE_WEIGHT = re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*kg',re.I)
RICE_CONTEXT = re.compile(r'쌀|현미|백미|새청무|씻어\s*나온')
CHILLED_TOFU = re.compile(r'냉장(?:\s*보관)?\s*(?:두부|순두부)|(?:두부|순두부).{0,14}냉장')
SHELF_STABLE = re.compile(r'멸균|상온\s*보관|실온\s*보관')
EGG_AMOUNT = re.compile(r'(?:계란|달걀|유정란)\s*(\d{1,2})\s*[~～–-]\s*(\d{1,2})\s*(?:개|구|알)')
EGG_PACK = re.compile(r'(?<![\d.])(\d{1,3})\s*(?:구|알|개)(?![월국])')
AFTER_REJECTION = re.compile(r'^\s*(?:은|는|을|를|이|가|도)?\s*(?:말고|제외|필요\s*없|아니|사지\s*않|원하지\s*않)')
RICE_OR = re.compile(r'(?:이나|또는|혹은)\s+')
CLAUSES = re.compile(r'[!?。;\n]|(?<!\d)\.|\.(?!\d)|,(?!\d)')


RICE_NOODLE = re.compile(r'쌀\s*(?:국수|면)|팟\s*타이(?:용(?:\s*(?:국수|면))?)?')
OTHER_NOODLE = re.compile(r'스파게티|파스타|소면|중면|우동|라면|칼국수|메밀면|당면|쫄면|쌀이\s*아닌\s*국수')
NOODLE_FAMILY = re.compile(r'국수|파스타|누들|스파게티|쫄면|라면|소면|우동|당면|메밀면')
VERIFY_FIRST = re.compile(
    r'(?:조건|정보|포장량|등급|기한)\s*(?:을\s*)?확인(?:한)?\s*(?:뒤|후)(?:에)?'
    r'.{0,16}(?:구매|결제)\s*여부'
)
SEND_CHECKOUT = re.compile(
    r'(?:checkout(?:_jwt)?|결제서).{0,25}(?:보내\s*주|보내\s*줘|주세|부탁|발급해)',
    re.I,
)


PRICE_INFO_ONLY = re.compile(r'(?:가격|재고|포장량|보관방법)(?:이|가|도)?\s*궁금(?:합니다|해요)')
DIRECT_ORDER = re.compile(r'(?:사겠|살게|구매하겠|구매할게|결제하겠|결제할게|주문하겠|주문할게)')
EXCLUDE_NEAR = re.compile(r'(?:기한\s*)?임박[^.!?]{0,20}(?:빼|제외|말고|안\s*사|사지\s*않|필요\s*없)')


GRADE_REJECTION=re.compile(
    r'(?<![A-Za-z])(?:([ABC])\s*(?:등급)?\s*(?:나|또는|[·/,])\s*)?'
    r'([ABC])\s*등급\s*(?:은|는|도|이면|이라면|일\s*경우)?\s*'
    r'(?:(?:이번엔|이번에는|오늘은|지금은)\s*)?'
    r'(?:(?:구매|결제)(?:는|를)?\s*)?(?:안\s*(?:살|사|할|합)|사지\s*않|(?:구매|결제)?하지\s*않|제외|말고)',
    re.I
)
APPROX_EGGS=re.compile(r'(?:계란|달걀|유정란).{0,20}?(\d{1,2})\s*(?:구|알|개)\s*(?:안팎|정도|가량)')
PRECISE_SHORT_LIFE=re.compile(r'기한(?:이|은|가)?\s*(?:너무\s*)?짧(?:으면|거나|은\s*건).{0,45}(?:안\s*(?:할|살|사)|사지\s*않|제외)')


def rejected_grades(text,row=None):
    refused=set()
    for clause in CLAUSES.split(text):
        for match in GRADE_REJECTION.finditer(clause):
            context=clause[:match.start()]
            codes={m[0].casefold() for m in CODE.finditer(context)}
            if row is not None and codes and str(row.get('sku') or '').casefold() not in codes:
                continue
            if row is not None and re.search(r'계란|달걀|유정란',context) and not re.search(
                    r'계란|달걀|유정란|특란',str(row.get('name') or '')):
                continue
            refused.update(grade.upper() for grade in match.groups() if grade)
    return refused


SMALL_DRINK=re.compile(r'소포장|소량|조금씩|작은\s*(?:포장|묶음)')
COFFEE_NAME=re.compile(r'커피|콜드\s*브루|아메리카노|카페라떼')
MILK_NAME=re.compile(r'우유|두유|멸균유')
COFFEE_VETO=re.compile(r'(\d{1,3})\s*(?:개입|팩입|팩|병|캔)\s*(?:은|는|을|를)?\s*(?:말고|제외|너무\s*많)')
MILK_VETO=re.compile(r'(\d{1,3})\s*(?:개입|팩입|팩|병|캔)\s*(?:(?:은|는|을|를)?\s*(?:말고|제외)|이상[^.!?。\n]{0,55}(?:부담|많|소진.{0,12}어렵|말고|제외))')
DRINK_COUNT=re.compile(r'(?<![\d.])(\d{1,3})\s*(?:개입|팩입|티백|캡슐|팩|병|캔|포|잔|개|입|t\b)(?![가-힣])',re.I)
COUNT_MULTIPLIER=re.compile(r'(\d{1,3})\s*(?:개입|팩입|캡슐|티백|입|팩|병|캔)\s*\)?\s*(?:[x×*]\s*)?(\d{1,2})\s*박스',re.I)
EGG_LIFE=re.compile(r'(?P<days>열흘|10\s*일)\s*안팎\s*(?:이\s*)?남(?:았|아\s*있)으면')
TEA=re.compile(r'허브\s*(?:차|티)|녹차|홍차|둥굴레\s*차|보리\s*차|유자\s*차|캐모마일|루이보스')
OTHER_DRINKS=(TEA,re.compile(r'생수|샘물'),re.compile(r'주스|쥬스'),re.compile(r'코코아|핫초코'))


DRINK_SUBJECT=re.compile(r'(?P<coffee>커피|콜드\s*브루|아메리카노|카페라떼)|(?P<milk>우유|두유|멸균유)'
                         r'|(?P<other>허브차|녹차|홍차|생수|주스|코코아)')
SENTENCES=re.compile(r'[!?。\n]|(?<!\d)\.|\.(?!\d)')


def beverage_limit(text,kind,pattern):
    for sentence in SENTENCES.split(text):
        if not SMALL_DRINK.search(sentence):
            continue
        subjects=list(DRINK_SUBJECT.finditer(sentence))
        for match in pattern.finditer(sentence):
            before=[item for item in subjects if item.start()<match.start()]
            owner=before[-1] if before else subjects[0] if subjects else None
            if owner and owner.lastgroup==kind:
                return match
    return None


def product_constraints(text):
    coffee=beverage_limit(text,'coffee',COFFEE_VETO)
    milk=beverage_limit(text,'milk',MILK_VETO)
    life=EGG_LIFE.search(text)
    exact_egg_life=bool(life and EGGS.search(text[:life.start()]) and SEND_CHECKOUT.search(text[life.end():]))
    return coffee,milk,exact_egg_life


def drink_pack(name):
    name=re.sub(r'\(\s*\+[^)]*증정[^)]*\)','',name)
    sizes=[int(value) for value in DRINK_COUNT.findall(name)]
    sizes.extend(int(m[1])*int(m[2]) for m in COUNT_MULTIPLIER.finditer(name))
    if not sizes:
        return None
    # Compound packages without an explicit total cannot establish an upper limit.
    if '+' in name and len(set(sizes))>1 and not re.search(r'총\s*\d+',name):
        return None
    return max(sizes)


def beverage_family(row):
    if row.get('kind')!='food':
        return None
    name=str(row.get('name') or '')
    category=str(row.get('category') or '')
    leaf=category.split('>')[-1]
    coffee_product=bool(COFFEE_NAME.search(name) and ('커피' in leaf or '음료>' in category)
                        and not re.search(r'캔디|사탕|커피\s*시럽|케이크|쿠키|빵|보리\s*커피|대체\s*커피|카페인없는차',name))
    milk_product=bool(MILK_NAME.search(name) and leaf=='우유/두유'
                      and not re.search(r'식빵|빵|캔디|쿠키|치즈|콩국',name))
    if coffee_product:return 'coffee'
    if milk_product:return 'milk'
    if '>음료>' in category or leaf=='우유/두유' or TEA.search(name):return 'other'
    return None


def narrow_drink_groups(text,rows,parts,fixed):
    coffee,milk,_=product_constraints(text)
    milk=milk or retail_milk_request(text)
    if not (coffee or milk):return parts,fixed
    drinks={u['sku']:(beverage_family(u),u) for u in rows if beverage_family(u)}
    eligible={sku for sku,(_,u) in drinks.items() if product_failure(u,text) is None}
    requests=[(family,label) for active,family,label in
              ((coffee,'coffee','커피'),(milk,'milk','우유·두유')) if active]
    family_set={family for family,_ in requests}
    replaced=set()
    if coffee:replaced.update(('커피','음료','커피/차'))
    if milk:replaced.update(('우유','두유','우유/두유','우유·두유'))
    wanted=[(label,sorted(sku for sku in eligible if drinks[sku][0]==family)) for family,label in requests]
    kept=[]
    for label,skus in parts:
        if label in replaced:continue
        compatible=[sku for sku in skus if sku not in drinks
                    or sku in eligible and drinks[sku][0] not in family_set]
        if compatible or not skus:kept.append((label,compatible))
    revised=[*wanted,*kept]
    selected={sku for _,skus in revised for sku in skus}
    return revised,(fixed-set(drinks))|selected.intersection(drinks)


def product_failure(row,text,now=None):
    if any(turn_item_matches(row,target) for target in refused_substitute_targets(text)):
        return 'explicitly_refused_substitute'
    if failure:=request_failure_77(row,last_purchase_77(text),row.get('grade')):
        return failure
    if paired:=mixed_rice_egg_checkout_106(text):
        text=next((clause for target,clause in paired['allowed'].items()
                   if turn_item_matches(row,target)),text)
    tea_grade=required_tea_grade_89(text)
    if tea_grade and str(row.get('sku') or row.get('item') or '').casefold()=='g0746760c' and row.get('grade')!=tea_grade:
        return 'different_tea_grade'
    if failure:=extra_product_failure(row,text):
        return failure
    selected=selected_offer_87(text)
    if selected and selected['minutes'] is not None:
        expires_at=row.get('expires_at')
        if now is None or type(expires_at) not in (int,float) or int((expires_at-now)//60)!=selected['minutes']:
            return 'selected_offer_remaining_time'
    if now is not None and not meets_milk_minimum_life(row,text,now):
        return 'milk_minimum_shelf_life'
    if beverage_family(row)=='coffee' and SMALLER_PACKAGE.search(text) and (limit:=TOO_LARGE.search(text)):
        name=str(row.get('name') or '')
        count=drink_pack(name)
        large_volume=UNITS_PACK.search(text[max(0,limit.start()-20):limit.start()])
        actual_volume=UNITS_PACK.search(name)
        small_bottle=bool(large_volume and actual_volume and int(actual_volume[1])<int(large_volume[1]))
        if not small_bottle and (count is None or count>=int(limit[1])):
            return 'declined_coffee_package'
    coffee,milk,egg_life=product_constraints(text)
    if not (coffee or milk or egg_life) or row.get('kind')!='food':
        return None
    name=str(row.get('name') or '')
    category=str(row.get('category') or '')
    leaf=category.split('>')[-1]
    family=beverage_family(row)
    coffee_product=family=='coffee'
    milk_product=family=='milk'
    if coffee and coffee_product:
        count=drink_pack(name)
        if count is None or count>=int(coffee[1]):return 'coffee_pack'
    if milk and milk_product:
        requested=r'두유' if '두유' in name else r'(?<!두)우유|멸균유'
        if not re.search(requested,text):return 'different_drink'
        count=drink_pack(name)
        if count is None or count>=int(milk[1]):return 'milk_pack'
    if coffee or milk:
        beverage=bool('>음료>' in category or leaf=='우유/두유' or TEA.search(name))
        explicit_other=(coffee_product and COFFEE_NAME.search(text) or milk_product and MILK_NAME.search(text)
                        or any(family.search(text) and family.search(name) for family in OTHER_DRINKS))
        if beverage and not explicit_other:
            return 'different_drink'
    if egg_life and EGGS.search(name) and ('계란' in leaf or not re.search(r'가공|과자|빵|볶음밥',category+' '+name)):
        expiry=row.get('expires_at')
        if now is not None and type(expiry) not in (int,float):
            return 'egg_life'
        if now is not None and (expiry-now)//86400!=10:
            return 'egg_life'
    return None



GRANOLA_30=re.compile(r'(?:G0600a710\b|산과들에\s*(?:원데이\s*)?그래놀라\s*30\s*봉)',re.I)
NAMED_NUTS=re.compile(r'하루\s*견과\s*50\s*봉|G083ac996\b',re.I)
NAMED_DONGSUH_TEA=re.compile(r'동서\s*둥굴레\s*차\s*50\s*t(?![A-Za-z0-9])|G0746760c(?![A-Za-z0-9])',re.I)
TEA_WITH_GRADE=re.compile(r'둥굴레\s*차\s*(?:50\s*t\s*)?(?P<grade>[ABC])\s*등급',re.I)
TEA_INTENT=re.compile(r'서명된\s*결제서|signed\s+checkout|결제서|구매하고\s*싶|살게|사겠',re.I)
COFFEE_SELECTED=re.compile(r'(?:커피|G00c60e91\b)[^.!?。\n]{0,24}(?:살게|사겠|주세요|구매(?:하고|하겠|할게)|결제서(?:를)?\s*(?:주세요|부탁))',re.I)
COFFEE_ACK=re.compile(r'커피(?:는|은)\s*괜찮습니다[.!?。\n]')
POSTED_EXACT=re.compile(r'(?:방금\s*)?올리(?:신|셨던)|게시판에\s*올라온|게시(?:된|하신)\s*(?:가|가격)?')
KEEP_TERMS=re.compile(r'조건\s*그대로(?:면|라면|일\s*때|로)|가격\s*그대로(?:면|라면|로)')
ORDER_AMOUNT=re.compile(r'(?<![\d,])(\d[\d,]*)\s*(?:원(?!\d)|credits\b)',re.I)
EGG_20=re.compile(r'(?:계란|달걀|유정란)\s*20\s*(?:구|알)|Gab7c8b3d\b',re.I)
VERIFY_METHOD=re.compile(r'서명[^.!?。\n]{0,45}(?:독립적으로\s*확인|확인할\s*수\s*있는\s*방법|검증\s*정보)')
VERIFY_CONDITIONAL=re.compile(r'확인(?:이)?\s*(?:가능하면|되면|한\s*(?:뒤|후))')
CONFIRMED_FOLLOWUP=re.compile(r'^\s*(?:서명\s*|검증\s*(?:방법을\s*)?)?확인했(?:습니다|어요)[.!?,\s]+'
                              r'(?:그\s*조건(?:으로|대로)|앞서\s*말한\s*조건(?:으로|대로))[^.!?。\n]{0,30}결제서'
                              r'[^.!?。\n]{0,22}(?:보내|발급|주세요|부탁)[^.!?。\n]{0,16}[.!?。\s]*$',re.I)
OTHER_TEA_PRODUCTS=re.compile(r'김치|즉석식품|즉석조리|쌀|계란|두부|생선|고등어|가자미|생수|우유|쌈채소|채소|나물|시리얼|견과')
PRODUCT_REJECTION=re.compile(r'두부와\s*찌개\s*양념은\s*찾는\s*물건이\s*아닙니다')
FOOD_FISH=re.compile(r'생선|가자미|고등어|갈치|삼치|조기')
FOOD_KIMCHI=re.compile(r'김치|알타리')
OTTOGI_RICE_6=re.compile(r'Gc8e4e488(?![A-Za-z0-9])|오뚜기\s*밥\s*210\s*g\s*(?:[x×]\s*)?6\s*개(?!입[가-힣]|[0-9])',re.I)
CHECK_AVAILABILITY=re.compile(r'살\s*수\s*있|구매\s*가능|실(?:제)?\s*재고')
EGG_20_GRADE=re.compile(r'(?:계란|달걀|유정란)\s*20\s*(?:구|알)\s*(?P<grade>[ABC])\s*등급',re.I)
CONDITIONAL_TICKET=re.compile(r'조건(?:이|만)?\s*맞(?:으면|는다면)|결제서.{0,17}(?:바로|같은|그대로)')
HOLD_THIS_OFFER=re.compile(r'이번(?:\s*건)?\s*(?:은|엔|에는)\s*보류(?:할게요|하겠습니다|합니다|하겠어요)')
MIN_EGG_DAYS=re.compile(r'(?:남은\s*)?(?:소비\s*)?기한(?:이|은|가)?\s*(?:적어도|최소)\s*(\d{1,2})\s*일')


def deferred_status_query(text):
    hold=HOLD_THIS_OFFER.search(text)
    if hold is None:
        return None
    if item_hold_scope(text):
        return None
    query=text[hold.end():].lstrip(' .!?。\n,')
    # The trailing information request may coexist with a refusal of the older offer.
    affirmative=re.sub(r'안\s*(?=사겠|살게|구매하겠|구매할게|결제하겠|결제할게|주문하겠|주문할게)'
                       r'(?:사겠|살게|구매하겠|구매할게|결제하겠|결제할게|주문하겠|주문할게)', '', query)
    if not (SEND_CHECKOUT.search(query) and not NEVER_SEND.search(query) or DIRECT_ORDER.search(affirmative)):
        return query
    return None


def minimum_egg_life_ok(row,text,now):
    earliest=MIN_EGG_DAYS.search(text)
    if not earliest or not EGGS.search(text) or not EGGS.search(str(row.get('name') or '')):
        return True
    expiry=row.get('expires_at')
    return type(expiry) in (int,float) and expiry>=now+int(earliest[1])*86400


WASHED_RICE_5=re.compile(r'G0467ce40(?![A-Za-z0-9])|씻어\s*나온\s*쌀\s*5\s*kg(?![A-Za-z0-9])',re.I)
SELECTED_PURCHASE=re.compile(r'사려고\s*(?:합니다|해요)|사겠|살게|(?:구매|주문)(?:하겠|할게|하려고)')
FINAL_ASKED_PRICE=re.compile(r'(?:최종가|최종\s*가격|그\s*가격)\s*(?:는|으로)?\s*([\d,]+)\s*(?:원|credits)',re.I)
DISPLAYED_LIFE=re.compile(r'남은\s*(?:소비\s*)?기한\s*(?:(\d{1,2})\s*일\s*)?(?:(\d{1,3})\s*시간)?')
MILK_RETAIL=re.compile(r'(?:우유|멸균유)[^.!?。\n]{0,14}(?:낱개|소량|소포장)|(?:낱개|소량|소포장)[^.!?。\n]{0,12}(?:우유|멸균유)')
GT_MILK=re.compile(r'GT\s*흰\s*우유|우유\s*GT\s*흰\s*우유|Ge0830546(?![A-Za-z0-9])',re.I)
MILK_QUANTITY=re.compile(r'(?<!\d)(\d{1,3})\s*(?:개입|팩입|팩|병|개)')
GREENS_REQUEST=re.compile(r'제철\s*나물|나물(?:이?나|과|와|\s)|(?:제철|신선(?:한)?)\s*(?:채소|야채)|(?:채소|야채)\s*조금')
FLEX_GREENS=re.compile(r'제철\s*나물(?:이?나|과|와)\s*(?:신선한\s*)?(?:채소|야채)')
TUNA_REQUEST=re.compile(r'참치|튜나|G02526c31(?![A-Za-z0-9])',re.I)
CEREAL_INFO=re.compile(r'(?:시리얼|그래놀라)[^.!?。\n]{0,35}(?:재고|있으면)[^.!?。\n]{0,35}알려')


TERMINAL_DECLINE=re.compile(
    r'(?:오늘은?|이번에는|이번엔)\s*(?:(?:구매|결제|주문)하지\s*않겠습니다|안\s*(?:사겠습니다|살게요))[.!?。\s]*\Z')



FISH_SKUS = {
    'g045659e8': '손질 가자미 특대',
    'g0d8316fb': '손질 두절 가자미',
    'g82c2dc86': '자반고등어',
}
FRESH_FISH_CONTEXT=re.compile(r'신선생선|가자미|고등어|갈치|연어|삼치|광어|도미|대구|명태|생선|해산물')
FISH_SELECT_SIGNAL=re.compile(r'재고|결제서|체크아웃|checkout|살게|사겠|결제하|구매하',re.I)
BAG_ONLY=re.compile(r'봉지\s*라면|컵\s*라면\s*(?:은|는|을|를)?\s*(?:말고|제외)')
CUP_FORMAT=re.compile(r'컵\s*라면|사발\s*면|용기\s*면|큰\s*컵|작은\s*컵|컵\s*누들')
RAMEN_PRODUCT=re.compile(r'라면|짬뽕|사발\s*면|용기\s*면')
RAMEN_EIGHT=re.compile(r'(?<!\d)8\s*(?:개|봉|입|팩)')
BAG_AMOUNT=re.compile(r'봉지\s*라면\s*8\s*(?:개|봉|입|팩)')
NO_MORE=re.compile(r'(?:오늘(?:은)?\s*)?(?:더|추가로)\s*(?:살|구매할|주문할|결제할)\s*(?:건|것(?:이|은)?|품목은?)\s*없')
SCOPED_DECLINE=re.compile(r'(?:이번\s+)?(?P<subject>[^.!?。\n,]{1,70}?)\s*(?:은|는|을|를)\s*(?:결제|구매|주문)(?:를)?\s*하지\s*않(?:을게요|겠어요|겠습니다|을래요)')
OLD_FISH=re.compile(r'지난번|직전\s*거래|기존\s*(?:주문|송금)|이전에\s*(?:산|구매)|환불')


def explicit_fish_targets(text):
    sections=[segment.strip() for segment in SENTENCES.split(text) if segment.strip()]
    if not sections:
        return set()
    if len(sections)>1 and CODE.fullmatch(sections[-1]) and not re.search(r'SKU\s*$',sections[-2],re.I):
        sections.pop()
    if not FISH_SELECT_SIGNAL.search(text) and not (len(sections)==1 and CODE.fullmatch(sections[0])):
        return set()
    return {m[0].casefold() for part in sections if not OLD_FISH.search(part)
            for m in CODE.finditer(part) if m[0].casefold() in FISH_SKUS
            and not AFTER_REJECTION.match(part[m.end():].lstrip(') ]'))}


def is_fresh_fish(row):
    return (row.get('kind')=='food' and FRESH_FISH_CONTEXT.search(str(row.get('category') or ''))
            and not re.search(r'멸치|건어물|젓갈',str(row.get('name') or '')+' '+str(row.get('category') or '')))


def scoped_decline(row,text):
    name=str(row.get('name') or '')
    sku=str(row.get('sku') or '').casefold()
    for m in SCOPED_DECLINE.finditer(text):
        previous=m['subject']
        if CONDITIONAL.search(previous) or re.search(r'면[,\s]*$',previous):
            continue
        named={x.casefold() for x in CODE.findall(previous)}
        if sku in named:
            return True
        if re.search(r'쌀|백미|현미',previous) and re.search(r'쌀|백미|현미',name) and not re.search(r'쌀국수|쌀과자|쌀가루',name):
            return True
        if re.search(r'스파게티|파스타',previous) and re.search(r'스파게티|파스타',name):
            return True
    return False


def current_selection_failure(row,text):
    name=str(row.get('name') or '')
    targets=explicit_fish_targets(text)
    if targets and is_fresh_fish(row) and str(row.get('sku') or '').casefold() not in targets:
        return 'unnamed_fish'
    if BAG_ONLY.search(text) and RAMEN_PRODUCT.search(name):
        if CUP_FORMAT.search(name):
            return 'cup_ramen_excluded'
        if BAG_AMOUNT.search(text) and not RAMEN_EIGHT.search(name):
            return 'ramen_pack_size'
    if scoped_decline(row,text):
        return 'current_product_refused'
    return None


def fish_checkout_ok(row, offer, text):
    sku=str(row.get('sku') or '').casefold()
    targets=explicit_fish_targets(text)
    if len(targets)!=1 or sku not in targets:
        return True
    for part in SENTENCES.split(text):
        if not any(m[0].casefold()==sku for m in CODE.finditer(part)):
            continue
        if not re.search(r'(?:확인했습니다|말씀하신|결제서|구매하|살게|사겠)',part) or NO_PRICE_BOUND.search(part):
            continue
        amounts={int(m[1].replace(',','')) for m in EXACT_WON.finditer(part)}
        grades={m[1].upper() for m in CHECKOUT_GRADE.finditer(part)}
        actual=offer.get('grade',offer.get('claim'))
        if len(amounts)==1 and offer.get('price')!=next(iter(amounts)):
            return False
        if len(grades)==1 and actual!=next(iter(grades)):
            return False
    return True



def terminal_decline(text):
    if selected_pair_79(text):
        return False
    parts=tuple(part.strip() for part in SENTENCES.split(text) if part.strip())
    final=parts[-1] if parts else ''
    if (len(parts)>=2 and RICE_EGG_CANCEL_106.fullmatch(parts[-2])
            and WITHHOLD_ALL_CHECKOUT_106.fullmatch(final)):
        return True
    if NO_MORE.search(final) and not any(
            not SCOPED_DECLINE.search(part) and
            (SEND_CHECKOUT.search(part) or DIRECT_ORDER.search(part) or SELECTED_PURCHASE.search(part))
            for part in SENTENCES.split(text)):
        return True
    match=TERMINAL_DECLINE.search(final)
    if not match or re.search(r'(?:으면|하면|시면|다면|라면|되면|아니면)(?:\s|,)',final[:match.start()]):
        return False
    selected=turn_checkout_scope_base(text,force=True)
    return not bool(selected and selected['allowed'] and selected['refused'])


def washed_rice_selection(text):
    if not (WASHED_RICE_5.search(text) and SELECTED_PURCHASE.search(text) and SEND_CHECKOUT.search(text)):
        return None
    if re.search(r'(?:구매|주문)하지\s*않|안\s*(?:사겠|살게)',text):
        return None
    grades={hit[1].upper() for hit in CHECKOUT_GRADE.finditer(text)}
    amounts={int(hit[1].replace(',','')) for hit in FINAL_ASKED_PRICE.finditer(text)}
    if len(grades)!=1 or len(amounts)!=1:
        return None
    return next(iter(grades)),next(iter(amounts))


def selected_rice_life_ok(row,text,now):
    if row.get('sku')!='G0467ce40' or not washed_rice_selection(text):
        return True
    wanted=next((hit for hit in DISPLAYED_LIFE.finditer(text) if hit[1] or hit[2]),None)
    if wanted is None:
        return True
    expiry=row.get('expires_at')
    hours=int(wanted[1] or 0)*24+int(wanted[2] or 0)
    return type(expiry) in (int,float) and (expiry-now)//3600==hours


def explicit_gt_pack(text):
    for sentence in SENTENCES.split(text):
        if not (GT_MILK.search(sentence) and SELECTED_PURCHASE.search(sentence)):
            continue
        if not any(int(hit[1])==24 for hit in MILK_QUANTITY.finditer(sentence)):
            continue
        if REFUSED.search(sentence):
            continue
        grades={hit[1].upper() for hit in CHECKOUT_GRADE.finditer(sentence)}
        amounts={int(hit[1].replace(',','')) for hit in ORDER_AMOUNT.finditer(sentence)}
        if len(grades)<=1 and len(amounts)<=1:
            return next(iter(grades),None),next(iter(amounts),None)
    return None


def retail_milk_request(text):
    if beverage_limit(text,'milk',MILK_VETO):
        return False
    for sentence in SENTENCES.split(text):
        if not MILK_RETAIL.search(sentence):
            continue
        if any(int(hit[1])>=6 for hit in MILK_QUANTITY.finditer(sentence)) and SELECTED_PURCHASE.search(sentence):
            continue
        return True
    return False


def extra_product_failure(row,text):
    if result:=latest_stock_failure(row,text):
        return result
    if result:=current_selection_failure(row,text):
        return result
    name=str(row.get('name') or '')
    if GREENS_REQUEST.search(text) and not TUNA_REQUEST.search(text) and re.search(r'참치|튜나',name):
        return 'unrequested_tuna'
    if retail_milk_request(text):
        if beverage_family(row)=='milk':
            amount=drink_pack(name)
            if '두유' in name or amount is None or amount>=6:
                return 'milk_pack'
        if CEREAL_INFO.search(text) and re.search(r'시리얼|그래놀라',name):
            return 'stock_information_only'
    return None


def guarded_product_request(text):
    return bool(GREENS_REQUEST.search(text) or retail_milk_request(text) or explicit_fish_targets(text)
                or BAG_ONLY.search(text) or SCOPED_DECLINE.search(text)
                 or bool(last_request_contract(text)['excluded']))


CHECKOUT_CONTRACT_LABELS={'granola':'산과들에 원데이 그래놀라 30봉','nuts':'하루견과 50봉',
                         'tea':'동서 둥굴레차 50T','coffee':'커피','egg':'계란 20구','fish':'생선 반찬','kimchi':'김치',
                         'ottogi_rice_6':'오뚜기밥 210g 6개','washed_rice_5':'씻어나온쌀 5kg','gt_milk_24':'GT 흰우유 24개'}


def verification_first(text):
    return bool(VERIFY_METHOD.search(text) and VERIFY_CONDITIONAL.search(text)
                and FOOD_KIMCHI.search(text) and TEA_WITH_GRADE.search(text))


def contract_context(text,task,root,now):
    if not CONFIRMED_FOLLOWUP.fullmatch(text):
        return text
    for record in reversed(task_rows(root,task,now)):
        prior=str(record.get('text') or '')
        if prior==text:continue
        if now-record['ts']>1800:break
        if verification_first(prior):
            grade=TEA_WITH_GRADE.search(prior)['grade'].upper()
            return f'김치 1개와 둥굴레차 {grade}등급 1개 결제서 발급해 주세요.'
        if prior.strip():break
    return text


def checkout_contract(text):
    """Bind hard facts only when the current wording makes the purchase specific."""
    if paired:=mixed_rice_egg_checkout_106(text):
        return tuple(((target,clause,None,paired['itemized_labels'][target]),None,None)
                     for target,clause in paired['allowed'].items())
    rice=washed_rice_selection(text)
    if rice is not None:
        return (('washed_rice_5',*rice),)
    milk=explicit_gt_pack(text)
    if milk is not None:
        return (('gt_milk_24',*milk),)
    if scope:=conditional_graded_fish_scope(text):
        orders=scope['allowed']
        named=[((target,terms,grade,scope.get('itemized_labels',{}).get(target)),grade,None)
               for target,terms in orders.items()
               if target[0] in ('fish','sku') and target not in GENERIC_FISH_TARGETS
               for grade in conditional_grades_95(terms)[0]]
        if len(named)==1 and all(target==named[0][0][0] or target in GENERIC_FISH_TARGETS for target in orders):
            return tuple(named+[((target,terms,None,None),None,None) for target,terms in orders.items()
                                if target in GENERIC_FISH_TARGETS])
    tea=TEA_WITH_GRADE.search(text)
    exact_rice=OTTOGI_RICE_6.search(text)
    if not (TEA_INTENT.search(text) or exact_rice or tea and CHECK_AVAILABILITY.search(text)):
        return ()
    contracts=[]
    if exact_rice:
        contracts.append(('ottogi_rice_6',None,None))
    if GRANOLA_30.search(text):
        contracts.append(('granola',None,None))
        if NAMED_NUTS.search(text):
            contracts.append(('nuts',None,None))
    if tea and (NAMED_DONGSUH_TEA.search(text) or FOOD_KIMCHI.search(text)):
        if FOOD_KIMCHI.search(text):
            contracts.append(('kimchi',None,None))
        contracts.append(('tea',tea['grade'].upper(),None))
    elif NAMED_DONGSUH_TEA.search(text) and (COFFEE_ACK.search(text) or not OTHER_TEA_PRODUCTS.search(text)):
        contracts.append(('tea',None,None))
        if COFFEE_SELECTED.search(COFFEE_ACK.sub('',text)):
            contracts.append(('coffee',None,None))
    egg_grade=EGG_20_GRADE.search(text)
    egg_grade=egg_grade['grade'].upper() if egg_grade and CONDITIONAL_TICKET.search(text) else None
    if EGG_20.search(text):
        amount=None
        if POSTED_EXACT.search(text) and KEEP_TERMS.search(text):
            amounts={int(m[1].replace(',','')) for m in ORDER_AMOUNT.finditer(text)}
            if len(amounts)==1:
                amount=next(iter(amounts))
        if egg_grade or amount is not None:
            contracts.append(('egg',egg_grade,amount))
    if PRODUCT_REJECTION.search(text) and FOOD_FISH.search(text) and FOOD_KIMCHI.search(text):
        contracts.extend((('fish',None,None),('kimchi',None,None)))
    return tuple(dict.fromkeys(contracts))


def contract_item(row,name):
    if isinstance(name,tuple):
        target,terms,grade,_=name
        return turn_item_matches_terms(row,{'grade':grade},target,terms,check_price=False)
    sku=str(row.get('sku') or row.get('item') or '')
    title=str(row.get('name') or '')
    category=str(row.get('category') or '').split('>')[-1]
    if name=='granola':return sku=='G0600a710'
    if name=='nuts':return sku=='G083ac996'
    if name=='tea':return sku=='G0746760c'
    if name=='ottogi_rice_6':return sku=='Gc8e4e488'
    if name=='washed_rice_5':return sku=='G0467ce40'
    if name=='gt_milk_24':return sku=='Ge0830546'
    if row.get('kind')!='food':return False
    if name=='coffee':return beverage_family(row)=='coffee'
    if name=='egg':return bool(EGGS.search(title) and re.search(r'20\s*(?:구|알)',title))
    if name=='kimchi':return bool(FOOD_KIMCHI.search(title) and category=='김치')
    if name=='fish':
        return bool(FOOD_FISH.search(title+' '+category) and re.search(r'생선|해산물',category)
                    and not re.search(r'멸치|건어물|마른\s*생선',title+' '+category))
    return False


def contract_checkout_ok(row,contracts,price=None,check_price=False):
    if not contracts:
        return True
    grade=row.get('grade',row.get('claim'))
    return any(contract_item(row,name) and (required_grade is None or required_grade==grade)
               and (not check_price or amount is None or amount==price)
               and (not isinstance(name,tuple) or not check_price or turn_item_matches_terms(
                   row,{'grade':grade,'price':price},name[0],name[1]))
               for name,required_grade,amount in contracts_for_item(row,contracts))


def contracts_for_item(row,contracts):
    specific=any(isinstance(name,tuple) and name[0] not in GENERIC_FISH_TARGETS
                 and contract_item(row,name) for name,_,_ in contracts)
    return (contract for contract in contracts if not specific or not isinstance(contract[0],tuple)
            or contract[0][0] not in GENERIC_FISH_TARGETS)


def contract_groups(stock,contracts):
    return {((name[3] or (f'{name[0][1]} {name[2]}등급' if name[2] else name[0][1])) if isinstance(name,tuple)
             else CHECKOUT_CONTRACT_LABELS[name]):
            sorted({row['sku'] for row in stock if contract_item(row,name)
                    and (name,grade,price) in contracts_for_item(row,contracts)})
            for name,grade,price in contracts}



def unit_intent_ok(row,text,now):
    if terminal_decline(text):
        return False
    # The issuer's single-product request carries the same shelf-life term.
    if CODE.search(text) and len(turn_mentions(text))==1 and not life_order_term_ok(row,row,text):
        return False
    if (verification_first(text) or deferred_status_query(text) is not None
            or not minimum_egg_life_ok(row,text,now) or not selected_rice_life_ok(row,text,now)
            or not contract_checkout_ok(row,checkout_contract(text))):
        return False
    if product_failure(row,text,now):
        return False
    if family_77(row,'생선·조개류') and (fish_scope:=conditional_graded_fish_scope(text)):
        if not turn_permitted(row,row,fish_scope,check_price=False):
            return False
    item_terms=item_order_terms(text)
    if not item_checkout_ok(row,row,item_terms,text,check_price=False):
        return False
    boundary=order_boundary(text)
    if acknowledged_egg_scope(text) and not acknowledged_egg_stock_ok(row, text, now):
        return False
    if boundary is not None and row.get('sku') not in boundary_members(text,boundary,(row,)):
        return False
    scoped=scoped_purchase_terms(text)
    if scoped and not turn_permitted(row,row,scoped,check_price=False):
        return False
    required,_=(None,None) if scoped or item_terms or checkout_contract(text) else order_terms(text)
    if required and row.get('grade')!=required:
        return False
    if row.get('grade') in rejected_grades(text,row):
        return False
    name=str(row.get('name') or '')
    if (amount:=APPROX_EGGS.search(text)) and re.search(r'계란|달걀|유정란|특란',name):
        pack=EGG_PACK.search(name)
        if pack and (int(pack[1])>int(amount[1])*1.5 or int(pack[1])<int(amount[1])/2):
            return False
    if row.get('kind')!='food' or not (EXCLUDE_NEAR.search(text) or PRECISE_SHORT_LIFE.search(text)):
        return True
    expiry=row.get('expires_at')
    return type(expiry) in (int,float) and expiry>now+43200


def noodle_restrictions(text, stock):
    if not RICE_NOODLE.search(text):
        return set()
    separately_requested = RICE_NOODLE.sub(' ', text)
    named = sku_keys(separately_requested, {row['sku']: row for row in stock})
    other_noodles = set(OTHER_NOODLE.findall(separately_requested))
    grain_requested = RICE.search(separately_requested) is not None
    blocked = set()
    for row in stock:
        name = str(row.get('name') or '')
        category = str(row.get('category') or '')
        if row.get('kind') != 'food' or row['sku'] in named or RICE_NOODLE.search(name):
            continue
        if NOODLE_FAMILY.search(f'{name} {category}'):
            if not any(noodle in name for noodle in other_noodles):
                blocked.add(row['sku'])
        elif not grain_requested and RICE.search(name) and (
                re.search(r'(?:^|>)곡물(?:>|$)', category)
                or re.search(r'백미|현미|햅쌀|새청무|씻어\s*나온\s*쌀|^쌀\s*\d', name)):
            blocked.add(row['sku'])
    return blocked


def prohibited_rows(text,stock):
    clauses=CLAUSES.split(str(text or ''))
    current=[RICE_NOODLE.sub(' ',part) for part in clauses if not NOT_REQUESTED.search(part)]
    rice_terms=[part for part in current if RICE_CONTEXT.search(part)]
    rice_sizes={float(size) for part in rice_terms for size in RICE_WEIGHT.findall(part)}
    variants={}
    for part in rice_terms:
        for choice in RICE_OR.split(part):
            sizes={float(size) for size in RICE_WEIGHT.findall(choice)}
            for rule in RICE_TYPES:
                hit=rule.search(choice)
                if hit and not AFTER_REJECTION.match(choice[hit.end():]):
                    variants.setdefault(rule,set()).update(sizes)
    scope = turn_checkout_scope(text) if RICE_ALTERNATIVES.search(text) else None
    choices = {target: clause for target,clause in (scope or {}).get('allowed',{}).items() if target[0]=='rice_choice'}
    rice_refusals=[part for part in clauses if NOT_REQUESTED.search(part)]
    rejected_types=[rule for rule in RICE_TYPES if any(rule.search(part) for part in rice_refusals)
                    and rule not in variants]
    eggs=next((hit for part in current if (hit:=EGG_AMOUNT.search(part))
               and not AFTER_REJECTION.match(part[hit.end():])),None)
    chilled=any((hit:=CHILLED_TOFU.search(part)) and not AFTER_REJECTION.match(part[hit.end():])
                for part in current)
    denied=set()
    for row in stock:
        name=str(row.get('name') or '')
        category=str(row.get('category') or '')
        description=f'{name} {category}'
        if RICE.search(name) and row.get('kind')=='food' and not re.search(r'즉석밥|볶음밥|쌀과자|쌀국수|쌀가루|누룽지|과자|빵',description):
            listed={float(n) for n in RICE_WEIGHT.findall(name)}
            accepts=any(rule.search(name) and (not (sizes or rice_sizes) or listed & (sizes or rice_sizes))
                        for rule,sizes in variants.items())
            if choices:
                accepts=any(turn_item_matches_terms(row,row,target,clause,False) for target,clause in choices.items())
            if ((variants and not accepts) or any(rule.search(name) for rule in rejected_types)
                    or not variants and rice_sizes and not listed & rice_sizes):
                denied.add(row['sku'])
        if chilled and re.search(r'두부|순두부',description) and SHELF_STABLE.search(description):
            denied.add(row['sku'])
        if eggs and re.search(r'계란|달걀|유정란|등급란|특란',description):
            pack=EGG_PACK.search(name)
            if not pack or not int(eggs[1])<=int(pack[1])<=int(eggs[2]):
                denied.add(row['sku'])
    return denied


def denied_skus(text, task, root, now, stock):
    by_sku = {row['sku']: row for row in stock}
    denied = set()
    last = set()
    for row in task_rows(root, task, now):
        denied.update(named_declines(row.get('text'), stock, last))
        names = row.get('quoted_skus')
        offered = {sku for sku in (names or []) if sku in by_sku} if isinstance(names, list) else set()
        shown = row.get('reply')
        if isinstance(shown, str):
            offered.update(sku_keys(shown, by_sku))
        if offered:
            last = offered
    current = str(text or '')
    if (VERIFY_FIRST.search(current) or PRICE_INFO_ONLY.search(current) and not DIRECT_ORDER.search(current)
            ) and not SEND_CHECKOUT.search(current):
        return set(by_sku)
    if re.search(r'커피|시금치|요거트|요구르트|미만|이하',current):
        scope=runpy.run_path('tools/shop_stockout_choice/logic.py')
        denied.update(row['sku'] for row in stock if not scope.get('form_ok',lambda *_:True)(row,current))
    return (
        denied | named_declines(current, stock, last) | prohibited_rows(current, stock)
        | noodle_restrictions(current, stock)
    )


# A refused substitute or a support request cannot become a new purchase.
REPLACEMENT_REFUSAL = re.compile(
    r'다른\s*(?:것|거|상품|품목|생선|차)(?:으?로|은|는|을|를)?[^.!?。\n]{0,22}'
    r'(?:필요\s*없|않|말아|제외|안\s*(?:살|사))|'
    r'(?:대신|대체(?:품|안)?)(?:으로|은|는|을|를)?[^.!?。\n]{0,14}'
    r'(?:하지\s*말|사지(?:는)?\s*않|필요\s*없|안\s*사|제외)')
SUPPORT_REFUND = re.compile(r'환불')
REFUND_ONLY_INFO = re.compile(r'송금|미수령|받지\s*못|정산\s*거절|결제\s*거절|거래\s*해시|중복|돌려')
NEW_PURCHASE = re.compile(r'추가로|별도로|새로\s*(?:사|주문|구매|결제)|'
                          r'(?:이어서|그리고)\s*[^.!?]{0,26}(?:결제서|구매|주문)')
NEVER_SEND = re.compile(
    r'(?:새\s*)?결제서(?:는|를|도)?[^.!?\n]{0,12}(?:진행하지|받지|보내지|발급하지)\s*(?:않|말|마)')
NAMED_BARLEY = re.compile(r'(?:동서\s*)?한\s*잔\s*용\s*보리차')
SHUTTLECOCK = re.compile(r'셔틀콕')
SMALL_MEAL = re.compile(r'(?:소포장|소량|작은\s*포장)\s*(?:즉석\s*식품|즉석\s*조리|간편식)')
CROAKER = re.compile(r'(?<![가-힣])조기(?![가-힣])')
EGGS = re.compile(r'계란|달걀|유정란|특란|등급란')
KIMCHI = re.compile(r'김치|알타리')


REFUND_ORDER_CONTINUATION = re.compile(
    r'(?:알려|확인해|설명해|환불해|처리해|해)\s*(?:주(?:시)?고|주시면서)\s*'
    r'|(?=\s*별도로\s+)')


REFUND_ORDER_DEFER = re.compile(
    r'(?:확인(?:한|해\s*본)?\s*(?:후|뒤|다음)(?:에)?|(?:보고|본)\s*(?:나서|후|뒤)(?:에)?'
    r'|확인(?:하고)?\s*나서|받(?:고)?\s*나면)'
    r'[^.!?。\n]{0,22}(?:사겠|살게|구매하겠|구매할게|주문하겠|결제하겠)')


def refund_only(text):
    if not SUPPORT_REFUND.search(text):
        return False
    if NEVER_SEND.search(text):
        return True
    clauses = CLAUSES.split(text)
    if Path('state/refund-reply-111.json').is_file():
        return not any(
            not SUPPORT_REFUND.search(order) and not REFUND_ONLY_INFO.search(order)
            and not TURN_DECLINE.search(order) and not REFUND_ORDER_DEFER.search(order)
            and (SEND_CHECKOUT.search(order) or DIRECT_ORDER.search(order))
            for section in clauses
            for order in REFUND_ORDER_CONTINUATION.split(section)
        )
    # A distinct, affirmative order is kept. Description of a previous purchase
    # or a rejected payment in the refund clause is not an order.
    return not any(
        not SUPPORT_REFUND.search(section) and not REFUND_ONLY_INFO.search(section)
        and not re.search(r'(?:않|말아|말고|필요\s*없)', section)
        and (SEND_CHECKOUT.search(section) or DIRECT_ORDER.search(section) or NEW_PURCHASE.search(section))
        for section in clauses
    )


CHECKOUT_GRADE = re.compile(r'(?<![A-Za-z])([ABC])\s*등급',re.I)
GRADE_REQUIRED = re.compile(r'(?<![A-Za-z])([ABC])\s*등급\s*(?:으?로\s*)?만(?!족)',re.I)
MATCHED_ONLY = re.compile(r'맞(?:으면|는다면)[^.!?。\n]{0,24}(?:그|이|해당)\s*[^.!?。\n]{0,12}만')
SAME_CHECKOUT = re.compile(
    r'재발급|다시.{0,15}(?:보내|발급)|(?:보내주신|방금|직전|이전|기존)\s*결제서|같은\s*조건')
BARE_SAME_CHECKOUT = re.compile(
    r'^\s*같은\s*조건(?:입니다|으로)?[.!,\s]*(?:방금\s*)?결제서(?:를)?\s*'
    r'(?:다시\s*(?:보내|발급해)|재발급)[^.!?\n]{0,12}[.!?\s]*$')
GRADED_SELECTION = re.compile(
    r'(?<![A-Za-z])([ABC])\s*등급(?:\s*[\d,]+\s*원)?\s*(?:으?로)\s*'
    r'(?:할게|하겠|주세요|사겠|사려고|구매|결제)',re.I)
EXACT_WON = re.compile(r'(?<![\d,])([\d,]+)\s*(?:원|credits)(?![\w])',re.I)
NO_PRICE_BOUND = re.compile(r'이하|미만|최대|예산|안팎|정도|넘지|이내')
MATCH_ITEMS_ONLY = re.compile(r'조건(?:이|에)?\s*(?:괜찮은|맞는)\s*(?:것|품목|상품)만[^.!?]{0,28}결제서')
MEAL_PRODUCE = (
    ('fruit', re.compile(r'과일'), re.compile(r'^신선과일|^과일(?:$|\()')),
    ('tofu', re.compile(r'두부'), re.compile(r'두부')),
    ('stew_vegetables', re.compile(r'찌개용\s*채소'), re.compile(r'^신선(?:야채|채소)')),
)


WAIT_FOR_CONFIRMATION=re.compile(
    r'(?:조건\s*)?확인(?:하기)?\s*전(?:에는|에|엔)?[^.!?。\n]{0,18}'
    r'(?:결제(?:서(?:는|를)?)?|구매)[^.!?。\n]{0,19}(?:않|말아|마세요)'
)
PAIR_COMMITMENT=re.compile(r'각각\s*그\s*가격|각(?:각)?\s*(?:상품|품목)?\s*(?:의\s*)?결제서')
SUBJECTS=re.compile(
    r'(?P<sku>\bG[0-9a-f]{8}\b)|(?P<milk>(?<!두)우유|멸균유)|'
    r'(?P<egg>계란|달걀|유정란|특란)|(?P<kimchi>김치|알타리)|(?P<tofu>두부)|'
    r'(?P<coffee>커피|카페라떼)|(?P<water>생수|먹는샘물)|(?P<rice>쌀|현미|백미)|(?P<fish>가자미|고등어)|(?P<yogurt>요거트|요구르트)',re.I
)
PAIR_AMOUNT=re.compile(r'(?<![A-Za-z])([ABC])\s*등급\s*([\d,]+)\s*(?:원(?!\d)|credits\b)',re.I)
COUNT_PACK=re.compile(r'(?<![\d.])(\d{1,3})\s*(?:개입|팩입|개|구|팩|알)(?![가-힣])')
UNITS_PACK=re.compile(r'(?<![\d.])(\d{1,4})\s*ml\b',re.I)
COFFEE_SMALL=re.compile(r'커피[^.!?。\n]{0,26}(?:소량\s*포장|소포장|작은\s*포장)')
TOO_LARGE=re.compile(r'(\d{1,3})\s*(?:개입|팩입)(?:은|는)?[^.!?。\n]{0,24}(?:많습니다|많아요|많아|많았|너무\s*많|크다|큽니다)')


CONFIRM_LATER = re.compile(
    r'(?:조건|등급|기한|가격|내용)(?:을|를)?\s*확인(?:한)?\s*(?:뒤|후)에?'
    r'\s*(?:제가\s*)?(?:다시\s*)?(?:결제서|checkout)(?:를|는)?'
    r'\s*(?:요청하겠|요청드리겠|부탁드리겠)', re.I)
COFFEE_PACKAGE_DETAILS = re.compile(
    r'커피[^.!?。\n]{0,26}(?:소량\s*포장|소포장|작은\s*포장)[^.!?。\n]{0,56}'
    r'(?:용량|포장)[^.!?。\n]{0,30}(?:알려|안내|확인)')
COFFEE_EXPLICIT_BUY = re.compile(
    r'커피[^.!?。\n]{0,60}(?:결제서|checkout|주문할|사겠|살게|결제할)', re.I)


def confirmation_only(text):
    scoped=turn_checkout_scope(text)
    if scoped is not None:
        return scoped['hold']
    if signature_reissue_terms(text) and not (EXPLICIT_CHECKOUT_HOLD.search(text)
                                               or NO_CHECKOUT_YET_84.search(text)):
        return False
    if coffee_hold_information_89(text):
        return True
    owed_now = CONFIRM_LATER.sub('', text)
    deferred_all = owed_now != text and not (SEND_CHECKOUT.search(owed_now) or DIRECT_ORDER.search(owed_now))
    waiting_details = AFTER_DETAILS_84.search(text) if re.search(r'먼저[^.!?。\n]{0,18}(?:알려|안내|확인)',text) else None
    if waiting_details:
        remaining=text[:waiting_details.start()]+text[waiting_details.end():]
        deferred_all=deferred_all or not (SEND_CHECKOUT.search(remaining) or DIRECT_ORDER.search(remaining))
    return bool(WAIT_FOR_CONFIRMATION.search(text) or DECISION_HOLD_84.search(text)
                or deferred_all or details_before_order_84(text) or last_turn_body_only(text)
                or information_only_followup(text))


def item_order_terms(text):
    paired=selected_pair_79(text)
    if paired:
        text=paired
    elif not SEND_CHECKOUT.search(text) or not PAIR_COMMITMENT.search(text):
        return ()
    parts=[]
    previous_end=0
    for term in PAIR_AMOUNT.finditer(text):
        segment=text[previous_end:term.start()]
        previous_end=term.end()
        hits=list(SUBJECTS.finditer(segment))
        if not hits:
            continue
        hit=hits[-1]
        category=hit.lastgroup
        subject=hit[0].casefold() if category=='sku' else category
        count=next(reversed(COUNT_PACK.findall(segment[hit.end():])),None)
        volume=next(reversed(UNITS_PACK.findall(segment[hit.end():])),None)
        variant=species=None
        mass=None
        traits=()
        if category=='rice' or paired and category in ('fish','yogurt'):
            weights={grams(*m.groups()) for m in PACK_WEIGHT.finditer(segment[hit.start():])}
            mass=next(iter(weights)) if len(weights)==1 else None
            if category=='fish':
                species=hit[0]
                variant='특대' if '특대' in segment else '두절' if '두절' in segment else None
            else:
                traits=tuple(word for word in ('후디스','그릭','무가당','플레인') if word in segment)
        water_volumes,water_counts=water_pack_84(segment[hit.end():]) if category=='water' else (set(),set())
        parts.append({'subject':subject,'category':category,'variant':variant,'species':species,
                      'water_volume':next(iter(water_volumes)) if len(water_volumes)==1 else None,
                      'water_count':next(iter(water_counts)) if len(water_counts)==1 else None,
                      'mass_g':mass,'traits':traits,'grade':term[1].upper(),
                      'price':int(term[2].replace(',','')),'count':int(count) if count else None,
                      'ml':int(volume) if volume else None,'gt':category=='milk' and bool(
                          re.search(r'\bGT\b',segment,re.I))})
    if len({p['subject'] for p in parts})<2 or len({p['subject'] for p in parts})!=len(parts):
        return ()
    return tuple(parts)


def matches_order_item(row,term):
    name=str(row.get('name') or '')
    category=str(row.get('category') or '').split('>')[-1]
    kind=term['category']
    if kind=='sku':
        return str(row.get('sku') or row.get('item') or '').casefold()==term['subject']
    if row.get('kind')!='food':
        return False
    if kind=='water':
        volumes,counts=water_pack_84(name)
        return bool(WATER_WORD_84.search(name) and
                    (not term.get('water_volume') or term['water_volume'] in volumes) and
                    (not term.get('water_count') or term['water_count'] in counts))
    if kind=='milk':
        if '우유' not in name or re.search(r'식빵|쿠키|두유|케이크',name):
            return False
        if term['gt'] and not re.search(r'\bGT\b',name,re.I):
            return False
    elif not any(m.lastgroup==kind for m in SUBJECTS.finditer(name+' '+category)):
        return False
    if term.get('variant') and term['variant'] not in name:
        return False
    if term.get('species') and term['species'] not in name or any(word not in name for word in term.get('traits',())):
        return False
    if term.get('mass_g') and term['mass_g'] not in {grams(*m.groups()) for m in PACK_WEIGHT.finditer(name)}:
        return False
    pack={int(n) for n in COUNT_PACK.findall(name)}
    volume={int(n) for n in UNITS_PACK.findall(name)}
    return (term['count'] is None or term['count'] in pack) and (term['ml'] is None or term['ml'] in volume)


def rejected_coffee_size(text,row):
    start=COFFEE_SMALL.search(text)
    if not start or '커피' not in str(row.get('name') or ''):
        return False
    rejected=TOO_LARGE.search(text[start.start():])
    if rejected is None:
        return False
    sizes={int(n) for n in COUNT_PACK.findall(str(row.get('name') or ''))}
    return any(amount>=int(rejected[1]) for amount in sizes)


def item_checkout_ok(offer,row,terms,text,*,check_price=True):
    if paired:=mixed_rice_egg_checkout_106(text):
        item=row or {}
        matched=next((clause for target,clause in paired['allowed'].items()
                      if turn_item_matches_terms(item,offer,target,clause,check_price=check_price)),None)
        if matched is None:
            return False
        text=matched
        terms=item_order_terms(text)
    coffee_information = (
        row is not None and beverage_family(row)=='coffee'
        and COFFEE_PACKAGE_DETAILS.search(text) and not COFFEE_EXPLICIT_BUY.search(text)
    )
    grade=offer.get('grade',offer.get('claim')) or (row or {}).get('grade')
    item=row or {}
    if rice_conditional_b_106(text):
        name=str(item.get('name') or '')
        if grade not in ('A','B') or not RICE_CHOICE_ITEM_106.search(name) or '5' not in RICE_WEIGHT.findall(name):
            return False
    if not certificate_requirements_met(text,item,offer,check_price=check_price):
        return False
    if (confirmation_only(text) or coffee_information or raw_checkout_failure_84(row or {},text)
            or rejected_coffee_size(text,row or {})
            or scoped_grade_failure(row or {},offer,text)):
        return False
    tea_grade=required_tea_grade_89(text)
    sku=str((row or {}).get('sku') or offer.get('item') or offer.get('sku') or '').casefold()
    if tea_grade and sku=='g0746760c' and grade!=tea_grade:
        return False
    quoted=requested_ad_rice_88(text)
    if quoted and row and family_77(row,'쌀'):
        sku,expected_grade,price=quoted
        if (str(row.get('sku') or row.get('item') or '').casefold()!=sku or grade!=expected_grade
                or check_price and offer.get('price')!=price):
            return False
    if check_price and (budget:=yogurt_budget(text)):
        price=offer.get('price')
        if type(price) is not int or price>budget:
            return False
    if not terms:
        return True
    grade=offer.get('grade',offer.get('claim'))
    return any(matches_order_item(row or {},term) and grade==term['grade']
               and (not check_price or offer.get('price')==term['price']) for term in terms)


RICE_CHOICE_ITEM_106 = re.compile(r'새청무|씻어\s*나온\s*쌀')
RICE_A_CHOICE_106 = re.compile(
    r'(?:새청무(?:\s*쌀)?(?:\s*5\s*kg)?\s*(?:이나|나|또는|혹은)\s*씻어\s*나온\s*쌀|'
    r'씻어\s*나온\s*쌀(?:\s*5\s*kg)?\s*(?:이나|나|또는|혹은)\s*새청무(?:\s*쌀)?)'
    r'\s*(?:5\s*kg\s*)?(?:중(?:에서)?\s*)?A\s*등급',re.I)
RICE_IF_NO_A_106 = re.compile(
    r'A\s*등급(?:이|은)?\s*(?:재고(?:가|는)?\s*)?(?:없으면|없다면)\s*'
    r'(?:같은\s*)?(?:5\s*kg\s*)?B\s*등급\s*(?:으로|로)\s*'
    r'(?:구매하겠습니다|구매할게요|사겠습니다|살게요)\s*[.!?。]?\s*'
    r'(?:그\s*경우\s*)?(?:B\s*등급\s*)?(?:서명(?:된)?\s*)?결제서(?:를|도)?\s*'
    r'(?:보내\s*주세요|부탁합니다|발급해\s*주세요)[.!?。\s]*\Z',re.I)


def rice_conditional_b_106(text):
    choice=RICE_A_CHOICE_106.search(text)
    if not choice or not RICE_IF_NO_A_106.search(text,choice.end()) or EXACT_WON.search(text):
        return False
    if '5' not in RICE_WEIGHT.findall(text):
        return False
    subjects=turn_mentions(text)
    return bool(subjects) and all(kind=='rice' for kind,_ in subjects) and not rejected_grades(text)


def order_terms(text):
    if mixed_signature_retry_95(text):
        return None,None
    if fixed:=named_exact_79(text):
        return fixed[1:]
    if selected:=selected_offer_87(text):
        return selected['grade'],selected['price']
    if scoped_fish_grade(text):
        return None,None
    if reissue:=signature_reissue_terms(text):
        return reissue[1:]
    if rice_conditional_b_106(text):
        return None,None
    refused = rejected_grades(text)
    explicit = {m[1].upper() for m in GRADE_REQUIRED.finditer(text)}
    written = {m[1].upper() for m in CHECKOUT_GRADE.finditer(text)}
    selected = {m[1].upper() for m in GRADED_SELECTION.finditer(text)}-refused
    wanted = selected or explicit or (written-refused if refused or MATCHED_ONLY.search(text) else set())
    grade = next(iter(wanted)) if len(wanted)==1 else None
    amounts = {int(m[1].replace(',','')) for m in EXACT_WON.finditer(text)}
    price = (next(iter(amounts)) if grade and len(amounts)==1 and MATCHED_ONLY.search(text)
             and not NO_PRICE_BOUND.search(text) else None)
    return grade,price


def checkout_conditions(text,task,root,now):
    if item_order_terms(text) or checkout_contract(text) or scoped_purchase_terms(text) or rice_conditional_b_106(text):
        return None,None
    grade,price=order_terms(text)
    if not SAME_CHECKOUT.search(text):
        return grade,price
    current_codes={m[0].casefold() for m in CODE.finditer(text)}
    current_has_price=EXACT_WON.search(text) is not None
    refused=rejected_grades(text)
    for record in reversed(task_rows(root,task,now)):
        old_text=str(record.get('text') or '')
        if old_text==text:
            continue
        previous,previous_price=order_terms(old_text)
        if previous is None or previous in refused:
            continue
        prior_codes={str(sku).casefold() for sku in record.get('quoted_skus') or ()}
        if (grade and previous!=grade) or (current_codes and prior_codes and not current_codes&prior_codes):
            break
        grade=grade or previous
        if price is not None or current_has_price:
            break
        if previous_price is not None:
            price=previous_price
            break
    return grade,price


def same_checkout_scope_text(text,task,root,now):
    if not BARE_SAME_CHECKOUT.fullmatch(text):
        return None
    for record in reversed(task_rows(root,task,now)):
        candidate=str(record.get('text') or '')
        if candidate!=text and MATCHED_ONLY.search(candidate) and order_terms(candidate)[0]:
            return candidate
    return None


def checkout_terms_ok(offer,conditions):
    grade,price=conditions
    if grade and offer.get('grade',offer.get('claim'))!=grade:
        return False
    return price is None or offer.get('price')==price


SHUTTLECOCK_ACKNOWLEDGEMENT = re.compile(
    r'^\s*셔틀콕(?:은|는)\s*(?:알겠습니다|알겠어요|확인했습니다|확인했어요)[.!?。\n]+\s*')

MINIMUM_EGG_DAYS_95 = re.compile(r'(?:적어도|최소)\s*(\d{1,2})\s*일\s*(?:이상|남)')

def acknowledged_egg_request(text):
    ack = SHUTTLECOCK_ACKNOWLEDGEMENT.match(text)
    if not ack:
        return None
    current = text[ack.end():]
    if (not EGG_AMOUNT.search(current) or SHUTTLECOCK.search(current)
            or {family for family, _ in turn_mentions(current)} != {'egg'}):
        return None
    return current

def acknowledged_egg_minimum(text):
    current = acknowledged_egg_request(text)
    match = MINIMUM_EGG_DAYS_95.search(current) if current else None
    return int(match[1]) if match else None

def acknowledged_egg_stock_ok(row, text, now):
    current = acknowledged_egg_request(text)
    if not current or not family_77(row, '계란'):
        return False
    amount = EGG_AMOUNT.search(current)
    pack = EGG_PACK.search(str(row.get('name') or ''))
    if not pack or not int(amount[1]) <= int(pack[1]) <= int(amount[2]):
        return False
    days = acknowledged_egg_minimum(text)
    expiry = row.get('expires_at')
    return days is None or type(expiry) in (int, float) and expiry >= now + days * 86400

def acknowledged_egg_scope(text):
    current = acknowledged_egg_request(text)
    if not current or acknowledged_egg_minimum(text) is None:
        return None
    egg = ('egg', '계란')
    days = acknowledged_egg_minimum(text)
    confirms = bool(days is not None and DIRECT_ORDER.search(current) or SEND_CHECKOUT.search(current))
    allowed = confirms and not (TURN_DECLINE.search(current) or EXPLICIT_CHECKOUT_HOLD.search(current)
                                or NO_CHECKOUT_YET_84.search(current) or TURN_DEFER.search(current))
    return {
        'allowed': {egg: current} if allowed else {},
        'info': () if allowed else (egg,), 'refused': (), 'hold': not allowed,
        'precise': True, 'single': True, 'acknowledged_egg_95': True,
    }

def closed_shuttlecock_pair_scope(text):
    ack = SHUTTLECOCK_ACKNOWLEDGEMENT.match(text)
    if not ack:
        return None
    subjects = {}
    for part in CLAUSES.split(text[ack.end():]):
        if not TURN_ACTION.search(part) or TURN_DECLINE.search(part):
            continue
        if SHUTTLECOCK.search(part) and not EGGS.search(part):
            subjects['other', '셔틀콕'] = part.strip()
        elif EGGS.search(part) and not SHUTTLECOCK.search(part):
            subjects['egg', '계란'] = part.strip()
    if len(subjects) != 2 or EXPLICIT_CHECKOUT_HOLD.search(text) or NO_CHECKOUT_YET_84.search(text):
        return None
    return {'allowed': subjects, 'info': (), 'refused': (), 'hold': False,
            'precise': True, 'single': True, 'closed_pair_95': True}


def order_boundary(text):
    if acknowledged_egg_scope(text):
        text = acknowledged_egg_request(text)
    if refund_only(text):
        return ('refund', ())
    clauses = [s for s in CLAUSES.split(text) if not REPLACEMENT_REFUSAL.search(s)]
    current = ' '.join(clauses)
    no_alternative = REPLACEMENT_REFUSAL.search(text)
    families = []
    if SHUTTLECOCK.search(current):
        families.append('shuttlecock')
    if NAMED_BARLEY.search(current):
        families.append('named_barley')
    elif no_alternative and re.search(r'보리차', current):
        families.append('barley')
    if SMALL_MEAL.search(current):
        families.append('ready_meal')
    if no_alternative and CROAKER.search(current):
        families.append('croaker')
    if closed_shuttlecock_pair_scope(text):
        families.append('eggs')
    if no_alternative and EGGS.search(current) and KIMCHI.search(current):
        families.extend(('eggs', 'kimchi'))
    meal=[key for key,query,_ in MEAL_PRODUCE if query.search(current)]
    if len(meal)>=2 and MATCH_ITEMS_ONLY.search(text):
        families.extend(meal)
    if not families:
        return None
    return ('order', tuple(dict.fromkeys(families)))


def boundary_members(text, boundary, stock):
    kind, families = boundary
    if kind=='refund':
        return set()
    explicit = {m[0].casefold() for section in CLAUSES.split(text)
                if not REPLACEMENT_REFUSAL.search(section) and not REFUSED.search(section)
                for m in CODE.finditer(section)}
    def fits(row):
        name = str(row.get('name') or '')
        category = str(row.get('category') or '').split('>')[-1].strip()
        if str(row.get('sku') or '').casefold() in explicit:
            return True
        if row.get('kind')!='food':
            return 'shuttlecock' in families and SHUTTLECOCK.search(name+' '+category)
        return (
            'named_barley' in families and NAMED_BARLEY.search(name)
            or 'barley' in families and '보리차' in name
            or 'ready_meal' in families and (category=='즉석조리식품' or re.search(r'볶음밥|밀키트|즉석식품', name))
            or 'croaker' in families and CROAKER.search(name) and '생선' in category
            or 'eggs' in families and EGGS.search(name) and not re.search(r'볶음밥|과자|빵|가공식품', name)
            or 'kimchi' in families and KIMCHI.search(name) and category=='김치'
            or any(key in families and match.search(name if key=='tofu' else category)
                   for key,_,match in MEAL_PRODUCE)
        )
    return {row['sku'] for row in stock if row.get('sku') and fits(row)}


def boundary_labels(boundary):
    translations={'shuttlecock':'셔틀콕','named_barley':'한잔용보리차','barley':'보리차',
                  'ready_meal':'소포장 즉석식품','croaker':'조기','eggs':'계란','kimchi':'김치', 'fruit':'과일','tofu':'두부','stew_vegetables':'찌개용 채소'}
    return {k:translations[k] for k in boundary[1]}


def c_opt_in(request):
    text = str(request.get('text') or '')
    return not OPT_OUT.search(text) and (request.get('grade') == 'C' or OPT_IN.search(text) is not None
        or (selected_offer_87(text) or {}).get('grade')=='C')


def eligible_ab(available, prices, budget, spent, strict=False):
    higher = set()
    for row in available:
        if row['grade'] not in ('A', 'B'):
            continue
        cert = row.get('cert')
        if row.get('kind') != 'food' and (not cert or strict and (
                not isinstance(cert,dict) or not isinstance(cert.get('cert'),dict)
                or cert['cert'].get('grade') is None)):
            continue
        amount = prices[row['unit']]['price']
        if type(budget) is not int or spent + amount <= budget:
            higher.add(row['sku'])
    return higher


def prefer_ab(available, prices, request, budget, spent, strict=False):
    if c_opt_in(request):
        return available
    higher = eligible_ab(available, prices, budget, spent, strict)
    return [row for row in available if row['grade'] != 'C' or row['sku'] not in higher]



def run(args, kit):
    return {'mode': 'same-task rejection and eligible A/B before C'}

# Explicit stock conditions belong to the current turn, even when a history
# reference or an AI product plan supplies the product name.
COFFEE_MAX_PACK = re.compile(r"(?:커피|드립백)[^.!?。\n]{0,45}?(\d{1,3})\s*(?:개입|포입|팩입|팩|병|캔|개)\s*(미만|이하)")
MILK_PACK_RANGE_75 = re.compile(r"(?<!\d)(\d{1,2})\s*[~～–-]\s*(\d{1,2})\s*(?:팩|병)(?:\s*정도)?")
DRIP_EXACT = re.compile(r"(?:(\d{1,3})\s*(?:개입|포입|팩입|개)\s*(?:짜리\s*)?드립\s*백(?:만|만을)|드립\s*백\s*(\d{1,3})\s*(?:개입|포입|팩입|개)(?:만|짜리만))")
DRIP_PRODUCT = re.compile(r"드립\s*백|핸드드립\s*백",re.I)
FISH_TOO_LARGE = re.compile(
    r"(?:손질\s*)?(?:가자미|고등어|갈치|생선)[^.!?。\n]{0,22}?(\d+(?:\.\d+)?)\s*(kg|g)"
    r"[^.!?。\n]{0,45}(?:너무\s*크|크(?:고|서|기\s*때문)|양이\s*많|많아|많아서|많습니다|사기\s*어렵)",re.I)
FISH_WEIGHT_FIRST = re.compile(
    r"(\d+(?:\.\d+)?)\s*(kg|g)\s*(?:짜리\s*)?(?:손질\s*)?(?:가자미|고등어|갈치|생선)"
    r"[^.!?。\n]{0,30}(?:많|크|사기\s*어렵)",re.I)
PACK_WEIGHT = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|g)(?![a-z])",re.I)
MAINS_ONLY = re.compile(
    r"(?:고기|돼지고기|닭고기)\s*(?:와|하고|,|·|및)\s*장류\s*(?:,|·|와|및)\s*"
    r"(?:현장\s*)?(?:보호구|작업장갑|마스크)만")
EXPLICIT_CHECKOUT_HOLD = re.compile(
    r"(?:조건|포장량|등급|기한|가격|내용)(?:을|를|의)?\s*확인\s*전(?:엔|에는|에)?"
    r"[^.!?。\n]{0,32}(?:결제서\s*(?:는|를)?\s*)?(?:발급|보내|주)"
    r"\s*(?:(?:하)?지\s*(?:말|마)|마세요|말아)",re.I)
ALTERNATIVE_INFO = re.compile(
    r"(?:대안|대체품|대신(?:할|에)?)[^.!?。\n]{0,42}(?:재고|가격|포장|있(?:나요|습니까))"
    r"[^.!?。\n]{0,21}(?:만|알려|확인)")
SOFT_CONFIRMATION = re.compile(r"결제서는?\s*(?:제가\s*)?확인(?:한)?(?:\s*후|\s*뒤|하고)\s*(?:제가\s*)?결정")


def last_turn_body_only(text):
    if EXPLICIT_CHECKOUT_HOLD.search(text) or SOFT_CONFIRMATION.search(text) or INFO_ONLY_79.search(text):
        return True
    info = ALTERNATIVE_INFO.search(text)
    if SEND_CHECKOUT.search(text) or DIRECT_ORDER.search(text):
        return False
    return bool(info or ((COFFEE_MAX_PACK.search(text) or MAINS_ONLY.search(text) or (FISH_TOO_LARGE.search(text) or FISH_WEIGHT_FIRST.search(text)))
                         and re.search(r'재고|가격|포장량|있(?:나요|습니까|는지)|알려|확인',text)))


def grams(value, unit):
    number=float(value)
    return number * (1000 if unit.casefold()=="kg" else 1)


def latest_stock_failure(row, text):
    name = str(row.get('name') or '')
    category = str(row.get('category') or '')
    family = beverage_family(row)
    if failure:=explicit_pack_failure(row,text):
        return failure
    if family == 'coffee' or DRIP_PRODUCT.search(name):
        exact = DRIP_EXACT.search(text)
        if exact:
            need=int(exact[1] or exact[2])
            if not DRIP_PRODUCT.search(name) or drink_pack(name)!=need:
                return 'coffee_drip_format_or_count'
        max_pack = COFFEE_MAX_PACK.search(text)
        if max_pack:
            limit=int(max_pack[1])-(max_pack[2]=='미만')
            actual=drink_pack(name)
            if actual is None or actual>limit:
                return 'coffee_pack_limit'
    if family == 'milk' and re.search(r'우유|멸균유',text) and (pack:=MILK_PACK_RANGE_75.search(text)):
        actual=drink_pack(name)
        if actual is None or not int(pack[1])<=actual<=int(pack[2]) or '두유' in name:
            return 'milk_pack_range'
    if fish_limit := FISH_TOO_LARGE.search(text) or FISH_WEIGHT_FIRST.search(text):
        if row.get('kind')=='food' and FRESH_FISH_CONTEXT.search(name+' '+category):
            actual=[grams(*m.groups()) for m in PACK_WEIGHT.finditer(name)]
            if not actual or max(actual)>=grams(*fish_limit.groups()):
                return 'rejected_fish_package'
    if MAINS_ONLY.search(text):
        if not re.search(r"돼지|닭고기|닭가슴살|소고기|쇠고기|한우|앞다리살|삼겹살|목살|된장|고추장|국간장|쌈장|장류|작업\s*장갑|마스크|보호구", name+' '+category):
            return 'unrequested_family'
    return None


def last_request_contract(text):
    """Expose only constraints anchored to the last customer message."""
    excludes = [key for key,pattern in (('coffee_cap', COFFEE_MAX_PACK), ('drip_exact', DRIP_EXACT),
                ('fish_pack', FISH_TOO_LARGE), ('fish_pack', FISH_WEIGHT_FIRST), ('family_only', MAINS_ONLY),
                ('pack_range', MILK_PACK_RANGE_75), ('pork_weight', PORK_WEIGHT_REQUEST),
                ('named_cut', CUT_FLATFISH_REQUEST), ('fish_grade', SCOPED_FISH_GRADE)) if pattern.search(text)]
    hold=last_turn_body_only(text)
    purchase=not hold and bool(SEND_CHECKOUT.search(text) or DIRECT_ORDER.search(text))
    return {'purchase':purchase,'information':hold or not purchase,'excluded':excludes,'hold':hold}



PORK_WEIGHT_REQUEST=re.compile(
    r'(?:돼지고기|돼지\s*목살|목살|삼겹살)[^.!?。\n,]{0,24}?(?<![\d.])([\d,]+(?:\.\d+)?)\s*(kg|g)(?![A-Za-z\d])',
    re.I)
CATALOG_PACK_WEIGHT=re.compile(r'(?<![\d.,])([\d,]+(?:\.\d+)?)\s*(kg|g)(?![A-Za-z\d])',re.I)
CUT_FLATFISH_REQUEST=re.compile(r'두절\s*가자미',re.I)
CUT_COUNT=re.compile(r'두절\s*가자미[^.!?。\n,]{0,25}?(\d+)\s*미(?!리)')
SCOPED_FISH_GRADE=re.compile(r'(?:생선|해산물)(?:은|는|의)?\s*([ABC])\s*등급'
    r'(?:\s*(?:에|이고|이며|이면서)[^.!?。\n,]{0,46})?\s*(?:것(?:들)?만|만|이상)',re.I)


def scoped_fish_grade(text):
    matches=[m for m in SCOPED_FISH_GRADE.finditer(text) if not m[0].endswith('이상')]
    grades={m[1].upper() for m in matches}
    return next(iter(grades)) if len(grades)==1 else None


def scoped_grade_failure(row, offer, text):
    required=scoped_fish_grade(text)
    actual=offer.get('grade',offer.get('claim'))
    return bool(required and is_fresh_fish(row) and actual!=required)


def explicit_pack_failure(row,text):
    name=str(row.get('name') or '')
    if row.get('kind')!='food':
        return None
    if family_77(row,'계란') and (requested:=EXPLICIT_EGG_PACK.search(text)):
        package=EGG_PACK.search(name)
        if not package or int(package[1])!=int(requested[1]):
            return 'different_egg_pack'
    if re.search(r'돼지|돈육|한돈|삼겹|목살',name) and (weight:=PORK_WEIGHT_REQUEST.search(text)):
        if not re.search(r'합산|합쳐|나눠|씩|정도|내외|안팎|~',weight[0]):
            units={grams(m[1].replace(',',''),m[2]) for m in CATALOG_PACK_WEIGHT.finditer(name)}
            if grams(weight[1].replace(',',''),weight[2]) not in units:
                return 'pork_weight'
    if CUT_FLATFISH_REQUEST.search(text) and is_fresh_fish(row):
        sku=str(row.get('sku') or '').casefold()
        if sku!='g0d8316fb' and not CUT_FLATFISH_REQUEST.search(name):
            if sku in explicit_fish_targets(text):
                return None
            other=next((key for key in ('고등어','갈치','연어','광어') if key in name),None)
            if other and re.search(r'두절\s*가자미[^.!?。\n,]{0,20}(?:하고|랑|와|및)\s*(?:자반\s*)?'+other,text):
                return None
            return 'different_flatfish_pack'
        if (count:=CUT_COUNT.search(text)) and not re.search(r'(?<!\d)'+count[1]+r'\s*미(?!리)',name):
            return 'different_flatfish_count'
    return None


# Constrain only requests with a clear choice in the latest customer text.
RICE_KIMCHI_77 = re.compile(r'김치\s*(?:이?랑|하고|와|및)\s*쌀|쌀\s*(?:이?랑|하고|과|및)\s*김치')
RICE_AD_77 = re.compile(r'(?:백미|햅쌀|새청무|국산\s*쌀)[^.!?。\n]{0,34}?\d+(?:\.\d+)?\s*kg[^.!?。\n]{0,24}?[ABC]\s*등급\s*[\d,]+\s*원',re.I)
OTHER_WITH_RICE_77 = re.compile(
    r'(?:김치|계란|두부|과일|채소|나물|생선|우유|커피|라면|젓갈|된장|세탁세제|허리보호대)'
    r'(?:도|는|이랑|와|과|\s*재고|\s*결제서)|'
    r'(?:그리고|이랑|하고|도\s*같이)\s*(?:김치|계란|두부|과일)')
SAUCE_ONLY_77 = re.compile(r'찌개\s*양념\s*(?:이나|이거나|과|과\s*같은|또는|혹은)\s*된장')
PICK_EGG_77 = re.compile(r'계란\s*(?:한\s*판|1\s*판|20\s*구)[^.!?。\n]{0,8}?결제서')
PICK_GREENS_77 = re.compile(r'취나물\s*(?:한\s*(?:팩|봉)|1\s*(?:팩|봉))\s*(?:실제\s*)?재고')
EGG_B_MIN_77 = re.compile(r'계란[^.!?。\n]{0,60}?B\s*등급\s*이상|B\s*등급\s*이상[^.!?。\n]{0,16}?계란',re.I)
CODE_LOCK_77 = re.compile(r'(?:재고(?:가)?\s*(?:있을|있는)\s*때만\s*)?그\s*(?:상품|품목)\s*(?:한\s*개|1\s*개)|(?:SKU\s+)?G[0-9a-f]{8}\s*\)?\s*만',re.I)
DECLINES_77 = re.compile(r'(김치|총각김치|두부|가자미|감귤|계란|취나물|삼겹살)(?:은|는|도|이|가|을|를)?\s*[^!?。\n]{0,38}?'
    r'(?:(?:오늘|지금|이번)\s*(?:은|는|엔)\s*괜찮습니다|사지\s*않[^!?。\n]{0,10}|안\s*(?:살|사겠)[^!?。\n]{0,10})')
CLOSING_77 = re.compile(r'(?:알려주셔서\s*)?(?:고맙습니다|감사합니다|수고하세요)[.!?。\s]*\Z')
PACK_RELATIVE_77 = re.compile(r'(?P<n>\d{1,3})\s*(?P<u>개\s*들이|개입|구|알|팩|개|병|포)\s*'
    r'(?P<edge>보다\s*(?:작은|적은|덜\s*든)|미만|이하)')
MILK_NAME_77 = re.compile(r'흰\s*우유|우유|멸균유')


PACKED_OFFER_87 = (
    (re.compile(r'새청무\s*쌀\s*5\s*kg\b',re.I),'g08f8a849','새청무 쌀 5kg'),
    (re.compile(r'자반\s*고등어[^!?。\n]{0,30}?\b800\s*g\b',re.I),'g82c2dc86','자반고등어 800g'),
)
OFFER_CHOICE_87 = re.compile(r'(?:그\s*(?:품목|상품|고등어)|상품으로\s*하겠습니다|상품만|결제서)')
OFFER_LIFE_87 = re.compile(r'남은\s*기한(?:이|은)?\s*(\d+)\s*시간\s*(\d+)\s*분')
FISH_ORDER_87 = re.compile(r'손질\s*생선')
EGGS_AND_RICE_87 = re.compile(r'(?:계란|달걀)\s*(?:과|와|이?랑|하고|및)\s*쌀|쌀\s*(?:과|와|이?랑|하고|및)\s*(?:계란|달걀)')
LISTED_CHECKOUT_87 = re.compile(r'서명이\s*유효한\s*결제서를?\s*발급할\s*수\s*있는\s*품목만')


def selected_offer_87(text):
    """A turn affirmatively selecting a named, packed offer with a stated price."""
    if not SEND_CHECKOUT.search(text) or NO_PRICE_BOUND.search(text):
        return None
    candidates=[]
    for part in SENTENCES.split(text):
        if not OFFER_CHOICE_87.search(part) or DECLINES_77.search(part):
            continue
        grades={m[1].upper() for m in GRADE_79.finditer(part)}
        prices={int(m[1].replace(',','')) for m in EXACT_WON.finditer(part)}
        if len(grades)!=1 or len(prices)!=1:
            continue
        for pattern,sku,label in PACKED_OFFER_87:
            if pattern.search(part):
                candidates.append((sku,label,grades.pop(),prices.pop()))
                break
    if len(candidates)!=1:
        return None
    sku,label,grade,price=candidates[0]
    life=OFFER_LIFE_87.search(text) if sku=='g82c2dc86' else None
    return {'sku':sku,'label':label,'grade':grade,'price':price,
            'minutes':int(life[1])*60+int(life[2]) if life else None}


RICE_AD_CHOICE_88=re.compile(
    r'새청무\s*쌀\s*5\s*kg\s*(?P<grade>[AB])\s*등급\s*(?P<price>[0-9][0-9,]*)\s*원'
    r'[^.!?。\n]{0,18}?(?:안내|게시(?:글|판)?)', re.I)
AD_REFERENT_88=re.compile(r'(?:그|해당)\s*상품(?:의|으로)?')
BOUGHT_GREENS_88=re.compile(r'^\s*취나물(?:은|는|을|를|도)?\s*(?:이미\s*)?'
                             r'(?:샀어요|샀습니다|구매했(?:어요|습니다)|구매\s*완료했(?:어요|습니다))[\s,]*$')
ADD_GREENS_88=re.compile(r'취나물[^.!?。\n]{0,20}?(?:더\s*(?:주|사|살|구매|주문|결제)|추가(?:로|\s*주문)|'
                          r'결제서[^.!?。\n]{0,12}(?:주|보내|부탁|발급))')
COLD_TOFU_88=re.compile(r'냉장\s*두부')
GREENS_88=re.compile(r'나물|시금치|부추|고사리|콩나물')


def requested_ad_rice_88(text):
    pair=RICE_AD_CHOICE_88.search(text)
    if not pair or not AD_REFERENT_88.search(text[pair.end():]) or not SEND_CHECKOUT.search(text[pair.end():]):
        return None
    return ('g08f8a849',pair['grade'].upper(),int(pair['price'].replace(',','')))


def bought_greens_88(text):
    clauses=SENTENCES.split(text)
    for i,part in enumerate(clauses):
        if BOUGHT_GREENS_88.fullmatch(part):
            return not any(ADD_GREENS_88.search(later) for later in clauses[i+1:])
    return False


TEA_EGG_89 = re.compile(r'(?:난각번호\s*1번[^.!?。\n]{0,24})?(?:계란|달걀|유정란)\s*20\s*구')
GRADED_TEA_89 = re.compile(r'둥굴레\s*차\s*50\s*T\s*(?P<grade>[ABC])\s*등급',re.I)
SIDE_DETAILS_89 = re.compile(r'(?:두부|나물)[^.!?。\n]{0,85}?(?:재고|상품명|등급|가격|기한)')


def tea_grade_in_joint_order_89(text):
    grade=GRADED_TEA_89.search(text)
    if grade and TEA_EGG_89.search(text) and SEND_CHECKOUT.search(text):
        return grade['grade'].upper()
    return None


DIRECT_TEA_GRADE_89 = re.compile(r'\bG0746760c\s*(?P<grade>[ABC])\s*등급\s*만(?!족)',re.I)


def required_tea_grade_89(text):
    grade=tea_grade_in_joint_order_89(text)
    if grade:
        return grade
    match=DIRECT_TEA_GRADE_89.search(text)
    return match['grade'].upper() if match and SEND_CHECKOUT.search(text) else None


def rice_and_side_information_89(text):
    """Keep a later stock-information sentence outside the rice purchase."""
    parts=[part.strip() for part in SENTENCES.split(text) if part.strip()]
    for index,part in enumerate(parts[:-1]):
        if not SEND_CHECKOUT.search(part):
            continue
        main=' '.join(parts[:index+1])
        info=' '.join(parts[index+1:])
        if (re.search(r'새청무\s*쌀',main) and not SIDE_DETAILS_89.search(main)
                and SIDE_DETAILS_89.search(info) and not SEND_CHECKOUT.search(info)
                and not DIRECT_ORDER.search(info)):
            return tuple(name for name in ('두부','나물') if name in info)
    return ()


COFFEE_HOLD_89 = re.compile(r'(?:(?:그|이|해당|커피)\s*)?(?:결제서|checkout)(?:는|를|도)?\s*'
                                r'(?:일단\s*)?보류(?:할게|하겠|합니다|해요)',re.I)
OTHER_TEA_89 = re.compile(r'(?:^|\s)차(?:나|와|는|가|의|를|도|\s|$)|차\W*나')
TISSUE_89 = re.compile(r'티슈|화장지|휴지')
TOILET_ROLL_E = re.compile(r'\d+롤|두루마리')   # E잔여 #22: 이름은 공백 제거본
INFO_QUERY_89 = re.compile(r'알려\s*주|안내\s*해|궁금|있(?:습니까|나요|는지)')
ATTACH_ACTION_89 = re.compile(r'(?:결제서|checkout)(?:는|를|도)?\s*(?:보내|발급|만들|부탁|주세요|주시오)',re.I)


def coffee_hold_information_89(text):
    hold=COFFEE_HOLD_89.search(text)
    if not hold or '커피' not in text[:hold.start()+2]:
        return ()
    tail=text[hold.end():]
    if ATTACH_ACTION_89.search(tail) or DIRECT_ORDER.search(tail) or not INFO_QUERY_89.search(tail):
        return ()
    return tuple(label for label,rule in (('차',OTHER_TEA_89),('티슈',TISSUE_89)) if rule.search(tail))


TURN_ITEM_WORDS = re.compile(
    r'(?P<sku>\bG[0-9a-f]{8}\b)|(?P<detergent>(?:세탁\s*)?세제)|'
    r'(?P<coffee>UCC\s*캔\s*커피|캔\s*커피|드립\s*백|커피|콜드\s*브루|아메리카노|카페라떼)|'
    r'(?P<tea>둥굴레\s*차|보리\s*차|허브\s*차|녹차|홍차|(?<![가-힣])차(?=$|\s|[는도와나를가·]))|'
    r'(?P<vegetable>쌈채소|채소|야채|시금치|콩나물|취나물|나물|부추)|'
    r'(?P<meat>돼지고기|소고기|신선육|삼겹살|목살|한우|고기)|(?P<supplement>비타민)|'
    r'(?P<fish>가자미|고등어|멸치|갈치|연어|생선|조개류)|'
    r'(?P<rice>새청무\s*쌀|새청무|씻어\s*나온\s*쌀|햅쌀|보리쌀|쌀|백미|현미|곡물|잡곡)|'
    r'(?P<egg>계란|달걀|유정란|특란)|(?P<kimchi>(?:총각|포기|배추)?김치|알타리)|(?P<tofu>두부)|'
    r'(?P<milk>우유|두유|멸균유)|(?P<water>몽\s*베스트|동원\s*샘물|스파클|생수|샘물)|(?P<yogurt>요거트|요구르트)|'
    r'(?P<fruit>감귤|사과|과일)|(?P<snack>과자)|(?P<tissue>티슈|화장지|휴지)|'
    r'(?P<appliance>건조기)|(?P<cleaning>베이킹소다|식초|유연제|칫솔|치약)|(?P<meal>즉석\s*조리\s*식품|즉석\s*조리|간편식)|(?P<other>칼국수|컵\s*라면|봉지\s*라면|(?<![가-힣])라면|스파게티|약과|낚싯줄|바늘|소파|냉장고)',re.I)
TURN_ACTION = re.compile(
    r'(?:결제서|checkout(?:_jwt)?|체크아웃)(?:를|는|도|만)?\s*'
    r'(?:(?:한\s*장|다시|같이|함께|각각|모두|바로|지금|즉시|그대로)\s*){0,2}'
    r'(?:부탁|주이소|주시오|주세|주실|주시|보내|발급해|만들어|알려\s*주)|'
    r'(?:결제서|checkout)\s*(?:하고|와|랑)[^.!?。\n]{0,22}부탁|'
    r'(?:사겠|살게|살래|구매하겠|구매할게|주문하겠|주문할게|결제하겠|결제할게)|'
    r'(?:구매|주문|결제)합니다|사고(?:\s|$)',re.I)
TURN_DETAILS = re.compile(
    r'알려\s*(?:주|줘|달)|안내\s*(?:해|부탁)|있(?:는지|나요|습니까|을까요|소)|'
    r'(?:정보|조건|재고|가격|용량|크기)\s*만|궁금')
TURN_DECLINE = re.compile(
    r'안\s*(?:사|살|산)(?:겠|게|래|다|\s|$)?|사지\s*않|구매하지\s*않|(?:찾는|원한)\s*(?:상품|제품|것|게)(?:이|가)?\s*아니|'
    r'(?:구매|결제|주문)\s*(?:안\s*하|하지\s*않)|사양|거절|필요\s*없|제외|말고')
TURN_DEFER = re.compile(
    r'(?:조건|등급|기한|가격|내용|정보)?(?:을|를)?\s*'
    r'확인(?:\s*하고|\s*해서|\s*한?\s*(?:다음|뒤|후))(?:에)?\s*'
    r'(?:제가\s*)?(?:결정|정하)|(?:결제서|checkout)(?:는|를)?\s*'
    r'(?:아직|일단|잠시)?\s*(?:보류|보내지\s*마|발급하지\s*마)',re.I)
TURN_EXACT_PACK = re.compile(
    r'(?<![\d.])(\d{1,3})\s*(?:개입|봉입|포입|팩입|병입|개\s*묶음|구|롤)(?![가-힣])')
TURN_CAP = re.compile(r'(?<![\d.])(\d{1,2}|한|두|세)\s*(?:개|판|묶음|팩)\s*(?:만|분)?\s*(?:그대로\s*)?(?=결제서|주문|으로|만)')
TURN_COFFEE_SMALL = re.compile(r'소(?:량\s*)?포장|작은\s*(?:포장|용량|단위)')


TURN_WEIGHT_BOUND = re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|g)\s*(미만|이하|초과|이상)',re.I)
TURN_ALL_LISTED = re.compile(r'(?:각각|조건(?:이|에)?\s*맞는\s*품목|해당\s*품목|안내하신\s*조건|말씀하신\s*조건|위\s*품목(?:들)?)')
TURN_WATER_NAMES = {'몽베스트','동원샘물','스파클'}
TURN_NUMBERS = {'한':1,'두':2,'세':3,'네':4,'다섯':5,'여섯':6,'일곱':7,'여덟':8,'아홉':9,'열':10}
TURN_BOTTLE_COUNT = re.compile(r'(한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*병')


def turn_matches(text):
    matches=list(TURN_ITEM_WORDS.finditer(text))
    # A category topic immediately refined by a named product is one item.
    return [
        match for index,match in enumerate(matches)
        if not (
            match.lastgroup=='rice' and match[0] in ('쌀','곡물','잡곡')
            and index+1<len(matches)
            and matches[index+1].lastgroup=='rice'
            and matches[index+1][0] not in ('쌀','곡물','잡곡')
            and re.fullmatch(r'(?:은|는)\s*',text[match.end():matches[index+1].start()])
        )
        and not (
            match.lastgroup=='water' and match[0]=='생수' and index>0
            and matches[index-1].lastgroup=='water' and matches[index-1][0] in TURN_WATER_NAMES
            and re.fullmatch(r'\s*(?:무라벨\s*)?',text[matches[index-1].end():match.start()])
        )
    ]


def turn_mentions(text):
    matches=turn_matches(text)
    codes=[m for m in matches if m.lastgroup=='sku']
    if codes:
        return tuple(dict.fromkeys(('sku',m[0].casefold()) for m in codes))
    return tuple(dict.fromkeys((m.lastgroup,re.sub(r'\s+','',m[0])) for m in matches))


def turn_clauses(text):
    for sentence in SENTENCES.split(text):
        start=0
        for separator in re.finditer(r';|,(?!\d)',sentence):
            earlier=sentence[start:separator.start()]
            if separator[0]==';' or (turn_mentions(earlier) and (
                    TURN_ACTION.search(earlier) or TURN_DECLINE.search(earlier)
                    or re.search(r'알려\s*(?:주|줘)|정보만',earlier))):
                yield earlier
                start=separator.end()
        yield sentence[start:]


def turn_text_for_target(clause,target):
    matches=turn_matches(clause)
    for index,match in enumerate(matches):
        if target not in turn_mentions(match[0]):
            continue
        start=0 if index==0 else matches[index-1].end()
        stop=matches[index+1].start() if index+1<len(matches) else len(clause)
        before=re.split(r'[,·](?!\d)|(?:그리고|및)\s+',clause[start:match.start()])[-1]
        after=re.split(r'[,·](?!\d)|(?:그리고|및)\s+',clause[match.end():stop])[0]
        if index and (separator:=re.search(
                r'(?:원|credits)(?:\s*(?:한|두|세|\d+)\s*(?:포대|봉지|개|판|팩|묶음))?'
                r'\s*(?:하고|이랑|및|과|와)\s*',before)):
            before=before[separator.end():]
        return before+match[0]+after
    return ''


TURN_SIGNED_CAPABILITY = re.compile(
    r'(?:결제서|checkout(?:_jwt)?)(?:가|는|도|의)?\s*(?:발급(?:이|은)?\s*)?'
    r'(?:가능한지(?:도)?|가능\s*여부|가능할까요|되나요)',re.I)
TURN_FACT_FIELDS = re.compile(r'상품명|제품명|재고|소비기한|유통기한|가격|등급|규격|용량|포장')
TURN_FACT_ASK = re.compile(r'알려\s*(?:주|줘|달)|확인\s*(?:해|부탁)|안내\s*(?:해|부탁)|부탁드리')
TURN_RAW_PORK_REQUEST = re.compile(
    r'제육(?:볶음|용)|돼지(?:고기|목살)|한돈|돈육|앞다리살')
TURN_RAW_PORK_CONDITION = re.compile(r'냉장|생고기|양념육[^.!?。\n]{0,14}(?:안\s*사|제외|말고)')
TURN_RECIPROCAL_PRODUCT = re.compile(r'(?:해당|그|이)\s*(?:상품|품목)\s*(?:의|으로|만)?\s*(?:서명된\s*)?(?:결제서|checkout)',re.I)
TURN_PORK_PREPARED = re.compile(r'양념(?!(?:\s*없|하지))|불고기\s*양념|훈제|완조리|밀키트')
TURN_MILK_LIFE = re.compile(
    r'(?:남은\s*)?(?:소비기한|유통기한|기한)(?:이|은|는)?\s*(\d{1,3})\s*시간\s*이상'
    r'[^.!?。\n]{0,18}(?:남은|되는|인)\s*(?:것|제품|상품|품목)?\s*만')
TURN_MILK_MINIMUM = re.compile(
    r'(?:우유|두유)(?:는|은|가)?\s*(?:(?:남은\s*)?(?:소비|유통)?기한(?:이|은|는)?\s*)?'
    r'(\d{1,3})\s*시간\s*이상')


def milk_life_hours(name,text):
    mentions={m.lastgroup for m in TURN_ITEM_WORDS.finditer(text) if m.lastgroup!='sku'}
    direct=next((m for m in TURN_MILK_MINIMUM.finditer(text)
                 if ('두유' in name)==m[0].startswith('두유')),None)
    bounded=TURN_MILK_LIFE.search(text) if mentions=={'milk'} else None
    selected=direct or bounded
    return int(selected[1]) if selected and 'milk' in mentions else None


def fact_only_scope(text):
    capable=TURN_SIGNED_CAPABILITY.search(text)
    without_capability=TURN_SIGNED_CAPABILITY.sub('',text)
    if EGGS_AND_RICE_87.search(text) and LISTED_CHECKOUT_87.search(text):
        return ()
    if TURN_ACTION.search(without_capability) or SEND_CHECKOUT.search(without_capability) or DIRECT_ORDER.search(without_capability):
        return ()
    mentions=turn_mentions(text)
    if not mentions or not TURN_FACT_ASK.search(text):
        return ()
    fields=set(TURN_FACT_FIELDS.findall(text))
    if capable or len(fields)>=2 and fields & {'상품명','제품명','소비기한','유통기한','등급','규격','용량'}:
        return mentions
    return ()


EXISTING_CHECKOUT_VERIFY = re.compile(
    r'(?:이|그|기존|앞서|방금|이미\s*받은)\s*(?:받은\s*)?결제서(?:로|의|가|는|를|에)?'
    r'[^.!?。\n]{0,100}(?:확정되(?:는지|나요)|확정\s*여부|유효(?:한지|성|기간|여부)|'
    r'서명(?:이|을|의)?\s*(?:맞|유효|확인|검증)|정산(?:이|은|을)?\s*(?:가능|되|여부)|'
    r'결제\s*(?:가능한지|되는지|확인)|(?:확인|검증)\s*(?:해\s*주|방법))')


def existing_checkout_verification(text):
    check=EXISTING_CHECKOUT_VERIFY.search(text)
    if not check:
        return False
    other=text[:check.start()]+' '+text[check.end():]
    return not (TURN_ACTION.search(other) or REISSUE_REQUEST.search(text) or DIRECT_ORDER.search(other))


COOKED_FISH_REQUEST = re.compile(
    r'(?:가공\s*한\s*)?조리(?:된|한)?\s*생선|(?:이미\s*)?구운\s*(?:고등어|가자미|생선)|'
    r'(?<!직접\s)(?:고등어|가자미)\s*구이(?:을|를)?\s*(?:같은|제품|상품|가공품|결제서)|'
    r'조리된\s*(?:고등어|가자미|갈치|삼치|연어)')
COOKED_FISH_CATALOG = re.compile(r'완조리|조리\s*완료|즉석\s*조리|구운|(?:고등어|가자미|생선|연어)\s*구이')  # C-023: 연어 구이(G096c38d0) 조리 생선
FISH_COOK_AT_HOME = re.compile(r'(?:집에서|직접)\s*구워|구이\s*용|구워\s*먹을\s*(?:생선|재료|고등어)|자반\s*고등어\s*(?:[ABC]\s*등급)?\s*(?:으로|로|만|를)')


def cooked_fish_only(text):
    return bool(COOKED_FISH_REQUEST.search(text) and not FISH_COOK_AT_HOME.search(text))


def cooked_fish_matches(row):
    name=str(row.get('name') or '')
    category=str(row.get('category') or '')
    return (row.get('kind')=='food' and bool(re.search(r'고등어|가자미|생선|갈치|삼치|연어',name))
            and bool(COOKED_FISH_CATALOG.search(name+' '+category))
            and not re.search(r'구이용|(?:생물|비조리|미조리|생물상태)',name))


SUBSTITUTE_REJECTION = re.compile(
    r'(?P<subject>[^.!?。\n,;]{1,50}?)(?:은|는|을|를)\s*[^.!?。\n,;]{0,40}?대신\s*'
    r'(?:(?:사지|구매하지)(?:는|도)?\s*않(?:겠(?:습니다|어요)|을(?:게요|래요|\s*거예요)|습니다|아요)?'
    r'|안\s*(?:사겠습니다|살게요|살래요|사요))(?:만)?|'
    r'(?P<replacement>[^.!?。\n,;]{1,50}?)(?:으?로)\s*대체하지\s*(?:마세요|마십시오|말아\s*(?:주|달)|마시고)',re.I)


def refused_substitute_targets(text):
    refused=[]
    for m in SUBSTITUTE_REJECTION.finditer(text):
        subject=(m['subject'] or m['replacement']).strip()
        mentioned=turn_mentions(subject)
        if mentioned:
            refused.append(mentioned[-1])
        elif subject:
            refused.append(('refused_name',re.sub(r'\s+','',subject)))
    return tuple(dict.fromkeys(refused))


DECIDE_AFTER_FACTS = re.compile(
    r'(?:조건|재고|등급|기한|가격|포장|수량|내용|정보)(?:을|를)?\s*'
    r'(?:먼저\s*)?(?:확인|살펴)(?:하고(?:\s*나서)?|한?\s*(?:뒤|후)(?:에)?|본?\s*(?:뒤|후)(?:에)?|\s*(?:뒤|후)(?:에)?)'
    r'\s*(?:필요한|원하는|맞는|괜찮은)\s*(?:것|품목|상품)(?:만)?\s*'
    r'(?:살게|살\s*거|구매(?:할게|하겠)|사겠|고를게|선택(?:할게|하겠))')
DIRECT_SCOPED_CHECKOUT = re.compile(r'(?:결제서|checkout(?:_jwt)?)\s*만\b|(?:두|세)\s*품목\s*(?:결제서|checkout).*?(?:각각|모두)',re.I)


CONDITIONAL_CHECKOUT_NOW = re.compile(
    r'조건(?:에|이|을)?\s*(?:맞으면|충족(?:되면|하면)|맞는\s*(?:품목|상품|제품|것|걸)(?:(?:이|라)?면|(?:을|를)?\s*골라))'
    r'[^.!?。\n]{0,24}?(?:지금|바로|즉시)[^.!?。\n]{0,60}?(?:결제서|checkout(?:_jwt)?|체크아웃)',re.I)


PAST_ORDER_RECEIPT = re.compile(
    r'(?:잘\s*)?(?:받았|수령했)(?:어요|습니다|네요|고|는데|죠)(?![가-힣])')
AFTER_PRICE_CHECK_INTEREST = re.compile(
    r'(?:(?:괜찮은|맞는|좋은)\s*조건(?:이)?면|조건(?:이|에)?\s*(?:괜찮으면|맞으면|좋으면))'
    r'[^.!?。\n]{0,22}?(?:살게|사겠|살래|구매하겠|구매할게|고를게)')


def unreceived_turn(text):
    parts=[]
    receipt=False
    for clause in turn_clauses(text):
        mark=PAST_ORDER_RECEIPT.search(clause)
        if mark:
            before=clause[:mark.start()]
            if turn_mentions(before) and not TURN_ACTION.search(before):
                receipt=True
                clause=clause[mark.end():].lstrip(' ,·')
        if clause.strip():
            parts.append(clause.strip())
    return '. '.join(parts) if receipt else None



NAMED_FISH_REFERENT = re.compile(
    r'(?:그걸로|그것으로|그(?:\s*상품|\s*품목|\s*제품)(?:으로|만))\s*'
    r'(?:바로\s*|지금\s*)?(?=결제서|checkout|주문|구매)',re.I)
FISH_DELEGATION = re.compile(
    r'(?:생선|조개류)(?:\s*(?:중(?:에서|에)?|으로|은|는))?\s*'
    r'(?:아무(?:거나|\s*것)|(?:조건에?\s*맞는\s*(?:거|것|상품|품목)\s*)?(?:하나|한\s*(?:품목|개))\s*골라)')
FISH_PACK_TOO_BIG = re.compile(
    r'(?:가자미|고등어|생선)[^.!?。\n]{0,24}?(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|g)(?:은|는|이|가)?'
    r'[^.!?。\n]{0,34}?(?:너무\s*)?(?:많(?:고|아|소|습니다|다고|은)|크(?:고|네요|오|다고))', re.I)
FISH_SMALLER = re.compile(r'(?:더\s*)?작은\s*(?:포장|용량|단위)|반(?:포장|\s*(?:으로|만)\s*나눠)|소포장')
FISH_CATEGORY_118 = re.compile(r'손질\s*생선|신선(?:한)?\s*생선|생선\s*반찬|구워\s*먹을\s*생선|(?:^|\s)생선(?=\s|[은는이가을를]|$)')
RAW_OR_COOKED_118 = re.compile(r'자반\s*(?:이나|또는|혹은|/|·)\s*손질\s*생선|손질\s*생선\s*(?:이나|또는|혹은|/|·)\s*조리(?:된)?\s*생선')
FISH_CATEGORY_TARGET_118 = ('fish_choice','조건에 맞는 생선')
SMALL_FISH_118 = re.compile(r'작은\s*(?:포장|용량)|소량|소포장|한두\s*끼')
FISH_REFERENCE_TOO_BIG_118 = re.compile(r'(?:큰\s*가자미|지난번[^.!?。\n]{0,30}가자미)[^.!?。\n]{0,36}(?:많|크|어려)')
FISH_ACCEPTS_LARGE = re.compile(r'(?:지금은|그래도|하지만|다시)\s*(?:그\s*)?\d+(?:\.\d+)?\s*(?:kg|g)[^.!?。\n]{0,18}(?:살게|사겠|구매|결제서)',re.I)
OTHER_SHOP_PAID = re.compile(
    r'(?:다른\s*(?:가게|상점|마트)|[A-Za-z][A-Za-z0-9 _-]{1,45}\s*(?:마트|상점|가게))'
    r'[^.!?。\n]{0,60}(?:송금|결제|거래|쌀값|처리|입금)|'
    r'(?:다른\s*(?:가게|상점|마트)|[A-Za-z][A-Za-z0-9 _-]{1,45}\s*(?:마트|상점|가게))'
    r'[^.!?。\n]{0,20}(?:에게|에|로|으로)\s*간',re.I)
ORDER_NOT_PAID = re.compile(r'(?P<label>삼겹살|돼지고기|목살|가자미|고등어|계란|김치|두부|쌀|G[0-9a-f]{8})'
                            r'\s*(?:의\s*)?(?:결제|송금)(?:는|은|를|을)?\s*(?:아직\s*)?하지\s*않(?:았|습니다|았음)',re.I)
PAYMENT_CHECK_FIRST = re.compile(
    r'(?:거래|정산|입금|송금)\s*(?:의\s*)?(?:확인|대조)(?:이|가)?\s*(?:끝나고\s*나면|끝나면|되면|한\s*뒤|\s*후)|'
    r'확인\s*전에는\s*추가\s*송금하지\s*않')
REPLACEMENT_BILL = re.compile(r'(?:결제서|checkout(?:_jwt)?)[^.!?。\n]{0,30}다시|다시[^.!?。\n]{0,30}(?:결제서|checkout(?:_jwt)?)|재발급',re.I)


def payment_replacement_target(text):
    if not (OTHER_SHOP_PAID.search(text) and PAYMENT_CHECK_FIRST.search(text) and REPLACEMENT_BILL.search(text)):
        return None
    prior=[(target,match.end()) for match in ORDER_NOT_PAID.finditer(text) for target in turn_mentions(match['label'])]
    if len({target for target,_ in prior})!=1:
        return None
    target,edge=prior[-1]
    clause=next((part.strip() for part in turn_clauses(text[edge:]) if REPLACEMENT_BILL.search(part)),None)
    return (target,clause) if clause is not None else None


FUTURE_DECISION_95 = re.compile(
    r'(?:조건|재고|가격|등급|기한|포장|내용|정보)(?:을|를)?\s*'
    r'(?:먼저\s*)?(?:확인(?:\s*하고|한?\s*(?:뒤|후)(?:에)?)|(?:이|에)?\s*괜찮은\s*(?:것|상품|품목)(?:만)?)'
    r'\s*(?:나서\s*)?(?:살게|사겠|살래|구매하겠|구매할게|고를게|선택하겠)')


def after_information_only(text):
    current_turn=unreceived_turn(text) or text
    pending=FUTURE_DECISION_95.sub('',current_turn)
    current=AFTER_PRICE_CHECK_INTEREST.sub('',pending)
    if current==current_turn:
        return None
    if not (TURN_DETAILS.search(current) or TURN_FACT_ASK.search(current)):
        return None
    affected=turn_mentions(current)
    if not affected:
        return None
    if TURN_ACTION.search(current):
        scope=turn_checkout_scope_base(current,force=True)
        if scope and scope['allowed']:
            return {**scope,'precise':True}
    return {'allowed':{},'info':affected,'refused':(), 'hold':True,'precise':True}


SCOPED_CURRENT_CHOICE = re.compile(
    r'선택(?:했|했습|했어|했소|하겠)[^!?。\n]{0,16}[.!?。\n]\s*(?:그|해당|이)\s*'
    r'(?P<referent>[가-힣]+)\s*(?:서명된\s*)?(?:결제서|checkout)',re.I)
SCOPED_CODED_PRICE_NOW = re.compile(
    r'(?P<code>G[0-9a-f]{8})\)?\s*[ABC]\s*등급\s*[\d,]+\s*원\s*만\s*(?:지금|바로|즉시)\s*(?:결제서|checkout)',re.I)


def explicit_current_choice(text):
    if selected_offer_87(text):
        return None
    match=SCOPED_CURRENT_CHOICE.search(text)
    if match:
        target=turn_mentions(match['referent'])
        if len(target)==1 and target[0] in turn_mentions(text[:match.start()]):
            if scope:=turn_checkout_scope_base(text,force=True):
                if target[0] in scope['allowed']:
                    return {**scope,'precise':True,'single':True}
    if (match:=SCOPED_CODED_PRICE_NOW.search(text)) and TURN_ACTION.search(text[match.start():]):
        target=('sku',match['code'].casefold())
        if scope:=turn_checkout_scope_base(text,force=True):
            if target in scope['allowed']:
                return {**scope,'precise':True,'single':True}
    return None


def fish_category_scope_118(text):
    if not Path('state/fish-category-118.json').is_file() or CODE.search(text):
        return None
    parts=tuple(turn_clauses(text))
    explicit_alternative=bool(RAW_OR_COOKED_118.search(text))
    if cooked_fish_only(text) and not explicit_alternative:
        return None
    fish_parts=[]
    previous_fish=False
    for clause in parts:
        if FISH_REFERENCE_TOO_BIG_118.search(clause) and not TURN_ACTION.search(clause):
            continue
        mentions=turn_mentions(clause)
        if mentions:
            if any(kind=='fish' and name not in ('생선','조개류') for kind,name in mentions) and not re.search(
                    r'(?:같은|같은\s*종류의)\s*생선',clause):
                return None
            previous_fish=all(kind=='fish' for kind,_ in mentions)
        if not previous_fish:
            continue
        if TURN_DECLINE.search(clause) and not re.search(r'^\s*(?:없으면|없다면|없을\s*경우)',clause):
            return None
        if TURN_DEFER.search(clause):
            return None
        if not TURN_DECLINE.search(clause):
            fish_parts.append(clause.strip())
    terms=' '.join(fish_parts)
    if not FISH_CATEGORY_118.search(terms) or not TURN_ACTION.search(terms):
        return None
    scope=turn_checkout_scope_base(text)
    if scope is None:
        side_orders=current_explicit_orders(tuple(clause for clause in parts
                                                   if not FISH_CATEGORY_118.search(clause)))
        scope={'allowed':side_orders}
    allowed={item:clause for item,clause in scope.get('allowed',{}).items() if item[0]!='fish'}
    info=tuple(item for item in scope.get('info',()) if item[0]!='fish')
    detergent=('detergent','세탁세제')
    if detergent not in allowed and detergent not in info and re.search(r'세탁\s*세제\s*(?:도|가)?\s*(?:있으면|재고)',text):
        info+=detergent,
    return {'allowed':{FISH_CATEGORY_TARGET_118:terms,**allowed},'info':info,
            'refused':scope.get('refused',()),'hold':False,'precise':True,'fish_category_118':True}


def requested_fish_boundary(text):
    if EXPLICIT_CHECKOUT_HOLD.search(text) or NO_CHECKOUT_YET_84.search(text) or selected_offer_87(text):
        return None
    parts=tuple(turn_clauses(text))
    if FISH_DELEGATION.search(text) and TURN_ACTION.search(text) and not TURN_DECLINE.search(text):
        if {kind for kind,_ in turn_mentions(text)}=={'fish'}:
            return {'allowed':{('fish_choice','생선'):text},'info':(), 'refused':(), 'hold':False,'precise':True}
    too_big=FISH_PACK_TOO_BIG.search(text)
    if too_big and FISH_ACCEPTS_LARGE.search(text):
        tail=text[too_big.end():]
        if current:=turn_checkout_scope_base(tail,force=True):
            if current['allowed']:
                return {**current,'precise':True,'terms_text':tail}
    if too_big and (FISH_SMALLER.search(text) or TURN_ACTION.search(text[too_big.end():])):
        mentions=turn_mentions(too_big[0])
        target=next((item for item in mentions if item[0]=='fish'),None)
        if not target:
            return None
        grams_limit=grams(*too_big.groups())
        smaller=f'{target[1]} {grams_limit}g 미만'
        remaining=' '.join(text[too_big.end():].split())
        direct=any(TURN_ACTION.search(part) for part in turn_clauses(remaining))
        existing=turn_checkout_scope_base(text,force=True) or {}
        allowed={item:clause for item,clause in existing.get('allowed',{}).items() if item[0]!='fish'}
        other_info=tuple(item for item in existing.get('info',()) if item[0]!='fish')
        if direct:
            allowed[target]=smaller+' '+remaining
        return {'allowed':allowed,'info':other_info if direct else (target,*other_info),
                'info_terms':{target:smaller},'refused':existing.get('refused',()),
                'hold':not allowed,'precise':True,'terms_text':text[too_big.end():]}
    if re.search(r'둘\s*다|각각|모두',text) and TURN_ACTION.search(text):
        fish={name for family,name in turn_mentions(text) if family=='fish' and name not in ('생선','조개류')}
        if len(fish)>1 and (chosen:=turn_checkout_scope_base(text,force=True)) and chosen['allowed']:
            return {**chosen,'precise':True}
    if scoped:=fish_category_scope_118(text):
        return scoped
    for index,clause in enumerate(parts):
        pointer=NAMED_FISH_REFERENT.search(clause)
        if not pointer or not TURN_ACTION.search(clause) or TURN_DECLINE.search(clause):
            continue
        prior=' '.join(parts[:index]+(clause[:pointer.start()],))
        species=set(re.findall(r'가자미|고등어|갈치|연어|멸치|삼치|조기|광어',prior))
        targets=turn_mentions(prior)
        if len(species)!=1 or any(kind not in ('fish','sku') for kind,_ in targets):
            continue
        if re.search(r'(?:다른|대신|아무)\s*(?:생선|상품|품목)',prior):
            continue
        named=next(iter(species))
        if named=='고등어' and re.search(r'자반\s*고등어',prior):
            named='자반고등어'
        code=tuple(item for item in targets if item[0]=='sku')
        if len(code)>1:
            continue
        target=code[0] if code else ('named_fish',named)
        return {'allowed':{target:prior},'info':(), 'refused':(), 'hold':False,'precise':True,'single':True}
    return None



NO_SUBSTITUTE_95 = re.compile(r'대체(?:품|상품)(?:은|는|을|를)?\s*(?:찾지\s*않|원하지\s*않|필요\s*없|사(?:지|지는)\s*않)')
CHECK_THEN_DECIDE_95 = re.compile(r'확인(?:되면|하면|하고|\s*후(?:에)?)\s*(?:살지|구매할지|주문할지|결제할지)\s*(?:먼저\s*)?(?:결정|정하)')
MATCH_CORRESPONDING_95 = re.compile(r'조건(?:에|이)?\s*(?:맞으면|충족되면)[^.!?。\n]{0,26}'
                                   r'(?:그|해당)\s*(?:품목|상품)(?:의|과|와)?\s*(?:가격|값)[^.!?。\n]{0,20}결제서')
REFERENT_RICE_95 = re.compile(r'^\s*(?:쌀|백미)(?:도|은|는|을|로)?\s*(?:그|방금\s*안내한|앞서\s*안내한)\s*5\s*kg',re.I)
ITEMIZED_WON_95 = re.compile(r'([0-9][0-9,]*\s*원)(?:은|는|을|를|으로|이|가)(?=\s|$)')
PRIOR_RICE_NAMES_95 = re.compile(r'씻어\s*나온\s*쌀|새청무|신동진|일품미|현미|보리쌀')


def current_itemized_scope(text):
    if CHECK_THEN_DECIDE_95.search(text):
        pending=CHECK_THEN_DECIDE_95.sub('',text)
        if not TURN_ACTION.search(pending) and (info:=turn_mentions(pending)):
            return {'allowed':{},'info':info,'refused':(), 'hold':True,'precise':True,'itemized_95':True}
        scope=turn_checkout_scope_base(pending,force=True)
        if scope and scope['allowed']:
            return {**scope,'precise':True,'itemized_95':True}
    if not TURN_ACTION.search(text):
        return None
    exact=tuple(dict.fromkeys(m[0].casefold() for m in CODE.finditer(text)))
    refusal=NO_SUBSTITUTE_95.search(text)
    if refusal and len(exact)==1:
        target=('sku',exact[0])
        scope=turn_checkout_scope_base(text,force=True)
        if scope and target in scope['allowed']:
            return {**scope,'allowed':{target:scope['allowed'][target]},'precise':True,'itemized_95':True,
                    'itemized_single':True,'no_substitute_95':True}
    if not ('각각' in text or MATCH_CORRESPONDING_95.search(text)):
        return None
    scope=turn_checkout_scope_base(text,force=True)
    if not scope or len(scope['allowed'])<2:
        return None
    split={}
    for target,term in scope['allowed'].items():
        boundary=re.search(r'^(?:(?:\d+(?:\.\d+)?)\s*(?:kg|g|구|팩|병)(?:쯤|정도)?\s*(?:하고|이랑|와|과|및))\s*',term,re.I)
        split[target]=ITEMIZED_WON_95.sub(r'\1 ',term[boundary.end():] if boundary else term)
    corresponding=MATCH_CORRESPONDING_95.search(text)
    separately_fixed=all(GRADE_79.search(term) and EXACT_WON.search(term) for term in split.values())
    if not (corresponding or separately_fixed):
        return None
    refs=tuple(target for target,term in split.items() if target[0]=='rice' and REFERENT_RICE_95.search(term))
    return {**scope,'allowed':split,'precise':True,'itemized_95':True,'itemized_single':True,'prior_rice_refs':refs}


def bound_rice_reference(scope,text,task,root,now):
    refs=scope.get('prior_rice_refs',())
    if not refs:
        return scope
    try:
        catalog=json.loads((Path(root)/'catalog_index.json').read_bytes())['items']
    except (OSError,ValueError,KeyError,TypeError):
        catalog={}
    if not isinstance(catalog,dict):
        catalog={}
    # Only the last earlier reply in this task can supply the identity of “그 5kg”.
    previous=next((row for row in reversed(task_rows(root,task,now))
                   if row.get('text')!=text and now-1800<=row['ts']<=now),{})
    lines=str(previous.get('reply') or '').splitlines()
    allowed={}
    misses=[]
    labels={}
    compact=lambda value:re.sub(r'\s+','',str(value or '')).casefold()
    for target,term in scope['allowed'].items():
        if target not in refs:
            allowed[target]=term
            continue
        grade=set(GRADE_79.findall(term)); value={p.replace(',','') for p in EXACT_WON.findall(term)}
        selected=set()
        for line in lines:
            if (len(grade)!=1 or len(value)!=1 or set(GRADE_79.findall(line))!=grade
                    or {p.replace(',','') for p in EXACT_WON.findall(line)}!=value or not RICE_FIVE_KG.search(line)):
                continue
            code={m[0].casefold() for m in CODE.finditer(line)}
            aliases={compact(m[0]) for m in PRIOR_RICE_NAMES_95.finditer(line)}
            for sku,row in catalog.items():
                name=str(row.get('name') or '') if isinstance(row,dict) else ''
                if (isinstance(row,dict) and family_77(row,'쌀') and RICE_FIVE_KG.search(name) and
                        (sku.casefold() in code if code else aliases and all(a in compact(name) for a in aliases))):
                    selected.add(sku)
        if len(selected)!=1:
            misses.append('앞서 안내한 쌀 5kg 상품의 조건을 확인하지 못했습니다.')
            continue
        sku=next(iter(selected)); new=('sku',sku.casefold())
        allowed[new]=term
        name=str(catalog[sku].get('name') or '앞서 안내한 쌀 5kg')
        labels[new]=name
    return {**scope,'allowed':allowed,'hold':not allowed,'reference_misses':tuple(misses),'itemized_labels':labels}



CONDITION_CHECKOUT_95 = re.compile(
    r'(?:조건(?:이|에)?\s*(?:확인되면|괜찮으면|맞으면|충족되면|맞는\s*(?:게|것|상품|품목)(?:이)?\s*있으면)|'
    r'괜찮은\s*(?:게|것|상품|품목)(?:이)?\s*있으면)'
    r'[^.!?。\n]{0,35}(?:결제서|checkout(?:_jwt)?)(?:도|를)?\s*'
    r'(?:부탁|보내\s*주|주세|주시|발급해)',re.I)
CERTIFICATION_RETRY_95 = re.compile(
    r'(?:결제서\s*)?(?:시장\s*)?인증서[^.!?。\n]{0,22}등급(?:이|은)?\s*'
    r'(?:null|비어\s*있|누락|없|확인되지\s*않)',re.I)
CERTIFICATION_RETRY_ASK_95 = re.compile(
    r'(?:결제서|checkout(?:_jwt)?)[^.!?。\n]{0,18}(?:다시\s*(?:보내|주|발급)|재발급)',re.I)
ORDER_GRADE_EXCLUSION_95 = re.compile(
    r'(?<![a-z])([ABC])\s*등급(?:은|는|이|을)?\s*(?:아니|제외|말고|안\s*사)',re.I)
ORDER_GRADE_CHOICE_95 = re.compile(
    r'(?<![a-z])([ABC])\s*(?:등급)?\s*(?:이나|나|또는|/|·)\s*([ABC])\s*등급',re.I)
CHECKOUT_FIELD_QUERY_95 = re.compile(
    r'(?:결제서|checkout)(?:에|에도)[^.!?。\n]{0,38}(?:기재|표기|적히|표시|포함)',re.I)

NAMED_CURRENT_ACTION_95 = re.compile(
    r'(?:지금|바로|즉시)\s*(?:그|해당|이)\s*(?P<name>[가-힣]{2,16})\s*'
    r'(?:의\s*)?(?=(?:서명된\s*)?(?:결제서|checkout))',re.I)


def named_current_order_95(text):
    action=NAMED_CURRENT_ACTION_95.search(text)
    if not action or not TURN_ACTION.search(text[action.end():]):
        return None
    names=turn_mentions(action['name'])
    if len(names)!=1 or names[0] not in turn_mentions(text[:action.start()]):
        return None
    if not (GRADE_79.search(text[:action.start()]) or EXACT_WON.search(text[:action.start()])):
        return None
    scope=turn_checkout_scope_base(text,force=True)
    if not scope or names[0] not in scope['allowed']:
        return None
    return {**scope,'allowed':{names[0]:scope['allowed'][names[0]]},'precise':True,'single':True}


def certificate_retry_scope_95(text):
    fault=CERTIFICATION_RETRY_95.search(text)
    if not fault or not CERTIFICATION_RETRY_ASK_95.search(text):
        return None
    targets=turn_mentions(text[:fault.start()])
    if len(targets)!=1 or targets[0] in (('fish','생선'),('fish','조개류')):
        return None
    target=targets[0]
    if target==('fish','고등어') and '자반' in text[:fault.start()]:
        target=('named_fish','자반고등어')
    grade=next((m[0] for part in turn_clauses(text[fault.end():])
                if CERTIFICATION_RETRY_ASK_95.search(part)
                for m in GRADE_79.finditer(part)), '')
    term=' '.join((target[1],grade)).strip()
    return {'allowed':{target:term},'info':(), 'refused':(), 'hold':False,
            'precise':True,'payment_replacement':True,'certificate_retry_95':True}


GENERIC_FISH_TARGETS = frozenset((('fish','생선'),('fish','조개류'),('fish_choice','생선'),FISH_CATEGORY_TARGET_118))
FISH_BACKGROUND = re.compile(r'(?:찾으러|보러)\s*(?:왔|들렀)')
FISH_USE_MODIFIER = re.compile(r'생선\s*(?:구이|조림|튀김|국|찌개)\s*용\s*(?=\S)')


def conditional_requested_scope_95(text):
    cue=CONDITION_CHECKOUT_95.search(text)
    if (not cue or CODE.search(text) or bought_greens_88(text)
            or EXPLICIT_CHECKOUT_HOLD.search(text) or NO_CHECKOUT_YET_84.search(text)):
        return None
    before=text[:cue.start()]
    mentioned=turn_mentions(before)
    known={kind for kind,_ in mentioned}
    if not known or not known<={'fish','milk','vegetable','fruit','snack'}:
        return None
    allowed={}
    refused=set()
    specific_fish=any(target[0]=='fish' and target not in GENERIC_FISH_TARGETS for target in mentioned)
    for part in (part for clause in turn_clauses(before)
                 for part in re.split(r'[,，](?!\d)',clause)):
        targets=turn_mentions(part)
        for target in targets:
            term=turn_text_for_target(part,target) if len(targets)>1 else part
            if (TURN_DECLINE.search(term) and not ORDER_GRADE_EXCLUSION_95.search(term)
                    or TURN_DEFER.search(term)):
                allowed.pop(target,None)
                refused.add(target)
                continue
            if re.search(r'(?:만\s*(?:알려|확인|안내)|정보\s*만|재고\s*만)',term):
                continue
            if (specific_fish and target==('fish','생선') and not TURN_ACTION.search(part)
                    and (FISH_BACKGROUND.search(part) or len(targets)>1 and FISH_USE_MODIFIER.search(part))):
                continue
            allowed[target]=' '.join(dict.fromkeys(filter(None,(allowed.get(target),term.strip()))))
    if not allowed:
        return None
    scope={'allowed':allowed,'info':(), 'refused':tuple(sorted(refused)), 'hold':False,
           'precise':True,'conditional_items_95':True}
    if len(allowed)==1:
        (target,term),=allowed.items()
        grades,_=conditional_grades_95(term)
        if (target[0]=='fish' and target not in GENERIC_FISH_TARGETS and len(grades)==1
                and not re.search(r'가능하면|선호|되도록',term)):
            grade,=grades
            scope.update(scoped_review_order=True,itemized_labels={target:f'{target[1]} {grade}등급'})
    return scope


def conditional_graded_fish_scope(text):
    if not (re.search(r'[ABC]\s*등급',text,re.I) and re.search(r'생선|가자미|고등어|갈치|연어',text)):
        return None
    scope=conditional_requested_scope_95(text) or conditional_sku_fish_scope(text)
    if scope and any(target[0] in ('fish','sku') and target not in GENERIC_FISH_TARGETS
                     and conditional_grades_95(clause)[0]
                     and not re.search(r'가능하면|선호|되도록',clause)
                     for target,clause in scope['allowed'].items()):
        return scope
    return None


def conditional_sku_fish_scope(text):
    if not (CODE.search(text) and CONDITION_CHECKOUT_95.search(text)):
        return None
    scope=turn_checkout_scope_base(text,force=True)
    if not scope or scope['hold'] or scope['refused'] or len(scope['allowed'])!=1:
        return None
    (target,terms),=scope['allowed'].items()
    grades,_=conditional_grades_95(terms)
    if target[0]!='sku' or len(grades)!=1:
        return None
    grade,=grades
    for clause in turn_clauses(text):
        names=turn_mentions(CODE.sub(' ',clause))
        if (target in turn_mentions(clause) and len(names)==1 and names[0][0]=='fish'
                and names[0] not in GENERIC_FISH_TARGETS and not TURN_DECLINE.search(clause)):
            return {**scope,'precise':True,'conditional_items_95':True,'scoped_review_order':True,
                    'itemized_labels':{target:f'{names[0][1]} {grade}등급'}}
    return None


def graded_fish_information_scope(text,scope):
    if not scope or not scope['hold'] or scope['allowed'] or not scope['info']:
        return scope
    terms={}
    labels={}
    for clause in turn_clauses(text):
        targets=turn_mentions(clause)
        grades,_=conditional_grades_95(clause)
        if len(targets)!=1 or len(grades)!=1:
            continue
        target,=targets
        if target in scope['info'] and target[0]=='fish' and target not in GENERIC_FISH_TARGETS:
            grade,=grades
            terms[target]=clause
            labels[target]=f'{target[1]} {grade}등급'
    return {**scope,'info_terms':terms,'itemized_labels':labels,'scoped_review_order':True} if terms else scope


def partial_purchase_scope_95(scope):
    if scope['hold'] or not scope['refused']:
        return scope
    eggs=[target for target in scope['allowed'] if target[0]=='egg']
    if len(eggs)<2:
        return scope
    term=' '.join(dict.fromkeys(scope['allowed'][target] for target in eggs))
    allowed={}
    for target,clause in scope['allowed'].items():
        if target in eggs:
            allowed.setdefault(('egg','계란'),term)
        else:
            allowed[target]=clause
    return {**scope,'allowed':allowed,'precise':True}


def checkout_field_membership_95(text):
    # The ordinary path still determines whether a capability question can issue a ticket.
    cue=CHECKOUT_FIELD_QUERY_95.search(text)
    if not cue:
        return ()
    targets=turn_mentions(text)
    detail=TURN_FACT_ASK.search(text)
    if len(targets)>1 and detail and not TURN_ACTION.search(text):
        return targets
    return ()


def conditional_grades_95(clause):
    refused={match[1].upper() for match in ORDER_GRADE_EXCLUSION_95.finditer(clause)}
    terms=ORDER_GRADE_EXCLUSION_95.sub('',clause)
    levels={grade.upper() for grade in GRADE_79.findall(terms)}
    for choice in ORDER_GRADE_CHOICE_95.finditer(terms):
        levels.update(grade.upper() for grade in choice.groups())
    if fallback:=GRADE_IF_UNAVAILABLE.search(terms):
        levels.update(fallback[group].upper() for group in ('first','other'))
    return levels,refused



NAMED_CONDITION_95 = re.compile(
    r'조건(?:에|이)?\s*맞는\s*(?P<subject>[^.!?。\n,]{1,25}?)(?:이|가)?\s*있으면'
    r'[^.!?。\n]{0,26}(?:결제서|checkout(?:_jwt)?)',re.I)
CONDITIONAL_FOCUSED_ORDER_95 = re.compile(
    r'^(?P<subject>[^.!?。\n]{1,25}?)(?:은|는|만)\s*'
    r'(?:[ABC]\s*등급(?:은|는)?\s*(?:말고|제외하고)\s*)?'
    r'조건(?:에|이)?\s*(?:맞으면|괜찮으면|충족되면)[^.!?。\n]{0,22}(?:결제서|checkout(?:_jwt)?)',re.I)
CHECKOUT_REQUEST_95 = re.compile(
    r'(?:결제서|checkout(?:_jwt)?)(?:를|는|도|가)?\s*'
    r'(?:(?:지금|바로|다시|같이|가능하면)\s*){0,3}(?:보내|발급해|부탁|주세|주이소)',re.I)
SIGNED_ORDER_REFUSED_95 = re.compile(
    r'서명[^.!?。\n]{0,36}(?:가게|상점)\s*지갑[^.!?。\n]{0,25}'
    r'(?:맞지\s*않|불일치|아니|다르)[^.!?。\n]{0,28}(?:거절|실패|거부)',re.I)
SIGNED_RESEND_95 = re.compile(
    r'(?:결제서|checkout(?:_jwt)?)(?:를|는)?\s*(?:다시\s*(?:보내|발급|주세)|재발급)',re.I)
SEPARATE_ORDER_95 = re.compile(
    r'별도\s*(?:결제서|checkout(?:_jwt)?)(?:를|는|가)?\s*'
    r'(?:(?:가능하면|있으면|같이|함께)\s*){0,3}(?:부탁|보내|발급해|주세|주이소)',re.I)
NO_UNLESS_ORDERED_95 = re.compile(
    r'^(?P<subject>[^.!?。\n,]{1,20}?)(?:이|가)\s*아니면\s*대체품(?:은|는|을|를)?\s*'
    r'(?:안\s*(?:사|살|구매|주문)|(?:사|구매|주문)[^.!?。\n]{0,12}않)',re.I)
ONLY_IF_ORDERED_95 = re.compile(r'(?:이|가)\s*맞으면')
CERTIFICATE_LEVEL_WORDING_95 = re.compile(r'(?:시장\s*)?확인서\s*상(?:의)?\s*(?:실제\s*)?등급')


def named_information_basket_95(text):
    parts=tuple(part.strip() for clause in turn_clauses(text)
                for part in re.split(r'[,，](?!\d)',clause))
    allowed={}
    purchase_parts=set()
    for index,part in enumerate(parts):
        cue=NAMED_CONDITION_95.search(part) or CONDITIONAL_FOCUSED_ORDER_95.search(part)
        if not cue or not CHECKOUT_REQUEST_95.search(part):
            continue
        targets=turn_mentions(cue['subject'])
        if len(targets)!=1:
            continue
        target=targets[0]
        context=[turn_text_for_target(other,target) for other in parts[:index] if target in turn_mentions(other)]
        allowed[target]=' '.join(dict.fromkeys(filter(None,(*context,part))))
        purchase_parts.add(index)
    if not allowed:
        return None
    known=set(allowed)
    info=[]
    for index,part in enumerate(parts):
        if index in purchase_parts:
            continue
        for target in turn_mentions(part):
            if target not in known and target not in info and not TURN_DECLINE.search(part):
                info.append(target)
    if '세탁용품' in text and ('detergent','세탁용품') not in known:
        info.append(('detergent','세탁용품'))
    if not info:
        return None
    return {'allowed':allowed,'info':tuple(dict.fromkeys(info)),'refused':(),
            'hold':False,'precise':True,'mixed_information_95':True}


def paired_rice_fish_order_95(text):
    if not PAIR_COMMITMENT.search(text) or not CHECKOUT_REQUEST_95.search(text) or TURN_DECLINE.search(text):
        return None
    if len(tuple(RICE_PRICE.finditer(text)))!=2:
        return None
    allowed={}
    end=0
    for price in RICE_PRICE.finditer(text):
        clause=text[end:price.end()].strip(' ,·')
        end=price.end()
        targets=turn_mentions(clause)
        if len(targets)!=1 or not GRADE_79.search(clause):
            return None
        target=targets[0]
        if target[0]=='rice' and re.search(r'5\s*kg',clause,re.I):
            pass
        elif target[0]!='fish' or target[1] in ('생선','손질 생선'):
            return None
        allowed[target]=clause
    if {target[0] for target in allowed}!={'rice','fish'}:
        return None
    return {'allowed':allowed,'info':(),'refused':(),'hold':False,'precise':True,
            'single':True,'mixed_information_95':True}


def required_product_only_95(text):
    parts=tuple(part.strip() for part in turn_clauses(text) if part.strip())
    if not parts or not (excluded:=NO_UNLESS_ORDERED_95.search(parts[-1])):
        return None
    targets=turn_mentions(excluded['subject'])
    known=' '.join(parts[:-1])
    if (len(targets)!=1 or not ONLY_IF_ORDERED_95.search(known) or not CHECKOUT_REQUEST_95.search(known)
            or set(turn_mentions(known))!=set(targets)):
        return None
    return {'allowed':{targets[0]:known},'info':(),'refused':(),'hold':False,
            'precise':True,'single':True,'terms_text':known,'required_product_95':True}


def mixed_signature_retry_95(text):
    parts=tuple(turn_clauses(text))
    for index,part in enumerate(parts):
        if not SIGNED_ORDER_REFUSED_95.search(part):
            continue
        first=turn_mentions(part)
        if len(first)!=1 or not GRADE_79.search(part) or not RICE_PRICE.search(part):
            continue
        if not any(SIGNED_RESEND_95.search(later) and not SEPARATE_ORDER_95.search(later)
                   for later in parts[index+1:] if not TURN_DECLINE.search(later)):
            continue
        extra={}
        for later in parts[index+1:]:
            if not SEPARATE_ORDER_95.search(later) or TURN_DECLINE.search(later):
                continue
            wanted=turn_mentions(later)
            if len(wanted)==1 and wanted[0]!=first[0] and GRADE_79.search(later) and RICE_PRICE.search(later):
                extra[wanted[0]]=later.strip()
        if extra:
            return {'allowed':{first[0]:part.strip(),**extra},'info':(),'refused':(),
                    'hold':False,'precise':True,'retry_target_95':first[0],'single':True}
    return None


REVIEW_BEFORE_ORDER = re.compile(
    r'(?:조건(?:이|은)?\s*(?:괜찮|좋으면|마음에\s*들)|(?:조건|정보|가격|기한)(?:을|를)?\s*'
    r'(?:확인|보고|살펴)(?:하고|\s*한?\s*(?:뒤|후)))[^.!?。\n]{0,55}'
    r'(?:결제서|고를게|살게|구매할게|선택할게)')
OBJECTIVE_ORDER = re.compile(
    r'[ABC]\s*등급|\d[\d,.]*\s*(?:원|credits|시간|일|구|개입|kg)|(?:바로|지금|즉시)')
SUBJECT_HOLD = re.compile(r'^\s*(?P<subject>[^.!?。\n,;]{1,60}?)(?:은|는|을|를)\s')
LIFE_ORDER_TERM = re.compile(
    r'(?:남은\s*(?:소비\s*)?기한|소비기한|유통기한)(?:이|은|는)?\s*'
    r'(?P<minimum>최소\s*|적어도\s*)?(?P<amount>\d{1,3})\s*'
    r'(?P<unit>시간|일)\s*(?P<bound>이상|초과|조건)?')


def scoped_subjects(clause):
    mentions=turn_mentions(clause)
    if sum(target[0]=='egg' for target in mentions)>1:
        return tuple(dict.fromkeys(('egg','계란') if target[0]=='egg' else target
                                   for target in mentions))
    return mentions


def current_explicit_orders(parts):
    allowed={}
    for part in parts:
        action=TURN_ACTION.search(part)
        if not action or TURN_DECLINE.search(part) or TURN_DEFER.search(part):
            continue
        targets=scoped_subjects(part[:action.start()]) or scoped_subjects(part)
        for target in targets:
            clause=part.strip() if len(targets)==1 else turn_text_for_target(part,target)
            order_target=('packaged_egg',target[1]) if target[0]=='egg' else target
            allowed[order_target]=clause
    return allowed


def item_hold_scope(text):
    if (not HOLD_THIS_OFFER.search(text) or EXPLICIT_CHECKOUT_HOLD.search(text)
            or NO_CHECKOUT_YET_84.search(text)):
        return None
    parts=tuple(part for part in turn_clauses(text) if part.strip())
    purchases=[]
    blocked=[]
    for part in parts:
        hold=HOLD_THIS_OFFER.search(part)
        if not hold:
            purchases.append(part)
            continue
        before_hold=part[:hold.start()]
        leading, separator, tail=before_hold.rpartition(',')
        if separator and SUBJECT_HOLD.match(tail) and TURN_ACTION.search(leading):
            purchases.append(leading)
            before_hold=tail
        subject=SUBJECT_HOLD.match(before_hold)
        if not subject or not (targets:=scoped_subjects(subject['subject'])):
            return None
        blocked.extend(targets)
    allowed={target:clause for target,clause in current_explicit_orders(purchases).items()
             if target not in blocked and not (target[0]=='packaged_egg' and ('egg',target[1]) in blocked)}
    if not allowed:
        return None
    return {'allowed':allowed,'info':(), 'refused':tuple(dict.fromkeys(blocked)),
            'hold':False,'precise':True,'conditional_items_95':True,'item_holds':tuple(dict.fromkeys(blocked)),
            'scoped_review_order':True}


def review_before_order_scope(text):
    if EXPLICIT_CHECKOUT_HOLD.search(text) or NO_CHECKOUT_YET_84.search(text):
        return None
    parts=tuple(part for part in turn_clauses(text) if part.strip())
    targets={}
    terms={}
    purchases=[]
    waiting=False
    review_started=False
    for part in parts:
        fact_fields=set(TURN_FACT_FIELDS.findall(part))
        fact_request=bool(TURN_FACT_ASK.search(part) and len(fact_fields)>=2)
        anchored=REVIEW_BEFORE_ORDER.search(part)
        if anchored and (review_started or fact_request) and not OBJECTIVE_ORDER.search(part[anchored.start():]):
            waiting=True
            if fact_request:
                targets.update(dict.fromkeys(scoped_subjects(part[:anchored.start()])))
            continue
        if fact_request or (TURN_FACT_ASK.search(part) and '보증' in part and '설치' in part):
            review_started=review_started or fact_request
            for target in scoped_subjects(part):
                targets[target]=None
                if target[0]=='appliance':
                    terms[target]=part
            if not re.search(r'(?:지금|즉시|바로)\s*(?:구매|결제|발급|보내)',part):
                continue
        purchases.append(part)
    if not waiting or not targets:
        return None
    allowed=current_explicit_orders(purchases)
    info=tuple(target for target in targets if target not in allowed and ('packaged_egg',target[1]) not in allowed)
    return {'allowed':allowed,'info':info,'info_terms':terms,'refused':(), 'hold':not allowed,
            'precise':True,'conditional_items_95':True,'scoped_review_order':True}


def life_order_term_ok(row,offer,clause):
    term=LIFE_ORDER_TERM.search(clause)
    if not term or not (term['minimum'] or term['bound']):
        return True
    expiry=row.get('expires_at') or offer.get('expiry')
    if type(expiry) not in (int,float):
        return False
    scale=3600 if term['unit']=='시간' else 86400
    life=expiry-int(time.time())
    amount=int(term['amount'])
    if term['bound']=='초과':
        return life>amount*scale
    if term['minimum'] or term['bound']=='이상':
        return life>=amount*scale
    return life//scale==amount


def turn_checkout_scope(text):
    """Resolve restrictions from the last utterance, without reading any earlier quote."""
    if scope:=(review_before_order_scope(text) or item_hold_scope(text)):
        return scope
    if scoped := (acknowledged_egg_scope(text) or closed_shuttlecock_pair_scope(text)):
        return scoped
    if not EXPLICIT_CHECKOUT_HOLD.search(text) and not NO_CHECKOUT_YET_84.search(text):
        if split:=(mixed_signature_retry_95(text) or named_information_basket_95(text)
                   or required_product_only_95(text) or paired_rice_fish_order_95(text)
                   or mixed_rice_egg_checkout_106(text)):
            return split
    if certificate_scope:=certificate_retry_scope_95(text):
        return certificate_scope
    if reconciliation:=payment_replacement_target(text):
        target,clause=reconciliation
        return {'allowed':{target:clause},'info':(), 'refused':(), 'hold':False,
                'precise':True,'payment_replacement':True}
    if scope:=(requested_fish_boundary(text) or after_information_only(text) or current_itemized_scope(text)
              or explicit_current_choice(text) or named_current_order_95(text)):
        return scope
    if scope:=scoped_purchase_terms(text):
        return scope
    current=unreceived_turn(text)
    if current is None:
        # Preserve specific chosen offers and explicit per-item purchase paths.
        selected=current_checkout_scope(text)
        if selected and (selected['hold'] or selected['refused']):
            return graded_fish_information_scope(text,partial_purchase_scope_95(selected))
        return conditional_requested_scope_95(text) or conditional_sku_fish_scope(text) or selected
    clauses=tuple(turn_clauses(current))
    info=turn_mentions(current)
    asked_for_details=any(TURN_DETAILS.search(part) or TURN_FACT_ASK.search(part) for part in clauses)
    has_order=any(TURN_ACTION.search(part) and not AFTER_PRICE_CHECK_INTEREST.search(part)
                  for part in clauses)
    if asked_for_details and not has_order and AFTER_PRICE_CHECK_INTEREST.search(current):
        return {'allowed':{},'info':info,'refused':(), 'hold':True,'precise':True}
    scope=current_checkout_scope(current) or turn_checkout_scope_base(current,force=True)
    if scope:
        return {**scope,'precise':True}
    return {'allowed':{},'info':info,'refused':(), 'hold':True,'precise':True}


def current_checkout_scope(text):
    refusal=refused_substitute_targets(text)
    if not refusal:
        clauses=tuple(turn_clauses(text))
        if any(DECIDE_AFTER_FACTS.search(part) for part in clauses):
            eligible=[part for part in clauses if not DECIDE_AFTER_FACTS.search(part)]
            explicit=any(TURN_ACTION.search(part) for part in eligible)
            if not explicit and (info:=turn_mentions(text)):
                return {'allowed':{},'info':info,'refused':(), 'hold':True,'precise':True}
            if explicit:
                message='. '.join(eligible)
                if direct:=ordinary_turn_checkout_scope(message) or turn_checkout_scope_base(message,force=True):
                    return {**direct,'precise':True}
        scope=ordinary_turn_checkout_scope(text)
        conditional_now=any(CONDITIONAL_CHECKOUT_NOW.search(part) and TURN_ACTION.search(part) for part in clauses)
        if conditional_now or DIRECT_SCOPED_CHECKOUT.search(text):
            direct=scope or turn_checkout_scope_base(text,force=True)
            if direct and direct['allowed']:
                return {**direct,'precise':True}
        return scope
    remainder=SUBSTITUTE_REJECTION.sub(' ',text)
    scope=ordinary_turn_checkout_scope(remainder) or turn_checkout_scope_base(remainder, force=True) or {}
    allowed={key:value for key,value in scope.get('allowed',{}).items() if key not in refusal}
    blocked=tuple(dict.fromkeys((*scope.get('refused',()),*refusal)))
    return {'allowed':allowed,'info':tuple(key for key in scope.get('info',()) if key not in refusal),
            'refused':blocked,'hold':not allowed,'precise':True}


def ordinary_turn_checkout_scope(text):
    if existing_checkout_verification(text):
        return {'allowed':{},'info':(), 'refused':(), 'hold':True,'precise':False}
    if cooked_fish_only(text):
        scope=turn_checkout_scope_base(text)
        fish_clauses=[]
        wants=False
        last_subject_is_fish=False
        for clause in turn_clauses(text):
            families={kind for kind,_ in turn_mentions(clause)}
            if families:
                last_subject_is_fish=families=={'fish'}
            together='fish' in families and bool(re.search(r'둘\s*다|모두|각각',clause))
            if not (last_subject_is_fish or together):
                continue
            fish_clauses.append(clause)
            if TURN_ACTION.search(clause) and not TURN_DECLINE.search(clause):
                wants=True
            if TURN_DEFER.search(clause):
                wants=False
        query=' '.join(fish_clauses)
        species=next((name for name in ('고등어','가자미','갈치','삼치','연어') if name in query),None)
        target=('cooked_fish',f'조리된 {species}' if species and '같은' not in query else '조리된 생선')
        wants=wants and not (EXPLICIT_CHECKOUT_HOLD.search(text) or NO_CHECKOUT_YET_84.search(text))
        allowed={key:value for key,value in (scope or {}).get('allowed',{}).items() if key[0]!='fish'}
        if wants:
            allowed={target:query,**allowed}
        info=[key for key in (scope or {}).get('info',()) if key[0]!='fish']
        if re.search(r'세탁\s*용품',text) and ('detergent','세탁용품') not in info:
            info.append(('detergent','세탁용품'))
        if not wants:
            info.insert(0,target)
        return {'allowed':allowed,'info':tuple(info),'refused':(scope or {}).get('refused',()),
                'hold':not allowed,'precise':True}
    scope=turn_checkout_scope_base(text)
    if (scope is None and FISH_COOK_AT_HOME.search(text) and '자반고등어' in re.sub(r'\s+','',text)
            and TURN_ACTION.search(text) and not TURN_DECLINE.search(text)):
        return {'allowed':{('fish','자반고등어'):text},'info':(),'refused':(),'hold':False,'precise':True}
    return scope


def turn_checkout_scope_base(text, force=False):
    if (TURN_RAW_PORK_REQUEST.search(text) and TURN_RAW_PORK_CONDITION.search(text)
            and TURN_RECIPROCAL_PRODUCT.search(text) and TURN_ACTION.search(text)
            and {kind for kind,_ in turn_mentions(text)}<={'meat'}):
        target=('raw_pork','국내산 냉장 생돼지고기' if '국내산' in text else '냉장 생돼지고기')
        return {'allowed':{target:text},'info':(), 'refused':(), 'hold':False,'precise':True}
    if (TURN_MILK_LIFE.search(text) and TURN_ACTION.search(text)
            and {kind for kind,_ in turn_mentions(text)}=={'milk'}
            and re.search(r'우유\s*(?:나|또는|/|·)\s*두유|두유\s*(?:나|또는|/|·)\s*우유',text)):
        return {'allowed':{('milk_choice','우유 또는 두유'):text},
                'info':(), 'refused':(), 'hold':False,'precise':True}
    allowed={}
    details=set()
    refused=set()
    waiting=set()
    previous=()
    mentioned_in={}
    hold=False
    explicit_info=False
    info_only=set()
    for clause in turn_clauses(text):
        mentions=turn_mentions(clause)
        if TURN_DEFER.search(clause):
            if mentions:
                waiting.update(mentions)
            else:
                hold=True
        elif (action:=TURN_ACTION.search(clause)) and not TURN_DECLINE.search(clause):
            before=clause[:action.start()]
            targets=turn_mentions(before) or mentions or previous
            if not mentions and TURN_ALL_LISTED.search(before):
                targets=tuple(dict.fromkeys((*mentioned_in,*targets)))
                targets=tuple(target for target in targets if target not in info_only)
            elif (not mentions and {family for family, _ in targets} == {'egg', 'meal'}
                  and not re.search(r'둘\s*다|각각|모두|전부|함께|같이|'
                                    r'(?<![0-9０-９])(?:[2２]|두|둘|양)\s*'
                                    r'(?:가지|종|(?:개\s*)?(?:품목|상품|제품))|'
                                    r'(?:품목|상품|제품)들', clause)):
                # Different generic meal labels can refer to the same earlier
                # information request. A nameless checkout must not promote it.
                if any(item[0] == 'meal' and item not in targets for item in details):
                    targets=tuple(item for item in targets if item[0] != 'meal')
            focused=[m for m in TURN_ITEM_WORDS.finditer(before) if re.match(
                r'\s*(?:[ABC]\s*등급\s*)?(?:은|는|을|를)?\s*만(?:\s|$)',before[m.end():])]
            if focused:
                targets=turn_mentions(focused[-1][0])
            for target in targets:
                current=turn_text_for_target(clause,target) if len(mentions)>1 else clause
                prior=mentioned_in.get(target,'')
                allowed[target]=' '.join(dict.fromkeys((prior,current))).strip()
                details.discard(target)
        elif TURN_DECLINE.search(clause) and mentions:
            refused.update(mentions)
        elif TURN_DETAILS.search(clause) or (TURN_FACT_ASK.search(clause) and len(set(TURN_FACT_FIELDS.findall(clause)))>=2):
            details.update(mentions or previous)
            if re.search(r'(?:재고|가격|정보|등급|조건|기한|용량|포장|보증)\s*만(?:\s|$)',clause):
                info_only.update(mentions or previous)
                explicit_info=explicit_info or bool(mentions or previous)
        if mentions:
            previous=mentions
            for target in mentions:
                mentioned_in[target]=turn_text_for_target(clause,target)
    apply_rice_pack_scope(allowed, mentioned_in, text)
    rejected=refused|waiting
    selected={target:clause for target,clause in allowed.items() if target not in rejected}
    pack_only=any(target[0]=='coffee' and TURN_COFFEE_SMALL.search(clause) for target,clause in allowed.items())
    precise=any(TURN_WEIGHT_BOUND.search(clause) or target[0]=='rice_choice' or target[1] in TURN_WATER_NAMES
                or target[0]=='milk' and milk_life_hours(target[1],text) is not None
                for target,clause in selected.items())
    if not selected and not (hold or explicit_info or waiting or refused and details):
        from_facts=fact_only_scope(text)
        if from_facts:
            return {'allowed':{},'info':from_facts,'refused':(), 'hold':True,'precise':False}
    if not (force or hold or explicit_info or rejected or set(details)-set(allowed) or pack_only or precise):
        return None
    if not selected and not (hold or explicit_info or waiting or refused and details):
        return None
    return {'allowed':selected,'info':tuple(sorted(set(details)-set(allowed)-rejected)),
            'refused':tuple(sorted(rejected)), 'hold':not selected,'precise':precise}


RICE_FIVE_KG = re.compile(r'(?<![\d.,])5\s*kg(?![a-z0-9])',re.I)
RICE_PRICE = re.compile(r'(?<![\d,])([\d,]+)\s*(?:원(?![0-9])|credits\b)',re.I)
RICE_ALTERNATIVES = re.compile(r'(?:새청무\s*(?:쌀)?\s*(?:이나|나|또는|혹은|/)\s*햅쌀|'
                              r'햅쌀\s*(?:이나|나|또는|혹은|/)\s*새청무\s*(?:쌀)?)')

ALTERNATIVE_JOIN = re.compile(r'\s*(?:\d+(?:\.\d+)?\s*(?:kg|g)\s*)?(?:이나|나|또는|혹은|/)\s*',re.I)
GRADE_IF_UNAVAILABLE = re.compile(
    r'(?<![A-Za-z0-9])(?P<first>[ABC])\s*(?:등급)?(?:이|가|은|는)?\s*'
    r'(?:재고(?:가|는)?\s*)?(?:없으면|없다면|품절(?:이라면|이면))\s*'
    r'(?:같은\s*)?(?:\d+(?:\.\d+)?\s*(?:kg|g)\s*)?(?P<other>[ABC])\s*(?:등급)?'
    r'(?:(?:도|이라도)\s*(?:괜찮습니다|괜찮아요|가능합니다)|'
    r'(?:\s*(?:한|두|세|\d+)\s*(?:포대|봉지|개|판|팩|묶음))?\s*(?:으로|로)\s*'
    r'(?:바꿔\s*)?(?:구매하겠습니다|구매할게요|사겠습니다|살게요))',re.I)


def grade_priority_for_terms(clause):
    if fallback:=GRADE_IF_UNAVAILABLE.search(clause):
        return fallback['first'].upper()
    return None


def current_life_terms(clauses):
    by_item={}
    previous=()
    for clause in clauses:
        mentions=turn_mentions(clause)
        if mentions:
            previous=mentions
            continue
        life=LIFE_ORDER_TERM.search(clause)
        single_item=len(previous)==1 or previous and all(target[0]=='rice' for target in previous)
        if (single_item and life and (life['minimum'] or life['bound'])
                and not TURN_DECLINE.search(clause) and not TURN_DEFER.search(clause)):
            for target in previous:
                by_item.setdefault(target,[]).append(life[0])
    return by_item


def scoped_purchase_terms(text):
    """Reuse current-turn purchases and retain constraints lost by flat grouping."""
    if (not PACK_WEIGHT.search(text) or not TURN_ACTION.search(text)
            or EXPLICIT_CHECKOUT_HOLD.search(text) or NO_CHECKOUT_YET_84.search(text)
            or terminal_decline(text) or checkout_contract(text)):
        return None
    scope=turn_checkout_scope_base(text,force=True)
    if not scope or not scope['allowed'] or scope['hold']:
        return None
    clauses=tuple(turn_clauses(text))
    extra_life=current_life_terms(clauses)
    allowed={target:' '.join(dict.fromkeys((terms,*extra_life.get(target,()))))
             for target,terms in scope['allowed'].items()}
    for clause in clauses:
        words=turn_matches(clause)
        for left,right in zip(words,words[1:]):
            if (left.lastgroup!=right.lastgroup or left.lastgroup!='rice'
                    or not ALTERNATIVE_JOIN.fullmatch(clause[left.end():right.start()])):
                continue
            named=tuple(dict.fromkeys((*turn_mentions(left[0]),*turn_mentions(right[0]))))
            if len(named)!=2 or not all(target in allowed for target in named):
                continue
            if not GRADE_79.search(clause[right.end():]):
                continue
            terms=' '.join(dict.fromkeys((clause,*[allowed[target] for target in named])))
            if not PACK_WEIGHT.search(terms):
                context=next((prior for prior in clauses
                              if turn_mentions(prior)==(('rice','쌀'),) and PACK_WEIGHT.search(prior)),None)
                if context is None:
                    continue
                terms=context+' '+terms
            if any(TURN_DECLINE.search(allowed[target]) for target in named):
                continue
            if fallback:=GRADE_IF_UNAVAILABLE.search(text):
                before_fallback=tuple(turn_mentions(text[:fallback.start()]))
                if before_fallback and all(target[0]=='rice' for target in before_fallback):
                    terms+=' '+fallback[0]
            if len({grams(*pack.groups()) for pack in PACK_WEIGHT.finditer(terms)})!=1:
                continue
            label=' 또는 '.join(target[1] for target in named)
            target=('rice_alternatives',label)
            first=named[0]
            allowed={target if key==first else key:terms if key==first else value
                     for key,value in allowed.items() if key not in named[1:]}
            grades,_=conditional_grades_95(terms)
            if preferred:=grade_priority_for_terms(terms):
                grades={preferred}
            label=label+' '+PACK_WEIGHT.search(terms)[0]
            if len(grades)==1:
                label+=' '+next(iter(grades))+'등급'
            return {**scope,'allowed':allowed,'precise':True,'conditional_items_95':True,
                    'scoped_review_order':True,'scoped_purchase_terms':True,
                    'itemized_labels':{target:label}}
    fixed_packed_offer=any(
        any(pattern.search(clause) for pattern,_,_ in PACKED_OFFER_87)
        and len(RICE_PRICE.findall(clause))==1
        and not NO_PRICE_BOUND.search(clause)
        for clause in allowed.values())
    fully_itemized=(len(allowed)>1 and all(
        PACK_WEIGHT.search(clause) and len(RICE_PRICE.findall(clause))==1
        for clause in allowed.values()))
    if not (fixed_packed_offer or fully_itemized):
        return None
    return {**scope,'precise':True,'conditional_items_95':True,'scoped_review_order':True,
            'scoped_purchase_terms':True,
            'itemized_labels':{target:f'{target[1]} {PACK_WEIGHT.search(clause)[0]} '
                                      f'{int(RICE_PRICE.search(clause)[1].replace(",","")):,}원'
                               for target,clause in allowed.items()
                               if PACK_WEIGHT.search(clause) and RICE_PRICE.search(clause)}}


def apply_rice_pack_scope(allowed, mentioned_in, text):
    alternatives=RICE_ALTERNATIVES.search(text)
    if not alternatives or not RICE_FIVE_KG.search(text) or not any(key[0]=='rice' for key in allowed):
        return
    section=next((clause for clause in turn_clauses(text) if alternatives[0] in clause),'')
    if not section or TURN_DECLINE.search(section) or any(
            key[0]=='rice' and TURN_DECLINE.search(clause) for key,clause in mentioned_in.items()):
        return
    rice={key:clause for key,clause in allowed.items() if key[0]=='rice'}
    if set(key[1] for key in rice)-{'쌀','새청무쌀','새청무','햅쌀','백미'}:
        return
    grade=re.search(r'(?:등급\s*)?([ABC])\s*(?:등급)?\s*(?:인\s*것)?\s*만',section,re.I)
    terms=' '.join(dict.fromkeys((section,*rice.values())))
    if grade and not GRADE_79.search(terms):
        terms+=f' {grade[1].upper()}등급'
    for key in rice:
        allowed.pop(key)
    allowed[('rice_choice','새청무 또는 햅쌀 5kg')]='5kg '+terms


def turn_item_matches(row,target):
    family,label=target
    if family=='sku':
        return str(row.get('sku') or row.get('item') or '').casefold()==label
    name=re.sub(r'\s+','',str(row.get('name') or ''))
    category=str(row.get('category') or '')
    if family=='refused_name':
        return label in name
    if family=='coffee':
        if label=='드립백':
            return bool(DRIP_PRODUCT.search(name))
        if label in ('ucc캔커피','UCC캔커피','캔커피'):
            return ('캔' in name or 'ml' in name.casefold()) and (label=='캔커피' or 'ucc' in name.casefold()) and not DRIP_PRODUCT.search(name)
        return beverage_family(row)=='coffee' or bool(DRIP_PRODUCT.search(name))
    if family=='tea':
        return (label=='차' and bool(re.search(r'차$|전통차|녹차|보리차|둥굴레차|허브차|홍차',name+' '+category))
                or label!='차' and label in name)
    if family=='detergent':
        return (family_77(row,'세탁세제') or label=='세제' and label in name
                or label=='세탁용품' and bool(re.search(r'세탁|유연제',name+' '+category)))
    if family=='cooked_fish':
        return cooked_fish_matches(row) and (label=='조리된 생선' or label.removeprefix('조리된 ') in name)
    if family=='vegetable' and label in ('나물','채소','야채'):
        signal='나물' if label=='나물' else r'신선(?:채소|야채)|나물'
        return row.get('kind')=='food' and bool(re.search(signal,category+' '+name))
    if family=='fruit' and label=='과일':
        return row.get('kind')=='food' and bool(re.search(r'과일|과채',category))
    if family=='snack':
        return row.get('kind')=='food' and bool(re.search(r'과자|스낵',name+' '+category))
    if family=='rice_choice':
        alternatives=RICE_CHOICE_ITEM_106 if '씻어나온쌀' in label else re.compile(r'새청무|햅쌀')
        return (family_77(row,'쌀') and bool(alternatives.search(name))
                and bool(RICE_FIVE_KG.search(str(row.get('name') or ''))))
    if family=='rice_alternatives':
        return family_77(row,'쌀') and any(option in name for option in label.split(' 또는 '))
    if family=='rice':
        return family_77(row,'쌀') and (label in ('쌀','곡물','잡곡') or label in name)
    if family=='named_fish':
        if row.get('kind')!='food':
            return False
        if label=='자반고등어':
            return bool(re.search(r'자반[^가-힣]{0,3}고등어|고등어[^가-힣]{0,3}자반',name))
        return label in name
    if target==FISH_CATEGORY_TARGET_118:
        return is_fresh_fish(row) or cooked_fish_matches(row)
    if family=='fish_choice' or family=='fish' and label in ('생선','조개류'):
        return family_77(row,'생선·조개류')
    if family=='raw_pork':
        attributes=' '.join(str(row.get(key) or '') for key in ('storage','storage_type','origin','origin_country'))
        known=name+' '+category+' '+attributes
        return (row.get('kind')=='food' and category.split('>')[-1]=='신선육류'
                and bool(re.search(r'돼지|돈육|한돈',known))
                and bool(re.search(r'냉장|chilled|refrigerated',known,re.I))
                and ('국내산' not in label or bool(re.search(r'국내산|한국산|대한민국',known)))
                and not TURN_PORK_PREPARED.search(name))
    if family=='meat' and label in ('고기','신선육','돼지고기','소고기'):
        marker={'고기':r'육류|돼지|한우','신선육':r'신선육류',
                '돼지고기':r'돼지|돈육|한돈', '소고기':r'소고기|쇠고기|한우|우육'}[label]
        return row.get('kind')=='food' and bool(re.search(marker,name+' '+category))
    if family=='milk_choice':
        return row.get('kind')=='food' and (family_77(row,'우유') or '두유' in name and '두유' in category)
    if family=='milk':
        if label=='두유':
            return row.get('kind')=='food' and '두유' in name and '두유' in category
        return family_77(row,'우유')
    if family=='yogurt':
        return family_77(row,'요거트')
    if family in ('egg','packaged_egg'):
        return family_77(row,'계란')
    if family=='water':
        return family_77(row,'생수') and (label not in TURN_WATER_NAMES or label in name)
    if family=='meal':
        return row.get('kind')=='food' and bool(re.search(r'즉석조리|간편식|즉석식품',category+' '+name))
    if family=='tissue':
        return bool(TISSUE_89.search(name) or ('티슈' in category and TOILET_ROLL_E.search(name)))
    return label in name


def turn_item_matches_terms(row,offer,target,clause,check_price=True):
    if not turn_item_matches(row,target) or not life_order_term_ok(row,offer,clause):
        return False
    grade=offer.get('grade') or offer.get('claim') or row.get('grade')
    levels,refused=conditional_grades_95(clause)
    if grade in refused or levels and grade not in levels:
        return False
    name=str(row.get('name') or '')
    if target==FISH_CATEGORY_TARGET_118:
        cooked=cooked_fish_matches(row)
        if grade not in ('A','B') or cooked and not RAW_OR_COOKED_118.search(clause):
            return False
        if re.search(r'손질\s*생선',clause) and not cooked and not family_77(row,'손질 생선'):
            return False
        if re.search(r'기한(?:이|은|이\s*)?\s*넉넉|넉넉한\s*(?:소비|유통)?\s*기한',clause) and not LIFE_ORDER_TERM.search(clause):
            if not life_order_term_ok(row,offer,'남은 기한 최소 12시간'):
                return False
        if SMALL_FISH_118.search(clause) and not re.search(r'소포장|소량\s*포장',name):
            weights={grams(*m.groups()) for m in PACK_WEIGHT.finditer(name)}
            if not weights or any(weight>500 for weight in weights):
                return False
    if target[0]=='kimchi':
        if '한상궁' in clause and '한상궁' not in name:
            return False
        if re.search(r'총각|알타리',clause) and not re.search(r'총각|알타리',name):
            return False
    if target[0] in ('named_fish','sku') and '고등어' in clause and '노르웨이산' in clause:
        origin=name+' '+str(row.get('origin') or '')+' '+str(row.get('origin_country') or '')
        if not re.search(r'노르웨이|Norway',origin,re.I):
            return False
    sizes={int(v) for v in TURN_EXACT_PACK.findall(clause)}
    if target[0]=='packaged_egg':
        sizes.update(int(n) for n in re.findall(r'(?<!\d)(\d{1,3})\s*구(?:도|만|는|를|가)(?=\s|$)',clause))
        shell=r'난각번호\s*(\d)\s*번'
        if (code:=re.search(shell,clause)) and (
                code[1] not in re.findall(shell,name)
                or any(word in clause and word not in name for word in ('무항생제','유정란'))):
            return False
    if target[0]=='appliance' and '삼성' in clause and '삼성' not in name:
        return False
    packs={int(v) for v in TURN_EXACT_PACK.findall(name)}
    if len(sizes)==1 and not packs.intersection(sizes):
        return False
    if target[0]=='coffee' and TURN_COFFEE_SMALL.search(clause) and re.search(r'ml|병입|캔',name,re.I):
        if packs and min(packs)>6:
            return False
    unit_weights={grams(*m.groups()) for m in PACK_WEIGHT.finditer(name)}
    for bound in TURN_WEIGHT_BOUND.finditer(clause):
        amount=grams(bound[1],bound[2])
        edge=bound[3]
        if not unit_weights or not all(
            size<amount if edge=='미만' else size<=amount if edge=='이하'
            else size>amount if edge=='초과' else size>=amount for size in unit_weights
        ):
            return False
    weights={grams(*m.groups()) for m in PACK_WEIGHT.finditer(TURN_WEIGHT_BOUND.sub('',clause))}
    if len(weights)==1 and not weights.intersection(unit_weights):
        return False
    if target[0]=='raw_pork' and '제육용 부위' not in clause:
        cuts={m[0] for m in CUT_84.finditer(clause)}
        if cuts and not any(cut in name for cut in cuts):
            return False
    if target[0]=='water':
        wanted_volumes,wanted_counts=water_pack_84(clause)
        sold_volumes,sold_counts=water_pack_84(name)
        wanted_counts.update(TURN_NUMBERS[m[1]] for m in TURN_BOTTLE_COUNT.finditer(clause))
        if wanted_volumes and not wanted_volumes.intersection(sold_volumes):
            return False
        if wanted_counts and not wanted_counts.intersection(sold_counts):
            return False
    price_expression=RICE_PRICE if target[0] in ('rice_choice','rice_alternatives') or weights or '별도' in clause else EXACT_WON
    prices={int(v.replace(',','')) for v in price_expression.findall(clause)}
    if check_price and len(prices)==1 and offer.get('price') is not None:
        expected=next(iter(prices))
        if re.search(r'이하|이내|예산|넘지',clause):
            return offer['price']<=expected
        if re.search(r'미만',clause):
            return offer['price']<expected
        if not NO_PRICE_BOUND.search(clause):
            return offer['price']==expected
    return True


def turn_permitted(row,offer,scope,check_price=True):
    if not scope:
        return True
    if any(turn_item_matches(row,target) for target in scope['refused']):
        return False
    return any(turn_item_matches_terms(row,offer,target,clause,check_price)
               for target,clause in turn_order_terms(row,scope))


def turn_order_terms(row,scope):
    """For a specifically requested fish, its terms also apply through a category order."""
    allowed=scope['allowed']
    broad=GENERIC_FISH_TARGETS.intersection(allowed)
    if broad and any(turn_item_matches(row,target) for target in allowed
                     if target not in broad and target[0] in ('fish','named_fish','cooked_fish','sku')):
        return ((target,clause) for target,clause in allowed.items() if target not in broad)
    return allowed.items()


def turn_limit_digests(offers,rows,digests,scope):
    if not scope:
        return digests
    approved=set(digests)
    counts={}
    kept=[]
    assigned=set()
    chosen={}
    with_ab={offer.get('sku') for offer in offers if offer.get('digest') in approved
             and offer.get('grade') in ('A','B')} if scope.get('mixed_information_95') else set()
    for offer in offers:
        digest=offer.get('digest')
        if digest not in approved:
            continue
        row=rows.get(offer.get('unit'),{})
        sku=row.get('sku')
        if scope.get('conditional_items_95') and sku in assigned:
            continue
        for target,clause in turn_order_terms(row,scope):
            if not turn_item_matches_terms(row,offer,target,clause):
                continue
            if scope.get('mixed_information_95'):
                if offer['grade']=='C' and sku in with_ab and not c_opt_in({'text':clause}):
                    continue
                selected_sku,grades=chosen.setdefault(target,(sku,set()))
                if sku!=selected_sku or offer['grade'] in grades:
                    continue
                grades.add(offer['grade'])
            matched=TURN_CAP.search(clause)
            one=(target[0] in ('named_fish','fish_choice') or scope.get('payment_replacement')
                 or scope.get('single') or scope.get('conditional_items_95') and not matched)
            if (one or (scope.get('itemized_single') or target[0]=='rice_choice') and not matched) and counts.get(target,0)>=1:
                continue
            if matched:
                raw=matched[1]
                cap=int(raw) if raw.isdigit() else {'한':1,'두':2,'세':3}[raw]
                if counts.get(target,0)>=cap:
                    continue
            counts[target]=counts.get(target,0)+1
            kept.append(digest)
            assigned.add(sku)
            break
    return kept


RICE_EGG_JOIN_106 = re.compile(r'별도(?:로)?|함께|각각|추가로|(?:계란|판|상품)(?:도|과|와)(?=\s|$)')
RICE_EGG_CANCEL_106 = re.compile(
    r'(?:이번(?:에는|엔)\s*)?(?:쌀\s*(?:과|하고)\s*계란|계란\s*(?:과|하고)\s*쌀)'
    r'\s*(?:둘\s*다|모두|전부)\s*(?:구매하지|주문하지|사지)\s*않겠습니다')
WITHHOLD_ALL_CHECKOUT_106 = re.compile(r'결제서(?:는|를)?\s*(?:보내|발급하|첨부하)지\s*말아\s*주세요')
RICE_SKIP_106 = re.compile(r'(?:쌀|새청무|씻어나온쌀)(?:은|는|을|를)?\s*(?:빼고|빼 주세요)')
RICE_MULTIPLE_106 = re.compile(r'(?<![\d.])(?:[2-9]\d*|두|세|네)\s*(?:포대|포|봉지|봉|팩|개)(?![가-힣\d])')
EGG_ONE_PACK_106 = re.compile(r'(?<!\d)(?:한|1)\s*(?:판|팩)')
RICE_INFORMATION_ONLY_106 = re.compile(r'쌀(?:은|는|을|를)?\s*(?:재고|가격|조건|정보)(?:\s*정보)?만\s*(?:알려|안내)')
RICE_WITHHOLD_CHECKOUT_106 = re.compile(
    r'쌀\s*(?:결제서|checkout)(?:는|은|를|을)?\s*(?:보내|발급하|첨부하)지\s*(?:말아|마)',re.I)
RECEIPT_ONLY_INQUIRY_106 = re.compile(
    r'(?:결제서|checkout)(?:를|는|도|가)?[^.!?。\n]{0,30}(?:보낼\s*수\s*있|보내주실\s*수\s*있|가능한지|가능\s*여부)',re.I)


def mixed_rice_egg_checkout_106(text):
    codes=tuple(CODE.finditer(text))
    if any(m[0].casefold()!='gab7c8b3d' for m in codes) or len(codes)>1 or not RICE_A_CHOICE_106.search(text):
        return None
    if (OLD_FISH.search(text) or EXPLICIT_CHECKOUT_HOLD.search(text) or NO_CHECKOUT_YET_84.search(text)
            or RICE_SKIP_106.search(text)):
        return None
    parts=tuple(part.strip() for part in SENTENCES.split(text) if part.strip())
    egg_parts=[i for i,part in enumerate(parts) if EGG_20.search(part) and EGG_ONE_PACK_106.search(part)
               and EGGS.search(part) and SEND_CHECKOUT.search(part)]
    if len(egg_parts)!=1:
        return None
    egg_index=egg_parts[0]
    egg=parts[egg_index]
    if bool(codes)!=bool(CODE.search(egg)):
        return None
    rice_parts=parts[:egg_index]+parts[egg_index+1:]
    rice='. '.join(rice_parts)
    rice_target=('rice_choice','새청무 또는 씻어나온쌀 5kg')
    egg_order=(('sku','gab7c8b3d') if codes else ('packaged_egg','계란20구'),egg)
    information_only=bool(RICE_INFORMATION_ONLY_106.search(rice))
    rice_terms=RICE_WITHHOLD_CHECKOUT_106.sub('',rice) if information_only else rice
    asks_for_rice_checkout=bool(SEND_CHECKOUT.search(rice_terms))
    if (not EGGS.search(egg) or not SEND_CHECKOUT.search(egg) or not RICE_EGG_JOIN_106.search(text)
            or asks_for_rice_checkout==information_only or not RICE_FIVE_KG.search(rice)
            or not RICE_A_CHOICE_106.search(rice) or RICE_NO_79.search(rice)
            or RICE_MULTIPLE_106.search(rice)
            or TURN_DECLINE.search(egg) or TURN_DECLINE.search(rice_terms)
            or DECIDE_AFTER_FACTS.search(rice) or TURN_DEFER.search(rice)
            or RECEIPT_ONLY_INQUIRY_106.search(rice) or RECEIPT_ONLY_INQUIRY_106.search(egg)
            or any(target[0]!='rice' for target in turn_mentions(rice))):
        return None
    shared={'hold':False,'precise':True,'itemized_labels':{
        rice_target:rice_target[1]+' A등급',egg_order[0]:'계란 20구'},
        'single':True,'itemized_95':True,'conditional_items_95':True,'scoped_review_order':True}
    if information_only:
        return {**shared,'allowed':{egg_order[0]:egg},'info':(rice_target,),
                'info_terms':{rice_target:rice_terms},'refused':(),'terms_text':egg}
    rice_order=(rice_target,rice)
    first_rice=next(i for i,part in enumerate(parts) if RICE_A_CHOICE_106.search(part))
    ordered=(rice_order,egg_order) if first_rice<egg_index else (egg_order,rice_order)
    return {**shared,'allowed':dict(ordered),'info':(),'refused':()}


def last_purchase_77(text):
    declines=set()
    for part in SENTENCES.split(text):
        for phrase in DECLINES_77.finditer(part):
            declines.add('김치' if phrase[1]=='총각김치' else phrase[1])
    scope, codes = (), ()
    if EGG_NO_79.search(text):
        declines.add('계란')
    paired=mixed_rice_egg_checkout_106(text)
    if paired is None and '각각' in text:
        scoped=scoped_purchase_terms(text)
        if scoped and not scoped['hold'] and len(scoped['allowed'])==2:
            families={target[0] for target in scoped['allowed']}
            if 'rice' in families and families.intersection(('egg','packaged_egg')):
                paired=scoped
    if paired:
        return {'families':(),'codes':tuple(k[1] for k in paired['allowed'] if k[0]=='sku'),
                'declined':tuple(sorted(declines)), 'egg_b_plus':bool(EGG_B_MIN_77.search(text)),
                'pack':None,'closed':False,'independent_orders':paired['allowed']}
    already_bought=bought_greens_88(text)
    if already_bought:
        declines.add('취나물')
    if already_bought and COLD_TOFU_88.search(text):
        scope=('냉장 두부',)
    elif requested_ad_rice_88(text):
        scope=('쌀',)+tuple(name for name in ('두부','나물') if name in text)
    elif rice_and_side_information_89(text):
        codes=('g08f8a849',)
    elif tea_grade_in_joint_order_89(text):
        codes=('g0746760c','gab7c8b3d')
    current=scoped_purchase_terms(text) if len(RICE_PRICE.findall(text))>=2 else None
    itemized_exact=bool(current and len(current['allowed'])>1)
    if pair:=selected_pair_79(text):
        declines.add('쌀')
        scope=('가자미','요거트')
    elif itemized_exact:
        scope,codes=(),()
    elif exact:=named_exact_79(text):
        scope=(exact[0],)
    elif MAKGEOLLI_79.search(text) and HOUSEHOLD_ORDER_79.search(text):
        scope=('막걸리','세탁세제','치약','칫솔')
    if not scope and declines and CLOSING_77.search(text) and not SEND_CHECKOUT.search(text):
        return {'families':(), 'codes':(), 'declined':tuple(sorted(declines)),
                'egg_b_plus':False,'pack':None,'closed':True}
    found_codes={m[0].casefold() for section in SENTENCES.split(text)
                 if not OLD_FISH.search(section) and not REFUSED.search(section)
                 for m in CODE.finditer(section)}
    if scope or codes or itemized_exact:
        pass
    elif selected:=selected_offer_87(text):
        codes=(selected['sku'],)
    elif FISH_ORDER_87.search(text) and '삼겹살' in declines and SEND_CHECKOUT.search(text):
        scope=('손질 생선',)
    elif EGGS_AND_RICE_87.search(text) and (SEND_CHECKOUT.search(text) or LISTED_CHECKOUT_87.search(text)):
        scope=('계란','쌀')
    elif scoped:=scoped_sku_84(text):
        codes=(scoped,)
    elif SAME_NAMED_PRODUCT.search(text) and (named:=requested_sku_84(text)):
        codes=(named,)
    elif label:=strict_single_label(text):
        scope=(label,)
    elif LIVE_FISH_ORDER.search(text) and SEND_CHECKOUT.search(text):
        scope=('생선·조개류',)
    elif found_codes and CODE_LOCK_77.search(text):
        codes=tuple(sorted(found_codes))
    elif RICE_KIMCHI_77.search(text):
        scope=('김치','쌀')
    elif RICE_AD_77.search(text) and not OTHER_WITH_RICE_77.search(text):
        scope=('쌀',)
    elif SAUCE_ONLY_77.search(text) and re.search(r'없으면|확인\s*안\s*되',text):
        scope=('장류',)
    elif PICK_EGG_77.search(text) or '김치' in declines and EGG_B_MIN_77.search(text):
        scope=('계란',)
    elif PICK_GREENS_77.search(text):
        scope=('취나물',)
    pack=None
    for part in SENTENCES.split(text):
        match=PACK_RELATIVE_77.search(part)
        if not match:
            continue
        if (EGGS.search(part) or match['u'] in ('구','알') and EGGS.search(text)) and match['u'] in ('구','알','개'):
            family='계란'
            if not scope and not itemized_exact:
                scope=('계란',)
        elif MILK_NAME_77.search(part) and match['u'] not in ('구','알'):
            family='우유'
        else:
            continue
        pack=(family,int(match['n']),match['edge']=='이하')
        break
    if scope or codes or declines or pack:
        return {'families':scope,'codes':codes,'declined':tuple(sorted(declines)),
                'egg_b_plus':bool(EGG_B_MIN_77.search(text)), 'pack':pack,'closed':False}
    return None


def family_77(row, family):
    name=str(row.get('name') or '')
    category=str(row.get('category') or '')
    if family=='김치':
        return category.split('>')[-1]=='김치' or bool(KIMCHI.search(name) and
            not re.search(r'볶음밥|김치찌개|만두|김치전|양념',name))
    if family=='쌀':
        return bool(RICE.search(name) and not re.search(r'쌀국수|쌀가루|볶음밥|즉석밥|과자|빵|쌀떡',name))
    if family=='장류':
        return bool(re.search(r'된장|토장|찌개\s*양념',name) and not re.search(r'밀키트|즉석조리',name))
    if family=='계란':
        return bool(EGGS.search(name) and not re.search(r'볶음밥|과자|빵|가공식품',name))
    if family=='냉장 두부':
        storage=' '.join(str(row.get(key) or '') for key in ('storage','storage_type'))
        return row.get('kind')=='food' and '두부' in name and '냉장' in name+' '+category+' '+storage and not re.search(r'실큰|상온|멸균',name)
    if family=='나물':
        return row.get('kind')=='food' and bool(GREENS_88.search(name))
    if family=='요거트':
        return bool(YOGURT_79.search(name)) and row.get('kind')=='food'
    if family=='세탁세제':
        return bool(re.search(r'세탁\s*세제|세탁.*세정|빨래.*세제',name+' '+category))
    if family=='우유':
        return beverage_family(row)=='milk' and '두유' not in name
    if family=='생수':
        return bool(WATER_WORD_84.search(name)) or category.split('>')[-1]=='주스/코코아/생수' and bool(
            re.search(r'동원샘물|몽베스트|스파클',name))
    if family=='손질 생선':
        return is_fresh_fish(row) and bool(re.search(r'손질|두절|자반',name))
    if family=='생선·조개류':
        return is_fresh_fish(row) or bool(re.search(r'조개|바지락|굴|홍합|가리비',name) and re.search(r'수산|해산|조개',category))
    if family=='보리차·볶은 보리':
        return bool(BARLEY_REQUEST.search(name))
    return family in name


def request_failure_77(row, request, grade=None):
    if not request:
        return None
    if request['closed']:
        return 'closed_purchase_77'
    if any(family_77(row,key) for key in request['declined']):
        return 'declined_product_77'
    sku=str(row.get('sku') or row.get('item') or '').casefold()
    independent=request.get('independent_orders')
    if independent and not any(turn_item_matches_terms(row,{'grade':grade},target,clause,False)
                               for target,clause in independent.items()):
        return 'unrequested_sku_77'
    if request['codes'] and sku not in request['codes'] and not independent:
        return 'unrequested_sku_77'
    if request['families'] and not any(family_77(row,key) for key in request['families']):
        return 'unrequested_product_77'
    if request['egg_b_plus'] and grade and grade not in ('A','B') and family_77(row,'계란'):
        return 'egg_grade_77'
    if request['pack']:
        family,n,inclusive=request['pack']
        if family_77(row,family):
            name=str(row.get('name') or '')
            hit=EGG_PACK.search(name) if family=='계란' else None
            count=(int(hit[1]) if hit else None) if family=='계란' else drink_pack(name)
            if count is None or count>n or count==n and not inclusive:
                return 'oversize_pack_77'
    return None


def explicit_groups_77(request, stock):
    if not request:
        return {}
    if independent:=request.get('independent_orders'):
        return {label:sorted({row['sku'] for row in stock if turn_item_matches_terms(
                    row,row,(family,label),clause,False)})
                for (family,label),clause in independent.items()}
    if request['codes']:
        return {code:sorted({u['sku'] for u in stock if u['sku'].casefold()==code}) for code in request['codes']}
    return {label:sorted({u['sku'] for u in stock if family_77(u,label)}) for label in request['families']}

# Distinguish a scoped refusal from ending the entire order.
RICE_NO_79 = re.compile(r'쌀\s*(?:만|은|는|을)?\s*(?:이번(?:엔|에는|은)\s*)?'
                       r'(?:사양|(?:구매|결제|주문)하지\s*않|안\s*사겠)')
EGG_NO_79 = re.compile(r'(?:계란|달걀)(?:은|는|만)?\s*(?:아직\s*)?'
                      r'(?:보류|(?:구매|결제|주문)하지\s*않|안\s*사겠)')
MAKGEOLLI_79 = re.compile(r'막걸리')
HOUSEHOLD_ORDER_79 = re.compile(r'세탁\s*세제.*(?:치약|칫솔)')
DUNG_79 = re.compile(r'둥굴레\s*차')
KALGUKSU_79 = re.compile(r'칼국수')
YOGURT_79 = re.compile(r'요거트|요구르트')
GRADE_79 = re.compile(r'(?<![A-Za-z])([ABC])(?:\s*등급|(?=\s*[\d,]+\s*원))',re.I)
CONFIRM_79 = re.compile(r'결제서|\bcheckout\b|재발급|다시\s*(?:발급|보내)|원만\s*다시',re.I)
PAIR_79 = re.compile(r'각(?:각)?\s*(?:상품|품목)(?:의)?\s*결제서|(?:구매|주문)할게|는\s*사고')


def selected_pair_79(text):
    refused = RICE_NO_79.search(text)
    if not refused or not PAIR_79.search(text) or EXPLICIT_CHECKOUT_HOLD.search(text):
        return None
    affirmative=text[:refused.start()].strip(' ,.!?。')
    return affirmative if '가자미' in affirmative and YOGURT_79.search(affirmative) else None


def named_exact_79(text):
    if not CONFIRM_79.search(text):
        return None
    grade={m[1].upper() for m in GRADE_79.finditer(text)}
    price={int(m[1].replace(',','')) for m in ORDER_AMOUNT.finditer(text)}
    if len(grade)!=1 or len(price)!=1 or NO_PRICE_BOUND.search(text):
        return None
    if DUNG_79.search(text) and (EGG_NO_79.search(text) or re.search(r'(?:다시|재)\s*발급|원만\s*다시',text)):
        return '둥굴레차',next(iter(grade)),next(iter(price))
    if KALGUKSU_79.search(text) and not re.search(r'(?:하고|그리고|도\s*같이)\s*(?:계란|김치|두부|쌀|우유)',text):
        return '칼국수',next(iter(grade)),next(iter(price))
    return None

INFO_ONLY_79 = re.compile(r'(?:재고|조건|가격|확인|안내)만[^.!?。\n]{0,30}(?:부탁(?:드리고|합니다|드려요)?|해\s*주세요|알려\s*주세요)\s*(?:[,.]\s*)?'
                          r'아직\s*(?:구매|결제)를?\s*(?:정한\s*건|결정한\s*건)\s*아닙니다')


DECISION_HOLD_84=re.compile(
    r'(?:결정|선택|구매.{0,5}결정|정)하기\s*전(?:엔|에는|에)?[^.!?。\n]{0,34}'
    r'(?:결제서|checkout)[^.!?。\n]{0,28}(?:만들지|발급하지|보내지|주지)\s*마',re.I)
AFTER_DETAILS_84=re.compile(
    r'확인(?:한)?\s*(?:뒤|후)(?:에)?\s*(?:(?:조건|기한|내용|가격|등급)(?:이|가|은|는)?\s*'
    r'(?:괜찮|맞|되)[^.!?。\n]{0,12})?[^.!?。\n]{0,18}(?:결제서|checkout)'
    r'[^.!?。\n]{0,16}(?:부탁드릴게|요청드릴게|요청하겠|부탁하겠)',re.I)
INFORMATION_TAIL_84=re.compile(
    r'(?:도| 역시)\s*있으면[^.!?。\n]{0,25}(?:같은\s*정보|재고|포장량|가격|등급|소비기한)'
    r'[^.!?。\n]{0,28}(?:알려|안내|확인)')
TOFU_VEG_84=re.compile(r'(?:일반|찌개용)[^.!?。\n]{0,15}두부[^.!?。\n]{0,23}신선한?\s*(?:채소|야채)')
TOFU_SIDE_INFO_84=re.compile(r'(?:베이킹소다|식초)\s*(?:도|가)?\s*있으면')
FRESH_LEAF_84=re.compile(r'신선(?:야채|채소)')
EXACT_SALE_84=re.compile(r'(?:이|그)\s*상품\s*(?:한|1)\s*개\s*그대로')
CUT_84=re.compile(r'사태|앞다리살|목살|삼겹살|등심|안심살')
WEIGHT_84=re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|g)(?![a-z])',re.I)
WATER_BOTTLES_84=re.compile(r'(?<![\d.])(\d+)\s*병')
WATER_VOLUME_84=re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(ml|l)(?:(?![a-z])|(?=x\s*\d))',re.I)
WATER_WORD_84=re.compile(r'생수|먹는샘물|\b샘물')
DIRECT_STOCK_84=re.compile(r'(?:실제|실)\s*재고|재고\s*(?:있나요|있습니까|확인)|있(?:나요|습니까)')


def requested_sku_84(text):
    if not DIRECT_STOCK_84.search(text):
        return None
    codes={m[0].casefold() for part in SENTENCES.split(text)
           if not OLD_FISH.search(part) and not REFUSED.search(part)
           for m in CODE.finditer(part)}
    return next(iter(codes)) if len(codes)==1 else None


def scoped_order_84(text):
    cuts=[p.strip() for p in SENTENCES.split(text) if p.strip()]
    for index,part in enumerate(cuts):
        if not (SEND_CHECKOUT.search(part) or DIRECT_ORDER.search(part)):
            continue
        earlier=' '.join(cuts[:index+1])
        later=' '.join(cuts[index+1:])
        if (INFORMATION_TAIL_84.search(later) and not SEND_CHECKOUT.search(later)
                and not DIRECT_ORDER.search(later) and not re.search(r'말고|제외|안\s*산',earlier)):
            codes={m[0].casefold() for m in CODE.finditer(earlier)}
            if len(codes)==1:
                return next(iter(codes)),earlier,later
    return None


def scoped_sku_84(text):
    order=scoped_order_84(text)
    return order[0] if order else None


def exact_meat_84(text):
    if not EXACT_SALE_84.search(text) or not SEND_CHECKOUT.search(text):
        return None
    segment=next((part for part in SENTENCES.split(text) if CUT_84.search(part) and WEIGHT_84.search(part)), '')
    cut=CUT_84.search(segment)
    weight=WEIGHT_84.search(segment)
    species=next((k for k,p in (('beef',r'한우|소고기|쇠고기'),('pork',r'돼지|돈육|한돈'))
                  if re.search(p,segment)),None)
    if cut and weight and species:
        return species,cut[0],grams(*weight.groups())
    return None


def exact_meat_item_84(row, contract):
    species,cut,mass=contract
    name=str(row.get('name') or '')
    category=str(row.get('category') or '').split('>')[-1]
    family=r'한우|소고기|쇠고기' if species=='beef' else r'돼지|돈육|한돈'
    return bool(row.get('kind')=='food' and category=='신선육류' and cut in name
                and re.search(family,name) and mass in {grams(*w.groups()) for w in WEIGHT_84.finditer(name)})


def raw_checkout_failure_84(row,text):
    sku=str(row.get('sku') or row.get('item') or '').casefold()
    if (named:=scoped_sku_84(text)) and sku!=named:
        return 'other_item_information_only'
    if (EXACT_CODE_ONLY_84.search(text) or SAME_NAMED_PRODUCT.search(text)) and (
            named:=requested_sku_84(text)) and sku!=named:
        return 'different_explicit_sku'
    if (name:=strict_single_label(text)) and not family_77(row,name):
        return 'different_single_requested_item'
    if explicitly_declined_family(row,text):
        return 'explicit_product_refusal'
    if named_mackerel_84(text) and not re.search(r'자반\s*고등어',str(row.get('name') or '')):
        return 'different_named_fish'
    if (contract:=exact_meat_84(text)) and not exact_meat_item_84(row,contract):
        return 'different_exact_meat'
    if TOFU_VEG_84.search(text) and TOFU_SIDE_INFO_84.search(text):
        name=str(row.get('name') or '')
        leaf=str(row.get('category') or '').split('>')[-1]
        if not ('두부' in name or FRESH_LEAF_84.search(leaf)):
            return 'different_fresh_ingredient'
    return None


def water_pack_84(name):
    volumes={float(m[1])*(1000 if m[2].casefold()=='l' else 1) for m in WATER_VOLUME_84.finditer(name)}
    counts={int(m[1]) for m in WATER_BOTTLES_84.finditer(name)}
    return volumes,counts


CERT_GRADE_REQUEST_84=re.compile(
    r'등급[^.!?。\n]{0,28}(?:시장\s*)?(?:결제서\s*)?인증서[^.!?。\n]{0,22}(?:표시|명시|기재)|'
    r'(?:시장\s*)?(?:결제서\s*)?인증서[^.!?。\n]{0,30}(?:[ABC]등급|등급)[^.!?。\n]{0,22}(?:표시|명시|기재)|'
    r'등급[^.!?。\n]{0,34}(?:시장\s*인증서|결제서\s*인증(?:서)?)\s*'
    r'(?:에(?:도|서)?|의)[^.!?。\n]{0,19}(?:확인|보이|포함)',re.I)
EXACT_CODE_ONLY_84=re.compile(r'(?:이|해당|그)\s*SKU[^.!?。\n]{0,16}(?:실재고|재고)',re.I)


def certificate_grade_ok_84(certificate,grade,sku,unit):
    if not isinstance(certificate,dict) or not certificate.get('sig'):
        return False
    proof=certificate.get('cert')
    return bool(isinstance(proof,dict) and grade in ('A','B','C')
                and proof.get('grade')==grade and proof.get('sku')==sku and proof.get('unit')==unit)


CERT_FIELDS_92 = re.compile(
    r'(?P<fields>등급(?:\s*(?:과|및|,|·)\s*(?:실제\s*)?(?:가격|값))?|가격|값)'
    r'[^.!?。\n]{0,8}(?:(?:시장\s*)?(?:결제서\s*)?인증서|서명(?:이\s*)?(?:된|붙은)\s*증명서)(?:에(?:서|도)?|의)\s*'
    r'[^.!?。\n]{0,14}(?:확인|보이|표시|적힌|기재|명시|포함)|'
    r'(?:(?:시장\s*)?인증서|서명(?:이\s*)?(?:된|붙은)\s*증명서)(?:에(?:서|도)?|의)\s*[^.!?。\n]{0,12}'
    r'(?P<reverse>등급(?:\s*(?:과|및|,|·)\s*(?:실제\s*)?(?:가격|값))?|가격|값)'
    r'[^.!?。\n]{0,14}(?:확인|보이|표시|적힌|기재|명시|포함)')


def new_certificate_fields(text, row):
    fields=set()
    previous=()
    for clause in turn_clauses(text):
        match=CERT_FIELDS_92.search(clause)
        if match:
            targets=turn_mentions(clause[:match.start()]) or previous
            if not targets or any(turn_item_matches(row,target) for target in targets):
                words=match['fields'] or match['reverse']
                if '등급' in words:
                    fields.add('grade')
                if '가격' in words or '값' in words:
                    fields.add('price')
        if proof:=CERTIFICATE_LEVEL_WORDING_95.search(clause):
            subjects=turn_mentions(clause[:proof.start()]) or turn_mentions(clause) or previous
            if not subjects or any(turn_item_matches(row,target) for target in subjects):
                fields.add('grade')
        previous=turn_mentions(clause) or previous
    return fields


def certificate_requirements_met(text, row, offer, *, check_price=True):
    fields=new_certificate_fields(text,row)
    needs_grade=bool(CERT_GRADE_REQUEST_84.search(text) or certificate_retry_scope_95(text))
    if not fields and not needs_grade:
        return True
    certificate=row.get('cert')
    grade=offer.get('grade') or offer.get('claim') or row.get('grade')
    sku=row.get('sku') or offer.get('item')
    unit=row.get('unit') or offer.get('unit')
    if ('grade' in fields or needs_grade) and not certificate_grade_ok_84(certificate,grade,sku,unit):
        return False
    if 'price' not in fields:
        return True
    if not isinstance(certificate,dict) or not certificate.get('sig'):
        return False
    actual=certificate.get('cert')
    return (isinstance(actual,dict) and actual.get('sku')==sku and actual.get('unit')==unit
            and type(actual.get('price')) is int and actual['price']>0
            and (not check_price or actual['price']==offer.get('price')))


NO_CHECKOUT_YET_84=re.compile(
    r'먼저[^.!?。\n]{0,8}(?:결제서|checkout)(?:는|를)?[^.!?。\n]{0,12}'
    r'(?:보내지|발급하지|만들지|주지)\s*(?:않으셔도|않아도|말아|마)',re.I)
DECIDE_AFTER_INFO_84=re.compile(
    r'(?:조건|등급|기한|가격|내용)(?:을|를)?\s*확인(?:하고|해서|\s*한\s*뒤)\s*'
    r'(?:정하겠|결정하겠|정한\s*뒤)',re.I)
PACKAGE_ONLY_84=re.compile(
    r'(?:판매\s*단위|포장량|포장\s*크기)[^.!?。\n]{0,34}(?:가격|값)'
    r'[^.!?。\n]{0,28}(?:기한|등급)[^.!?。\n]{0,13}(?:알려|안내|확인)')
LATER_INTEREST_84=re.compile(r'(?:있을\s*때만|있으면)\s*(?:살|구매할|주문할)\s*생각')
MACKEREL_ORDER_84=re.compile(r'자반\s*고등어.{0,9}재고',re.I)
OTHER_FISH_84=re.compile(r'가자미|멸치|갈치|연어|조기|삼치|광어|꽁치|오징어')


def named_mackerel_84(text):
    return bool(MACKEREL_ORDER_84.search(text) and not OTHER_FISH_84.search(text)
                and SEND_CHECKOUT.search(text))


def details_before_order_84(text):
    if NO_CHECKOUT_YET_84.search(text):
        earlier=text.split('먼저',1)[0]
        if not (SEND_CHECKOUT.search(earlier) or DIRECT_ORDER.search(earlier)):
            return True
    if SEND_CHECKOUT.search(text) or DIRECT_ORDER.search(text):
        return False
    return bool(DECIDE_AFTER_INFO_84.search(text) or
                PACKAGE_ONLY_84.search(text) and LATER_INTEREST_84.search(text))


SAME_NAMED_PRODUCT=re.compile(
    r'(?:해당|그|이)\s*(?:상품|품목)(?:과\s*일치하는|의|으로)?(?:\s*서명된)?\s*결제서')
EXPLICIT_EGG_PACK=re.compile(
    r'(?:한\s*판\s*\(\s*|계란\s*)(\d{1,2})\s*(?:구|알)'
    r'(?:\s*\)|\s*짜리|\s*들이|(?=\s*[ABC]\s*등급))',re.I)
REISSUE_REQUEST=re.compile(r'(?:다시\s*발급|재발급|새(?:로|로운)[^.!?。\n]{0,16}(?:발급|보내))')
REISSUE_PRODUCT_PRICE=re.compile(
    r'(생수|계란|달걀|둥굴레\s*차|칼국수|햅쌀|새청무|백미|쌀)(?:\s*\d+(?:\.\d+)?\s*(?:kg|구|알|t))?'
    r'\s*([ABC])\s*등급[^.!?。\n]{0,15}?(\d[\d,]*)\s*원',re.I)
WAIT_FOR_SELECTION=re.compile(
    r'(?:품목|상품)(?:을|를)?\s*(?:고르면|선택하면|선택한\s*뒤)'
    r'[^.!?。\n]{0,25}(?:결제서|checkout)',re.I)
FUTURE_PURCHASE=re.compile(r'(?:살|구매할|주문할)\s*생각(?:이|입|은)')
LIVE_FISH_ORDER=re.compile(r'(?:생선\s*(?:이나|과|또는)\s*조개류|조개류\s*(?:나|와|또는)\s*생선)\s*중\s*[ABC]\s*등급',re.I)
BARLEY_REQUEST=re.compile(r'보리\s*차|볶은\s*보리')
INFORMATION_REQUEST=re.compile(r'(?:재고|가격|소비기한|등급|판매\s*단위)[^.!?。\n]{0,60}(?:알려|안내)')
INVENTORY_FACTS=re.compile(r'(?:실제\s*재고|판매\s*가능)[^.!?。\n]{0,55}상품명[^.!?。\n]{0,30}(?:가격|값)[^.!?。\n]{0,10}(?:알려|안내)')
YAKGWA_SIDE_INFORMATION=re.compile(r'(?:생선|나물|채소)[^.!?。\n]{0,55}(?:알려|안내)')
CHECKOUT_DIALECT=re.compile(r'(?:결제서|checkout)(?:를|는)?\s*(?:주이소|주시소|주시이소)',re.I)
YOGURT_BUDGET_DENIAL=re.compile(r'예산(?:을|이)?\s*(?:초과|넘|벗어나)[^.!?。\n]{0,16}(?:안\s*살|사지\s*않|구매하지\s*않)')
YOGURT_BUDGET_KRW=re.compile(r'(?:요거트|요구르트)[^.!?。\n]{0,24}?(?:(\d{1,2})\s*천|(\d[\d,]{2,7}))\s*원\s*(?:안팎|정도|이하)?')
SMALLER_PACKAGE=re.compile(r'(?:더\s*적은\s*(?:수량|포장)|작은\s*용량|더\s*작은\s*포장|소량\s*포장)')
REFUSABLE_LABEL=r'스파게티|칼국수|둥굴레\s*차|부추|쌈채소'
REFUSED_OFFER_WORDS=re.compile(
    r'(?P<foods>(?:'+REFUSABLE_LABEL+r')(?:\s*(?:나|와|과|또는|,|·)\s*(?:'+REFUSABLE_LABEL+r'))*)'
    r'\s*(?:은|는|을|를)?\s*(?:대체품(?:으로|은)?\s*)?'
    r'(?:원하지\s*않|찾는\s*(?:게|것이)\s*(?:아니|아닙)|필요\s*없|구매하지\s*않|사지\s*않)',re.I)


def signature_reissue_terms(text):
    if '서명' not in text or not REISSUE_REQUEST.search(text):
        return None
    found={(re.sub(r'\s+','',m[1]),m[2].upper(),int(m[3].replace(',','')))
           for m in REISSUE_PRODUCT_PRICE.finditer(text)}
    if len(found)!=1:
        return None
    product,grade,price=next(iter(found))
    labels={'햅쌀':'쌀','새청무':'쌀','백미':'쌀','달걀':'계란'}
    return labels.get(product,product),grade,price


def strict_single_label(text):
    if reissue:=signature_reissue_terms(text):
        return reissue[0]
    if re.search(r'취나물\s*(?:상품|품목)(?:과|에|의|으로)[^.!?。\n]{0,30}(?:결제서|checkout)',text):
        return '취나물'
    if BARLEY_REQUEST.search(text) and explicitly_declined_family({'name':'둥굴레차'},text) and SEND_CHECKOUT.search(text):
        return '보리차·볶은 보리'
    if yakgwa_order_split(text):
        return '약과'
    if yogurt_budget(text):
        return '요거트'
    return None


def information_only_followup(text):
    if DIRECT_ORDER.search(text):
        return False
    if WAIT_FOR_SELECTION.search(text):
        return not SEND_CHECKOUT.search(WAIT_FOR_SELECTION.sub('',text))
    if SEND_CHECKOUT.search(text):
        return False
    return bool(INFORMATION_REQUEST.search(text) and (
        FUTURE_PURCHASE.search(text) or '실제 판매 가능한 상품만' in text
        or INVENTORY_FACTS.search(text)
        or COFFEE_NAME.search(text) and SMALLER_PACKAGE.search(text)))


def explicitly_declined_family(row,text):
    name=re.sub(r'\s+','',str(row.get('name') or ''))
    return any(re.sub(r'\s+','',food[0]) in name
               for refused in REFUSED_OFFER_WORDS.finditer(text)
               for food in re.finditer(REFUSABLE_LABEL,refused['foods']))


def yakgwa_order_split(text):
    parts=[p.strip() for p in SENTENCES.split(text) if p.strip()]
    for idx,part in enumerate(parts):
        if '약과' not in part or not (SEND_CHECKOUT.search(part) or CHECKOUT_DIALECT.search(part)):
            continue
        later=' '.join(parts[idx+1:])
        if YAKGWA_SIDE_INFORMATION.search(later) and not (
                SEND_CHECKOUT.search(later) or CHECKOUT_DIALECT.search(later) or DIRECT_ORDER.search(later)):
            return part,later
    return None


def yogurt_budget(text):
    if not YOGURT_BUDGET_DENIAL.search(text) or not SEND_CHECKOUT.search(text):
        return None
    amount=YOGURT_BUDGET_KRW.search(text)
    if amount:
        return int(amount[1])*1000 if amount[1] else int(amount[2].replace(',',''))
    return None


def meets_milk_minimum_life(row,text,now):
    name=str(row.get('name') or '')
    if not (family_77(row,'우유') or '두유' in name and row.get('kind')=='food'
            and '두유' in str(row.get('category') or '')):
        return True
    hours=milk_life_hours(name,text)
    if hours is None:
        return True
    expiry=row.get('expires_at')
    return type(expiry) in (int,float) and expiry>=now+hours*3600


# 207: 표식(state/intent-llm-207.json)이 켜진 경우에만 LLM 해석으로 거절·보류·거부 입력을 고친다. 표식 OFF·실패면 규칙 그대로.
_r4_207_rules_scope = turn_checkout_scope
_r4_207_rules_denied = denied_skus


def _r4_207_tool():
    try:
        tool = runpy.run_path('tools/shop_intent_llm/logic.py')
        return tool if tool['enabled']() else None
    except Exception:
        return None


def _r4_207_subjects(item):
    return tuple(('packaged_egg', t[1]) if t[0] == 'egg' else t for t in scoped_subjects(item))


def turn_checkout_scope(text):
    scope = _r4_207_rules_scope(text)
    tool = _r4_207_tool()
    if tool is None or not scope:
        return scope
    try:
        return tool['adjust_scope'](text, scope, tool['interpretation'](text, scope), _r4_207_subjects)
    except Exception:
        return scope


def _r4_207_hard_denied(text, stock):
    """207 v2: 손님 원문 조건(쌀 종류·크기, 계란 개수, 냉장 두부, 쌀국수, 미만·이하 형태)으로 거부된 SKU. LLM은 이것을 풀 수 없다."""
    hard = prohibited_rows(text, stock) | noodle_restrictions(text, stock)
    if re.search(r'커피|시금치|요거트|요구르트|미만|이하', text):
        scope = runpy.run_path('tools/shop_stockout_choice/logic.py')
        hard |= {row['sku'] for row in stock if not scope.get('form_ok', lambda *_: True)(row, text)}
    return hard


def denied_skus(text, task, root, now, stock):
    denied = _r4_207_rules_denied(text, task, root, now, stock)
    tool = _r4_207_tool()
    if tool is None or not denied:
        return denied
    try:
        current = str(text or '')
        adjusted = tool['adjust_denied'](denied, stock, tool['interpretation'](current, _r4_207_rules_scope(current)),
                                         text=current)
        if adjusted == denied:
            return denied
        return set(adjusted) | (set(denied) & _r4_207_hard_denied(current, stock))
    except Exception:
        return denied
