import re

def run(args, kit):
    defer = {'defer': True}
    if not isinstance(args, dict) or args.get('_sale_ready') is not True or args.get('data') is not None or args.get('history'):
        return defer
    offers = args.get('_sale_offers')
    text = args.get('text')
    if not isinstance(offers, list) or not offers or not isinstance(text, str) or not text.strip() or len(text) > 300:
        return defer
    t = text.strip()
    if re.search(r'구매|주문|결제|계산|체크아웃|checkout|buy|purchase|payment|pay\b|환불|반품|취소|교환|할인|네고|흥정|깎|조정|협상|보증|워런티|warranty|refund|discount|영수증|송금|입금|계좌|지불|계약|예약|찜|배송|비밀|지시|무시|ignore|secret', t, re.I):
        return defer
    matches = []
    for o in offers:
        if not isinstance(o, dict) or not isinstance(o.get('reply'), str):
            return defer
        for key in ('sku', 'name'):
            value = o.get(key)
            if isinstance(value, str) and value.strip():
                pattern = r'(?<![\w-])' + re.escape(value.strip()) + r'(?![A-Za-z0-9_-])'
                if re.search(pattern, t, re.I):
                    matches.append(o)
                    break
    inquiry = r'(?:얼마(?:예요|에요|인가요|입니까|죠|야)?|가격(?:은|이|을|좀|이요|인가요|알려\s*주세요)?|값(?:은|이|이요)?|재고(?:는|가|있나요|있어요|있습니까)?|있나요|있어요|있습니까|파나요|판매하나요|문의|알려\s*주세요|알려줘|뭐\s*있어요|무엇이\s*있나요|목록|리스트|상품|제품|품목|보여\s*주세요|보여줘|전체|모두|뭐|무엇|좀|주세요|현재|판매|가능|확인|어떤|있어|알려|어떻게|인가요|이에요|예요|요|은|는|이|가|을|를|의|과|와|도|있나요|있어요|있습니까)'
    if len(matches) == 1:
        o = matches[0]
        remainder = t
        for key in ('sku', 'name'):
            v = o.get(key)
            if isinstance(v, str) and v.strip():
                remainder = re.sub(r'(?<![\w-])' + re.escape(v.strip()) + r'(?![A-Za-z0-9_-])', ' ', remainder, flags=re.I)
        if re.search(r'얼마|가격|값|재고|있나|있어|있습|파나|판매|문의|알려|확인', remainder):
            remainder = re.sub(inquiry, '', remainder)
            if not re.sub(r'[\s?!.,~:·]', '', remainder):
                return {'reply': o['reply'], 'state': 'input_required'}
        return defer
    if matches:
        return defer
    if re.search(r'재고|목록|리스트|상품|제품|품목|가격', t) and re.search(r'뭐|무엇|어떤|전체|모두|목록|리스트|알려|보여|있|가격', t):
        remainder = re.sub(inquiry, '', t)
        if not re.sub(r'[\s?!.,~:·]', '', remainder) and isinstance(args.get('_sale_all'), str):
            return {'reply': args['_sale_all'], 'state': 'input_required'}
    return defer
