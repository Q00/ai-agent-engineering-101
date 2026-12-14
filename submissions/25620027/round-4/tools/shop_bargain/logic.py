import re
NUM=dict(zip('한 두 세 네 다섯 여섯 일곱 여덟 아홉 일 이 삼 사 오 육 칠 팔 구'.split(),list(range(1,10))*2))
ATOM=r'(?:[0-9]+(?:\s*,\s*[0-9]{3})+|[0-9]+|'+'|'.join(NUM)+r')'
PREFIX=rf'(?:{ATOM}\s*)?'
AMT=rf'(?:(?={PREFIX}[만천백십])(?:{PREFIX}만\s*)?(?:{PREFIX}천\s*)?(?:{PREFIX}백\s*)?(?:{PREFIX}십\s*)?(?:{ATOM})?|{ATOM})'
MONEY=re.compile(rf'(?<![A-Za-z0-9.,])(?:₩\s*(?P<p>{AMT})(?![A-Za-z0-9.,])|(?P<s>{AMT})\s*(?:원|₩|credits(?![A-Za-z0-9_])|크레딧))',re.I)
GRADE=re.compile(r'(?<![A-Za-z0-9_])([ABC])\s*(?:등급|급)',re.I)
BARE=re.compile(r'(?<![A-Za-z0-9_])([ABC])(?=\s*[:=]?\s*$)',re.I)
PAST=re.compile(r'^\s*(?:에|으로|로|을|를)?\s*(?:(?:예전|지난번|여러\s*번|전에|이미|그때)\s*)*(?:샀|구매했|구입했|구매한|구입한|주고\s*샀)')
ASK=re.compile(r'(?:가격|단가|금액).{0,25}(?:얼마|알려|문의)|얼마(?:인가|인지|예요|에)')
CUT=r'[;.!?\n]'
FALLBACK=re.compile(r'(?<![A-Za-z0-9_])A\s*등급(?:이|은|가)?\s*없(?:고|으면|다면).*?B\s*등급|(?<![A-Za-z0-9_])A\s*등급.*?재고.*?만약\s*A(?![A-Za-z0-9_]).*?B\s*등급',re.I|re.S)

def number(s):
    s=re.sub(r'[\s,]','',s)
    def atom(v,default):
        return int(v) if v.isascii() and v.isdigit() else NUM.get(v,default if not v else 0)
    n=0
    for mark,mult in [('만',10000),('천',1000),('백',100),('십',10)]:
        if mark in s:
            head,s=s.split(mark,1)
            n+=atom(head,1)*mult
    return n+atom(s,0)

def terms(text):
    text=str(text or '')
    matches=list(MONEY.finditer(text))
    bids={}; ranked=[]; last=0; carry=None; past=False; upgrade=False
    for i,m in enumerate(matches):
        gap=text[last:m.start()]; last=m.end()
        left=re.split(CUT,gap)[-1]
        right=re.split(r'[,;.!?\n]',text[last:matches[i+1].start() if i+1<len(matches) else len(text)],maxsplit=1)[0]
        inherited=carry if left==gap else None
        carry=None
        if PAST.match(right):
            past=True
            continue
        n=number(m.group('p') or m.group('s'))
        if n<=0: continue
        explicit=list(GRADE.finditer(left))
        bare=BARE.search(left)
        contrast=bare and not re.search(r'\b[ABC]\s*to\s*[ABC]\b',left,re.I) and (':' in left[bare.start():] or re.search(r'[,/]|또는|대신|혹은',gap) or any(BARE.search(text[x.end():y.start()]) for x,y in zip(matches,matches[1:])))
        g=bare[1].upper() if contrast else explicit[-1][1].upper() if explicit else inherited
        if i+1<len(matches) and (re.search(r'비싸|비싼',right) or re.match(r'\s*(?:인데|이지만|지만)',right)):
            carry=g
            continue
        per=bool(re.search(r'(?:세트|개|묶음)\s*당\s*(?:단가\s*)?[:=]?\s*$|단가\s*[:=]?\s*$',left) or re.match(r'\s*(?:/\s*(?:세트|개)|(?:세트|개)당)',right))
        total=bool(re.search(r'(?:총액|합계|총\s*금액|총)\s*[:=]?\s*$',left) or re.match(r'\s*(?:총액|합계)',right))
        score=3 if per else -2 if total else 1
        if g and not total:
            bids[g]=n
            if g=='A' and re.search(r'가능하면|가능할\s*경우|가능하다면|최대|까지',left+right): upgrade=True
        ranked.append((score,i,n))
    return {'bid':max(ranked)[2] if ranked else None,'grade_bids':bids,'upgrade_a':upgrade,'discount':bool(re.search(r'할인|깎|에누리|싸게|네고|단골',text) or (past and ASK.search(text))),'a_inquiry_with_b_fallback':bool(bids.get('B') and FALLBACK.search(text))}

def decide(q,prior,unit,request,alternative=False):
    prior=prior or {}; request=request or {}; unit=unit or {}
    t=terms(request.get('text',''))
    t.update({k:request[k] for k in t if k in request})
    grade=str(unit.get('grade','')).upper(); sku=unit.get('sku')
    floor=int(q['floor']); ladder=q.get('ladder',q['price'])
    if isinstance(ladder,dict): ladder=ladder.get(grade,q['price'])
    if not isinstance(ladder,(int,float)): ladder=q['price']
    ladder=max(floor,int(ladder))
    alternative=alternative or bool(sku and prior.get('sku') and prior['sku']!=sku)
    same=not alternative and bool(sku and grade) and prior.get('sku')==sku and str(prior.get('grade','')).upper()==grade
    base=int(prior['price']) if same and prior.get('price') else ladder
    eligible=int(request.get('qty') or 1)>=2 or request.get('returning_verified') is True
    accept=max(floor,(base*95+99)//100)
    low=max(floor,(base*90+99)//100) if eligible else accept
    discount='단골/묶음 할인 적용'
    def out(price,note,kind): return {'price':max(floor,price),'note':note,'kind':kind}
    bids=t.get('grade_bids') or {}
    if grade=='A' and t.get('a_inquiry_with_b_fallback') is True and not alternative:
        return out(ladder,f'A등급 현재 최저가 {ladder:,}원','upgrade')
    bid=None if alternative else bids.get(grade) if bids else t.get('bid')
    if grade=='A' and t.get('upgrade_a') and type(bid) is int and bid>=ladder:
        return out(ladder,'A등급 사다리 가격 적용','upgrade')
    if type(bid) is int and bid>0:
        if bid>=accept: return out(bid,'제시가 수락','accept')
        return out(low,f'최저가 {low:,}원'+(f' ({discount})' if eligible else ''),'counter')
    if eligible and (alternative or t.get('discount')):
        return out(low,discount,'discount')
    return out(ladder,'정가 기준, 2개 이상이나 재방문 시 할인','ineligible_discount' if t.get('discount') and not eligible else 'list')

def run(args,kit):
    op=args.get('op')
    if op=='terms': return terms(args.get('text',''))
    if op=='decide': return decide(args['q'],args.get('prior'),args.get('unit'),args.get('request'),args.get('alternative',False))
    raise ValueError('op must be terms or decide')
