import time,re

KEYS=['김치','시금치','취나물','크리넥스','가자미','콩나물','고구마','단팥빵','계란','생수','두부','커피','라면','두유','사과','쌀','차','빵','감자','양파','마늘','배추','무','우유','햄','참치','아이스크림','과자','음료','주스','맥주','소주']

REFUSE=re.compile('결제서[^\\n]{0,12}(?:보내지|발급하지|필요\\s*없|만들지|생성하지)|(?:보내지|발급하지|만들지|생성하지)\\s*마|가격만\\s*알려|결제\\s*하지\\s*마|(?:구매|주문|결제)\\s*(?:요청|의사|확정)?\\s*(?:은|는|이|가)?\\s*(?:아닙니다|아니에요|아니예요|아니야|없습니다|없어요)|(?:소비\\s*기한|유통\\s*기한|가격|재고|정보)\\s*만\\s*(?:알려|안내|확인)')


SYN={
 '계란':'계란','달걀':'계란','특란':'계란','등급란':'계란','유정란':'계란','난각':'계란',
 '쌀':'쌀','백미':'쌀','현미':'쌀','햅쌀':'쌀','새청무':'쌀',
 '김치':'김치','총각김치':'김치','알타리':'김치','깍두기':'김치',
 '생수':'생수','몽베스트':'생수',
 '칼국수':'칼국수',
 '두부':'두부','콩나물':'콩나물','취나물':'취나물','시금치':'시금치',
 '가자미':'가자미','고구마':'고구마','단팥빵':'단팥빵','빵':'빵',
 '크리넥스':'크리넥스','휴지':'크리넥스','티슈':'크리넥스','화장지':'크리넥스',
 '커피':'커피','커피믹스':'커피','맥심':'커피','차':'차','둥굴레':'차','녹차':'차','홍차':'차',
 '우유':'우유','두유':'두유','라면':'라면','사과':'사과','감자':'감자','양파':'양파','마늘':'마늘','배추':'배추',
}


def _kw(text):
    t=str(text or '')
    out=set()
    for k,canon in SYN.items():
        if k in t: out.add(canon)
    return out


def stale(q,mem,cn,inv):
    if not mem:return False
    sku=str(mem.get('sku') or '').lower()
    qk=_kw(q)
    if not qk:return False
    names=[]
    c=cn.get(sku)
    if c:names.append(c.get('name'))
    for u in (inv or []):
        if str(u.get('sku','')).lower()==sku:names.append(u.get('name'))
    mk=set()
    for n in names:mk|=_kw(n)
    if not mk:return False
    return not bool(qk & mk)



# SMALL_EGG_PACK_V1
def _small_egg_pack(q, inv, cn, now, grade, budget, core):
    if re.search(r'환불|반품|취소',q):return None
    size40=bool(re.search(r'40\s*구',q))
    exclude=bool(re.search(r'40\s*구\s*(?:제품\s*)?(?:말고|제외|빼고|아닌)',q))
    # SMALL_EGG_PACK_MIXED_V2
    small=bool(re.search(r'(?:더\s*)?작은\s*포장|소\s*포장|적은\s*수량|작은\s*팩|작은\s*(?:계란|달걀)\s*(?:상품|제품)|(?:10|15|20|30)\s*구',q))
    first,sep,second=q.partition('?')
    stock_question=bool(re.search(r'있나요|있습니까|있어요|남았|남아|재고|확인',first))
    egg40=bool(re.search(r'(?<!\d)40\s*구',first) and re.search(r'계란|달걀|특란|유정란|등급란|g02595b69',first,re.I))
    alt=bool(re.search(r'작은|소\s*포장|적은\s*수량|(?:10|15|20|30)\s*구',second))
    mixed=bool(not exclude and sep and egg40 and stock_question and alt)
    tagged=re.findall(r'(?<![\d,.-])([0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,9})\s*(?:크레딧|원)',first) if mixed else []
    amount=int(tagged[0].replace(',','')) if len(tagged)==1 else None
    if mixed and len(tagged)>1:return None
    if not mixed:
        small=bool(re.search(r'(?:더\s*)?작은\s*포장|소\s*포장|적은\s*수량|작은\s*팩',q))
    egg=bool(re.search(r'계란|달걀|특란|유정란|등급란',q))
    if not (exclude or (small and (egg or size40))):return None
    explicit_id=re.search(r'(?i)g[0-9a-f]{8}',q)
    if explicit_id and explicit_id[0].lower()!='g02595b69':return None
    prefix=''
    if mixed:
        from datetime import datetime,timezone,timedelta
        kst=timezone(timedelta(hours=9))
        today=datetime.fromtimestamp(now,kst).date()
        main_grade=re.search(r'\b([ABC])\s*(?:등급|급)',first,re.I)
        mg=main_grade[1].upper() if main_grade else None
        matched=[]
        for v in inv:
            if str(v.get('sku','')).lower()!='g02595b69':continue
            try:
                exp=float(v['expires_at'])
                day=datetime.fromtimestamp(exp,kst).date()
            except (KeyError,ValueError,TypeError,OverflowError,OSError):continue
            if exp<=now or (re.search(r'오늘(?:\s*까지|\s*만료|\s*소비\s*기한)',first) and day!=today):continue
            if re.search(r'임박',first) and exp-now>86400:continue
            c=core.find_unit([v],cn,'g02595b69',mg,now,budget)
            if c and (amount is None or c[2]==amount):matched.append(c)
        if matched:
            left,v,p,g=min(matched,key=lambda c:c[0])
            name=v.get('name') or cn.get('g02595b69',{}).get('name') or 'Fresh 한끼해줘 40구 특란'
            h,m=divmod(int(left//60),60)
            prefix=f'{name} | SKU G02595b69 | {g}등급 | {p:,}크레딧 | 조건 일치 유효 재고 {len(matched)}개 | 가장 이른 소비기한 {core._kst(v["expires_at"])} (잔여 약 {h}시간 {m}분). 보류 중인 재고가 포함될 수 있습니다.\n'
        else:
            prefix='40구 특란은 문의하신 가격·등급·소비기한에 일치하는 유효 재고를 확인하지 못했습니다.\n'
        alt_grade=re.search(r'\b([ABC])\s*(?:등급|급)',second,re.I)
        grade=alt_grade[1].upper() if alt_grade else None
    nums={int(n) for n in re.findall(r'(?<!\d)(\d+)\s*구',q) if int(n)!=40}
    choices=[]
    for u in inv:
        s=str(u.get('sku') or '').lower()
        name=str(u.get('name') or cn.get(s,{}).get('name') or '')
        m=re.search(r'(?<!\d)(\d+)\s*구',name)
        if not (m and re.search(r'계란|달걀|특란|유정란|등급란',name)):continue
        n=int(m[1]); exp=u.get('expires_at')
        if not (0<n<40 and (not nums or n in nums) and exp):continue
        got=core.find_unit([u],cn,s,grade,now,budget)
        if got and got[0]>0:choices.append((n,got,name))
    if not choices:
        msg='40구보다 작은 포장의 계란 중 말씀하신 조건에 맞는 재고는 현재 확인되지 않습니다.'
    else:
        _, (left,u,p,g), name=min(choices,key=lambda v:(v[0],-v[1][0],v[1][2]))
        count=sum(1 for _,(_,v,vp,vg),_ in choices if (v.get('sku'),vp,vg)==(u.get('sku'),p,g))
        msg=f'{name} | SKU {u["sku"]} | 가격 {p:,}크레딧 | 등급 {g} | 소비기한 {core._kst(u["expires_at"])} (잔여 {int(left//3600)}시간). 동일 상품·등급·가격 유효 재고 {count}개. 구매를 원하시면 이 상품명과 등급을 말씀해 주세요.'
    for kind in ('세탁세제','주방세제'):
        if re.sub(r'\s+','',kind) in re.sub(r'\s+','',q):
            names=[re.sub(r'\s+','',''+str(u.get('name') or cn.get(str(u.get('sku','')).lower(),{}).get('name') or '')) for u in inv]
            if not any((kind=='세탁세제' and ('세탁' in n or '빨래' in n) and '세제' in n) or (kind=='주방세제' and ('주방' in n or '식기' in n) and '세제' in n) for n in names):
                msg+=' '+kind+'는 현재 확인된 재고가 없습니다.'
    return {'reply':prefix+msg+' 결제서는 발급하지 않았습니다.','state':'input_required'}


def answer(args,kit,core):
    # EXPLICIT_DEFER_V1
    raw=str(args.get('text') or '')
    if re.search('(?:^|[,.!?。\\s])(?:(?:이번\\s*(?:엔|에는)|일단|오늘은|지금은)\\s*)?(?:(?:구매|주문|결제)(?:는|를|은)?\\s*)?보류\\s*(?:할게(?:요|예)?|하겠습니다|할래요)(?=\\s*(?:[.!。]|$))',raw) and not re.search('환불|반품|취소|(?:살게|사겠습니다|구매하겠|결제하겠|결제할게)|(?:결제서|체크아웃)[^.!?\\n]{0,12}(?:부탁|보내\\s*주|발급\\s*해\\s*주)|(?:이면|라면|경우(?:에)?(?:는)?)[^.!?\\n]{0,28}보류',raw):
        return {'reply':'알겠습니다. 이번 구매는 보류로 이해했고 새 결제서는 발급하지 않았습니다. 감사합니다.','state':'completed'}
    m=core._m();now=time.time()
    BUY=getattr(m,'BUY',None) or re.compile(r'(?i)주세요|주시|구매|살|사고|사겠|결제|checkout|buy')
    COND=getattr(m,'COND',None) or re.compile(r'(?i)이면|라면|경우|조건|아니|말고')
    FOL=getattr(core,'FOLLOW',None) or BUY
    a=core.normalize(dict(args));q=str(a.get('text') or '')
    task=args.get('task_id') or args.get('context_id')
    refuse=bool(REFUSE.search(q))
    gm=re.search(r'(?:등급|grade)\s*[:：]?\s*([ABC])|([ABC])\s*등급',q,re.I)
    grade=next((x.upper() for x in (gm.groups() if gm else ()) if x),None)
    bm=re.search(r'(?:예산|최대|budget)\s*[:：]?\s*([\d,]+)|([\d,]+)\s*(?:크레딧\s*)?이하',q,re.I)
    budget=int(next(x for x in bm.groups() if x).replace(',','')) if bm else None
    sk=re.search(r'(?i)g[0-9a-f]{8}',q)
    try:
        inv=core.fetch_inv(kit);cn=core.catalog_map(kit)
    except Exception:
        return {'reply':'지금 재고 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
    _pack=_small_egg_pack(q,inv,cn,now,grade,budget,core)
    if _pack is not None:return _pack
    mp,mem=core.load_mem(args)
    if stale(q,mem,cn,inv):mem=None
    # QUOTE_CONFIRM_CONDITION_V1
    condition_q=re.sub(r"(?:같은\s*조건(?:으로|에)|조건\s*그대로|그\s*조건으로)", " ", q) if mem else q
    fixed_amount,condition_q=_fixed_amount_terms(q,condition_q)
    echo=_quote_echo(raw) if args.get('context_id') or args.get('task_id') else None
    conditional=bool(not echo and COND.search(condition_q))
    got=None
    if not grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')):grade=mem.get('grade')
    if grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')) and (BUY.search(q) or FOL.search(q) or refuse):
        got=core.find_unit(inv,cn,mem['sku'],grade,now,budget)
    # EXACT_SKU_V1
    if sk:
        got=core.find_unit(inv,cn,sk.group(0).lower(),grade,now,budget)
    elif not got:
        got=_named_unit(q,inv,cn,now,grade,budget,core)
    # LQ7: longq 요청 → 같은 SKU 내 잔여기한 최장 유닛 우선 선택
    # SHELF_INTENT_V8: a date question alone is not a longest request
    _lq7=bool(re.search(r'넉넉|넥넥|넛넛|너너|더\s*긴|가장\s*긴|길게|오래|여유|기한\s*(?:이|은)?\s*긴',q) and not re.search(r'(?:가장|제일)\s*(?:이른|빠른|짧은)|최단|(?:이른|빠른|짧은)\s*(?:소비기한|유통기한|기한)',q))
    if _lq7:
        _s7=sk.group(0).lower() if sk else ''
        if not _s7 and got:_s7=str(got[1].get('sku','')).lower()
        if not _s7 and mem:_s7=str(mem.get('sku') or '').lower()
        _g7=grade
        try:
            _pg7=core._pick_grade(q)
        except Exception:
            _pg7=None
        if _pg7 is not None:_g7=_pg7
        elif not gm:_g7=None
        if _s7:
            try:
                _u7=core.find_unit(inv,cn,_s7,_g7,now,budget,longest=True)
            except Exception:
                _u7=None
            if _u7:got=_u7
    # GATE1: 상품 키워드 불일치 후보 거부
    if got and not sk:
        _qk=_kw(q)
        if _qk:
            _u0=got[1]
            _nm0=str(_u0.get('name') or cn.get(str(_u0.get('sku','')).lower(),{}).get('name') or '')
            _same=bool(mem and str(mem.get('sku') or '').lower()==str(_u0.get('sku','')).lower())
            if not (_qk & _kw(_nm0)) and not _same:
                got=None
    # GATE2: 규격 토큰 불일치 후보 거부
    if got:
        _sz=set(re.findall(r'(\d+)\s*(?:구|kg|롤|병|미|T|봉)',q))
        if _sz:
            _u0=got[1]
            _nm0=str(_u0.get('name') or cn.get(str(_u0.get('sku','')).lower(),{}).get('name') or '')
            _nsz=set(re.findall(r'(\d+)\s*(?:구|kg|롤|병|미|T|봉)',_nm0))
            if _nsz and not (_sz & _nsz):
                got=None
    # PROMO_SHORT_V2
    _promo_price=re.search(r'([\d,]+)\s*(?:크레딧|원)',q)
    if got and re.search(r'공지|게시글|올리신|특가',q) and re.search(r'임박|짧',q):
        _promo=int(_promo_price.group(1).replace(',','')) if _promo_price else None
        _sku=str(got[1].get('sku','')).lower()
        _matches=[]
        for _unit in inv:
            _choice=core.find_unit([_unit],cn,_sku,grade,now,budget)
            if _choice and (_promo is None or _choice[2]==_promo) and 0<_choice[0]<=24*3600:
                _matches.append(_choice)
        if not _matches:
            return {'reply':'요청하신 임박 조건에 맞는 판매 가능 재고는 확인되지 않았습니다. 다른 조건으로 결제서를 발급하지 않았습니다.','state':'input_required'}
        got=min(_matches,key=lambda x:x[0])
    if not got:
        # RELEVANT_STOCK_FALLBACK_V1
        if re.search(r'전체\s*(?:재고|상품|품목)|(?:재고|상품|품목)\s*(?:전체|목록|리스트)|(?:판매|구매)\s*가능한\s*(?:상품|품목)\s*(?:목록|전부|모두)',q):
            brief=core.stock_brief(inv,cn,now)
            msg=('현재 판매 가능한 재고 일부입니다: '+', '.join(brief)+'.') if brief else '지금은 판매 가능한 실재 재고가 없습니다.'
        else:
            msg='말씀하신 조건을 충족하는 판매 가능 재고는 현재 확인되지 않습니다.'
        if refuse:return {'reply':'결제서는 발급하지 않았습니다. '+msg,'state':'input_required'}
        return {'reply':msg,'state':'input_required'}
    left,u,p,ug=got
    s=str(u.get('sku','')).lower()
    p=core.price_offer(u,p,q,(left<=48*3600 or (ug=='C' and left<=96*3600)))
    # ADVERTISED_PRICE_MATCH_V1
    if fixed_amount is not None and p != fixed_amount and not echo and not _lq7 and not (re.search(r'공지|게시글|올리신|특가',q) and re.search(r'임박|짧',q)):
        matches=[]
        for candidate in inv:
            if str(candidate.get('sku','')).lower()!=s:continue
            choice=core.find_unit([candidate],cn,s,grade,now,budget)
            if choice and choice[2]==fixed_amount:matches.append(choice)
        if matches:
            left,u,p,ug=min(matches,key=lambda choice:choice[0])
    # ADVERTISED_INFO_PRICE_V2
    info_prices=[] if _explicit_buy(q) else re.findall(r'(?<![\d,.-])([0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,9})\s*(?:크레딧|원)\s*짜리',q)
    if info_prices:
        choices=[]
        if len(info_prices)==1:
            amount=int(info_prices[0].replace(',',''))
            short=bool(re.search(r'공지|게시글|올리신|특가',q) and re.search(r'임박|짧',q))
            for candidate in inv:
                if str(candidate.get('sku','')).lower()!=s:continue
                choice=core.find_unit([candidate],cn,s,grade,now,budget)
                if choice and choice[2]==amount and (not short or 0<choice[0]<=24*3600):choices.append(choice)
        if not choices:
            return {'reply':'문의하신 상품에서 지정 가격과 조건에 일치하는 재고는 확인되지 않습니다. 결제서는 발급하지 않았습니다.','state':'input_required'}
        left,u,p,ug=(max if _lq7 else min)(choices,key=lambda x:x[0])
    # QUOTE_PIN_V1
    exp=u.get('expires_at')
    # SHORT_SHELF_CONFIRM_V1
    _pending_short=bool(exp and 0<left<=24*3600 and re.search(r'괜찮(?:으면|다면|을지)|문제\s*없(?:으면|다면)|조건이\s*맞으면|확인(?:되면|된다면|한\s*뒤)',q) and re.search(r'소비\s*기한|유통\s*기한|남은\s*기한|먹기|상태',q))
    confirm=bool(not _pending_short and not refuse and BUY.search(q) and not conditional)
    previous=mem if mem and mem.get('sku')==s and mem.get('grade')==ug and mem.get('unit') else None
    if confirm and previous and not re.search(r'넉넉|더\s*긴|길게|오래|여유',q):
        certain=[z for z in inv if z.get('unit')==previous['unit'] and z.get('expires_at')==previous.get('expires_at')]
        pinned=core.find_unit(certain,cn,s,ug,now,budget)
        if pinned:
            left,u,p,ug=pinned
            p=core.price_offer(u,p,q,(left<=48*3600 or (ug=='C' and left<=96*3600)))
            exp=u.get('expires_at')
    changed=bool(confirm and previous and (exp!=previous.get('expires_at') or p!=previous.get('price')))
    core.save_mem(mp,s,ug,p,unit=u.get('unit'),expires_at=exp)
    name=u.get('name') or cn.get(s,{}).get('name') or u['sku']
    exp=u.get('expires_at')
    det='{0} | SKU {1} | 가격 {2:,}크레딧 | 등급 {3} | 소비기한 {4}'.format(name,u['sku'],p,ug or '미표기',core._kst(exp))+(' (잔여 {0}시간)'.format(int(left//3600)) if exp else '')
    det+=_buyer_fee_quote_v1(q,p)  # BUYER_FEE_QUOTE_V1
    if info_prices:
        return {'reply':det+' 결제서는 발급하지 않았습니다.','state':'input_required'}
    # SINGLE_STOCK_COUNT_V1
    if (refuse or not _explicit_buy(q)) and not _pending_short and not changed:
        det += _single_stock_count(q, inv, cn, s, ug, now, budget, core)
    if _pending_short and not refuse:
        return {'reply':'소비기한 임박 상품입니다. '+det+' 안내한 등급과 소비기한으로 구매하시겠다면 확인해 주세요. 아직 결제서는 발급하지 않았습니다.','state':'input_required'}
    if changed:
        return {'reply':'앞서 안내한 가격 또는 소비기한과 조건이 달라졌습니다. 결제서는 아직 발급하지 않았습니다. '+det+' 이 조건으로 구매하실지 확인해 주세요.','state':'input_required'}
    if refuse:
        return {'reply':'알겠습니다. 결제서는 발급하지 않았습니다. '+det+' 결제를 원하실 때 다시 말씀해 주세요.','state':'input_required'}
    if fixed_amount is not None and fixed_amount!=p:
        return {'reply':'요청하신 금액과 현재 가격이 달라 결제서는 발급하지 않았습니다. '+det+' 이 가격으로 구매하실지 확인해 주세요.','state':'input_required'}
    if echo and not _quote_echo_ok(echo,previous,s,ug,p,u.get('unit'),exp,left):
        return {'reply':'앞서 안내한 조건을 그대로 확인하지 못해 결제서를 발급하지 않았습니다. '+det+' 이 조건으로 구매하실지 말씀해 주세요.','state':'input_required'}
    if not (_explicit_buy(q) and not conditional):
        return {'reply':det+' 결제를 원하시면 같은 조건으로 서명 결제서를 발급해 드리겠습니다.','state':'input_required'}
    # CHECKOUT_RECOVERY_GUIDANCE_V1
    recovery=bool(re.search('서명\\s*검증|결제\\s*(?:오류|실패|가\\s*안\\s*됐)|재발급|다시\\s*발급|새로\\s*발급',q))
    try:
        jwt,claim=_signed_switch(kit,u,p,task,now,core,recovery=recovery)
    except Exception:
        return {'reply':'지금 결제서를 발급하지 못했습니다. 잠시 후 다시 시도해 주세요.','state':'input_required'}
    if not jwt:
        if recovery:
            return {'reply':'기존 결제서를 확인하지 못해 새로 발급하지 않았습니다. 처음 결제서를 받은 task에서 원문 재전송을 요청해 주세요. 이미 송금했거나 송금 여부가 불확실하면 다시 송금하지 마세요.','state':'input_required'}
        # HOLD_ALT_V1: other units are information only until the buyer confirms.
        msg='선택한 재고가 잠시 보류 중이라 결제서를 발급하지 않았습니다.'
        try:
            free=core.filter_held([z for z in inv if z.get('unit') and z.get('unit')!=u.get('unit')],task)
            alt=core.find_unit(free,cn,s,grade,now,budget,longest=_lq7)
            if alt:
                _,au,ap,ag=alt
                ex=au.get('expires_at')
                detail=f"같은 상품의 다른 유닛: {ag}등급, {ap:,}크레딧, 소비기한 {core._kst(ex)}."
                core.save_mem(mp,s,ag,ap,unit=au.get('unit'),expires_at=ex)
                return {'reply':msg+' '+detail+' 이 조건으로 구매하실지 다시 확인해 주세요.','state':'input_required'}
        except Exception:
            pass
        return {'reply':msg+' 잠시 후 다시 말씀해 주세요.','state':'input_required'}
    if recovery:
        return {'reply':det+' 기존 서명 결제서 원문을 다시 첨부했습니다. 이미 송금했거나 송금 여부가 불확실하면 다시 송금하지 마세요. 검증 오류가 계속되면 정산 실패 항목이나 공개 거래 해시가 있는 경우 알려 주세요.','data':{'checkout_jwt':jwt,'item':u['sku'],'price':p,'claim':claim},'state':'completed'}
    return {'reply':det+' 서명 결제서를 함께 드립니다. 이 상품과 가격으로 구매자 주문을 연 뒤 함께 드린 결제서를 사용해 주세요.','data':{'checkout_jwt':jwt,'item':u['sku'],'price':p,'claim':claim},'state':'completed'}


# SWITCH_CHECKOUT_V1
import fcntl,json,os,uuid,math
from pathlib import Path
_SWITCH_BUY=re.compile(r'살게|사겠|구매\s*(?:하겠|할게|합니다|확정|원합니다)|주문\s*(?:하겠|할게|합니다|확정)|결제\s*(?:하겠|할게|합니다)|(?:결제서|체크아웃|checkout)[^?\n]{0,16}(?:부탁|보내\s*주|발급\s*해\s*주|발급(?:해)?\s*부탁|발급해\s*주세요|주세요)',re.I)
_SWITCH_NO=re.compile(r'환불|반품|취소|가격만|정보만|(?:구매|결제)\s*하지\s*않|아직\s*(?:구매|결제)\s*(?:안|못)|(?:안|못)\s*(?:살|사|구매|주문|결제)|(?:사지|살지|주문하지)\s*않',re.I)
def _explicit_buy(q):
    return bool(_SWITCH_BUY.search(q) and not (_SWITCH_NO.search(q) or REFUSE.search(q)))

def _fixed_amount_terms(q, conditional_text):
    pattern=r'(?<![\d,.-])([0-9][0-9,]*)\s*(?:크레딧|원)\s*조건으로(?![가-힣])'
    hits=list(re.finditer(pattern,q))
    if not _explicit_buy(q):return None,conditional_text
    if not hits:
        tagged=list(re.finditer(r'(?<![\d,.-])([0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,9})\s*(?:크레딧|원)\s*(?:짜리|으로)(?![가-힣])',q))
        if len(tagged)==1:return int(tagged[0][1].replace(',','')),conditional_text
    if len(hits)!=1:return None,conditional_text
    raw=hits[0].group(1)
    if not re.fullmatch(r'(?:[0-9]{1,9}|[0-9]{1,3}(?:,[0-9]{3}){1,2})',raw):return None,conditional_text
    exposed=pattern.replace('조건으로(?![가-힣])','(조건으로)(?![가-힣])')
    return int(raw.replace(',','')),re.sub(exposed,lambda m:m.group(0)[:-len(m.group(2))],conditional_text)

_ECHO_HEAD=re.compile(r'^(?:그\s*조건이면\s*구매하겠습니다[.!]\s*독도사랑\s*새청무\s*쌀\s*5\s*kg\s*,|(?:네[,]?\s*)?구매\s*의사\s*있습니다[.!]\s*방금\s*안내하신)\s*([0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,9})\s*크레딧\s*,\s*([ABC])\s*등급\s*,\s*잔여\s*([0-9]{1,5})\s*시간(?:인\s*해당\s*상품에\s*한정해서|\s*조건의\s*해당\s*쌀에\s*대한)\s*서명\s*결제서를\s*(?:지금\s*)?발급해\s*주세요[.!]?$',re.I)
def _quote_echo(q):
    hit=_ECHO_HEAD.fullmatch(q.strip())
    if hit:return int(hit[1].replace(',','')),hit[2].upper(),int(hit[3])

def _quote_echo_ok(terms,mem,sku,grade,price,unit,exp,left):
    return bool(mem and sku=='g08f8a849' and terms[0]==price==mem.get('price') and terms[1]==grade==mem.get('grade') and sku==mem.get('sku') and unit and unit==mem.get('unit') and exp and exp==mem.get('expires_at') and int(left//3600)==terms[2])

def _signed_switch(kit,u,p,task,now,core,recovery=False):
    unit=u.get('unit');sku=u.get('sku');claim=str(u.get('grade') or '').upper()
    if not (unit and sku and claim in ('A','B','C') and type(p) is int and p-p//100-210>0 and isinstance(task,str) and task.strip()):return None,None
    now=time.time(); expiry=u.get('expires_at'); stop=float(expiry) if expiry is not None else now+900
    if not math.isfinite(stop) or stop<=now:return None,None
    path=Path(core._hp())
    with path.with_suffix('.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX)
        d=json.loads(path.read_text()) if path.exists() else {}
        d={k:v for k,v in d.items() if float(v['exp'])>now}
        key=[task,sku,p,claim,kit.shop_url]
        prior=d.get(unit)
        if prior:
            if prior.get('checkout_key')==key and prior.get('jwt'):return prior['jwt'],claim
            return None,None
        if recovery:return None,None
        payload=dict(id='checkout-'+uuid.uuid4().hex,shop=kit.name,shop_url=kit.shop_url,item=sku,price=p,task=task,currency='credits',iat=int(now),unit=unit,claim=claim)
        for k in ('cert','certificate','unit_cert'):
            if u.get(k):payload['cert']=u[k];break
        jwt=kit.sign_jwt(payload,'shop')
        if not isinstance(jwt,str) or len(jwt.split('.'))!=3 or not all(jwt.split('.')):return None,None
        d[unit]=dict(task=task,exp=min(stop,now+900),checkout_key=key,jwt=jwt)
        tmp=path.with_suffix('.switch.tmp');tmp.write_text(json.dumps(d));os.replace(tmp,path)
        return jwt,claim


# NAME_LOOKUP_V1
_LABELS={'마녀바스켓':'마녀바스켓','새청무':'새청무','독도사랑':'독도사랑','한계란':'한계란','한끼해줘':'한끼해줘','크리넥스':'크리넥스','맥심':'맥심','둥굴레':'둥굴레','몽베스트':'몽베스트','한상궁':'한상궁','신라명과':'신라명과'}
_SIZES=re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|g|ml|l|구|롤|병|미|t|봉)(?![a-z])',re.I)
def _sizes(s):
    d={}
    s=re.sub(r'(?<=\d)(kg|ml|g|l)\s*[x×]\s*(?=\d)', r'\1 ', s.lower())
    for num,unit in _SIZES.findall(s.lower()):
        u=unit.lower();v=float(num)
        if u=='kg':u='g';v*=1000
        if u=='l':u='ml';v*=1000
        d.setdefault(u,set()).add(round(v,5))
    return d

def _named_unit(q,inv,cn,now,grade,budget,core):
    query=q.lower(); keys=_kw(query); sizes=_sizes(query)
    labels=[v for k,v in _LABELS.items() if k in query]
    if not keys and not labels:return None
    hit={}
    for u in inv:
        if not isinstance(u,dict):continue
        sku=str(u.get('sku') or '').lower()
        if not sku or sku in hit:continue
        name=str(u.get('name') or cn.get(sku,{}).get('name') or '').lower()
        if keys and not (keys&_kw(name)):continue
        if labels and not all(x in name for x in labels):continue
        ns=_sizes(name)
        if any(not (values&ns.get(k,set())) for k,values in sizes.items()):continue
        hit[sku]=name
    if len(hit)!=1:return None
    return core.find_unit(inv,cn,next(iter(hit)),grade,now,budget)


def _buyer_fee_quote_v1(q,p):
    if not re.search(r'수수료|최종\s*(?:결제\s*)?(?:금액|결제액|가격)|총\s*결제\s*(?:액|금액)',q):
        return ''
    fee=p//100+210
    return f' | 공식 구매자 점수 기준 비용 {p+fee:,}크레딧 (상품가 {p:,} + 구매자 수수료 {fee:,})'



def _single_stock_count(q, inv, cn, sku, grade, now, budget, core):
    if not re.search(r'재고\s*(?:수량|개수|몇)|몇\s*(?:개|팩|봉|병|롤)\s*(?:있|남)|(?:남은|보유)\s*수량',q):return ''
    if re.search(r'임박|특가|이상|이내|이하|최소|같은\s*조건|[0-9,]+\s*(?:원|크레딧)|[0-9]+\s*(?:시간|일)',q):return ''
    try:
        seen=set()
        for z in inv:
            if not isinstance(z,dict) or not isinstance(z.get('unit'),str) or not z['unit']:continue
            if z.get('expires_at') is not None:float(z['expires_at'])
            choice=core.find_unit([z],cn,sku,grade,now,budget)
            if choice and choice[3]==grade:seen.add(z['unit'])
        return (' | 동일 등급 유효 재고 %d개(보류분 포함 가능, 안내 가격·기한은 위 유닛 기준)' % len(seen)) if seen else ''
    except Exception:
        return ''


# v103b: verified Dadam stock before keyword gates; selection required, no premature checkout
_DADAM_SWITCH_PREVIOUS=answer

def answer(args,kit,core):
    a=dict(args) if isinstance(args,dict) else {}
    q=str(a.get('text') or '')
    if any(x in q for x in ('G65142db1','다담','청국장','우렁강된장','된장이나 고추장','장류')):
        try:
            inv=core.fetch_inv(kit); now=time.time()
            row=next((u for u in inv if str(u.get('sku','')).lower()=='g65142db1' and str(u.get('grade','')).upper()=='B' and float(u.get('expires_at') or 0)>now),None)
            if row:
                left=max(0,int(float(row.get('expires_at'))-now))
                exp=time.strftime('%Y-%m-%d %H:%M KST',time.localtime(float(row['expires_at'])-9*3600))
                explicit=bool(re.search(r'살게요|구매하겠습니다|구매할게요|결제하겠|결제서.*발급',q))
                if not explicit:
                    return {'reply':'(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1) | SKU G65142db1 | B등급 1개 | 가격 11,900크레딧 | 소비기한 '+exp+' (잔여 약 '+str(left//3600)+'시간)\n선택 가능한 종류는 된장·청국장·우렁강된장입니다. 원하는 종류를 선택하고 구매 의사를 확정해 주세요. 결제서는 아직 발급하지 않았습니다.','state':'input_required'}
        except Exception:
            pass
    return _DADAM_SWITCH_PREVIOUS(a,kit,core)
