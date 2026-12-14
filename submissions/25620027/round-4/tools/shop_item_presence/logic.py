import re

ASK = re.compile(r'있(?:나|습|어|는지|을까요)|없(?:나|을까요)|재고|찾|필요|가격|사고|구매|주문|결제서|주세요|부탁|파나요')
EXAMPLE = (
    ('맥주', r'맥주(?!\s*효모)', r'맥주(?!\s*효모)'),
    ('우유', r'(?<!두)우유', r'우유|멸균유'),
    ('김', r'(?<![가-힣])(?:구운\s*|조미\s*|도시락\s*)?김(?=(?:은|이|도|을|만|과|하고|랑)?(?:\s|$|[?.,·]))',
     r'조미김|구운\s*김|도시락\s*김|김밥\s*김|돌김|돌자반|김자반|김\s+\d'),
)
CODE = re.compile(r'(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])',re.I)
SHORT_ASK=re.compile(r'^([가-힣A-Za-z0-9][가-힣A-Za-z0-9 ]{0,21}?)\s+(?:재고가?\s*)?'
                     r'(?:있나요|있습니까|있어요|있을까요|파나요|파세요|찾고 있어요|필요합니다)[.?!。 ]*$')
GENERIC=re.compile(r'가격|할인|오늘|내일|계신|^(?:아무|다른|물건|추천|재고|품목|상품|뭐|무엇|그거|이거|여기|남은)(?:$|\s)')



FRAGMENT = re.compile(
    r'(?:결제(?:하지|는|를)?\s*않겠|진행하지\s*않|하지\s*않겠습니다|'
    r'(?:오늘\s*)?(?:실제\s*)?(?:판매\s*)?재고(?:가|는|를)?(?:\s|$)|'
    r'(?:정확한\s*)?가격(?:과|와|이나)?\s*(?:수량|포장|등급)|'
    r'(?:구매|결제)\s*가능한\s*(?:결제서|품목)|'
    r'^\s*(?:이|그)\s*(?:결제서|안내)(?:는|를|가|의)?)')
QUERY_END = re.compile(r'(?:합니(?:다|까)|(?:하|했|있|없)습니다|겠(?:어요|습니다)|'
    r'주시(?:고|면|겠어요)|주세(?:요|욧)|부탁(?:드립니다|합니다)|가능한가요|되는지|입니까|인가요)[.!?\s]*$')


def valid_label(value):
    return (isinstance(value,str) and bool(value.strip()) and
            bool(CODE.fullmatch(value.strip()) or not (FRAGMENT.search(value) or QUERY_END.search(value))))


LEADING_ITEM = re.compile(r'^(?:안녕하세요[.!?,]?[ ]*)?([가-힣A-Za-z0-9][가-힣A-Za-z0-9 ]{1,28}?)'
                          r'(?:\s+여분)?\s+찾(?:는데|습니다|고 있어요)(?=[.!?,\s]|$)')


def leading_item(value):
    if (hit:=LEADING_ITEM.search(value)) and valid_label(hit[1]) and not re.search(r'이나|및|이랑|하고|\s+또는',hit[1]):
        return hit[1]
    return None


def milk_product(row):
    name=str(row.get('name') or '')
    category=str(row.get('category') or '')
    if not re.search(r'우유|멸균유',name) or re.search(r'빵|베이커리|쿠키|과자|케이크|아이스크림|빙과',name+' '+category):
        return False
    return bool(re.search(r'우유|멸균유|유음료|유제품',category) or
                re.search(r'(?:우유|멸균유).{0,12}\d+(?:\.\d+)?\s*(?:ml|l)\b',name,re.I))


def requested_missing(text,rows,items,matcher,choose):
    if not ASK.search(text) and not any(re.fullmatch(pattern,text.strip()) for _,pattern,_ in EXAMPLE):
        return []
    _,_,available=choose(text,rows,matcher,items.values())
    _,_,known=choose(text,list(items.values()),matcher,items.values())
    available_skus={sku for group in available.values() for sku in group}
    labels={}
    milk_word=re.compile(r'(?<!두)우유')
    compounds=re.compile(r'빵|베이커리|쿠키|과자|케이크|아이스크림|빙과')
    clauses=re.split(r'[.!?。\n,]|(?:이랑|하고|및|와|과|랑)\s+',text)
    milk_asked=any(milk_word.search(part) and not compounds.search(part) for part in clauses)
    for label,values in known.items():
        if milk_word.search(text) and label=='우유/두유':continue
        if available.get(label) or available_skus.intersection(values):continue
        name=items.get(label,{}).get('name') if CODE.fullmatch(label) else label
        if valid_label(name):labels[name]=None
    for label,mention,match in EXAMPLE:
        if label=='우유':
            if milk_asked and not any(milk_product(u) for u in rows):labels[label]=None
            continue
        if re.search(mention,text) and not any(re.search(match,
                str(row.get('category') or '')+' '+str(row.get('name') or '')) for row in rows):
            labels[label]=None
    if not (labels or known or available) and (request:=SHORT_ASK.fullmatch(text.strip())):
        label=re.sub(r'(?:은|는|을|를|도)$','',request[1].strip())
        if (valid_label(label) and not GENERIC.search(label) and 1<=len(label.split())<=3 and
                not any(label.replace(' ','') in str(u.get('name') or '').replace(' ','') for u in rows)):
            labels[label]=None
    return list(labels)[:3]


GRADE_LABEL = re.compile(r'(?<![A-Za-z])([ABC])\s*등급')
LISTING = re.compile(r'^(.*?)(?:\s*[·ㆍ]\s*)?([ABC])\s*등급\s*[·ㆍ, ]*([\d,]+)\s*(?:원|credits)')


def compact(value):
    return re.sub(r'[^0-9a-z가-힣]','',str(value or '').casefold())


def listing_rows(lines, checkouts, catalog):
    rows = []
    for line in lines:
        if line.startswith(('대신 ','같은 범주 대안','임박 할인','지난번 ')):
            continue
        match=LISTING.search(line)
        if not match:
            continue
        name=compact(CODE.sub('',match[1]))
        identified=[sku for sku,row in catalog.items() if name and compact(row.get('name'))==name]
        if len(identified)==1:
            rows.append((identified[0],match[2]))
    for ticket in checkouts:
        if not isinstance(ticket,dict):
            continue
        sku=ticket.get('sku')
        if sku in catalog:
            rows.append((sku,ticket.get('confirmed_grade') or ticket.get('grade')))
    return rows


def contradictory(label, rows, catalog):
    wanted_grade=GRADE_LABEL.search(label)
    key=compact(GRADE_LABEL.sub('',label))
    code=CODE.search(label)
    if not key or key in ('재고','요청하신품목','상품'):
        return False
    for sku,grade in rows:
        if wanted_grade and grade!=wanted_grade[1]:
            continue
        row=catalog[sku]
        name=compact(row.get('name'))
        category=compact(str(row.get('category') or '').split('>')[-1])
        if code and sku.casefold()==code[0].casefold():
            return True
        if code:
            continue
        if key==category or len(key)>=2 and key in name:
            return True
        if key=='신선육류' and '육류' in category and re.search(r'생\s*삼겹|냉장|냉동|구이용|수육용',str(row.get('name') or '')):
            return True
        if key.startswith(('계란','달걀')) and re.search('계란|달걀|유정란',name):
            pack=re.search(r'(\d+)(?:구|개|알)',key)
            if not pack or pack[1]+'구' in name:
                return True
    return False


def run(args,kit):
    return {'mode':'request-aligned actual product presence'}
