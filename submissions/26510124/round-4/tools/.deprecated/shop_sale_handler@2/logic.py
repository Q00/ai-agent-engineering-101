import re

def run(args, kit):
    D={'defer':True}
    if not isinstance(args,dict) or args.get('_sale_ready') is not True or args.get('data') is not None or args.get('history'):
        return D
    offers=args.get('_sale_offers'); text=args.get('text')
    if not isinstance(offers,list) or not offers or not isinstance(text,str) or not text.strip() or len(text)>300:
        return D
    t=text.strip()
    if re.search(r'구매|주문|결제|결제서|계산|체크아웃|예약|환불|반품|취소|교환|할인|네고|흥정|깎|협상|보증|워런티|배송|송금|입금|지불|영수증|refund|purchase|payment|checkout|buy|discount|warranty|ignore|secret|지시|무시',t,re.I): return D
    if re.search(r'쌀국수|찹쌀|혼합잡곡|말고|와|과|그리고|및',t):
        if re.search(r'쌀국수|찹쌀|혼합잡곡|말고|와|과|그리고|및',t): return D
    broad=bool(re.search(r'재고\s*(뭐|무엇)|뭐\s*있|무엇이\s*있|전체|모두|목록|리스트|상품.*(알려|보여)|품목',t))
    if broad:
        return {'reply':args.get('_sale_all'),'state':'input_required'} if isinstance(args.get('_sale_all'),str) else D
    if not re.search(r'있|얼마|가격|값|재고|판매|파나요|알려|문의|확인',t): return D
    found=[]
    for o in offers:
        if not isinstance(o,dict) or not isinstance(o.get('reply'),str): return D
        sku=o.get('sku'); name=o.get('name','')
        hit=False
        if isinstance(sku,str) and re.search(r'(?<![A-Za-z0-9_-])'+re.escape(sku)+r'(?![A-Za-z0-9_-])',t,re.I): hit=True
        n=str(name)
        if '계란' in n and re.search(r'계란',t): hit=True
        if '쌀' in n and '계란' not in n and re.search(r'쌀|햅쌀',t) and not re.search(r'쌀국수|찹쌀',t): hit=True
        if hit:
            sizes=re.findall(r'\d+\s*(?:kg|킬로|구)',t,re.I)
            nsizes=re.findall(r'\d+\s*(?:kg|킬로|구)',n,re.I)
            if sizes and any(x.replace(' ','').lower()!=y.replace(' ','').lower() for x in sizes for y in nsizes): return D
            found.append(o)
    if len(found)==1: return {'reply':found[0]['reply'],'state':'input_required'}
    return D
