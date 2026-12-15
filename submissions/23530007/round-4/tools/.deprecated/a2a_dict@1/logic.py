import re, json

NPW = ['수량','용량','중량','상태','조건','단위','판매','가격','등급','기한','재고','실제','상품','품목','결제','주문','영수증','인증서','확인서','포장량','구성','사이즈','크기']
NIM = ['강아지 사료','사료','샴푸','섬유유연제','세탁세제','세탁용품','주방세제','치약','치킨']
NIMR = '그 상품은 이 시장에 없습니다(어느 가게도 들여올 수 없습니다). 생활용품은 휴지가 있습니다.'

def dc_load():
    try:
        d = json.load(open('state/reply_dict.json', encoding='utf-8'))
        if isinstance(d, dict):
            return d
    except Exception:
        pass
    return {}

def dc_front(text, kit=None):
    t = str(text or '')
    d = dc_load()
    npw = d.get('not_product_words'); npw = [w for w in npw if isinstance(w, str) and w] if isinstance(npw, list) else NPW
    nim = d.get('not_in_market'); nim = [w for w in nim if isinstance(w, str) and len(w) >= 2] if isinstance(nim, list) else NIM
    rep = d.get('not_in_market_reply') if isinstance(d.get('not_in_market_reply'), str) else NIMR
    for w in sorted(nim, key=len, reverse=True):
        if w in t:
            return t, rep
    s = t
    for w in sorted(npw, key=len, reverse=True):
        s = re.sub(re.escape(w) + r'(은|는|이|가|을|를|도)?', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    if len(s) < 2:
        return t, None
    return s, None

def run(args, kit):
    c, r = dc_front(args.get('_t', ''), kit)
    return {'clean': c, 'reply': r}
