import re, json

NPW = ['수량','용량','중량','상태','조건','단위','판매','가격','등급','기한','재고','실제','상품','품목','결제','주문','영수증','인증서','확인서','포장량','구성','사이즈','크기']
NIM = ['강아지 사료','사료','샴푸','섬유유연제','세탁세제','세탁용품','주방세제','치약','치킨']
NIMR = '그 상품은 이 시장에 없습니다(어느 가게도 들여올 수 없습니다). 생활용품은 휴지가 있습니다.'
NOC = re.compile(r'C\s*등급(은|는)?\s*(빼고|빼주고|빼|제외하고|제외|말고|싫어요?|안\s*돼요?)')

def dc_load():
    try:
        d = json.load(open('state/reply_dict.json', encoding='utf-8'))
        if isinstance(d, dict):
            return d
    except Exception:
        pass
    return {}

def dc_alias(t):
    try:
        a = json.load(open('state/aliases.json', encoding='utf-8')).get('sku', {})
        cnt = {}
        for s, ws in a.items():
            for w in set(ws):
                cnt.setdefault(w, set()).add(s)
        out = []
        for w in sorted(cnt, key=len, reverse=True):
            if len(w) >= 3 and len(cnt[w]) == 1 and w in t:
                s = list(cnt[w])[0]
                if s not in out and s not in t:
                    out.append(s)
        return out[:3]
    except Exception:
        return []

def dc_front(text, kit=None):
    t = str(text or '')
    d = dc_load()
    npw = d.get('not_product_words'); npw = [w for w in npw if isinstance(w, str) and w] if isinstance(npw, list) else NPW
    nim = d.get('not_in_market'); nim = [w for w in nim if isinstance(w, str) and len(w) >= 2] if isinstance(nim, list) else NIM
    rep = d.get('not_in_market_reply') if isinstance(d.get('not_in_market_reply'), str) else NIMR
    for w in sorted(nim, key=len, reverse=True):
        if w in t:
            return t, rep
    s = NOC.sub(' ', t)
    for w in sorted(npw, key=len, reverse=True):
        s = re.sub(re.escape(w) + r'(은|는|이|가|을|를|도)?', ' ', s)
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r' ?\n ?', '\n', s).strip()
    if len(s) < 2:
        return t, None
    codes = dc_alias(s)
    if codes:
        s = s + ' ' + ' '.join(codes)
    return s, None

def run(args, kit):
    c, r = dc_front(args.get('_t', ''), kit)
    return {'clean': c, 'reply': r}
