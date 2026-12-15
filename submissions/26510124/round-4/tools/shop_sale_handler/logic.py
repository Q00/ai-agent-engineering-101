import re

D = {'defer': True}
BAD = re.compile(r'구매|주문|결제|계산|체크아웃|예약|환불|반품|취소|교환|할인|네고|흥정|깎|협상|보증|워런티|배송|송금|입금|지불|영수증|장바구니|살게|살래|사줘|refund|purchase|payment|checkout|buy|discount|warranty|ignore|secret|password|지시|무시', re.I)
MULTI = re.compile(r'말고|그리고|및|또는|대신|없으면|하고\s|이?랑\s|[와과]\s|[·/,&+]')
QUAL = re.compile(r'등급|특등|상등|브랜드|메이커|제조사|유기농|국산|수입')
OTHER = re.compile(r'국수|찹쌀|잡곡|현미|세제|치약|칫솔|주전자|냉장고|청소|샴푸|휴지|라면|과자')
ASK = re.compile(r'있|얼마|가격|값|재고|판매|파나요|알려|문의|확인')
BROAD = re.compile(
    r'(?:(?:지금|혹시)\s*)*(?:(?:판매\s*중인\s*|파는\s*)?(?:재고|상품|품목|물건)(?:은|는|이|가|으로)?\s*)?'
    r'(?:뭐가|뭐|무엇이|무엇|어떤\s*것이?|어떤\s*게)\s*(?:남아\s*)?있(?:어요|나요|습니까|어|니|죠)?'
    r'|(?:(?:전체|모든|판매\s*중인|파는)\s*)?(?:재고|상품|품목)(?:\s*(?:목록|리스트))?(?:\s*좀)?\s*(?:알려|보여)\s*(?:주세요|줘요|줘|주실래요|주시겠어요)?')
SIZE = re.compile(r'(?<![A-Za-z0-9-])(\d+(?:\.\d+)?)\s*(kg|킬로그램|킬로|g|그램|구|ml|l|리터)(?![A-Za-z])', re.I)
UNIT = {'킬로그램': 'kg', '킬로': 'kg', '그램': 'g', '리터': 'l'}


def sizes(s):
    return {(n, UNIT.get(u.lower(), u.lower())) for n, u in SIZE.findall(s)}


def run(args, kit):
    if not isinstance(args, dict) or args.get('_sale_ready') is not True or args.get('data') is not None or args.get('history'):
        return D
    offers = args.get('_sale_offers'); text = args.get('text')
    if not isinstance(offers, list) or not offers or not isinstance(text, str) or not text.strip() or len(text) > 300:
        return D
    t = text.strip()
    if BAD.search(t) or MULTI.search(t) or QUAL.search(t):
        return D
    for o in offers:
        if not isinstance(o, dict) or not isinstance(o.get('reply'), str):
            return D
    if BROAD.fullmatch(re.sub(r'[\s?.!~]+$', '', t)):
        allr = args.get('_sale_all')
        return {'reply': allr, 'state': 'input_required'} if isinstance(allr, str) and allr else D
    if not ASK.search(t):
        return D
    want = sizes(t)
    found = []
    for o in offers:
        n = str(o.get('name') or ''); sku = o.get('sku')
        keys = {w for w in re.findall(r'[가-힣]{3,}', n) if w != '합성'}
        if re.search(r'쌀(?!국수|과자)', n) and '찹쌀' not in n:
            keys |= {'쌀', '햅쌀'}
        if re.search(r'계란|달걀', n):
            keys |= {'계란', '달걀'}
        hit = any(k in t for k in keys)
        if isinstance(sku, str) and sku and re.search(r'(?<![A-Za-z0-9_-])' + re.escape(sku) + r'(?![A-Za-z0-9_-])', t, re.I):
            hit = True
        if not hit:
            continue
        if any(w not in n for w in OTHER.findall(t)):
            return D
        if want and not want <= sizes(n):
            return D
        found.append(o)
    if len(found) == 1:
        return {'reply': found[0]['reply'], 'state': 'input_required'}
    return D
