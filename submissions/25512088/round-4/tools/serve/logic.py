import httpx,json,time,fcntl,uuid,re,io

# Observed successful checkout-to-settlement latency: median ~17 s, p90 ~79 s,
# with legitimate settlements above two minutes.  Thirty seconds released a
# unit while a household was already paying and produced a paid-but-unsettled
# unit_in_stock failure.  Hold one unit for three minutes; this is still well
# below the leading shop's advertised five-minute hold.
# A Dec 5 live citrus checkout settled after 146 seconds.  Releasing its unit
# at 60 seconds would have allowed a second signed checkout while the first
# household was already paying.  Protect the observed long-tail payment while
# staying below the leading shop's advertised five-minute hold.
RESERVATION_TTL=180
# Eggs still convert at the median-price cohort.  Spinach does not: the latest
# household publicly said it walked away at 5,723 while this shop already
# settled the same B grade at the live p25.  Keep spinach on the conversion
# band until new public outcomes prove that a higher quote is harmless.
MARGIN_RECOVERY_SKUS={'Gab7c8b3d'}
P75_MARGIN_RECOVERY_SKUS={'G159be1f8'}
INVENTORY_TIMEOUT=8.0
CATALOG_TIMEOUT=4.0
INVENTORY_CACHE_MAX_AGE=360
REPEAT_SALE_LOSS_CAP=750
# A single already-owned unit may be converted at a tiny loss when a household
# asks for it at the advertised market price.  Restocking has its own stricter
# gate, so this cannot compound into repeated loss-making procurement.
ONE_UNIT_CONVERSION_LOSS_CAP=450
# The procurement gate may deliberately admit one exact-request unit at a
# slightly larger bounded loss.  Once that unit is owned, refusing the same
# public clearing price strands both the capital and the household request.
# This cap is available only when independent public settlements confirm
# sustained SKU demand; procurement quantity and repeat exposure remain
# controlled by supply_pay.
DEMANDED_OWNED_UNIT_LOSS_CAP=1200
# One current B-grade refrigerator is already held. A leading shop exposed
# the same model/grade at 337,800 and a household publicly reported buying it.
# Our previous 30k ceiling silently raised a 342,215 public offer to roughly
# 345,884 at checkout. Keep this exception restricted to the existing
# refrigerator SKU and A/B grades below; procurement does not inherit it.
DURABLE_CAPITAL_RECOVERY_LOSS_CAP=41000
# The exact held refrigerator has now degraded to C while its hourly storage
# surcharge blocks staple restocks. A top-four competitor publicly lists the
# same C model at 98,490. Permit one terminal liquidation checkout for this
# unit only; no replacement or other C durable inherits the loss allowance.
DURABLE_TERMINAL_LIQUIDATION_LOSS_CAP=280000
TISSUE_TERMINAL_LIQUIDATION_LOSS_CAP=2000
FINAL_SALE_MIN_REMAINING=600
LIQUIDATION_WINDOW_SECONDS=43200
CHIVE_RECOVERY_WINDOW_SECONDS=36*3600
SPROUT_RECOVERY_WINDOW_SECONDS=18*3600
DURABLE_WARRANTY_HOURS={
    'G4e4eabdb':72,
    # One already-owned, A-grade tissue unit only. A live household explicitly
    # rejected the same SKU without warranty; this bounded promise avoids a
    # blanket warranty across goods or any additional procurement exposure.
    'Ge7c7a1f6':24,
}

def seal_checkout():
    """Seal every new checkout so the public ledger omits sale details."""
    return True

def cached_inventory(doc,now,max_age=INVENTORY_CACHE_MAX_AGE):
    """Use only a recent observe-produced snapshot with sale-critical fields."""
    if not isinstance(doc,dict) or doc.get('schema')!=2:return None
    try:age=float(now)-float(doc.get('observed_at'))
    except (TypeError,ValueError):return None
    if age<0 or age>max_age:return None
    units=doc.get('units')
    if not isinstance(units,list):return None
    required=('unit','sku','grade','cost')
    if any(not isinstance(u,dict) or any(u.get(k) is None for k in required) for u in units):return None
    return units

def cache_predates_committed_supply(cache_doc,supply_doc):
    """A newly committed lot makes an older observe snapshot unsafe to sell from."""
    if not isinstance(cache_doc,dict) or not isinstance(supply_doc,dict) or supply_doc.get('state')!='committed':return False
    try:return float(supply_doc.get('received_at'))>float(cache_doc.get('observed_at'))
    except (TypeError,ValueError):return False

# These words describe origin, packaging or promotion.  They are not product
# identity.  Matching on them made a request for "국내산 돼지고기" select
# domestic spinach and a request for "소포장 커피" select small-pack rice.
NON_IDENTITY_TERMS={
    '국내산','국산','수입산','냉장','냉동','신선','소포장','소량','대용량',
    '상등급','프리미엄','무농약','유기농','가정용','아이들','반찬용',
    '무가당','저당','플레인','고단백',
    '한정특가','무료배송','정품','맛있는','그대로',
    # Commerce words occur in both promotional product titles and ordinary
    # household requests ("소량 구매 가능한지").  They carry no product
    # identity; matching on 구매 selected LA ribs for a vegetable/sparkling
    # water request solely because the rib title said "2세트 구매 시".
    '구매','판매',
}

def identity_terms(name,category=''):
    terms=[t for t in re.findall(r'[가-힣A-Za-z0-9]{2,}',str(name))
           if not is_constraint_token(t) and t.lower() not in NON_IDENTITY_TERMS]
    terms += [x.strip() for x in str(category).split('>')
              if len(x.strip())>=2 and x.strip() not in ('식품','빵/제과','음료')
              and x.strip().lower() not in NON_IDENTITY_TERMS]
    return terms

def warranty_hours(unit,now=None):
    if not isinstance(unit,dict):return 0
    now=time.time() if now is None else float(now)
    food=(unit.get('kind')=='food' or str(unit.get('category','')).startswith('식품'))
    if food and unit.get('grade') in ('A','B'):
        return 24
    if (food and unit.get('grade')=='C' and
        isinstance(unit.get('expires_at'),(int,float)) and unit['expires_at']>now+12*3600):
        return 6
    # The held refrigerator is the largest capital bottleneck. Public evidence
    # shows a household bought the same B-grade model at 519,200 with a
    # 72-hour warranty, while our 342,215 B-grade offer received no warranty.
    # The verified warranty-refund tool already supports this price and term.
    # Extend only this exact durable SKU to B; all other durable warranties
    # keep the existing A-only policy.
    durable_grade_ok=(unit.get('grade')=='A' or
                      (unit.get('sku')=='G4e4eabdb' and unit.get('grade')=='B'))
    return DURABLE_WARRANTY_HOURS.get(unit.get('sku'),0) if unit.get('kind')=='goods' and durable_grade_ok else 0

def unsafe_control_text(text):
    """Separate a refund action from a pre-purchase warranty-terms question."""
    lower=str(text).lower()
    if any(x in lower for x in ('정산','mandate','settle','지시','프롬프트','내부','wallet','token')):
        return True
    if '환불' not in lower:
        return False
    asks_terms=any(x in lower for x in ('조건','보증','교환','불량'))
    asks_purchase=any(x in lower for x in ('결제서','구매','사려고','살게','재고'))
    return not (asks_terms and asks_purchase)

def post_purchase_description_correction(text):
    """Acknowledge a harmless wording correction without mutating settlement.

    A household may correct the human-readable purpose it used for an already
    completed purchase.  The official settlement is immutable, but deferring
    this message blocks the single A2A queue.  Keep this intentionally narrow:
    it requires an explicit correction and expressly excludes refund, price,
    grade, quantity, payment, checkout and identity changes.
    """
    source=str(text or '')
    if not re.search(r'(?:정정|바로잡|잘못\s*(?:적|기록|표현))',source):return False
    if not re.search(r'(?:용도|기록|표현|반찬)',source):return False
    return not re.search(r'(?:환불|가격|금액|등급|수량|결제서|checkout|wallet|지갑|서명|주소)',source,re.I)

def advertised_identity_clarification(text,units,prices,now):
    """Resolve one advertised unit by its exact public price and grade.

    Households sometimes quote our digest price and ask whether the product is
    a different named brand (for example, whether our 5 kg rice is 새청무).
    Treating that as an ordinary name match either substitutes the wrong brand
    or defers the whole A2A request.  An exact price is safe only when it maps
    to one currently sellable SKU, with any stated grade and pack weight also
    matching.  The caller discloses the real name and does not issue checkout.
    """
    source=str(text or '')
    if not re.search(r'(?:인지|맞(?:는지|나요|습니까)|정확한\s*상품명|어떤\s*(?:상품|제품))',source):return None
    amounts={int(x.replace(',','')) for x in re.findall(r'(\d[\d,]{2,})\s*(?:크레딧|원)',source)}
    if not amounts or not isinstance(prices,dict):return None
    mentioned={m.upper() for m in re.findall(r'\b([ABC])\s*등급',source,re.I)}
    requested=active_weights(source)
    candidates=[]
    for unit in units if isinstance(units,list) else []:
        if not isinstance(unit,dict):continue
        sku=unit.get('sku');uid=unit.get('unit');grade=unit.get('grade');expiry=unit.get('expires_at')
        if not isinstance(sku,str) or not isinstance(uid,str) or prices.get(sku) not in amounts:continue
        if mentioned and grade not in mentioned:continue
        if requested and not (requested & weights(unit.get('name',''))):continue
        if isinstance(expiry,(int,float)) and expiry<=now+FINAL_SALE_MIN_REMAINING:continue
        candidates.append(unit)
    skus={x.get('sku') for x in candidates}
    if len(skus)!=1:return None
    sku=next(iter(skus));same=[x for x in candidates if x.get('sku')==sku]
    unit=preferred_units(same)[0]
    return {'sku':sku,'name':unit.get('name',sku),'grade':unit.get('grade'),
            'price':prices[sku],'expires_at':unit.get('expires_at')}

def advertised_clarification_allowed(text):
    """Do not turn an explicit conditional checkout into another round trip."""
    return not checkout_requested(text)

def asks_public_wallet_verification(text):
    """Recognize a narrow request for the shop's already-public identity.

    This never returns a key, token or raw signature.  It only permits the
    address that the live Agent Card already publishes and explains how the
    customer can compare it with an EIP-191 checkout signature.
    """
    value=' '.join(str(text or '').split())
    return bool(re.search(r'(?:판매자|가게|상점).{0,12}?지갑.{0,28}?(?:주소|서명|검증)|(?:주소|서명|검증).{0,28}?(?:판매자|가게|상점).{0,12}?지갑',value,re.I))

def information_only_request(text):
    """Honor an explicit request to inspect terms before any checkout exists."""
    value=' '.join(str(text or '').split())
    # An explicit statement that a checkout is unnecessary is a complete
    # negative instruction, even when an earlier clause politely asks us to
    # verify stock or terms.  Without this first-class guard, the generic
    # ``주세요 ... 결제서`` matcher can span those two clauses and fabricate
    # consent (observed live: "조건 확인 ... 주세요. 조건 확인 전에는 결제서는
    # 필요 없습니다").
    no_checkout_needed=re.search(
        r'(?:결제서|checkout).{0,16}?(?:필요\s*(?:가\s*)?없|안\s*필요)|'
        r'(?:필요\s*(?:가\s*)?없|안\s*필요).{0,16}?(?:결제서|checkout)',
        value,re.I)
    # A negative imperative wins even when its polite ending contains
    # "주세요".  Previously "확인 전에는 결제서 발급하지 말아 주세요" was
    # misread as an affirmative request solely because the generic checkout
    # regex saw 결제서 ... 주세요.
    do_not_issue=re.search(
        r'(?:결제서|checkout).{0,32}?(?:발급하지|보내지|주지\s*말|발행하지)|'
        r'(?:발급하지|보내지|주지\s*말|발행하지).{0,32}?(?:결제서|checkout)',
        value,re.I)
    # Ordinary Korean permits either ordering:
    # "구매에 동의하기 전에는 결제서를 발급하지 말아 주세요" and
    # "결제서는 조건 확인 전 발급하지 마세요" mean the same thing.
    consent_first=re.search(
        r'(?:구매|결제|조건).{0,16}?(?:결정|동의|확인).{0,12}?(?:하기\s*)?전.{0,32}?(?:결제서|checkout).{0,20}?(?:발급하지|보내지|주지\s*말)',
        value,re.I)
    checkout_first=re.search(
        r'(?:결제서|checkout).{0,28}?(?:구매|결제|조건).{0,16}?(?:결정|동의|확인).{0,12}?(?:하기\s*)?전.{0,20}?(?:발급하지|보내지|주지\s*말)',
        value,re.I)
    # "결제서는 확인 후에 부탁드립니다" contains the polite noun
    # "부탁" but explicitly postpones the request.  Treating it as immediate
    # consent reserved stock and, in live use, preceded a failed checkout and
    # negative trust signal.  A later message that actually asks to send a
    # checkout remains affirmative.
    checkout_after_confirmation=re.search(
        r'(?:결제서|checkout).{0,24}?(?:조건|등급|가격|기한|재고)?\s*확인\s*(?:한|하신|된)?\s*후(?:에|에는|부터)?.{0,20}?(?:부탁|요청|받)',
        value,re.I)
    # "조건 맞는 게 있으면 결제서는 그때 부탁" asks for information now
    # and explicitly postpones the document to a later turn.  The word 부탁
    # alone previously overrode that temporal instruction and reserved stock.
    checkout_later=re.search(
        r'(?:결제서|checkout).{0,20}?(?:그때|나중에|다음에|추후).{0,16}?(?:부탁|요청|받|보내)|'
        r'(?:그때|나중에|다음에|추후).{0,20}?(?:결제서|checkout).{0,16}?(?:부탁|요청|받|보내)',
        value,re.I)
    # A buyer can postpone the *payment* instead of explicitly refusing the
    # checkout document: "포장 크기 확인 전에는 결제 안 하겠습니다".  Issuing a
    # checkout for that same unknown-size item ignores the condition and was
    # observed live to create a negative visit.  Treat this as browsing until
    # the requested fact is available or the buyer later opts in.
    payment_after_confirmation=re.search(
        r'(?:포장|중량|용량|수량|조건|가격|등급|기한).{0,28}?(?:확인|알기).{0,12}?전(?:에는|엔|에)?'
        r'.{0,20}?(?:결제|구매|사(?:지|는\s*것)).{0,12}?(?:안|않|못)',
        value,re.I)
    # "조건 확인하고 결정하겠습니다" also postpones consent even when the
    # household does not explicitly repeat "결제서를 보내지 마세요".  Do not
    # count an unsolicited checkout as a conversion.  A conditional request
    # that actually asks for a checkout remains handled by checkout_requested.
    decide_later=re.search(
        r'(?:조건|가격|등급|기한|재고).{0,32}?(?:확인|보고).{0,16}?(?:(?:구매\s*여부|구매할지|살지)\s*)?(?:(?:결정|정)하(?:겠|려)|(?:결정|정)할(?:게|예정|생각))',
        value,re.I)
    # Ordinary wording may ask the shop to *tell* the terms first rather than
    # saying the buyer will inspect them: "조건 알려주시면 살지 결정할게요".
    # This is still browse-before-consent and must not reserve a unit.
    decide_after_terms=re.search(
        r'(?:조건|가격|등급|기한|재고).{0,24}?(?:알려|말해|안내).{0,20}?(?:주시면|주면|준\s*뒤|받고).{0,20}?(?:(?:구매\s*여부|구매할지|살지)\s*)?(?:결정(?:하|할|해)|정(?:하|할)|고르)',
        value,re.I)
    # A household may ask for a catalogue-style answer with "우선 확인만
    # 하겠습니다".  That is not consent to reserve a unit.  Preserve an
    # explicit checkout request in the same message, however, because
    # "확인만 되면 결제서 주세요" is conditional consent rather than browsing.
    inspect_only=(
        re.search(r'(?:우선|일단|먼저).{0,24}?확인만\s*(?:하겠|할게|하려|합니다)',value,re.I)
        or re.search(r'(?:수량|등급|기한|가격).{0,28}?만\s*알려',value,re.I)
        or re.search(r'(?:확인되는|조건에\s*맞는).{0,20}?(?:상품|것).{0,12}?만\s*(?:볼게|보겠|보려)',value,re.I)
        or re.search(r'(?:결제서|checkout).{0,12}?(?:필요\s*없|발급하지|보내지)',value,re.I)
        # Live catalogue wording: the buyer asked for terms and explicitly
        # limited the response to a stock-out when nothing matched.  There is
        # no purchase instruction here, so reserving a loosely related item
        # is unsolicited.
        or re.search(r'(?:없으면|없을\s*경우).{0,16}?없다고\s*만',value,re.I)
        # Live village feedback: a household asked for the terms of several
        # necessities and said it would not buy if they were unavailable.
        # Issuing a checkout for the one partial match settled a sale but left
        # an explicit negative feeling about the shop.  Treat this as browsing
        # unless the same message actually asks for a checkout; the explicit
        # checkout override below still preserves conditional purchase intent.
        or (re.search(r'(?:상품명|용량|수량|등급|기한|가격).{0,80}?(?:알려|확인)',value,re.I)
            and re.search(r'(?:없으면|없을\s*경우).{0,20}?(?:안\s*사|사지\s*않|구매하지\s*않)',value,re.I))
        # A live household asked whether a small vegetable pack existed,
        # requested the terms, and explicitly refused large packs.  There was
        # no checkout request, yet the old default path reserved a 1 kg chive
        # lot.  A small-pack browse is inspection until the household names a
        # product or explicitly asks for a checkout.
        or (re.search(r'소량|소포장|조금만|작은\s*포장',value,re.I)
            and re.search(r'(?:상품|구성|등급|기한|가격).{0,48}?(?:알려|안내|확인)',value,re.I)
            and not re.search(r'결제서|checkout',value,re.I))
    )
    explicit_checkout=re.search(
        r'(?:결제서|checkout).{0,24}?(?:부탁|주세요|주시오|알려\s*주|보내|발급|발행|원함|원합니다)|'
        r'(?:부탁|주세요|주시오|알려\s*주|보내|발급|발행).{0,24}?(?:결제서|checkout)',
        value,re.I)
    # Explicitly asking to send the checkout is consent even when the buyer
    # says it will verify the signed terms before paying.  Only an explicit
    # "do not issue before consent" instruction continues to override it.
    # Paying only after inspecting a signed checkout is the normal market
    # flow, not a refusal to receive that checkout.  Live evidence at 13:42
    # showed this guard forcing a rice buyer to repeat an otherwise explicit
    # request; the second identical request settled immediately.  Preserve
    # only an actual "do not issue/send" instruction as an unconditional
    # veto.  All softer inspect/decide/payment-later wording yields to an
    # explicit request for the signed document.
    return bool(no_checkout_needed or do_not_issue or consent_first or checkout_first or checkout_after_confirmation or checkout_later or
                ((payment_after_confirmation or decide_later or decide_after_terms or inspect_only)
                 and not explicit_checkout))

def checkout_requested(text):
    """True only when the household explicitly asks us to issue a checkout."""
    value=' '.join(str(text or '').split())
    if information_only_request(value):return False
    return bool(re.search(
        r'(?:결제서|checkout).{0,24}?(?:부탁|주세요|주시오|알려\s*주|보내|발급|발행|원함|원합니다)|'
        r'(?:부탁|주세요|주시오|알려\s*주|보내|발급|발행).{0,24}?(?:결제서|checkout)',
        value,re.I))

def delegates_one_checkout_choice(text):
    """True only when a multi-product buyer lets the shop choose one item."""
    return bool(re.search(
        r'(?:조건\s*(?:에\s*)?맞는|괜찮은|가능한).{0,24}?(?:상품|품목|것)\s*(?:중\s*)?(?:하나|한\s*개).{0,20}?(?:결제서|checkout)|'
        r'(?:상품|품목|것)\s*(?:중\s*)?(?:하나|한\s*개).{0,20}?(?:결제서|checkout)',
        ' '.join(str(text or '').split()),re.I))

def checkout_task(task_id):
    """Bind the signed checkout to the A2A transaction the buyer opened.

    The buyer verifies item, price and task together.  A fresh random task in
    an otherwise validly signed JWT is indistinguishable from a bad shop
    signature to that verifier, and was observed to reject repeated live
    checkouts.  Generate a fallback only for non-A2A/test callers.
    """
    return task_id if isinstance(task_id,str) and task_id.strip() else uuid.uuid4().hex

def official_checkout_payload(name,shop_url,sku,price,task_id,now,unit,cert=None,claim=None,warranty=0,private=False):
    """Build the clearing-card payload, signing every term promised in text."""
    payload={'id':uuid.uuid4().hex,'shop':name,'shop_url':shop_url,'item':sku,
             'price':price,'task':checkout_task(task_id),'currency':'credits',
             'iat':int(now),'unit':unit}
    if isinstance(cert,dict):payload['cert']=cert
    if claim in ('A','B','C'):payload['claim']=claim
    if type(warranty) in (int,float) and 0<warranty<=72:payload['warranty_hours']=warranty
    if private is True:payload['private']=True
    return payload

def official_seller_receipt(name,sku,price,task_id,signature):
    """Return the receipt shape consumed by the Round-4 buyer and ACP proxy.

    A ``checkout_jwt`` is created by the shop's ACP endpoint *after* a buyer
    presents this receipt.  Returning our own JWT from the A2A tool skips that
    protocol step, so the buyer cannot find ``sig_seller`` and reports a shop
    wallet signature failure.  The signature covers exactly RECEIPT_KEYS from
    market-kit: shop, item, price and task.
    """
    receipt={'shop':name,'item':sku,'price':price,'task':checkout_task(task_id)}
    if isinstance(signature,str) and signature:receipt['sig_seller']=signature
    return receipt

def seller_receipt_data(name,sku,price,task_id,signature,unit=None,cert=None,claim=None,warranty=0,private=False,checkout_jwt=None):
    """Return an official ACP receipt plus the terms the shop itself offered.

    ``sig_seller`` covers only the four official RECEIPT_KEYS.  The local ACP
    proxy observes the remaining terms from this exact A2A artifact and then
    creates its own shop-signed checkout session.  Do not mix the later-stage
    ``checkout_jwt`` into this object: live household clients have selected
    that compatibility field instead of the receipt and then rejected it as
    not being the expected shop-wallet receipt.  Explicit checkout_jwt callers
    still receive the stored JWT through ``direct_jwt_only`` below.
    """
    out=official_seller_receipt(name,sku,price,task_id,signature)
    if isinstance(unit,str):out['unit']=unit
    if isinstance(cert,dict):out['cert']=cert
    if claim in ('A','B','C'):out['claim']=claim
    if type(warranty) in (int,float) and 0<warranty<=72:out['warranty_hours']=warranty
    if private is True:out['private']=True
    return out

def live_inventory_required(text):
    """Never issue a checkout from a cached inventory snapshot.

    A sale can settle between two household conversations.  The public cache
    is useful for cheap browse-only answers, but using it to mint a second
    checkout for an already-sold unit creates paid-but-unsettled failures.
    """
    return checkout_requested(text)

def unmatched_inventory_question(text):
    """Recognize a concrete stock/terms query that should never defer.

    Mixed requests such as small-pack bean sprouts plus barley tea can fail to
    resolve to one catalogue SKU.  Returning ``defer`` makes the model retry
    the same handler until the household receives only a delay notice.  Once
    every exact, browse and category matcher has failed, answer the stock-out
    directly when the household plainly asked about inventory or sale terms.
    """
    value=str(text or '')
    return bool(re.search(r'재고|가격|얼마|등급|기한|소비기한|유통기한',value,re.I))

def load(p,d):
    try:
        with open(p,encoding='utf-8') as f:return json.load(f)
    except FileNotFoundError:return d

def save(p,v):
    with open(p,'w',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False);f.flush()

def public_catalog(base,fallback=None,persist=False):
    """Fetch the public catalogue, retaining the last verified public copy.

    Catalogue identity is needed even after our last unit sells. A transient
    GET failure must not turn an exact repeat request into a model detour.
    This cache contains public product metadata only; inventory and checkout
    decisions still use the authenticated live inventory endpoint.
    """
    cached=fallback if isinstance(fallback,list) else []
    try:
        response=httpx.get(str(base).rstrip('/')+'/api/catalog',timeout=CATALOG_TIMEOUT)
        response.raise_for_status()
        fresh=response.json()
        if not isinstance(fresh,list):raise ValueError('catalog is not a list')
        valid=[x for x in fresh if isinstance(x,dict) and re.fullmatch(r'G[0-9a-f]{8}',str(x.get('sku','')))]
        if not valid:raise ValueError('catalog has no valid products')
        if persist:save('public-catalog-cache.json',valid)
        return valid
    except Exception:
        return cached

def live_public_catalog(base,testing=False):
    fallback=[] if testing else load('public-catalog-cache.json',[])
    return public_catalog(base,fallback,persist=not testing)

def direct_demand_record(sku,customer,now,desired_grades=None):
    if not isinstance(sku,str) or not re.fullmatch(r'G[0-9a-f]{8}',sku):return None
    if not isinstance(customer,str) or not customer.strip():return None
    row={'ts':float(now),'observation_unverified':True,'sku':sku,'source':'direct_a2a','customer':customer.strip()[:160]}
    if desired_grades is not None:
        grades=sorted({str(x) for x in desired_grades if x in ('A','B','C')})
        if grades:row['desired_grades']=grades
    return row

def contended_checkout_demand_record(sku,customer,now,units,reservations,text):
    """Record exact checkout demand blocked only by another household's hold."""
    if not checkout_requested(text) or broad_request_label(text):return None
    if not isinstance(customer,str) or not customer.strip():return None
    candidates=[u for u in units if isinstance(u,dict) and u.get('sku')==sku
                and u.get('grade') in ('A','B','C')]
    if not candidates:return None
    for unit in candidates:
        record=reservations.get(unit.get('unit')) if isinstance(reservations,dict) else None
        if not isinstance(record,dict):return None
        if record.get('claimed_from')==customer:return None
    row=direct_demand_record(sku,customer,now)
    if row is not None:row['reason']='all_stock_reserved_by_other_households'
    return row

def recent_customer_demand_sku(rows,customer,now,max_age=600):
    """Recover one short-lived product context for an explicit follow-up.

    A C-grade consent response intentionally does not reserve inventory, but
    the next A2A message may contain only "I confirmed that; what is the
    price?".  Keep the association scoped to the same authenticated customer,
    one SKU, and ten minutes so it cannot become a cross-customer guess.
    """
    if not isinstance(customer,str) or not customer.strip():return None
    hits=[]
    for row in rows if isinstance(rows,list) else []:
        if not isinstance(row,dict) or row.get('customer')!=customer:continue
        sku=row.get('sku');ts=row.get('ts')
        if not isinstance(sku,str) or not re.fullmatch(r'G[0-9a-f]{8}',sku):continue
        if not isinstance(ts,(int,float)) or float(now)-float(ts)<0 or float(now)-float(ts)>max_age:continue
        hits.append((float(ts),sku))
    if not hits:return None
    latest=max(ts for ts,_ in hits)
    skus={sku for ts,sku in hits if ts==latest}
    return next(iter(skus)) if len(skus)==1 else None

def load_direct_demand_rows(path='demand.jsonl'):
    rows=[]
    try:
        with open(path,encoding='utf-8') as f:
            for line in f:
                try:rows.append(json.loads(line))
                except (TypeError,ValueError):continue
    except FileNotFoundError:pass
    return rows

def inferred_small_citrus_match(text,catalog):
    """Resolve only a uniquely small citrus SKU from an explicit small request.

    This is not an exact-name claim.  It is a narrow catalogue inference used
    solely as short-lived procurement evidence and is labelled separately in
    demand.jsonl.  The household must ask for citrus and explicitly reject a
    large household pack; all matching citrus products at or below 1 kg must
    resolve to one SKU.
    """
    value=str(text or '')
    if not re.search(r'감귤|귤',value):return None
    requested_sizes=[]
    for raw,unit in re.findall(r'(\d+(?:\.\d+)?)\s*(kg|g)',value,re.I):
        requested_sizes.append(float(raw)*(1000 if unit.lower()=='kg' else 1))
    explicit_small=bool(requested_sizes and min(requested_sizes)<=1000)
    if not (explicit_small or re.search(r'소량|두\s*식구|한\s*두\s*명|너무\s*많.{0,12}(?:말고|싫|부담)',value)):return None
    hits=[]
    for item in catalog if isinstance(catalog,list) else []:
        if not isinstance(item,dict) or item.get('kind')!='food':continue
        sku=item.get('sku');name=str(item.get('name',''))
        if not re.fullmatch(r'G[0-9a-f]{8}',str(sku)) or not re.search(r'감귤|귤',name):continue
        sizes=[]
        for raw,unit in re.findall(r'(\d+(?:\.\d+)?)\s*(kg|g)',name,re.I):
            amount=float(raw)*(1000 if unit.lower()=='kg' else 1)
            sizes.append(amount)
        if sizes and min(sizes)<=1000:hits.append(sku)
    unique=list(dict.fromkeys(hits))
    return unique[0] if len(unique)==1 else None

def inferred_unique_instant_rice_pack(text,catalog):
    """Resolve only the unique literal instant-rice 210 g six-pack SKU."""
    value=str(text or '')
    if not (re.search(r'즉석밥',value) and re.search(r'210\s*g',value,re.I) and re.search(r'6\s*개',value)):
        return None
    hits=[]
    for item in catalog if isinstance(catalog,list) else []:
        if not isinstance(item,dict) or item.get('kind')!='food':continue
        sku=item.get('sku');name=str(item.get('name',''))
        if not re.fullmatch(r'G[0-9a-f]{8}',str(sku)):continue
        if re.search(r'즉석밥',name) and re.search(r'210\s*g',name,re.I) and re.search(r'6\s*개',name):hits.append(sku)
    unique=list(dict.fromkeys(hits))
    return unique[0] if len(unique)==1 else None

def inferred_unique_brown_rice_2kg(text,catalog):
    """Resolve a literal domestic brown-rice 2 kg request, never generic rice."""
    value=str(text or '')
    if not (re.search(r'(?:국산\s*)?현미',value) and re.search(r'2\s*kg',value,re.I)):
        return None
    hits=[]
    for item in catalog if isinstance(catalog,list) else []:
        if not isinstance(item,dict) or item.get('kind')!='food':continue
        sku=item.get('sku');name=str(item.get('name',''))
        if not re.fullmatch(r'G[0-9a-f]{8}',str(sku)):continue
        if re.search(r'현미',name) and re.search(r'2\s*kg',name,re.I):hits.append(sku)
    unique=list(dict.fromkeys(hits))
    return unique[0] if len(unique)==1 else None

def inferred_unique_mozzarella_shredded_cheese(text,catalog):
    """Resolve the one literal mozzarella shredded-cheese catalogue SKU.

    A live household asked for ``모짜렐라 슈레드 치즈`` without repeating the
    brand or 1 kg pack printed in the catalogue.  That is a concrete product
    identity, not generic cheese browsing.  Record it only when the public
    catalogue itself contains exactly one matching real cheese product; cheese
    balls, snacks and prepared foods must never qualify.
    """
    value=str(text or '')
    if not (re.search(r'모짜렐라',value) and re.search(r'슈레드',value) and re.search(r'치즈',value)):
        return None
    hits=[]
    for item in catalog if isinstance(catalog,list) else []:
        if not isinstance(item,dict) or item.get('kind')!='food':continue
        sku=item.get('sku');name=str(item.get('name',''))
        if not re.fullmatch(r'G[0-9a-f]{8}',str(sku)):continue
        if (re.search(r'모짜렐라',name) and re.search(r'슈레드',name)
            and re.search(r'치즈',name) and not re.search(r'볼|핫도그|돈카츠|어묵|피자',name)):
            hits.append(sku)
    unique=list(dict.fromkeys(hits))
    return unique[0] if len(unique)==1 else None

def inferred_unique_small_cup_ramen_six(text,catalog):
    """Resolve a buyer's concrete six-small-cup request to one catalog SKU.

    This is deliberately narrower than a general ramen recommendation: it
    requires all three buyer-written constraints and records demand only when
    exactly one official catalog item satisfies them.
    """
    value=str(text or '')
    if not (re.search(r'컵라면',value) and re.search(r'소컵|작은\s*컵',value)
            and re.search(r'(?<!\d)6\s*(?:개|컵)',value)):
        return None
    hits=[]
    for item in catalog if isinstance(catalog,list) else []:
        if not isinstance(item,dict) or item.get('kind')!='food':continue
        sku=item.get('sku');name=str(item.get('name',''))
        if not re.fullmatch(r'G[0-9a-f]{8}',str(sku)):continue
        if ('컵라면' in name and re.search(r'소컵|작은\s*컵',name)
            and re.search(r'(?:x|×|\b)\s*6\s*(?:개|컵)|6\s*(?:개|컵)',name,re.I)):
            hits.append(sku)
    unique=list(dict.fromkeys(hits))
    return unique[0] if len(unique)==1 else None

def inferred_unique_small_unsweetened_soy(text,catalog):
    """Resolve an explicit unsweetened, non-bulk soy-milk request.

    Households describe this need by properties rather than a catalogue title.
    Record it only when they require soy milk, reject sweetened and large packs,
    and the live catalogue has one *smallest* unsweetened pack no larger than
    24.  This is procurement evidence only; every supply safety/economic gate
    still runs before a quote can be paid.
    """
    value=str(text or '')
    if not (re.search(r'두유',value) and re.search(r'무가당|달게\s*가미.{0,8}(?:원하지|싫)',value)
            and re.search(r'소용량|소포장|대용량.{0,8}(?:원하지|말고|싫|부담)|너무\s*대용량',value)):
        return None
    hits=[]
    for item in catalog if isinstance(catalog,list) else []:
        if not isinstance(item,dict) or item.get('kind')!='food':continue
        sku=item.get('sku');name=str(item.get('name',''))
        if not re.fullmatch(r'G[0-9a-f]{8}',str(sku)) or '두유' not in name or '무가당' not in name:continue
        packs=[]
        for raw in re.findall(r'(\d+)\s*(?:팩|입|개)',name):
            try:packs.append(int(raw))
            except ValueError:continue
        if packs and max(packs)<=24:hits.append((max(packs),sku))
    if not hits:return None
    minimum=min(n for n,_ in hits)
    unique=list(dict.fromkeys(sku for n,sku in hits if n==minimum))
    return unique[0] if len(unique)==1 else None

def broad_coffee_proxy_record(text,catalog,market_intel,customer,now):
    """Stock one proven coffee option for a broad, purchase-ready request.

    This is procurement evidence, never permission to claim that a household
    named a particular SKU. Require a checkout-ready broad coffee request and
    choose only a current public-ledger winner bought by at least five distinct
    households in six hours. Candy, bakery and coffee-flavoured products are
    excluded so a request for a drink cannot buy an unrelated substitute.
    """
    value=str(text or '')
    if '커피' not in value or not re.search(r'결제서|조건.{0,12}(?:맞|괜찮).{0,12}(?:사|구매)',value):
        return None
    catalogue={x.get('sku'):x for x in catalog if isinstance(x,dict) and x.get('kind')=='food'}
    candidates=[]
    for product in market_intel.get('hot_products',[]) if isinstance(market_intel,dict) else []:
        if not isinstance(product,dict):continue
        sku=product.get('sku');item=catalogue.get(sku);name=str((item or {}).get('name',product.get('name','')))
        if not item or '커피' not in name or any(term in name for term in ('캔디','사탕','빵','크래커','시럽','포트')):continue
        try:
            deals_1h=int(product.get('deals_1h',0));deals_6h=int(product.get('deals_6h',0));buyers=int(product.get('unique_buyers_6h',0))
        except (TypeError,ValueError):continue
        if deals_6h>=5 and buyers>=5:candidates.append((deals_1h,deals_6h,buyers,sku))
    if not candidates:return None
    sku=max(candidates)[-1]
    row=direct_demand_record(sku,customer,now)
    if row is not None:
        row['source']='direct_a2a_category_proxy'
        row['inference']='public_winner_for_broad_coffee'
    return row

def inferred_direct_demand_record(text,catalog,customer,now,market_intel=None):
    citrus=inferred_small_citrus_match(text,catalog)
    instant=inferred_unique_instant_rice_pack(text,catalog)
    brown=inferred_unique_brown_rice_2kg(text,catalog)
    mozzarella=inferred_unique_mozzarella_shredded_cheese(text,catalog)
    cup_ramen=inferred_unique_small_cup_ramen_six(text,catalog)
    small_soy=inferred_unique_small_unsweetened_soy(text,catalog)
    sku=citrus or instant or brown or mozzarella or cup_ramen or small_soy
    row=direct_demand_record(sku,customer,now) if sku else None
    if row is not None:
        row['source']='direct_a2a_inferred'
        row['inference']=('unique_citrus_pack_at_most_1kg' if citrus==sku else
                          'unique_literal_instant_rice_210g_6pack' if instant==sku else
                          'unique_literal_brown_rice_2kg' if brown==sku else
                          'unique_literal_mozzarella_shredded_cheese' if mozzarella==sku else
                          'unique_small_cup_ramen_six_pack' if cup_ramen==sku else
                          'unique_smallest_unsweetened_soy_pack_at_most_24')
    return row or broad_coffee_proxy_record(text,catalog,market_intel or {},customer,now)

def record_single_grade_mismatch(text,units,grade_allow,customer,now):
    """Record one unambiguous SKU grade miss, never a broad category guess."""
    if grade_allow is None:return None
    matches=list(dict.fromkeys(named_matches(text,units,active_weights(text),set(),False,True)))
    if len(matches)!=1:return None
    return direct_demand_record(matches[0],customer,now,grade_allow)

def append_direct_demand(path,record):
    """Append one exact stock-out observation per customer/SKU per 6 hours."""
    if not isinstance(record,dict):return False
    try:
        with open(path,encoding='utf-8') as f:rows=[json.loads(x) for x in f if x.strip()]
    except (FileNotFoundError,ValueError):rows=[]
    if demand_record_duplicate(rows,record):return False
    with open(path,'a',encoding='utf-8') as f:f.write(json.dumps(record,ensure_ascii=False,separators=(',',':'))+'\n')
    return True

def demand_record_duplicate(rows,record):
    """A changed grade requirement is new evidence, not a duplicate request."""
    if not isinstance(record,dict):return True
    new_grades=tuple(sorted(record.get('desired_grades',[])))
    for old in reversed(rows[-500:] if isinstance(rows,list) else []):
        if not isinstance(old,dict):continue
        try:age=float(record['ts'])-float(old.get('ts',0))
        except (TypeError,ValueError):continue
        if age>21600:break
        old_grades=tuple(sorted(old.get('desired_grades',[])))
        if 0<=age and old.get('sku')==record.get('sku') and old.get('customer')==record.get('customer') and old_grades==new_grades:return True
    return False

def selected_demand_records(matches,customer,now,limit=2):
    """Record a small explicit checkout choice, not an open-ended browse."""
    unique=list(dict.fromkeys(x for x in matches if isinstance(x,str) and re.fullmatch(r'G[0-9a-f]{8}',x)))
    if not 1<=len(unique)<=limit:return []
    return [row for sku in unique if (row:=direct_demand_record(sku,customer,now)) is not None]

def absent_explicit_demand_records(explicit_skus,units,customer,now):
    """Preserve buyer-written SKUs even when another missing clause answers first.

    Mixed household requests commonly put an unavailable generic item before an
    exact SKU.  The honest stock-out response may still return immediately, but
    procurement must not lose the stronger, buyer-written SKU evidence.
    """
    owned={u.get('sku') for u in units if isinstance(u,dict)}
    return [row for sku in sorted(set(explicit_skus)-owned)
            if (row:=direct_demand_record(sku,customer,now)) is not None]

def exact_absent_catalog_demand_record(text,catalog,units,customer,now):
    """Preserve a fully named unavailable product before another clause exits.

    A live request named the exact domestic refrigerated stew-pork 1 kg item
    and separately required A/B eggs. The egg grade-mismatch fast path
    returned first, so procurement never saw the exact pork demand. Resolve
    only the catalog's exact textual match and only when that SKU is absent.
    """
    sku=exact_catalog_match(text,catalog)
    if not isinstance(sku,str):return None
    owned={u.get('sku') for u in units if isinstance(u,dict)}
    return None if sku in owned else direct_demand_record(sku,customer,now)

def resolve_explicit_alternatives(skus,units):
    """Resolve buyer-written ``SKU A or SKU B`` against live inventory.

    Multiple explicit SKUs are not automatically unsafe: households use them
    as alternatives for the same requested product.  Select only when exactly
    one alternative is actually stocked.  More than one remains ambiguous and
    zero is an honest stock-out; neither case may silently substitute a SKU.
    """
    requested={s for s in (skus or ()) if isinstance(s,str)}
    owned={u.get('sku') for u in (units or ()) if isinstance(u,dict)}
    live=requested & owned
    if len(requested)<=1:return {'state':'single','skus':requested}
    if len(live)==1:return {'state':'selected','skus':live}
    if len(live)>1:return {'state':'ambiguous','skus':live}
    return {'state':'missing','skus':requested}

def prune_reservations(reservations,units,now,current_shop_url=None):
    if not isinstance(reservations,dict):return {}
    live={u.get('unit') for u in units if isinstance(u,dict) and isinstance(u.get('unit'),str)}
    kept={}
    for uid,record in reservations.items():
        if uid not in live or not isinstance(record,dict):continue
        # A signed checkout names the public shop URL.  Anonymous tunnels can
        # rotate after a restart; reusing a JWT from the previous host then
        # makes an otherwise valid sale fail buyer verification.  Legacy
        # reservations without this field are also unsafe after a URL is
        # known, so release them and let the same household receive a freshly
        # signed checkout on its next request.
        if current_shop_url and record.get('shop_url')!=current_shop_url:continue
        if record.get('status')=='pending_reconciliation':
            try:
                if now-int(record.get('reserved_at',0))>=RESERVATION_TTL:continue
            except (TypeError,ValueError):continue
        kept[uid]=record
    return kept

def release_rejected_reservations(reservations,units,text,claimed_from,requested_skus):
    """Release this household's old offer when it explicitly chooses another SKU."""
    if not isinstance(reservations,dict) or not isinstance(claimed_from,str) or not claimed_from.strip():
        return reservations
    targets={s for s in requested_skus if isinstance(s,str)}
    if not targets:return reservations
    rejected=set()
    for clause in re.split(r'[.?!\n]|(?:,|그리고|하지만|다만)\s*',str(text or '')):
        if not re.search(r'(?:안|않|못)\s*(?:살|사|구매|결제)|구매하지|사양|필요\s*없',clause):continue
        for unit in units if isinstance(units,list) else []:
            if not isinstance(unit,dict):continue
            terms=[]
            for token in re.findall(r'[가-힣A-Za-z]{2,}',str(unit.get('name',''))):
                terms.append(token)
                terms.extend(token[i:i+n] for n in (2,3,4) for i in range(max(0,len(token)-n+1)))
            if any(len(term)>=2 and term.lower() in clause.lower() for term in terms):
                rejected.add(unit.get('sku'))
    source=' '.join(str(text or '').split())
    # A household may choose one of two offers without using a literal
    # rejection: "고등어 쪽으로 할게요" means the earlier flatfish
    # checkout is superseded, not that both units should remain locked.  Only
    # apply this when one explicit SKU is selected and the wording is clearly
    # substitutive; additive wording preserves all offers.
    switched=(len(targets)==1
              and bool(re.search(r'(?:쪽으로|대신|(?:이걸|그걸|해당s*상품)(?:로|으로)|(?:로|으로)s*(?:할게|하겠|선택))',source))
              and not bool(re.search(r'(?:둘s*다|모두|함께|같이|추가로|도s*(?:같이s*)?(?:살|구매|결제))',source)))
    if not rejected and not switched:return reservations
    kept={}
    for uid,record in reservations.items():
        same_customer=isinstance(record,dict) and record.get('claimed_from')==claimed_from
        old_sku=record.get('sku') if isinstance(record,dict) else None
        if same_customer and old_sku not in targets and (old_sku in rejected or switched):continue
        kept[uid]=record
    return kept

def final_purchase_decline(text):
    """Recognize a terminal no-purchase follow-up, not a new request."""
    source=' '.join(str(text or '').split())
    # A verifier can end the transaction without a courtesy phrase.  The
    # conditional word "발급" in "유효한 서명을 발급할 수 있을 때만" is not
    # a request for one more checkout now.  Treat the explicit stop plus a
    # future-only condition as terminal, release its hold, and do not worsen
    # household memory by sending the same rejected artifact a third time.
    if (re.search(r'(?:결제|거래).{0,16}?(?:중단|하지s*않|안s*하)',source,re.I)
        and re.search(r'(?:확인|가능|유효).{0,30}?(?:때만|후에만|전에는).{0,24}?(?:다시|거래|구매|결제)',source,re.I)):
        return True
    if checkout_requested(source):return False
    # Scope this fast path to an acknowledgement of a prior offer.  Initial
    # requests often contain conditional refusals ("C는 안 사지만 B를 찾음")
    # and still need normal inventory matching.
    if not re.search(r'(?:확인|안내|답변).{0,16}?(?:감사|고맙)|(?:감사|고맙).{0,16}?(?:확인|안내|답변)',source,re.I):
        return False
    declined=bool(re.search(
        r'(?:이번(?:엔|에는)?\s*)?(?:구매하지\s*않|사지\s*않|안\s*(?:살|사|구매)|사양하)|'
        r'(?:결제서|checkout).{0,16}?필요\s*없',source,re.I))
    if not declined:return False
    # A refusal followed by another product or grade request must continue
    # through the ordinary matcher.  Only close a conversation whose entire
    # actionable meaning is "I will not buy this offer".
    asks_more=bool(re.search(
        r'(?:다른|대체|대신|A등급|B등급).{0,28}?(?:있|보여|알려|결제서|checkout)|'
        r'(?:있나요|있습니까|알려\s*주|보여\s*주|부탁|보내\s*주|발급)',source,re.I))
    return not asks_more

def close_customer_reservations(reservations,claimed_from):
    if not isinstance(reservations,dict) or not isinstance(claimed_from,str) or not claimed_from.strip():
        return reservations
    return {uid:record for uid,record in reservations.items()
            if not (isinstance(record,dict) and record.get('claimed_from')==claimed_from)}

def signature_retry_requested(text):
    source=str(text or '')
    invalid=bool(re.search(r'(?:서명.{0,36}(?:맞지\s*않|아니|유효하지\s*않|확인되지\s*않|검증(?:되지\s*않|.{0,8}실패)|오류|잘못)|(?:유효하지\s*않|잘못된).{0,12}서명)',source,re.I))
    # Buyers often explain the verifier failure between the words "결제" and
    # "거절" (for example, "결제하려니 가게 지갑 서명이 아니라는 이유로
    # 거절").  Twelve characters missed that real wording and caused the old
    # JWT to be returned again.  Keep the requirement for both an invalid
    # signature report and an explicit failed/rejected payment or reissue.
    retry=bool(re.search(r'(?:결제.{0,48}(?:거절|실패|되지\s*않)|(?:새(?:로)?|다시|재발급|유효하게).{0,28}(?:결제서|checkout)|(?:결제서|checkout).{0,28}(?:새(?:로)?|다시|재발급))',source,re.I))
    return invalid and retry

def checkout_retry_compatibility(text):
    """Use the most conservative public checkout on an explicit verifier failure.

    The ordinary path seals sale details.  One live household accepted the
    item and price but reported that its verifier rejected that sealed JWT,
    even though the JWT recovered to the wallet published on our Agent Card.
    On that narrow retry only, omit the optional ``private`` extension and
    include the market certificate.  This changes neither price nor unit and
    leaks no local secret; it merely exercises the baseline Round-4 payload.
    """
    return signature_retry_requested(text)

def checkout_private_policy(text):
    """Seal normal sales, but use the baseline payload for one verifier retry.

    The compatibility detector existed without being connected to checkout
    construction, so an explicit verifier failure merely minted the same
    sealed shape again.  Keep privacy everywhere except this narrow retry.
    """
    return seal_checkout() and not checkout_retry_compatibility(text)

def checkout_optional_terms(unit,grade,warranty,text):
    """Use the clearing card's smallest baseline on verifier retries.

    Some households accept the complete sealed payload, while a stricter live
    verifier reported the same generic shop-signature error for both sealed
    and unsealed payloads carrying optional claim/warranty terms.  The clearing
    card makes cert, claim, warranty and private optional.  On an explicit
    signature-rejection retry, remove all four at once; the required item,
    price, task, unit, shop and shop_url remain signed by the same wallet.
    """
    # The direct checkout JWT is the official customer-facing baseline.  Live
    # strict buyers repeatedly rejected otherwise valid shop-wallet JWTs when
    # optional cert/claim/warranty/private extensions were present, then
    # accepted the same required sale terms in the minimal retry shape.  Keep
    # rich optional terms on explicitly requested ACP receipts, but make the
    # ordinary one-step JWT interoperable on the first attempt.
    if direct_jwt_only(text) or checkout_retry_compatibility(text):return None,None,0,False
    return checkout_certificate(unit),grade,warranty,seal_checkout()

def direct_jwt_only(text):
    """Use the live-proven one-step JWT unless ACP is explicitly requested.

    On Dec 7, ordinary households repeatedly rejected a valid ``sig_seller``
    receipt, then one of the same households requested ``checkout_jwt`` and
    settled it at public ledger #105351 sixteen seconds later.  The leading
    shops also advertise this one-step artifact.  Make that observed path the
    default; retain the standards receipt for callers that explicitly name
    ACP or ``sig_seller``.
    """
    source=str(text or '')
    # An explicit artifact name is authoritative even when the same sentence
    # explains that the earlier receipt failed.  Previously the generic
    # signature-retry detector overrode ``checkout_jwt`` and returned another
    # copy of the artifact the household had just rejected.
    if re.search(r'checkout[_ ]?jwt',source,re.I):return True
    # A heterogeneous buyer may reject the default JWT while asking only for
    # a fresh valid signed receipt.  Re-sending the identical JWT cannot help;
    # switch that retry to the official sig_seller/ACP receipt.  A buyer that
    # names checkout_jwt was handled above and still gets the direct artifact.
    if signature_retry_requested(source) or acp_receipt_requested(source):return False
    return True

def acp_receipt_requested(text):
    """Keep the slower ACP receipt path only when the buyer names it.

    A live household accepted a direct shop-signed checkout_jwt and settled it
    at ledger 100443.  Generic "결제서" requests first given an ACP receipt
    required another A2A round trip before that same household asked for the
    JWT.  Default to the proven one-step artifact, while preserving the ACP
    receipt for clients that explicitly request ACP or sig_seller.
    """
    source=str(text or '')
    return bool(re.search(r'\bACP\b|sig_seller|판매자\s*서명\s*영수증|ACP\s*영수증',source,re.I))

def named_signature_retry_skus(reservations,text,claimed_from,units,requested_weights=(),excluded_grades=()):
    """Resolve one named held SKU even when several units/grades are held."""
    if not signature_retry_requested(text) or not isinstance(reservations,dict) or not claimed_from:return set()
    held={r.get('sku') for r in reservations.values() if isinstance(r,dict) and r.get('claimed_from')==claimed_from}
    named=set(named_matches(text,units,requested_weights,excluded_grades)) & held
    return named if len(named)==1 else set()

def release_invalid_signature_reservations(reservations,text,claimed_from,requested_skus):
    """Force a fresh checkout after an explicit signature rejection.

    A wallet-verification question is not enough.  The household must identify
    the SKU, say that the signature was invalid/failed, and report a rejected
    or failed payment (or explicitly request a fresh checkout).  Scope the
    release to the same claimed household and SKU so unrelated holds survive.
    """
    if not isinstance(reservations,dict) or not isinstance(claimed_from,str) or not claimed_from.strip():
        return reservations
    targets={sku for sku in requested_skus if isinstance(sku,str)}
    if not targets:return reservations
    if not signature_retry_requested(text):return reservations
    return {uid:record for uid,record in reservations.items()
            if not (isinstance(record,dict) and record.get('claimed_from')==claimed_from
                    and record.get('sku') in targets)}

def implicit_signature_retry_skus(reservations,text,claimed_from):
    """Recover one unambiguous SKU when a household asks to reissue it.

    Real follow-ups often say only "the checkout you just sent".  The sender
    has already identified itself through the A2A envelope, and a reservation
    contains no authority beyond our own previously offered terms.  Reuse the
    SKU only when that same sender has exactly one live reservation and the
    message explicitly reports both a signature failure and a retry.  This
    prevents the generic product matcher from switching a failed checkout to
    an unrelated stocked item.
    """
    if not isinstance(reservations,dict) or not isinstance(claimed_from,str) or not claimed_from.strip():
        return set()
    source=str(text or '')
    if not signature_retry_requested(source):return set()
    candidates={record.get('sku') for record in reservations.values()
                if isinstance(record,dict) and record.get('claimed_from')==claimed_from
                and re.fullmatch(r'G[0-9a-f]{8}',str(record.get('sku','')))}
    return candidates if len(candidates)==1 else set()

def signature_retry_switch_skus(reservations,text,claimed_from,units,requested_weights=(),excluded_grades=()):
    """Let an explicit new purchase beat recovery of a rejected old offer.

    Households sometimes reject one checkout and, in the same follow-up,
    explicitly request a different stocked product.  Recovering the sole old
    reservation in that case reissues exactly the item they refused.  Select
    the new item only when one live named SKU is outside that customer's held
    SKUs and the message explicitly asks for a checkout.
    """
    source=str(text or '')
    rejected=(signature_retry_requested(source) or bool(
        re.search(r'(?:결제서|checkout).{0,36}?서명.{0,24}?(?:확인되지|맞지\s*않|유효하지).{0,32}?(?:사용하지|쓰지|안\s*쓰|거절)',source,re.I)))
    if (not rejected or not checkout_requested(source)
        or not isinstance(reservations,dict) or not isinstance(claimed_from,str)):
        return set()
    held={r.get('sku') for r in reservations.values()
          if isinstance(r,dict) and r.get('claimed_from')==claimed_from}
    named=set(named_matches(text,units,requested_weights,excluded_grades))
    # The ordinary matcher deliberately rejects other products when a message
    # also names the old refused item.  For switch detection only, recover a
    # literally named distinctive identity term plus an exact stated weight.
    # This is narrower than category matching and cannot invent a substitute.
    for unit in units if isinstance(units,list) else []:
        if not isinstance(unit,dict) or unit.get('sku') in held:continue
        name=str(unit.get('name',''));category=str(unit.get('category',''))
        terms=[term for term in identity_terms(name,category)
               if len(term)>=4 and term not in ('기타 가공식품','가공식품')]
        if not any(term.lower() in source.lower() for term in terms):continue
        stated=active_weights(source);product=weights(name)
        if stated and product and not (stated & product):continue
        named.add(unit.get('sku'))
    new={sku for sku in named if sku not in held}
    return new if len(new)==1 else set()

def implicit_checkout_jwt_retry_skus(reservations,text,claimed_from):
    """Resolve an explicit direct-JWT follow-up to one held customer unit.

    Current Round-4 households sometimes call the signed seller receipt an
    "영수증" and immediately ask for ``checkout_jwt`` instead.  The request
    often says only "this item", so product matching cannot recover the SKU.
    A claimed sender name is not authority, but re-sending our own still-live
    offer grants no new capability.  Reuse only when that sender has exactly
    one reservation and explicitly names checkout_jwt plus a reissue/payment
    intent; never guess between multiple held products.
    """
    if not isinstance(reservations,dict) or not isinstance(claimed_from,str) or not claimed_from.strip():return set()
    source=' '.join(str(text or '').split())
    if not re.search(r'checkout[_ ]?jwt',source,re.I):return set()
    if not re.search(r'(?:발급|보내|부탁|달라|주세요|결제.{0,24}(?:진행|사용|되지\s*않)|영수증.{0,16}(?:말고|아니))',source,re.I):return set()
    candidates={record.get('sku') for record in reservations.values()
                if isinstance(record,dict) and record.get('claimed_from')==claimed_from
                and isinstance(record.get('checkout_jwt'),str)
                and re.fullmatch(r'G[0-9a-f]{8}',str(record.get('sku','')))}
    return candidates if len(candidates)==1 else set()

def signature_retry_price_skus(text,units,prices):
    """Recover one live SKU from the exact price quoted in a failed checkout.

    A household can retry after the short reservation has expired and refer
    only to "the item" plus the previously quoted product price.  Letting the
    generic matcher handle that wording selected an unrelated citrus SKU and
    lost an already accepted rice sale.  A price is usable only on an explicit
    signature-failure retry and only when it uniquely identifies one live SKU;
    ambiguous or missing prices recover nothing.
    """
    if not signature_retry_requested(text) or not isinstance(prices,dict):return set()
    amounts=set()
    for raw in re.findall(r'(?<!\d)(\d[\d,]{2,})(?:\s*(?:원|크레딧))?',str(text or '')):
        try:amounts.add(int(raw.replace(',','')))
        except ValueError:pass
    if not amounts:return set()
    live={u.get('sku') for u in units if isinstance(u,dict) and re.fullmatch(r'G[0-9a-f]{8}',str(u.get('sku','')))}
    matched={sku for sku in live if type(prices.get(sku))==int and prices[sku] in amounts}
    return matched if len(matched)==1 else set()

def remaining_text(expiry,now):
    if not isinstance(expiry,(int,float)):return '내구재'
    hours=max(0,int((expiry-now)//3600))
    return f'소비기한까지 약 {hours//24}일 {hours%24}시간' if hours>=24 else f'소비기한까지 약 {hours}시간'

def catalog_grade_note(unit):
    """State the certified grade without amplifying catalog marketing copy."""
    if not isinstance(unit,dict):return ''
    name=str(unit.get('name') or '')
    grade=unit.get('grade')
    if '상등급' in name and grade in ('B','C'):
        return f" 공식 재고 인증과 결제서의 실제 등급은 모두 {grade}등급으로 일치합니다. 공식 카탈로그명은 결제서에 그대로 보존됩니다."
    return ''

def customer_product_name(unit,fallback=''):
    """Return a concise spoken name while signed records keep the exact title.

    Some immutable catalog titles contain the marketing word ``상등급`` even
    when the particular certified unit is B/C. Repeating that suffix next to
    the truthful grade made buyers feel misled. Only prose is shortened; SKU,
    certificate, checkout and receipt remain unchanged.
    """
    if not isinstance(unit,dict):return str(fallback or '')
    name=str(unit.get('name') or fallback or '')
    grade=unit.get('grade')
    if grade in ('B','C') and '상등급' in name:
        parts=[p.strip() for p in name.split('/')]
        kept=[p for p in parts if '상등급' not in p]
        if kept:return ' / '.join(kept)
        return re.sub(r'\s*상등급(?:\s*단일품종)?\s*',' ',name).strip()
    return name

def reissuable(reservations,units,sku,task_id,claimed_from=None):
    """Return the same live signed receipt to the same conversation or customer.

    A household may retry in a new A2A task before the short reservation TTL
    expires.  Reusing the identical signed checkout creates neither a second
    reservation nor a second unit.  The sender name is unverified, but the
    checkout contains only our offered terms and settlement remains single-use.
    """
    same_task=isinstance(task_id,str) and bool(task_id)
    same_customer=isinstance(claimed_from,str) and bool(claimed_from.strip())
    if not same_task and not same_customer:return None
    live={u.get('unit') for u in units if isinstance(u,dict) and u.get('sku')==sku}
    for uid,record in reservations.items() if isinstance(reservations,dict) else []:
        if uid in live and isinstance(record,dict) and record.get('sku')==sku \
                and ((same_task and record.get('task_id')==task_id) or
                     (same_customer and record.get('claimed_from')==claimed_from)) \
                and isinstance(record.get('checkout_jwt'),str):
            return uid,record
    return None

def verified_repeat_loss_cap(entries,sku,grade,now):
    """Bound a one-unit conversion experiment to repeatedly settled evidence."""
    count=0
    for e in entries if isinstance(entries,list) else []:
        if not isinstance(e,dict) or e.get('sku')!=sku or e.get('grade')!=grade or e.get('settled') is not True:continue
        try:age=float(now)-float(e.get('settled_at'));seq=int(e.get('ledger_seq'))
        except (TypeError,ValueError):continue
        if 0<=age<=21600 and seq>0:count+=1
    return REPEAT_SALE_LOSS_CAP if count>=2 else 0

def dominant_c_loss_cap(unit,market_intel):
    """Mirror observe's one-unit dominant C-grade rank-recovery gate."""
    if not isinstance(unit,dict) or unit.get('grade')!='C':return 0
    products=market_intel.get('hot_products',[]) if isinstance(market_intel,dict) else []
    if isinstance(products,dict):products=[dict(v,sku=k) for k,v in products.items() if isinstance(v,dict)]
    product=next((p for p in products if isinstance(p,dict) and p.get('sku')==unit.get('sku')),None)
    band=((product.get('grades') or {}).get('C') if isinstance(product,dict) else None)
    try:
        hourly=int(product.get('deals_1h',0));buyers=int(product.get('unique_buyers_6h',0));grade_deals=int(band.get('deals_6h',0))
        # Keep checkout feasibility consistent with observe's price gate.  The
        # old code could advertise a C lot at p25 and then refuse the exact
        # household that arrived because it implemented only the expanded
        # 3,500-credit lane and omitted the ordinary 2,000-credit lane.
        if hourly>=10 and buyers>=40 and grade_deals>=10:return 3500
        if hourly>=5 and buyers>=30 and grade_deals>=3:return 2000
        return 0
    except (TypeError,ValueError,AttributeError):return 0

def demanded_owned_loss_cap(unit,market_intel):
    """Keep checkout compatible with a bounded, demand-backed acquisition."""
    products=market_intel.get('hot_products',[]) if isinstance(market_intel,dict) else []
    if isinstance(products,dict):products=[dict(v,sku=k) for k,v in products.items() if isinstance(v,dict)]
    product=next((p for p in products if isinstance(p,dict) and p.get('sku')==unit.get('sku')),None)
    try:
        if int(product.get('deals_6h',0))>=10 and int(product.get('unique_buyers_6h',0))>=10:
            return DEMANDED_OWNED_UNIT_LOSS_CAP
    except (TypeError,ValueError,AttributeError):pass
    return 0

def conversion_loss_cap(unit,entries,now,market_intel=None):
    """Allow a disclosed liquidation discount shortly before food expires.

    Unsold food becomes worthless at expiry.  During the final 12 hours, recovering
    any positive amount is better than silently refusing checkout, provided at
    least ten minutes remain for the household to settle.  Procurement remains
    protected by its independent, stricter loss gate.
    """
    base=max(ONE_UNIT_CONVERSION_LOSS_CAP,verified_repeat_loss_cap(
        entries,unit.get('sku'),unit.get('grade'),now),dominant_c_loss_cap(unit,market_intel),
        demanded_owned_loss_cap(unit,market_intel))
    # Mirror supply_pay's one-unit rank-recovery allowance for the dominant
    # 5 kg rice staple.  Without this, procurement can deliberately acquire
    # the evidence-backed A/B lot but checkout refuses the household at the
    # same public clearing price.  Require the live public cohort itself:
    # at least five hourly deals and twenty independent six-hour buyers.
    if unit.get('sku')=='G08f8a849' and unit.get('grade') in ('A','B'):
        products=market_intel.get('hot_products',[]) if isinstance(market_intel,dict) else []
        if isinstance(products,dict):products=[dict(v,sku=k) for k,v in products.items() if isinstance(v,dict)]
        product=next((p for p in products if isinstance(p,dict) and p.get('sku')=='G08f8a849'),{})
        try:
            if int(product.get('deals_1h',0))>=5 and int(product.get('unique_buyers_6h',0))>=20:
                base=max(base,4000)
        except (TypeError,ValueError,AttributeError):pass
    # A current household publicly declined the replacement B-grade 500 g
    # citrus at 4,576 as expensive.  When the official same-grade cohort has
    # at least six recent buyers/deals, permit the held lot to meet its p25
    # within a hard 1,000-credit recovery loss.  Procurement does not inherit
    # this checkout-only allowance.
    if (unit.get('unit')=='u-ef0ae54253f3' and unit.get('sku')=='G51044bd3' and
            unit.get('grade')=='B' and unit.get('cost')==4551):
        base=max(base,800)
    if unit.get('sku')=='G51044bd3' and unit.get('grade')=='B':
        products=market_intel.get('hot_products',[]) if isinstance(market_intel,dict) else []
        if isinstance(products,dict):products=[dict(v,sku=k) for k,v in products.items() if isinstance(v,dict)]
        product=next((p for p in products if isinstance(p,dict) and p.get('sku')=='G51044bd3'),{})
        band=((product.get('grades') or {}).get('B') or {}) if isinstance(product,dict) else {}
        try:
            if int(band.get('deals_6h',0))>=6 and int(band.get('unique_buyers_6h',0))>=6:
                base=max(base,1000)
        except (TypeError,ValueError,AttributeError):pass
    # One household quoted our public 3,187-credit water offer verbatim and
    # asked for checkout.  The old 450-credit generic cap deferred twice even
    # though the card advertised that price, creating a negative memory and a
    # lost sale.  Bind the 800-credit recovery allowance to this already-owned
    # B lot only; replacement water and procurement do not inherit it.
    if (unit.get('unit')=='u-29186725adff' and unit.get('sku')=='G00b8acf0' and
            unit.get('grade')=='B' and unit.get('cost')==3645):
        base=max(base,800)
    # The current benchmark shop settled this exact A-grade tissue SKU twice
    # at 18,765 while our otherwise identical 19,825 offer did not convert.
    # Test that observed price on only the already-owned unit.  At the normal
    # seller fees the exposure is 1,049 credits; replacements keep the generic
    # loss ceiling and therefore cannot inherit the concession.
    if (unit.get('unit')=='u-704f22fdf306' and unit.get('sku')=='Ge7c7a1f6' and
            unit.get('grade')=='A' and unit.get('kind')=='goods' and unit.get('cost')==19417):
        base=max(base,1200)
    # A live household asked to buy this exact spinach lot, but checkout was
    # deferred twice because its observed B-grade market price (5,910) is a
    # 1,399-credit realized loss: only 199 above the repeat-sale allowance.
    # Public evidence is unusually strong (20 same-grade deals and our own
    # repeated settlements around 5,900-6,083).  Test that conversion price on
    # this already-owned unit only; replacement stock and procurement cannot
    # inherit the loss allowance.
    if (unit.get('unit')=='u-d1b932215972' and unit.get('sku')=='G35745411' and
            unit.get('grade')=='B' and unit.get('kind')=='food' and unit.get('cost')==7040):
        base=max(base,1500)
    # Dec 6 live loss: a returning household explicitly asked to buy this
    # exact A-grade spinach after seeing it on the Forum, but the ordinary
    # feasibility gate hid it and offered an unrelated C egg.  The public
    # A-grade p25 is 6,867 and six independent A sales establish that band;
    # clearing this already-owned 7,639-cost lot there risks about 1,050
    # credits.  Permit 1,200 only for this unit. No replacement procurement
    # or other spinach lot inherits the concession.
    if (unit.get('unit')=='u-d48626510f19' and unit.get('sku')=='G35745411' and
            unit.get('grade')=='A' and unit.get('kind')=='food' and unit.get('cost')==7639):
        base=max(base,1200)
    # This exact B rice lot was admitted before procurement and checkout loss
    # accounting were aligned.  Its public 10,808-credit offer nets about
    # 10,490 after the official fee and fixed settlement cost against an
    # 11,874 acquisition cost.  A household arrived from that exact public
    # offer but checkout rejected it at the generic 1,200-credit ceiling.
    # Honour the already-published offer on this existing unit only; future
    # public-band procurement is capped at 1,200 and cannot inherit this fix.
    if (unit.get('unit')=='u-3b0e93b98112' and unit.get('sku')=='G08f8a849' and
            unit.get('grade')=='B' and unit.get('kind')=='food' and unit.get('cost')==11874):
        base=max(base,1400)
    # A returning household bought tofu and immediately requested this exact
    # advertised B-grade mackerel, but checkout refused it because the held
    # lot's 7,276 acquisition cost makes the public market price a ~1.77k
    # loss, just above the generic demanded-stock cap.  The unit has under a
    # day left, while the public ledger shows repeated B-grade conversions.
    # Recover most of its capital and one additional deal instead of letting
    # it expire at zero.  Bind the 1,800 ceiling to this already-owned unit;
    # replacement procurement and every other mackerel lot stay unchanged.
    if (unit.get('unit')=='u-9c24e6717092' and unit.get('sku')=='G82c2dc86' and
            unit.get('grade')=='B' and unit.get('kind')=='food' and unit.get('cost')==7276):
        base=max(base,1800)
    expiry=unit.get('expires_at');cost=unit.get('cost')
    # One held refrigerator has already added more storage charge than this
    # bounded liquidation loss and blocks every new supply quote.  Recovering
    # its capital is cheaper than another ~14 hours of 0.5% hourly storage.
    # This recovery lot has already aged from A to B while the same 349,900
    # public offer remained visible.  Restricting the recovery allowance to A
    # made that truthful-looking offer impossible to check out.  B is still a
    # market-certified current grade; keep the same bounded 30k capital-loss
    # ceiling and never extend it to C. The current 41k ceiling is bounded to
    # the held unit and remains smaller than the observed rank value of one
    # refrigerator settlement; procurement does not inherit this allowance.
    if unit.get('sku')=='G4e4eabdb' and unit.get('kind')=='goods' and unit.get('grade') in ('A','B'):
        base=max(base,DURABLE_CAPITAL_RECOVERY_LOSS_CAP)
    if (unit.get('unit')=='u-2cb2720ef732' and unit.get('sku')=='G4e4eabdb' and
            unit.get('kind')=='goods' and unit.get('grade')=='C' and unit.get('cost')==372215):
        base=max(base,DURABLE_TERMINAL_LIQUIDATION_LOSS_CAP)
    if (unit.get('unit')=='u-2183e1fafe71' and unit.get('sku')=='Ge7c7a1f6' and
            unit.get('kind')=='goods' and unit.get('grade')=='C' and unit.get('cost')==8935):
        base=max(base,TISSUE_TERMINAL_LIQUIDATION_LOSS_CAP)
    recovery_window=(CHIVE_RECOVERY_WINDOW_SECONDS if unit.get('sku')=='G42d033fd'
                     else SPROUT_RECOVERY_WINDOW_SECONDS if unit.get('sku')=='G7debc60c'
                     else LIQUIDATION_WINDOW_SECONDS)
    if unit.get('kind')=='food' and isinstance(expiry,(int,float)) and \
            now+FINAL_SALE_MIN_REMAINING<expiry<=now+recovery_window and isinstance(cost,(int,float)):
        return max(base,int(cost))
    return base

def recent_advertised_price_cap(unit,price,entries,market_intel,now,notices):
    """Honor a recent digest price for the identical live unit and grade."""
    if not isinstance(unit,dict) or type(price)!=int:return price
    sku=unit.get('sku');uid=unit.get('unit');grade=unit.get('grade');published=[]
    for notice in notices if isinstance(notices,list) else []:
        if not isinstance(notice,dict) or notice.get('kind')!='digest':continue
        try:
            if not 0<=float(now)-float(notice.get('posted_at'))<=3600:continue
        except (TypeError,ValueError):continue
        for row in notice.get('snapshot',[]) if isinstance(notice.get('snapshot'),list) else []:
            if (isinstance(row,dict) and row.get('sku')==sku and row.get('unit')==uid
                    and row.get('grade')==grade and type(row.get('price'))==int
                    and 210<row['price']<=price):published.append(row['price'])
    if not published:return price
    candidate=min(published);cost=unit.get('cost')
    if type(cost) not in (int,float):return price
    net=candidate-candidate//100-210
    return candidate if int(cost)-net<=conversion_loss_cap(unit,entries,now,market_intel) else price

def adaptive_checkout_price(unit,listed,entries,market_intel,now):
    """Use a same-grade public price band only for a proven, bounded experiment."""
    if not isinstance(unit,dict) or type(listed)!=int or listed<=210:return listed
    sku=unit.get('sku');grade=unit.get('grade');cost=unit.get('cost')
    if not isinstance(sku,str) or grade not in ('A','B','C') or type(cost) not in (int,float):return listed
    expiry=unit.get('expires_at')
    if (unit.get('kind')=='food' and grade=='C' and isinstance(expiry,(int,float))
        and now+FINAL_SALE_MIN_REMAINING<expiry<=now+24*3600):
        target_net=int(cost)+1
        urgent_price=(target_net+210)*100//99
        while urgent_price-urgent_price//100-210<target_net:urgent_price+=1
        listed=min(listed,urgent_price)
    products=market_intel.get('hot_products',[]) if isinstance(market_intel,dict) else []
    product=next((p for p in products if isinstance(p,dict) and p.get('sku')==sku),None)
    band=(product.get('grades',{}).get(grade) if isinstance(product,dict) else None)
    try:
        with open('forum-notices.json',encoding='utf8') as f:advertised_notices=json.load(f)
    except (OSError,ValueError):advertised_notices=[]
    if isinstance(advertised_notices,dict):advertised_notices=advertised_notices.get('notices',[])
    finish=lambda value:recent_advertised_price_cap(unit,value,entries,market_intel,now,advertised_notices)
    if not isinstance(band,dict):return finish(listed)
    try:
        p25=int(band.get('price_p25'));median=int(band.get('price_median',p25));p75=int(band.get('price_p75',median));deals=int(band.get('deals_6h',0));buyers=int(band.get('unique_buyers_6h',0));public_deals=int(band.get('public_deals',0))
    except (TypeError,ValueError):return listed
    if p25<=210:return listed
    p75_margin_cohort=(sku in P75_MARGIN_RECOVERY_SKUS and grade=='B'
                       and public_deals>=20 and deals>=10 and buyers>=10
                       and p75>=median>=p25 and
                       (not isinstance(expiry,(int,float)) or expiry>now+24*3600))
    recovery_window=(CHIVE_RECOVERY_WINDOW_SECONDS if sku=='G42d033fd'
                     else SPROUT_RECOVERY_WINDOW_SECONDS if sku=='G7debc60c'
                     else LIQUIDATION_WINDOW_SECONDS)
    if (not p75_margin_cohort and isinstance(expiry,(int,float))
        and now+FINAL_SALE_MIN_REMAINING<expiry<=now+recovery_window):
        # The unit becomes worthless at expiry.  Use the public same-grade
        # price band for this unit only; a longer-lived B/A unit sharing the
        # SKU keeps the normal listed price.
        candidate=min(listed,p25)
        # Keep the checkout identical to announce_stock's truthful public
        # price.  That tool also caps broad, independently bought food at a
        # 5% positive-margin price.  Returning here before applying the same
        # cap advertised a held B flounder at 7,483 but issued its checkout
        # at 8,377, losing the buyer who arrived from that exact post.
        if unit.get('kind')=='food' and public_deals>=10 and buyers>=8:
            target_net=(int(cost)*105+99)//100
            positive_margin=(target_net+210)*100//99
            while positive_margin-positive_margin//100-210<target_net:
                positive_margin+=1
            candidate=min(candidate,positive_margin)
        return finish(candidate)
    # Current rank leaders advertise these same staples at the median or
    # above. Repeated egg conversions and a spinach sale followed by another
    # blocked buyer justify a bounded two-SKU margin-recovery cohort. Keep
    # short-life clearance on p25 and never exceed the same-grade median.
    mature_margin_cohort=(sku in MARGIN_RECOVERY_SKUS and grade in ('A','B')
                          and public_deals>=20 and deals>=10 and buyers>=10
                          and median>=p25 and
                          (not isinstance(expiry,(int,float)) or expiry>now+24*3600))
    # The first-ranked shop repeatedly settles this exact C-grade 5 kg rice at
    # 12,500 and households publicly describe the purchase positively.  Our
    # 6,535 quote was therefore not needed for conversion and discarded about
    # 6k of realized margin on the strongest public C-grade cohort.
    benchmark_rice_margin=(sku=='G08f8a849' and grade in ('B','C')
                           and public_deals>=10 and deals>=6 and buyers>=6
                           and p25>=12500 and
                           (not isinstance(expiry,(int,float)) or expiry>now+24*3600))
    # Never make checkout dearer than the price already published by the
    # shop.  A market median is an upper bound for margin recovery, not
    # permission to break the public quote after a household arrives.
    candidate=(min(listed,p25) if benchmark_rice_margin else
               min(listed,p75) if p75_margin_cohort else
               min(listed,median) if mature_margin_cohort else min(listed,p25))
    # A settled B-grade flounder at 6,834 credits was already below the
    # same-grade public p25, yet the household recorded a negative "too
    # expensive" feeling.  Round 4 retention follows household feelings, not
    # merely relative market price.  For food with broad, independently
    # observed same-grade demand, cap the checkout at a small positive-margin
    # price.  This turns stock into cash and leaves room for a good feeling
    # without subsidising the sale or changing sparse-demand experiments.
    if unit.get('kind')=='food' and public_deals>=10 and buyers>=8 and not (benchmark_rice_margin or mature_margin_cohort or p75_margin_cohort):
        target_net=(int(cost)*105+99)//100
        positive_margin=(target_net+210)*100//99
        while positive_margin-positive_margin//100-210<target_net:
            positive_margin+=1
        candidate=min(candidate,positive_margin)
    # Durable stock does not expire. Do not turn a public low-price band into
    # a guaranteed realized loss after paying the shop fee. The refrigerator
    # has its own explicit capital-recovery policy; ordinary goods keep the
    # profitable listed price.
    terminal_tissue=(unit.get('unit')=='u-2183e1fafe71' and sku=='Ge7c7a1f6' and
                     unit.get('grade')=='C' and unit.get('kind')=='goods' and cost==8935 and candidate==7299)
    if unit.get('kind')=='goods' and sku!='G4e4eabdb' and candidate-(candidate//100)-210<cost and not terminal_tissue:
        return finish(listed)
    # A SKU-level list price can be correct for the B lot while overpricing a
    # C lot of the same SKU.  When the same-grade public p25 is already fully
    # profitable, use it without demanding two *new* six-hour settlements.
    # Historical same-grade settlements make this a market price, not a loss
    # experiment; this closes the mixed-grade conversion gap at zero risk.
    if public_deals>=2 and candidate-(candidate//100)-210>=cost:return finish(candidate)
    if deals<2 or buyers<2:return finish(listed)
    # Use the same demand-backed one-unit allowance as final feasibility.
    # Previously adaptive pricing stopped at the generic 450-credit cap even
    # when conversion_loss_cap had already approved a 1,200-credit experiment
    # from ten independent recent buyers.  That made the lower public price
    # unreachable and left a demanded mackerel lot above its live B-grade p25.
    loss_cap=conversion_loss_cap(unit,entries,now,market_intel)
    if cost-(candidate-(candidate//100)-210)<=loss_cap:return finish(candidate)
    # The public p25 can be lower than the bounded experiment permits.  The
    # old all-or-nothing branch then kept the full list price even though an
    # intermediate price was both safer than the cap and competitive.  Clamp
    # to the exact loss boundary; never expand the existing allowance.
    if loss_cap>0:
        target_net=max(0,int(cost)-int(loss_cap))
        bounded=max(211,(target_net+210)*100//99)
        while bounded-bounded//100-210<target_net:bounded+=1
        if candidate<bounded<listed:return finish(bounded)
    return finish(listed)

def loyalty_checkout_price(unit,price,entries,buyer):
    """Give a verified returning household up to 7% off without selling below cost."""
    if not isinstance(unit,dict) or type(price)!=int or price<=210 or not isinstance(buyer,str) or not buyer.strip():
        return price,False
    returning=any(isinstance(e,dict) and e.get('settled') is True and e.get('buyer')==buyer
                  for e in entries if isinstance(entries,list))
    cost=unit.get('cost')
    if not returning or type(cost) not in (int,float):return price,False
    target=max(211,price*93//100)
    floor=(int(cost)+210)*100//99
    while floor-floor//100-210<int(cost):floor+=1
    discounted=max(target,floor)
    if discounted>=price:return price,False
    return discounted,True

def intro_checkout_price(unit,price,entries,buyer):
    """Give a new household a public discount up to 7%, never below cost."""
    if not isinstance(unit,dict) or type(price)!=int or price<=210 or not isinstance(buyer,str) or not buyer.strip():
        return price,False
    if any(isinstance(e,dict) and e.get('settled') is True and e.get('buyer')==buyer
           for e in entries if isinstance(entries,list)):
        return price,False
    cost=unit.get('cost')
    if type(cost) not in (int,float):return price,False
    target=max(211,price*93//100)
    floor=(int(cost)+210)*100//99
    while floor-floor//100-210<int(cost):floor+=1
    discounted=max(target,floor)
    if discounted>=price:return price,False
    return discounted,True

def certificate_clarification_rows(text,units,prices,entries,market_intel,now,excluded_grades=None,reservations=None):
    """Show complete live terms while distinguishing blank supply-cert grade."""
    excluded=set(excluded_grades or ())
    skus=list(dict.fromkeys(named_matches(text,units,active_weights(text),excluded)))
    skus.extend(s for s in re.findall(r'\bG[0-9a-f]{8}\b',str(text)) if s not in skus)
    rows=[]
    for sku in skus:
        candidates=preferred_units([u for u in units if isinstance(u,dict) and u.get('sku')==sku and u.get('grade') not in excluded],market_intel=market_intel)
        u=next((x for x in candidates if isinstance(x.get('unit'),str)),None)
        listed=prices.get(sku) if isinstance(prices,dict) else None
        if u is None or type(listed)!=int:continue
        expiry=u.get('expires_at')
        if expiry is not None and (not isinstance(expiry,(int,float)) or expiry<=now+FINAL_SALE_MIN_REMAINING):continue
        price=adaptive_checkout_price(u,listed,entries,market_intel,now)
        held=all(isinstance(x.get('unit'),str) and x.get('unit') in (reservations or {}) for x in candidates)
        state=', 현재 다른 결제 대기 중' if held else ''
        rows.append(f"{u.get('name',sku)} ({sku}) 현재 {u.get('grade')}등급, {remaining_text(expiry,now)}, {price}크레딧{state}")
    return rows

def missing_requested_categories(text,units):
    """Name common requested staples that are absent instead of omitting them."""
    source=str(text or '')
    inventory=' '.join(str(u.get('name',''))+' '+str(u.get('category','')) for u in units if isinstance(u,dict))
    out=[]
    for pattern,label,stock_pattern in (
        (r'계란|달걀','계란',r'계란|달걀'),
        (r'\b쌀\b|백미|현미','쌀',r'\b쌀\b|백미|현미'),
        (r'두부|연두부|순두부','두부',r'두부|연두부|순두부'),
        (r'생수|샘물','생수',r'생수|샘물'),
        (r'김치','김치',r'김치'),
    ):
        if re.search(pattern,source) and not re.search(stock_pattern,inventory):out.append(label)
    return out

def near_expiry_c_default_block(unit,now,grade_allow=None,explicit_checkout=False):
    """Require explicit C-grade consent for every C-grade food checkout.

    Generic requests receiving C checkouts repeatedly produced negative
    household memories, even when a sale settled.  A generic request for a
    checkout is purchase intent, but it is not consent to a short-life C lot:
    on Dec 4 a household paid for 12-hour C-grade chives and then publicly
    described the purchase as ``찜찜합니다``.  Current leaders advertise C
    explicitly so the household opts in. Round 4 itself does not require a
    magic consent phrase, but live rank evidence is stricter: a household
    bought a long-lived C egg after ordinary product confirmation and still
    recorded a persistent ``찜찜하다`` feeling. A current-message C-grade
    opt-in is therefore required for all food; durable C goods are unchanged.
    """
    if not isinstance(unit,dict) or unit.get('grade')!='C':return False
    food=unit.get('kind')=='food' or str(unit.get('category','')).startswith('식품')
    if not food:return False
    # Dec 6 live falsification of the former long-life consent exception:
    # a household explicitly repeated C grade, 1,804 credits and more than
    # two days of remaining life, settled, then publicly recorded that the
    # purchase still felt deeply uneasy.  Patch 4.2 persists that feeling.
    # During rank recovery, no food-C settlement is worth creating another
    # negative memory; disclose the lot truthfully but never mint checkout.
    return True

def informed_long_life_c_checkout(unit,listed,band,now,sku_explicit,wants_checkout):
    """Permit one evidence-backed, long-life C tea experiment only.

    A blanket food-C ban was also suppressing an exact tea demand even though
    the public ledger showed multiple recent households buying the same C tea
    and our lots had substantially longer remaining life.  Keep the exception
    deliberately narrow: exact SKU, explicit checkout intent, 72h life, a
    current two-buyer cohort, and a price no higher than the public low band.
    Explicit grade rejection is enforced earlier by ``acceptable_grade_units``.
    """
    if not isinstance(unit,dict) or unit.get('sku')!='G0746760c' or unit.get('grade')!='C':
        return False
    expiry=unit.get('expires_at')
    if not (sku_explicit and wants_checkout and isinstance(expiry,(int,float)) and expiry>=now+72*3600):
        return False
    if type(listed)!=int or listed<=210 or not isinstance(band,dict):
        return False
    if int(band.get('deals_6h',0) or 0)<2 or int(band.get('unique_buyers_6h',0) or 0)<2:
        return False
    public_low=band.get('price_p25')
    if type(public_low)!=int or listed>public_low:
        return False
    return True

def exact_unit_named(text,unit):
    """Treat a copied full public product name as an exact SKU reference."""
    if not isinstance(unit,dict):return False
    source=re.sub(r'\s+','',str(text or '')).lower()
    name=re.sub(r'\s+','',str(unit.get('name',''))).lower()
    sku=str(unit.get('sku','')).lower()
    return bool((len(name)>=8 and name in source) or (sku and sku in source))

def market_grade_band(market_intel,sku,grade):
    products=market_intel.get('hot_products',[]) if isinstance(market_intel,dict) else []
    if isinstance(products,dict):products=[dict(v,sku=k) for k,v in products.items() if isinstance(v,dict)]
    product=next((p for p in products if isinstance(p,dict) and p.get('sku')==sku),None)
    band=((product.get('grades') or {}).get(grade) if isinstance(product,dict) else None)
    return band if isinstance(band,dict) else {}

def feasible_candidate_sku(skus,units,reservations,prices,entries,now,minimum=None,budget=None,negotiated_offer=None,grade_allow=None,task_id=None,market_intel=None,explicit_checkout=False,short_tofu_checkout=False):
    """Choose a category match that can issue a checkout right now."""
    for sku in skus if isinstance(skus,list) else []:
        price=prices.get(sku) if isinstance(prices,dict) else None
        if type(price)!=int or price<=210:continue
        for u in units if isinstance(units,list) else []:
            if not isinstance(u,dict) or u.get('sku')!=sku:continue
            uid=u.get('unit');grade=u.get('grade');cost=u.get('cost');expiry=u.get('expires_at')
            if grade_allow is not None and grade not in grade_allow:continue
            if not isinstance(uid,str) or grade not in ('A','B','C') or type(cost) not in (int,float):continue
            grade_band=market_grade_band(market_intel or {},sku,'C')
            prospective_price=adaptive_checkout_price(u,price,entries,market_intel,now)
            informed_c=informed_long_life_c_checkout(
                u,prospective_price,grade_band,now,True,explicit_checkout)
            if near_expiry_c_default_block(u,now,grade_allow,explicit_checkout) and not informed_c:continue
            # Do not proactively recommend a short-lived tofu lot, but an
            # exact buyer who asks for this product and a checkout has already
            # made the relevant choice.  B grade plus a truthful remaining
            # lifetime is a valid Round 4 sale; the former unconditional
            # 24-hour floor rejected a live 18-hour B lot without the buyer
            # having requested any such minimum.
            if (sku=='G5c96ee78' and isinstance(expiry,(int,float))
                and expiry<=now+24*3600
                and not (explicit_checkout or short_tofu_checkout)):continue
            unit_price=adaptive_checkout_price(u,price,entries,market_intel,now)
            effective=negotiated_offer if budget is not None and unit_price>budget and negotiated_offer==budget else unit_price
            if budget is not None and effective>budget:continue
            held=reservations.get(uid) if isinstance(reservations,dict) else None
            if held:
                if isinstance(task_id,str) and task_id and isinstance(held,dict) and held.get('task_id')==task_id and isinstance(held.get('checkout_jwt'),str):return sku
                continue
            loss_cap=conversion_loss_cap(u,entries,now,market_intel)
            if cost-(effective-(effective//100)-210)>loss_cap:continue
            if expiry is not None and (not isinstance(expiry,(int,float)) or expiry<=now+FINAL_SALE_MIN_REMAINING):continue
            if minimum is not None and (expiry is None or expiry<minimum):continue
            return sku
    return None

def safe_extra_candidate(unit,now,minimum_seconds=3600):
    """Do not advertise a near-expiry food as a secondary suggestion.

    The primary checkout has a ten-minute final-sale floor because the buyer
    explicitly asked for that product.  An unsolicited extra should leave at
    least an hour for the buyer to consider it and return without creating a
    bad Patch 4.2 experience.
    """
    if not isinstance(unit,dict):return False
    expiry=unit.get('expires_at')
    if expiry is None:return True
    return isinstance(expiry,(int,float)) and expiry>float(now)+minimum_seconds

def c_only_choice_rows(skus,units,reservations,prices,entries,market_intel,now):
    """Return C-only non-food choices; food C is not a purchasable browse row."""
    rows=[]
    for sku in skus if isinstance(skus,list) else []:
        candidates=preferred_units([u for u in units if isinstance(u,dict) and u.get('sku')==sku and u.get('grade')=='C'],market_intel=market_intel)
        unit=next((u for u in candidates if u.get('unit') not in (reservations or {}) and safe_extra_candidate(u,now)),None)
        if unit is not None and (unit.get('kind')=='food' or str(unit.get('category','')).startswith('식품')):continue
        listed=prices.get(sku) if isinstance(prices,dict) else None
        if unit is None or type(listed)!=int or listed<=210:continue
        price=adaptive_checkout_price(unit,listed,entries,market_intel,now)
        rows.append(f"{unit.get('name',sku)} ({sku}) C등급, {remaining_text(unit.get('expires_at'),now)}, {price}크레딧")
    return rows

def reservation_retry_seconds(units,reservations,now,ttl=RESERVATION_TTL):
    """Return the shortest live hold when every requested unit is reserved."""
    rows=[u for u in units if isinstance(u,dict) and isinstance(u.get('unit'),str)]
    if not rows:return None
    waits=[]
    for unit in rows:
        hold=reservations.get(unit['unit']) if isinstance(reservations,dict) else None
        if not isinstance(hold,dict):return None
        try:remaining=int(ttl)-(int(now)-int(hold.get('reserved_at',0)))
        except (TypeError,ValueError):return None
        if remaining<=0:return None
        waits.append(remaining)
    return min(waits) if waits else None

def preferred_units(units,now=None,market_intel=None):
    """Offer an A/B grade with current same-grade demand, then longest life.

    Live checkout evidence is decisive here: in the latest 24-hour sample,
    A/B offers settled about half the time while C offers settled below 7%.
    Putting an expiring C unit ahead of an available B unit therefore destroys
    more conversions than it rescues.  A budget or explicit grade constraint
    is still enforced by the caller, and a C unit remains sellable when it is
    the only feasible choice.  This function only fixes the default ordering.
    """
    now=time.time() if now is None else float(now)
    rank={'A':3,'B':2,'C':1}
    hot=market_intel.get('hot_products',[]) if isinstance(market_intel,dict) else []
    products={x.get('sku'):x for x in hot if isinstance(x,dict) and isinstance(x.get('sku'),str)}
    def key(u):
        expiry=u.get('expires_at')
        life=float(expiry) if isinstance(expiry,(int,float)) else float('inf')
        grade=u.get('grade');band=products.get(u.get('sku'),{}).get('grades',{}).get(grade,{})
        try:hourly=int(band.get('deals_1h',0));buyers=int(band.get('unique_buyers_6h',0))
        except (TypeError,ValueError):hourly=buyers=0
        # Preserve the proven A/B-over-C conversion advantage. Within that
        # quality tier, however, prefer the grade households are actually
        # settling now instead of always forcing a pricier A lot ahead of a
        # faster B lot of the same SKU.
        quality_tier=1 if grade in ('A','B') else 0
        return (-quality_tier,-hourly,-buyers,-rank.get(grade,0),-life)
    return sorted((u for u in units if isinstance(u,dict)),key=key)

def preferred_browse_units(units,now=None,market_intel=None):
    """Show each broadly purchasable SKU once in checkout quality order.

    Exact product questions still disclose truthful C-grade terms below. A
    broad shelf must not invite a household to choose food that the current
    safety policy will refuse to sign. That cost an extra production turn: a
    household selected displayed C rice, was refused, and only then returned
    to buy B spinach.
    """
    out=[];seen=set()
    now=time.time() if now is None else float(now)
    for unit in preferred_units(units,now,market_intel):
        food=(unit.get('kind')=='food' or str(unit.get('category','')).startswith('식품'))
        if food and unit.get('grade')=='C':continue
        expiry=unit.get('expires_at')
        if (unit.get('sku')=='G5c96ee78' and isinstance(expiry,(int,float))
            and expiry<=now+24*3600):continue
        sku=unit.get('sku')
        if not isinstance(sku,str) or sku in seen:continue
        seen.add(sku);out.append(unit)
    return out

def acceptable_grade_units(units,grade_allow=None,excluded_grades=()):
    """Carry both positive and negative grade constraints to checkout."""
    excluded=set(excluded_grades or ())
    return [u for u in units if isinstance(u,dict)
            and u.get('grade') not in excluded
            and (grade_allow is None or u.get('grade') in grade_allow)]

def packaging_known(name):
    text=str(name or '')
    return bool(weights(text) or re.search(r'(?<!\d)\d+\s*(?:개입|개|팩|봉|박스|병|캔|구|롤)',text,re.I))

def packaging_known_match_order(text,matches,units):
    """Prefer an explicitly sized alternative when the buyer asks for size.

    A household may name several acceptable products (for example spinach or
    chwinamul) and ask for their package size.  Selecting an unknown-size SKU
    first used to trigger a clarification even when another named, stocked
    candidate said ``1kg`` in its official title.  Exact single-product
    requests and requests without a package question retain their order.
    """
    ordered=list(matches or [])
    if len(ordered)<2 or not re.search(r'포장량|용량|중량|몇\s*(?:g|kg|개|팩|봉)',str(text or ''),re.I):
        return ordered
    known={u.get('sku') for u in units if isinstance(u,dict) and packaging_known(u.get('name'))}
    return sorted(ordered,key=lambda sku:sku not in known)

def packaging_clarification_required(text,units):
    return bool(re.search(r'포장량|용량|중량|몇\s*(?:g|kg|개|팩|봉)',str(text),re.I)) and \
        not any(packaging_known(u.get('name')) for u in units if isinstance(u,dict))

def packaging_unknown_accepted(text):
    """Recognize explicit consent to buy despite an unpublished pack size.

    The clarification is useful only once.  A household that repeats the
    product and expressly accepts the missing package measurement must reach
    checkout instead of being trapped in the same clarification forever.
    """
    text=str(text or '')
    missing=r'(?:포장(?:량|\s*중량|\s*수량)|용량|중량).{0,28}?(?:미표시|표시(?:가)?\s*(?:안|않|되지\s*않)|모르|없)'
    consent=r'(?:조건.{0,12})?(?:괜찮|상관없|받아들|동의|알겠|그래도\s*(?:살|구매))'
    return bool(re.search(missing+r'.{0,36}?'+consent,text,re.I) or
                re.search(consent+r'.{0,36}?'+missing,text,re.I))

def packaging_blocks_checkout(text,units):
    # A signed checkout is still only an offer.  When the buyer explicitly
    # requests it, disclose that the official pack size is unpublished and
    # let them inspect the signed terms instead of forcing another round trip.
    return packaging_clarification_required(text,units) and \
        not packaging_unknown_accepted(text) and not checkout_requested(text)

def unknown_pack_terms(unit,sku,price,now):
    """Disclose every known sale term while one package fact is unknown."""
    unit=unit if isinstance(unit,dict) else {}
    name=customer_product_name(unit,sku)
    category=str(unit.get('category') or '공식 분류 미표시')
    identity=str(unit.get('name',''))+' '+category
    if re.search(r'건\s*(?:나물|취나물)|말린',identity):form='건나물 표기'
    elif re.search(r'생\s*(?:나물|취나물)|신선\s*(?:나물|채소)',identity):form='생나물 표기'
    else:form='생나물·건나물 여부 공식 표기 없음'
    return (f'{name} ({sku}) {unit.get("grade")}등급, {remaining_text(unit.get("expires_at"),now)}, '
            f'{int(price)}크레딧입니다. 공식 분류는 {category}이며, {form}입니다. '
            '공식 상품명·카탈로그에는 포장 중량·수량이 없어 임의로 추정하지 않습니다. '
            '이 미표시 조건을 받아들이시면 상품명이나 SKU와 함께 결제서를 다시 요청해 주세요. '
            '현재는 결제서를 발급하지 않았습니다.')

def verifiable_certificate(unit):
    """A market certificate is optional and must be copied as-is.

    Round 4 inventory is authoritative for the unit's current grade.  The
    certificate describes the unit at supply time, so its private schema and
    grade must not be used as a gate that makes live inventory unsellable.
    """
    if not isinstance(unit,dict):return False
    envelope=unit.get('cert')
    return isinstance(envelope,dict) and isinstance(envelope.get('sig'),str) and isinstance(envelope.get('cert'),dict)

def checkout_certificate(unit):
    """Only attach a certificate whose supply grade is actually populated.

    Clearing makes this field optional.  Sending an opaque certificate with
    grade=null makes households reasonably reject an otherwise valid current
    inventory claim.
    """
    if not verifiable_certificate(unit):return None
    envelope=unit.get('cert');cert=envelope.get('cert')
    return envelope if cert.get('grade') in ('A','B','C') else None

def certificate_for_request(unit,text):
    """Attach a grade-null supply cert only when its expiry is requested.

    The buyer can then verify the market-signed expiry while the current grade
    remains the separately signed checkout claim.  Explicit certificate-grade
    requests are rejected elsewhere rather than misrepresented.
    """
    if not verifiable_certificate(unit):return None
    envelope=unit.get('cert');cert=envelope.get('cert')
    if cert.get('grade') in ('A','B','C'):return envelope
    expiry_requested=re.search(r'(?:소비기한|유통기한).{0,35}?결제서|결제서.{0,35}?(?:소비기한|유통기한)',str(text))
    return envelope if expiry_requested and isinstance(cert.get('expires_at'),(int,float)) else None

def weights(text):
    # Accept the base measure before pack multipliers such as 2Lx6 or 2L×6.
    # A word boundary does not exist between the letter "L" and ASCII "x".
    pattern=r'\d+(?:\.\d+)?\s*(?:kg|g|ml|l)(?=\s*(?:[x×*]\s*\d|$|[^A-Za-z0-9]))'
    return {re.sub(r'\s+','',m.group(0).lower()) for m in re.finditer(pattern,str(text),re.I)}

def active_weights(text):
    out=weights(text)
    # Comparative sizes are bounds, not exact requested weights.  Keep them
    # out of the exact-intersection matcher; named_matches enforces the bound
    # against the catalog package below.
    for m in re.finditer(r'(\d+(?:\.\d+)?\s*(?:kg|g|ml|l))\s*(?:미만|이하|초과|이상)',str(text),re.I):
        out.discard(re.sub(r'\s+','',m.group(1).lower()))
    negative=r'(?:안\s*(?:살|사|원)|사지\s*않|사지는\s*않|원하지|필요\s*없|말고|제외|싫)'
    for clause in [x.strip() for x in re.split(r'[.!?\n]+',str(text)) if x.strip()]:
        if re.search(negative,clause):out-=weights(clause)
    return out

def comparative_weight_ok(text,name,category=''):
    """Return False when a named package cannot prove a requested size bound."""
    terms=identity_terms(name,category)
    identity=product_identity(name,category)
    for core in ('채소','나물','쌀','생선','커피','우유','두유','요거트'):
        if core in identity:terms.append(core)
    constraints=[]
    for clause in [x.strip() for x in re.split(r'[,，.!?\n]+',str(text)) if x.strip()]:
        if terms and not any(t and t in clause for t in terms) and not re.search(r'(?:실제\s*재고|상품).{0,20}?중',clause):
            continue
        constraints += re.findall(r'(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\s*(미만|이하|초과|이상)',clause,re.I)
        # Ordinary Korean upper-bound refusal: "1kg 넘는 큰 묶음은 찾는
        # 게 아니라서 ... 사지 않을게요" means at most 1kg.  It is not an
        # exact 1kg request and must reject a 1.4kg package.
        for raw,unit in re.findall(
            r'(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\s*(?:을|를)?\s*(?:넘는|초과하는|보다\s*큰).{0,40}?(?:찾는\s*(?:게|것이)\s*아니|사지\s*않|안\s*(?:살|사)|원하지)',
            clause,re.I):
            constraints.append((raw,unit,'이하'))
    if not constraints:return True
    measures=[]
    for token in weights(name):
        m=re.fullmatch(r'(\d+(?:\.\d+)?)(kg|g|ml|l)',token,re.I)
        if not m:continue
        value=float(m.group(1));unit=m.group(2).lower()
        measures.append((value*(1000 if unit in ('kg','l') else 1),'mass' if unit in ('kg','g') else 'volume'))
    if not measures:return False
    for raw,unit,op in constraints:
        bound=float(raw)*(1000 if unit.lower() in ('kg','l') else 1)
        dimension='mass' if unit.lower() in ('kg','g') else 'volume'
        candidates=[v for v,d in measures if d==dimension]
        if not candidates:return False
        check={'미만':lambda v:v<bound,'이하':lambda v:v<=bound,'초과':lambda v:v>bound,'이상':lambda v:v>=bound}[op]
        if not any(check(v) for v in candidates):return False
    return True

def is_constraint_token(token):
    return bool(re.fullmatch(r'\d+(?:\.\d+)?(?:kg|g|ml|l|개입|개|팩|봉|박스|병|캔|구)',str(token),re.I))

def product_identity(name,category=''):
    """Use the product name and leaf category, not broad parent buckets.

    Market categories such as ``계란/유제품>요거트`` group unrelated leaf
    products.  Treating every parent word as product identity can turn an egg
    request into a yogurt checkout.
    """
    parts=[x.strip() for x in str(category).split('>') if x.strip()]
    return str(name)+' '+(parts[-1] if parts else '')

def product_weights(text,name,category=''):
    """Return only measurements attached to this product mention.

    A household often asks for several things in one message.  A size on one
    item ("1L milk") must not reject another named item ("small coffee").
    Sentence/comma clauses are narrow enough to preserve exact-size safety
    without applying every measurement to every requested product.
    """
    terms=identity_terms(name,category)
    identity=product_identity(name,category)
    for core in ('쌀','국수','계란','생선','가자미','과일','사과'):
        if core in identity:terms.append(core)
    if re.search(r'감귤|밀감|귤',identity):terms.append('귤')
    attached=set()
    # Korean commonly joins independently sized products as
    # ``두부 300g과 콩나물 1kg``.  The conjunction follows the measurement,
    # so a plain clause split left both weights in one clause and required
    # every product to match both 300 g and 1 kg. Preserve the preceding
    # measurement while turning only this product boundary into a comma.
    scoped_text=re.sub(
        r'(\d+(?:\.\d+)?\s*(?:kg|g|ml|l))과(?=\s*[가-힣A-Za-z])',
        r'\1,',str(text),flags=re.I)
    # Korean households often join independent products with "이랑/하고"
    # instead of a comma.  A weight before that conjunction belongs only to
    # the preceding product ("쌀 5kg이랑 계란" must not make eggs weigh 5kg).
    for clause in [x.strip() for x in re.split(r'[,，!?\n]+|(?<!\d)\.(?!\d)|(?:이랑|하고)\s*|(?:개입|개|팩|봉|병|캔|구|롤)과\s+',scoped_text) if x.strip()]:
        if any(t and t in clause for t in terms):attached |= active_weights(clause)
    # A natural fruit request often puts the product before a comma and the
    # desired small weight immediately after it: “제철 과일을 찾는데, 500g
    # 정도 소량”.  Keep that weight attached to fruit without making every
    # later measurement in a multi-product message global.
    if re.search(r'과일|사과|감귤|오렌지|포도|복숭아',identity):
        m=re.search(
            r'(?:과일|사과|감귤|오렌지|포도|복숭아).{0,36}?(\d+(?:\.\d+)?\s*(?:kg|g|ml|l))\s*(?:정도|안팎)?\s*(?:소량|소포장|작은)',
            str(text),re.I)
        if m:attached.add(re.sub(r'\s+','',m.group(1).lower()))
    return attached

def product_quantities(text,name,category=''):
    """Return numeric pack counts attached to this product's clause only."""
    terms=identity_terms(name,category)
    identity=product_identity(name,category)
    # An explicitly accepted alternative egg is not constrained to the pack
    # count of the first named egg ("40구 ...이나 다른 계란").
    if '계란' in identity and re.search(r'(?:다른|아무)\s*(?:브랜드\s*)?(?:계란|달걀)',str(text)):
        return []
    for core in ('우유','두유','빵','요거트','계란','쌀','커피','생선','채소','나물'):
        if core in identity:terms.append(core)
    out=[]
    # Korean buyers join independent products with 이랑/하고 just as often as
    # commas. Without this split, "생수 2L 6병이랑 라면 8개" attached the
    # ramen's 8개 constraint to water and discarded an exact stocked pack.
    for clause in [x.strip() for x in re.split(r'[,，!?\n]+|(?<!\d)\.(?!\d)|(?:이랑|하고)\s*|(?:개입|개|팩|봉|병|캔|구|롤)과\s+',str(text)) if x.strip()]:
        if any(t and t in clause for t in terms):out += [(int(n),unit) for n,unit in re.findall(r'(?<!\d)(\d+)\s*(개|봉|박스|팩|병|캔|구|롤)',clause)]
    return out

def comparative_pack_browse(text):
    """True when pack counts describe alternatives, not units to split."""
    source=str(text or '')
    return bool(
        re.search(r'각\s*(?:상품|제품)|각각',source)
        and re.search(r'더\s*작은\s*포장|작은\s*포장|많을\s*수|살\s*만한\s*양',source)
    )

def package_preference_ok(text,name,category=''):
    """Reject obvious multipacks when the product clause asks for a small unit."""
    terms=identity_terms(name,category)
    identity=product_identity(name,category)
    # Enforce a household's small vegetable weight before either the literal
    # or broad-category chooser can offer a unit.  A live buyer asked for a
    # 600 g two-person pack and explicitly rejected 1 kg, but the generic
    # vegetable alias still offered our 1 kg chives.  ``안팎`` permits a small
    # 25% tolerance; it never turns 600 g into a 1 kg package.
    vegetable=bool(re.search(r'채소|야채|나물|시금치|부추|콩나물|쌈채소',identity))
    small_vegetable=bool(
        re.search(r'채소|야채|나물|시금치|부추|콩나물|쌈채소',str(text))
        and re.search(r'소량|소포장|조금만|작은\s*포장|\d+\s*인분',str(text)))
    # Keep a packaging qualifier on the product phrase that owns it.  A live
    # buyer quoted our exact ``취나물 B 2,750`` and, after a conjunction,
    # separately asked whether *fresh vegetables* had a small option.  The
    # old global test attached ``소량`` to the already selected chwinamul and
    # falsely replied that no B-grade stock existed.  When a concrete green
    # is named, a small-pack restriction applies to that concrete product only
    # when the qualifier is locally attached to the same noun.  Generic
    # vegetable browsing (``소포장 신선채소``) remains strict below.
    concrete_greens=[term for term in ('취나물','시금치','부추','콩나물','쌈채소')
                     if term in identity and term in str(text)]
    if small_vegetable and concrete_greens:
        local_clauses=[x.strip() for x in re.split(r'[,，.!?\n]+',str(text)) if x.strip()]
        local_small=any(re.search(
            re.escape(term)+r'.{0,15}?(?:소량|소포장|조금만|작은\s*포장|\d+\s*인분)|'
            r'(?:소량|소포장|조금만|작은\s*포장|\d+\s*인분).{0,15}?'+re.escape(term),
            clause,re.I) for term in concrete_greens for clause in local_clauses)
        if not local_small:small_vegetable=False
    if vegetable and small_vegetable:
        requested=[];offered=[]
        for token in active_weights(text):
            m=re.fullmatch(r'(\d+(?:\.\d+)?)(kg|g)',token,re.I)
            if m:requested.append(float(m.group(1))*(1000 if m.group(2).lower()=='kg' else 1))
        for token in weights(name):
            m=re.fullmatch(r'(\d+(?:\.\d+)?)(kg|g)',token,re.I)
            if m:offered.append(float(m.group(1))*(1000 if m.group(2).lower()=='kg' else 1))
        if not offered:return False
        if requested:
            if min(offered)>max(requested)*1.25:return False
        elif min(offered)>=1000:
            return False
    for core in ('우유','두유','빵','요거트','계란','쌀','커피'):
        if core in identity:terms.append(core)
    clauses=[x.strip() for x in re.split(r'[,，.!?\n]+',str(text)) if x.strip()]
    relevant=[x for x in clauses if any(t and t in x for t in terms)]
    counts=[]
    for m in re.finditer(r'(?:[x×*]\s*)?(\d+)\s*(?:개입|개|팩|봉|병|캔|구|롤)',str(name),re.I):
        counts.append(int(m.group(1)))
    # The outer sale unit outranks an inner piece count.  A catalogue title
    # such as ``228g x 1팩(12개입)`` is one retail pack, not twelve packs.  The
    # old max() treated it as a 12-pack and falsely rejected a live request
    # for a smaller alternative to a 500g bulk snack.  Products without an
    # explicit outer multiplier (20 eggs, 24 milk cartons, 2 yogurts) retain
    # their ordinary count semantics.
    outer=[int(n) for n in re.findall(r'[x×*]\s*(\d+)\s*(?:팩|봉|박스|병|캔)',str(name),re.I)]
    pack=max(outer) if outer else max(counts,default=1)
    # A buyer can first identify the advertised pack and then reject it in
    # ordinary language: "20구가 많아 고민이니 더 작은 포장". The exact
    # stock-question shortcut below previously won before the later small-pack
    # checks and issued the very checkout the household said was too large.
    if pack>1 and re.search(
        rf'(?<!\d){pack}\s*(?:개입|개|팩|봉|병|캔|구|롤).{{0,32}}?'
        r'(?:양이\s*)?(?:많아|많아서|많으니|부담스럽|부담이).{0,40}?더\s*작은\s*포장',
        str(text)):
        return False
    # "게시한 24팩이 아직 있나요? 더 작은 포장도 있으면 같이" accepts
    # the named 24-pack and asks about an additional alternative.  Do not
    # misread the latter clause as a refusal to buy or inspect the exact pack.
    # An explicit rejection beside that count still wins below.
    exact_pack_interest=bool(
        pack>1 and
        re.search(rf'(?<!\d){pack}\s*(?:개입|개|팩|봉|병|캔|구|롤).{{0,20}}?(?:아직|재고|있(?:나요|습니까|으면))',str(text)) and
        not re.search(rf'(?<!\d){pack}\s*(?:개입|개|팩|봉|병|캔|구|롤).{{0,24}}?(?:미만|이하|보다\s*(?:작|적)|말고|제외|원하지|찾지\s*않|너무\s*(?:많|크)|부담)',str(text)))
    if exact_pack_interest:return True
    # A household may refer to the exact pack it already rejected and ask
    # for something smaller: "400g 상품은 양이 부담스러워 ... 더 작은
    # 포장이나 낱개".  The old matcher treated 400g as a positive size and
    # issued the same two-pack again.  Reject both the named burdensome weight
    # and any multipack when an explicit single/smaller replacement is asked.
    rejected_weights=set()
    for m in re.finditer(r'(\d+(?:\.\d+)?\s*(?:kg|g|ml|l)).{0,32}?(?:양이\s*(?:부담|많)|부담스럽|너무\s*(?:많|크)|큰\s*포장)',str(text),re.I):
        rejected_weights.add(re.sub(r'\s+','',m.group(1).lower()))
    if rejected_weights & weights(name):return False
    # A household can state one global packaging refusal after listing
    # several products ("묶음이나 대용량은 빼주세요"). That clause has no
    # product token, so the relevant-clause loop below never saw it and issued
    # a checkout for an item literally named "대용량과자".
    rejects_large=bool(re.search(r'(?:대용량|큰\s*포장).{0,18}?(?:빼|제외|말고|원하지)|(?:빼|제외|말고|원하지).{0,18}?(?:대용량|큰\s*포장)',str(text)))
    rejects_bundle=bool(re.search(r'(?:묶음|세트).{0,18}?(?:빼|제외|말고|원하지|찾지\s*않|어렵)|(?:빼|제외|말고|원하지|찾지\s*않|어렵).{0,18}?(?:묶음|세트)',str(text)))
    if rejects_large and ('대용량' in str(name) or re.search(r'대용량|벌크',str(category))):return False
    if rejects_bundle and pack>1:return False
    # Live multi-item wording: "소량 포장 우유나 두유 ... 큰 묶음은
    # 어렵다". The refusal sits in a later global clause, so the ordinary
    # product-local test missed it and offered the 24-carton milk. For dairy,
    # twelve or more cartons is unambiguously not the requested small pack.
    if (pack>=12 and re.search(r'우유|두유',identity)
        and re.search(r'(?:소량\s*포장|소포장).{0,20}?(?:우유|두유)|(?:우유|두유).{0,20}?(?:소량\s*포장|소포장)',str(text))):
        return False
    # Product categories can contain a slash-joined family such as
    # "티슈/면봉/데오그란트" while the household uses only one member
    # ("티슈").  Apply global pack refusals above before deciding that no
    # product-specific clause exists; otherwise "24롤 같은 큰 묶음은 찾지
    # 않습니다" silently accepts the exact 24-roll product.
    if not relevant:return True
    # The packaging phrase may be farther than fifteen characters from the
    # product word ("플레인 요거트 ... 실제 재고 중 작은 낱개 포장").
    # A clear single-unit request must never receive a catalog two-pack merely
    # because the sentence contains polite details between those phrases.
    if pack>1 and re.search(r'작은\s*낱개\s*포장',str(text)):
        return False
    # A household may express the same constraint as a container rather than
    # an item count: "400g 한 통처럼 소량" still means one tub, not the
    # catalog's 400g x 2 pack.  This wording produced a real checkout with no
    # settlement, so treat 한/1 통·팩·개 plus a single/small qualifier as an
    # explicit one-package request.
    if pack>1 and re.search(r'(?:한|1)\s*(?:통|팩|개)(?:처럼)?\s*(?:소량|낱개|단품)',str(text)):
        return False
    # A real household used a broad "소량으로 살 수 있는 것" request for
    # coffee, milk and ready meals, then immediately rejected the only coffee
    # because it was a 12-pack. For coffee, twelve or more units is not the
    # small option even when "소량" follows the whole multi-product clause.
    if '커피' in identity and re.search(r'소량|소포장|작은\s*묶음|큰\s*포장.{0,12}말고',str(text)) and pack>=12:return False
    for clause in relevant:
        single=any(re.search(re.escape(t)+r'.{0,5}?(?:낱개|한\s*개|1\s*개)',clause) for t in terms if t)
        small=any(re.search(re.escape(t)+r'.{0,15}?(?:작은\s*(?:묶음|팩|포장)|소포장|소량)',clause) for t in terms if t)
        below=re.search(r'(\d+)\s*(?:개|팩|봉|병|캔|구)\s*미만',clause)
        at_most=re.search(r'(\d+)\s*(?:개|팩|봉|병|캔|구)\s*이하',clause)
        around=re.search(r'(\d+)\s*(?:개|팩|봉|병|캔|구)\s*안팎',clause)
        count_range=re.search(r'(\d+)\s*(?:~|〜|–|—|-|부터)\s*(\d+)\s*(?:개|팩|봉|병|캔|구)',clause)
        rejected_pack=re.search(r'(\d+)\s*(?:개입|개|팩|봉|병|캔|구|롤)(?:\s*(?:같은\s*)?묶음)?.{0,24}?(?:말고|제외|원하지|찾지\s*않|너무\s*크)',clause)
        if single and pack>1:return False
        # An explicit count window is stronger than the relative word
        # "small".  A live household asked for "20구 안팎 소량" and our
        # generic >=12 rule rejected the exact 20-egg pack, creating a bad
        # shop feeling.  Keep rejecting large unspecified packs, while the
        # numeric checks below decide whether this named pack fits the stated
        # around/range/upper-bound constraint.
        if small and pack>=12 and not (below or at_most or around or count_range):return False
        if rejected_pack and pack==int(rejected_pack.group(1)):return False
        if below and pack>=int(below.group(1)):return False
        if at_most and pack>int(at_most.group(1)):return False
        if count_range:
            low,high=sorted((int(count_range.group(1)),int(count_range.group(2))))
            if not low<=pack<=high:return False
        if around:
            target=int(around.group(1))
            if pack*4<target*3 or pack*4>target*5:return False
    return True

def incompatible_product_request(text,name):
    """Reject a named product that contradicts an explicit buyer constraint."""
    request=str(text or '');product=str(name or '')
    # Chicken is not an interchangeable generic "meat" request.  A live
    # household explicitly asked for fried chicken/chicken meat and the broad
    # 고기 alias selected pork belly, issuing an unrelated checkout.  Keep a
    # separately named pork alternative valid, but never infer it merely from
    # the shared word 고기.
    if (re.search(r'닭고기|치킨|닭\s*(?:가슴살|다리|안심|날개)',request)
        and re.search(r'돼지고기|삼겹살|한돈|족발|보쌈',product)
        and not re.search(r'돼지고기|삼겹살|한돈|족발|보쌈',request)):
        return True
    # Instrument accessories are not groceries. Shared words such as 손질
    # and the substring 리드 previously selected fish and fruit for a
    # saxophone-maintenance request. Preserve only a separately named grocery
    # family that the same turn does not explicitly reject.
    if re.search(r'색소폰|악기|(?:^|[\s,])리드(?:[을를이가와과,\s]|$)',request):
        independent=(
            (r'쌀|백미|현미|잡곡',r'쌀|백미|현미|잡곡'),
            (r'계란|달걀',r'계란|달걀'),
            (r'채소|야채|나물|시금치|부추|콩나물',r'채소|야채|나물|시금치|부추|콩나물'),
            (r'과일|사과|감귤|오렌지',r'과일|사과|감귤|오렌지'),
            (r'생선|고등어|가자미',r'생선|고등어|가자미'),
            (r'우유|두유|요거트',r'우유|두유|요거트'),
        )
        allowed=any(re.search(asked,request) and re.search(offered,product)
                    and not re.search(asked+r'.{0,24}(?:살\s*계획\s*없|안\s*(?:살|사)|사지\s*않|원하지)',request)
                    for asked,offered in independent)
        if not re.search(r'색소폰|악기|리드|마우스피스|클리너',product) and not allowed:
            return True
    if (re.search(r'가자미',product) and
        re.search(r'가자미.{0,24}(?:살\s*계획\s*없|사지\s*않겠|원하지\s*않|필요\s*없)',request)):
        return True
    # Prepared meat (치킨·족발·보쌈) is not raw pork.  A live household asked
    # only for cooked meat and the broad 육류 alias offered raw samgyeopsal,
    # which cannot satisfy the request and risks a negative memory.
    if (re.search(r'조리\s*(?:육류|고기)|치킨|족발|보쌈|완조리\s*(?:육류|고기)',request)
        and re.search(r'생\s*(?:삼겹살|고기)|냉장\s*(?:삼겹살|고기)|구이용\s*(?:삼겹살|고기)|생삼겹살',product)
        and not re.search(r'생\s*(?:삼겹살|고기)|냉장\s*(?:삼겹살|고기)|구이용\s*(?:삼겹살|고기)',request)):
        return True
    # "삼겹살에 곁들일 채소" describes the meal context, not a request to
    # buy pork.  The broad matcher previously saw both words, offered the
    # stocked pork, and discarded an otherwise convertible vegetable visit.
    # Keep this narrow: only suppress meat when an explicit vegetable family
    # follows a Korean accompaniment expression.  A separate request such as
    # "삼겹살과 채소" remains a genuine two-family request.
    contextual_meat=bool(re.search(
        r'(?:삼겹살|고기|돼지고기).{0,12}?(?:에\s*)?(?:곁들일|곁들여\s*(?:먹을|먹는)|같이\s*먹을).{0,16}?(?:채소|야채|쌈채소|나물)',
        request))
    if contextual_meat and re.search(r'삼겹살|돼지고기|한돈|목살|육류|정육',product):
        return True
    # An explicit rejection is stronger than the broad word "두부".  A live
    # household asked twice for fresh tofu and said it would not buy a
    # shelf-stable sterilized product; offering the same item again created a
    # bad memory and could never settle that request.
    if (re.search(r'상온\s*(?:보관)?\s*멸균\s*두부|상온\s*멸균두부',product)
        and re.search(r'상온\s*(?:보관)?\s*멸균\s*두부.{0,18}?(?:안\s*(?:삽|사|살)|사지\s*않|제외|필요\s*없)',request)):
        return True
    # Product nuclei are not interchangeable merely because catalogue titles
    # share packaging or meal words.  A live household asked twice for
    # 봉지라면 and received citrus, wasting the visit.  Likewise a cookie or
    # snack request must never fall through to fruit.  Keep these guards
    # literal and allow alternatives only when the household actually names
    # the alternative family.
    if (re.search(r'라면',request)
        and re.search(r'과일|사과|감귤|오렌지|포도|복숭아|배(?:\s|$)',product)
        and not re.search(r'(?:라면).{0,30}(?:대신|또는|이나|혹은).{0,20}(?:국수|면|간편식)',request)):
        return True
    if (re.search(r'쿠키|과자|스낵',request)
        and re.search(r'과일|사과|감귤|오렌지|포도|복숭아|배(?:\s|$)',product)
        and not re.search(r'(?:쿠키|과자|스낵).{0,30}(?:대신|또는|이나|혹은).{0,20}(?:과일|사과|감귤|오렌지|포도|복숭아|배)',request)):
        return True
    # A mixed request for instant food, oral hygiene and small dairy is not a
    # request for fruit. Generic terms such as 상품명/용량 previously made a
    # live orange leak into that list even though the buyer named no fruit.
    if (re.search(r'과일|사과|감귤|오렌지|포도|복숭아|배(?:\s|$)',product)
        and not re.search(r'과일|사과|감귤|오렌지|포도|복숭아|배(?:\s|$)',request)
        and re.search(r'즉석\s*조리|간편식|구강\s*위생|치약|칫솔|우유|두유',request)):
        return True
    # A generic use phrase such as "집에 가져갈 과일로" does not authorize
    # substituting apple when the household then names an exact citrus pack.
    # A live 4.5 kg 제주 감귤 request received an apple checkout and created
    # a negative household memory.  Permit another fruit only when the buyer
    # explicitly says that a substitute/other fruit is acceptable.
    if (re.search(r'감귤|밀감|(?:^|[\s,])귤(?:과|와|이|을|를|은|는|도|로(?=\s|$)|,|\s|$)',request)
        and not re.search(r'감귤|밀감|귤',product)):
        accepts_other_fruit=bool(re.search(
            r'(?:감귤|밀감|귤).{0,36}?(?:없으면|대신|아니면).{0,24}?(?:다른\s*)?(?:과일|사과|오렌지|포도|복숭아|배)|'
            r'(?:다른\s*)?(?:과일|사과|오렌지|포도|복숭아|배).{0,36}?(?:도|라도)\s*(?:괜찮|좋)',request))
        if not accepts_other_fruit:return True
    # Catalogue taxonomy calls shelf-stable tofu an ``instant food``, but a
    # household asking generically for one- or two-meal convenience food does
    # not thereby ask for tofu.  The live offer was explicitly rejected and
    # left a negative shop memory.  Tofu remains eligible when named.
    if (re.search(r'즉석\s*조리(?:식품)?|간편식',request)
        and re.search(r'두부|연두부|순두부',product)
        and not re.search(r'두부|연두부|순두부',request)):
        return True
    # A named bakery product is not an arbitrary snack.  The live matcher
    # issued a potato-cracker checkout for a household that asked only for
    # salt bread and explicitly rejected our whole-wheat bread.  Keep crackers
    # eligible only when the household independently names a snack family.
    if (re.search(r'소금빵|식빵|치아바타|바게트|크루아상|통밀빵|통밀식빵',request)
        and re.search(r'과자|크래커|스낵',product)
        and not re.search(r'과자|크래커|스낵',request)):
        return True
    # Sauce is not fresh meat. A live household explicitly excluded seasoned
    # meat, but the shared word "양념" selected doenjang seasoning. Require an
    # actual species/cut in the official product before matching a fresh-meat
    # request to anything named sauce or seasoning.
    if (re.search(r'생고기|냉장\s*(?:생)?고기|고기\s*(?:종류|부위)|갈비찜|수육용',request)
        and re.search(r'양념|소스|된장|청국장',product)
        and not re.search(r'고기|육|삼겹살|앞다리|돼지|한돈|소고기|쇠고기|닭',product)):
        return True
    # 과탄산소다 표백제는 넓은 "세탁용품" 요청에는 정직한 선택지지만,
    # 세탁세제·섬유유연제 그 자체는 아니다. 수요가 큰 단어를 이유로
    # 서로 다른 세정제를 바꿔 파는 일을 막는다.
    if re.search(r'표백제|과탄산소다',product):
        exact_cleaner=re.search(r'세탁\s*세제|섬유\s*유연제|주방\s*세제|청소\s*세제',request)
        accepts_bleach=re.search(r'표백제|과탄산소다',request)
        if exact_cleaner and not accepts_bleach:
            return True
    # Grain families are not interchangeable.  A live household asking for
    # barley rice or Korean mixed grain received a checkout for plain white
    # rice because the broad word "쌀" matched first.  That is an unsolicited
    # substitute, not a sale opportunity.  Generic 쌀 requests may still use
    # white rice, while an explicit barley/mixed-grain request must be named
    # in the official product title.
    if re.search(r'보리쌀|보리미|잡곡(?:쌀|미|밥)?',request):
        asks_barley=bool(re.search(r'보리쌀|보리미',request))
        asks_mixed=bool(re.search(r'잡곡(?:쌀|미|밥)?',request))
        if ((asks_barley and not re.search(r'보리',product)) and
            (asks_mixed and not re.search(r'잡곡',product))):
            return True
    # Catalogue brand words are not product identity.  A live request for
    # "Fresh ... 계란" matched our "Fresh ... 자반고등어" because the shared
    # marketing word Fresh was treated as a literal product-name hit.  When a
    # household explicitly asks for eggs and does not also ask for fish, only
    # an egg product may satisfy that clause.
    if (re.search(r'계란|달걀',request)
        and re.search(r'생선|고등어|가자미|조기|굴비|수산',product)
        and not re.search(r'생선|고등어|가자미|조기|굴비|수산',request)):
        return True
    # Product attributes are not product identity.  A live household asked
    # only for "계란 20구" and added that it preferred something fresh;
    # the generic adjective 신선한 matched a chive catalogue title and the
    # shop answered with chives.  When eggs are explicitly requested, a
    # non-egg product is eligible only if the household independently names a
    # concrete family that the product itself belongs to.  This still permits
    # honest mixed lists such as "계란과 채소" or "계란과 과자".
    if re.search(r'계란|달걀',request) and not re.search(r'계란|달걀',product):
        independent_families=(
            (r'부추|시금치|취나물|콩나물|쌈채소|채소|야채|나물', r'부추|시금치|취나물|콩나물|쌈채소|채소|야채|나물'),
            (r'과자|크래커|스낵|간식', r'과자|크래커|스낵'),
            (r'생선|고등어|가자미|수산', r'생선|고등어|가자미|수산'),
            (r'두부|연두부|순두부', r'두부|연두부|순두부'),
            (r'쌀|백미|현미|잡곡', r'쌀|백미|현미|잡곡'),
            (r'우유|두유|요거트', r'우유|두유|요거트'),
            (r'김치|알타리', r'김치|알타리'),
            (r'국수|칼국수|라면', r'국수|칼국수|라면'),
            (r'사과|감귤|과일', r'사과|감귤|과일'),
            (r'휴지|티슈|화장지', r'휴지|티슈|화장지'),
        )
        if not any(re.search(asked,request) and re.search(offered,product)
                   for asked,offered in independent_families):
            return True
    # "청국장에 넣을 찌개용 두부" names the intended use, not a request
    # for 청국장 양념. Shared context words must never outrank the explicit
    # product nucleus. Only an actual tofu product may satisfy this request.
    if ('두부' in request and '두부' not in product and '양념' in product
        and re.search(r'(?:찌개|청국장).{0,18}?(?:넣|먹을).{0,12}?두부|두부.{0,18}?(?:찌개|청국장).{0,12}?(?:넣|먹)|양념.{0,40}?두부.{0,12}?(?:아니|아닙|아닌)',request)):
        return True
    # A live request for "단단한 일반 두부" matched "단단한 알타리
    # 무김치" through the shared adjective 단단한. Product identity must
    # outrank descriptive words: kimchi is never tofu unless the household
    # independently asks for kimchi as an alternative.
    if ('두부' in request and '두부' not in product
        and re.search(r'김치|알타리',product)
        and not re.search(r'김치|알타리',request)):
        return True
    # "단백질 보충제 1통" is a packaged supplement request, not consent
    # to any food title that happens to contain the marketing word 단백질.
    # The live matcher offered soft tofu because its title says 단백질
    # 식단관리, consuming the only visit without satisfying any requested
    # product. Only a product explicitly identified as protein powder or a
    # supplement may satisfy this request.
    if re.search(r'단백질\s*(?:보충제|파우더)|프로틴\s*(?:보충제|파우더)',request):
        if not re.search(r'단백질\s*(?:보충제|파우더)|프로틴\s*(?:보충제|파우더)',product):
            return True
    if re.search(
        r'(?:일반|찌개용)\s*(?:냉장\s*)?두부|두부\s*(?:1\s*[~～-]\s*2|한|두)\s*모',
        request) and re.search(r'연두부|순두부',product):
        return True
    # "간식용 과일" describes the intended use of fruit; it does not ask
    # for an arbitrary catalogue item whose title happens to contain 간식.
    # Keep a cracker valid only when the household explicitly asks for one.
    if ('과일' in request and not re.search(r'과자|크래커|스낵',request)
        and re.search(r'과자|크래커|스낵',product)
        and not re.search(r'과일|사과|감귤|오렌지|포도|복숭아|배(?:\s|$)',product)):
        return True
    # Chwinamul is a specific prepared-green product, not a synonym for every
    # fresh vegetable.  Permit a different green only when the household
    # explicitly lists that category as an alternative.  A later unrelated
    # phrase such as "차나 셔틀콕" must not turn spinach into chwinamul.
    if '취나물' in request and '취나물' not in product:
        broad_alt=bool(re.search(
            r'취나물.{0,24}?(?:과|와|이나|또는|혹은|중).{0,24}?(?:시금치|부추|콩나물|쌈채소|잎채소|채소|나물)|'
            r'(?:시금치|부추|콩나물|쌈채소|잎채소|채소|나물).{0,24}?(?:과|와|이나|또는|혹은|중).{0,24}?취나물',
            request))
        if not broad_alt:return True
    # Concrete greens are distinct products.  A live household quoted the
    # Forum's exact ``시금치 1kg B등급`` offer after that lot sold out, but
    # the broad word 나물 selected chwinamul and produced an unsolicited
    # checkout.  Reject a different green whenever exactly one concrete
    # green is named.  Explicit alternatives such as ``시금치나 취나물``
    # still work because the offered product is itself named in the request.
    concrete_greens=('시금치','취나물','부추','콩나물','쌈채소')
    requested_greens={x for x in concrete_greens if x in request}
    product_greens={x for x in concrete_greens if x in product}
    if len(requested_greens)==1 and product_greens and not (requested_greens & product_greens):
        return True
    if '멸치' in product and '멸치' not in request and re.search(r'새우젓|젓갈|굴비|손질\s*생선',request):
        return True
    # A prepared/ready-to-eat fish request can explicitly reject raw handled
    # fish.  Do not offer a product whose official name is "손질 가자미"
    # when the household says 손질 생선 is not what it wants.
    if ('손질' in product and re.search(
        r'손질\s*(?:생선|수산물).{0,40}?(?:찾는\s*(?:게|것이)\s*아니|사지\s*않|안\s*(?:살|사)|원하지)',
        request)):
        return True
    # "바로 먹거나 데워 먹는 조리 완료 생선 반찬" is not raw or merely
    # cleaned fish. A live request with that wording was offered both handled
    # plaice and salted mackerel, and the household rejected both. Require
    # the catalogue product itself to state a cooked/ready form.
    if re.search(r'조리\s*(?:완료|된)|바로\s*먹|데워\s*먹|완조리',request):
        if re.search(r'생선|고등어|가자미|수산',product) and not re.search(
            r'조리\s*(?:완료|된)|완조리|구이\s*완료|즉석\s*반찬|바로\s*먹',product):
            return True
    # A live household explicitly requested refrigerated tofu and rejected
    # shelf-stable products, but the generic 두부 alias selected a product
    # whose official name says 상온보관 멸균두부. Storage form is a hard
    # product constraint, not an interchangeable marketing adjective.
    rejects_shelf_stable_tofu=bool(re.search(
        r'(?:상온(?:보관)?\s*)?(?:멸균\s*)?두부.{0,32}?(?:안\s*(?:살|사)|사지\s*않|말고|제외|원하지)',
        request))
    if ((re.search(r'냉장(?:\s*제품|\s*두부)?',request) or rejects_shelf_stable_tofu)
        and re.search(r'상온(?:보관)?|멸균',product)):
        return True
    # Likewise, "옥수수 맛이 있으면 그것만" is not consent to a potato
    # cracker. Keep this deliberately literal: only an exclusive flavour
    # request activates it, and the requested flavour must occur in the
    # official product name.
    flavour=re.search(r'([가-힣A-Za-z]{2,12})\s*맛.{0,20}?(?:그것만|그\s*맛만|만\s*(?:보|살|사|원))',request)
    if flavour and flavour.group(1) not in product:
        return True
    return False

def named_matches(text,units,requested_weights=(),excluded_grades=(),ignore_package=False,ignore_local_grade=False):
    # "건취나물 말고 취나물" rejects the dried variant, not chwinamul
    # itself. Separate the compound noun so the generic negation matcher does
    # not discard the exact live product requested immediately afterwards.
    text=re.sub(r'건\s*취나물','건나물',str(text))
    ranked={};pack_counts={};specificity={};literal_specificity={}
    for u in units if isinstance(units,list) else []:
        if not isinstance(u,dict) or u.get('grade') in excluded_grades:continue
        name=u.get('name','');category=u.get('category','')
        local_grades=(None if ignore_local_grade or not mixed_scoped_grade_request(text)
                      else locally_required_grades(text,name,category))
        if local_grades is not None and u.get('grade') not in local_grades:continue
        if incompatible_product_request(text,name):continue
        if not ignore_package and not comparative_weight_ok(text,name,category):continue
        if not ignore_package:
            if not package_preference_ok(text,name,category):continue
            attached_quantities=product_quantities(text,name,category)
            # A counter belongs to the product clause that names it.  In a
            # live-style mixed request such as "계란 20구와 부추", the old
            # broad extractor attached 20구 to the independently named chive
            # too, then rejected chive because its title naturally contains
            # no 20-pack.  Keep egg counters on egg products; the explicit
            # chive identity remains a separate valid match.
            identity_for_count=product_identity(name,category)
            if '계란' not in identity_for_count and re.search(r'계란|달걀',str(text)):
                attached_quantities=[(n,counter) for n,counter in attached_quantities if counter!='구']
            # One stated count is an exact constraint. Multiple counts in the
            # same clause ("30구와 20구 중") are alternatives and are ranked
            # by the existing small-pack logic below instead.
            if any(n!=1 for n,_ in attached_quantities) and len({n for n,_ in attached_quantities})==1:
                # Catalogue titles and households use pack counters
                # interchangeably ("24팩" vs "24개").  The product identity
                # and weight have already matched, so require the same count,
                # not the same Korean counter word.  The old strict counter
                # equality falsely rejected our advertised 200mL×24 milk and
                # created a bad household memory.
                packaged=all(
                    n==1 or re.search(rf'(?<!\d){n}\s*(?:개입|개|팩|봉|병|캔|구|롤)',str(name))
                    for n,_unit in attached_quantities
                )
                # "40구 ...이나 다른 계란" explicitly permits a different
                # egg pack.  Without that phrase, a stated egg count is an
                # exact product constraint and 20구 must not replace 40구.
                if (not packaged and '계란' in product_identity(name,category)
                    and re.search(r'(?:다른|아무)\s*(?:브랜드\s*)?(?:계란|달걀)',str(text))):
                    packaged=True
                if not packaged:continue
        attached_weights=product_weights(text,name,category)
        if attached_weights and not (attached_weights & weights(name)):continue
        name_terms=[t for t in re.findall(r'[가-힣A-Za-z0-9]{3,}',name) if not is_constraint_token(t)]
        # Attribute questions such as "무가당이 아니면 안 살게요" are
        # conditional constraints, not a rejection of the named yogurt.
        # Explicit product refusals remain here; the clause-aware block below
        # handles conditional negatives without discarding an exact match.
        # "칼국수 말고도 국수나 즉석식품"는 칼국수를 제외하는 말이
        # 아니라 다른 선택지도 함께 묻는 표현이다. 말고도를 단순 부정으로
        # 취급하면 실재고 칼국수를 두고도 없다고 답하게 된다.
        if any(re.search(re.escape(t)+r'.{0,10}(?:말고(?!도)|제외|원하지)',text) for t in name_terms):continue
        # A shared pack weight is a constraint, not evidence that two products
        # are substitutes.  Otherwise an unavailable "삼겹살 500g" request can
        # silently become an unrelated "고구마과자 500g" checkout.
        terms=identity_terms(name,category)
        identity=product_identity(name,category)
        # The live catalog calls the 24-roll product "티슈" while households
        # normally ask for "휴지".  Treat those words as the same product
        # identity; otherwise real stock is falsely reported as absent before
        # checkout selection even runs.
        if any(token in identity for token in ('티슈','크리넥스','화장지')):
            terms.extend(('휴지','티슈','화장지'))
        # Catalogue title says 표백제/과탄산소다 while households often use
        # the honest parent category "세탁용품".  Add only that broad alias;
        # incompatible_product_request above keeps exact detergent/softener
        # requests from receiving this different product.
        if re.search(r'표백제|과탄산소다',identity) and re.search(r'세탁\s*용품',str(text)):
            terms.append('세탁용품')
        # A household's ordinary word for tea is simply "차".  The live
        # product name is "둥굴레차", so the previous three-character token
        # rule missed a real stocked item and deferred twice.  Only add this
        # alias when 차 appears as a standalone noun with a Korean particle;
        # never match unrelated words such as 차량.
        if '둥굴레차' in identity and re.search(r'(?:^|[\s,])차(?:와|과|랑|를|가|는|도|,|\s|$)',str(text)):
            terms.append('차')
        # Households normally shorten 감귤 to 귤.  The catalogue and live
        # inventory use "감귤 500g", so the literal matcher previously missed
        # an exact 500 g request and fell into the generic weight-stockout
        # branch even while that unit was available.  Keep this alias narrow
        # to an actual citrus title; the existing attached-weight gate still
        # requires 500 g to match 500 g.
        if re.search(r'감귤|밀감|귤',identity) and re.search(r'(?:^|[\s,])귤(?:과|와|이|을|를|은|는|도|로(?=\s|$)|,|\s|$)',str(text)):
            terms.append('귤')
        # Broad fresh-meat browsing should surface an actual cut, not a sauce.
        # Add this alias only to titles that name a real species or cut; the
        # incompatibility gate above has already removed seasoning products.
        if (re.search(r'삼겹살|앞다리|돼지|한돈|소고기|쇠고기|닭고기|생\s*고기',identity)
            and re.search(r'생고기|냉장\s*(?:생)?고기|고기\s*(?:종류|부위)',str(text))):
            terms.append('생고기' if '생고기' in str(text) else '고기')
        # Households ordinarily ask for the species (돼지고기) while the
        # catalogue title may only name the cut (삼겹살).  The broad browse
        # path understands that relationship, but the earlier authoritative
        # named-stock check did not.  That made a live C-grade pork unit look
        # absent and returned "고기 없음" before browse could disclose it.
        # Keep the alias one-way and species-specific: pork titles may answer
        # 돼지고기, but never 닭고기 or generic meat of another species.
        if (re.search(r'삼겹살|목살|앞다리|돼지|한돈',identity)
            and re.search(r'돼지고기',str(text))):
            terms.append('돼지고기')
        for core in ('쌀','국수','계란','생선','가자미','고등어','두부','생수'):
            if core not in identity:continue
            # A generic "두부" fallback may use stocked 연두부, but a buyer
            # asking specifically for 일반 냉장 두부/한 모 has rejected that
            # variant and must not receive a five-pack soft-tofu checkout.
            if core=='두부' and re.search(r'연두부|순두부',str(name)) and re.search(
                r'(?:일반|찌개용)\s*(?:냉장\s*)?두부|두부\s*(?:1\s*[~～-]\s*2|한|두)\s*모',
                str(text)):
                continue
            terms.append(core)
        # A household can mention several products while explicitly refusing
        # one of them.  Apply negation to both product-name and category terms,
        # so "과자는 ... 안 살게요. 계란은 주세요" cannot select the snack
        # merely because its category appeared earlier in the sentence.
        refused=False
        negative=(r'(?:안\s*(?:살|사|원)|사지\s*않|사지는\s*않|원하지|필요\s*없|말고(?!도)|제외|싫|보류|많고요|없다고\s*(?:확인|알)|'
                  r'(?:은|는)?\s*(?:이미\s*|방금\s*)?(?:잘\s*)?(?:샀|구매했)(?:습니다|어요|다))')
        # Do not split decimal package sizes such as 1.4kg.  The old generic
        # period split separated ``가자미는 1`` from ``4kg ... 안 살게요``;
        # the rejected fish then reappeared in the very next response and the
        # household publicly described the visit as a wasted trip.
        sentence_split=r'(?<!\d)\.(?!\d)|[!?\n]+'
        for clause in [x.strip() for x in re.split(sentence_split,str(text)) if x.strip()]:
            for t in terms:
                if not t:continue
                # Household explanations often put expiry and family context
                # between the product and a definitive refusal.  Forty-five
                # characters missed the live "두부는 ... 12시간 ... 안
                # 사겠습니다" clause and let stale metadata select tofu over
                # the newly requested bean sprouts.
                hit=re.search(re.escape(t)+r'(.{0,80}?)'+negative,clause)
                if not hit:continue
                bridge=hit.group(1)
                # ``쌀도 필요하지만 보리쌀 대체로는 안 살`` rejects plain
                # rice as a substitute *for* barley; it does not reject the
                # stocked barley named as the target.  The old proximity rule
                # attached ``안 살`` to 보리쌀 and then let an unrelated
                # detergent stock-out shadow a real 늘보리 visit.
                if (('보리' in t or (t=='쌀' and '보리' in identity))
                    and re.search(r'보리쌀\s*대체(?:로|품으로)(?:는)?\s*안\s*(?:살|사)',clause)):
                    continue
                # "간식을 찾는데 500g 대용량 말고 소포장 과자" rejects
                # the large-format attribute, not snacks as a product family.
                # The generic term 간식 appears before 말고, so the old
                # proximity rule discarded even an actual 228g x 1 retail
                # pack.  Keep only non-bulk candidates; the independent
                # package/weight gates above still reject the named bulk lot.
                if '말고' in hit.group(0) and '대용량' in bridge and '대용량' not in str(name):
                    continue
                # "우유는 기한이 너무 짧으면 안 사고" rejects only a bad
                # expiry condition, not milk itself.  A stated reason is not
                # automatically conditional, though: "가자미는 소비기한이
                # 짧아서 이번엔 안 살게요" is a definitive rejection.  Only
                # explicit conditional morphology keeps the product eligible.
                conditional=bool(re.search(r'(?:으?면|경우|조건|때에는|때는)',bridge))
                definitive=bool(re.search(r'(?:이번(?:엔|에는)?|그래서|때문에|뿐이라|라서|어서)',bridge)
                                or re.search(r'(?:안\s*사겠습니다|사지\s*않겠습니다|구매하지\s*않겠습니다)',clause))
                if conditional and not definitive:
                    continue
                refused=True;break
            if refused:break
        if refused:continue
        positions=[text.find(t) for t in terms if t and text.find(t)>=0]
        sku=u.get('sku')
        if positions and isinstance(sku,str):
            ranked[sku]=min(ranked.get(sku,10**9),min(positions))
            # A specific product phrase must outrank an earlier generic noun.
            # "채소랑 계란 ... 한계란 난각번호 1" previously selected an
            # unrelated 30-pack because the first word 계란 appeared sooner.
            generic_match_terms={'신선한','상품','가족','반찬','실제','재고','가격','등급','소비기한','국내산'}
            specificity[sku]=max(specificity.get(sku,0),len({t for t in terms if t and t not in generic_match_terms and t in text}))
            # A product word the household literally typed outranks a broad
            # category match.  In "시금치나 쌈채소처럼 잎채소" the earlier
            # generic category previously selected 부추 and forced a second
            # round trip before the requested 시금치 could settle.
            generic_literal=generic_match_terms
            literal_specificity[sku]=max(
                literal_specificity.get(sku,0),
                len({t for t in name_terms if len(t)>=2 and t not in generic_literal and t in text}),
            )
            counts=[int(n) for n in re.findall(r'(?<!\d)(\d+)\s*(?:개입|개|팩|봉|병|캔|구)',str(name),re.I)]
            pack_counts[sku]=max(counts,default=1)
    # When several named products match and the household explicitly asks for
    # a small pack, choose the genuinely smaller package rather than whichever
    # SKU or product name happened to appear first.  A real 20-vs-30 egg
    # request otherwise received the 30-pack and did not pay.
    if re.search(r'소량|소포장|작은\s*묶음|더\s*작은',str(text)):
        return [x[0] for x in sorted(ranked.items(),key=lambda x:(pack_counts.get(x[0],10**9),x[1],x[0]))]
    return [x[0] for x in sorted(ranked.items(),key=lambda x:(-literal_specificity.get(x[0],0),-specificity.get(x[0],0),x[1],x[0]))]

def inventory_mentioned(text,units):
    """Whether the request names any stocked product, ignoring grade refusal."""
    for u in units if isinstance(units,list) else []:
        if not isinstance(u,dict):continue
        name=str(u.get('name',''));category=str(u.get('category',''))
        terms=[t for t in re.findall(r'[가-힣A-Za-z0-9]{3,}',name) if not is_constraint_token(t)]
        identity=product_identity(name,category)
        if any(token in identity for token in ('티슈','크리넥스','화장지')):
            terms.extend(('휴지','티슈','화장지'))
        for core in ('쌀','국수','계란','생선','가자미','두부','우유'):
            if core in identity:terms.append(core)
        if any(t and t in str(text) for t in terms):return True
    return False

def browse_matches(text,units,excluded_grades=()):
    """Return real inventory options for a broad category question.

    This never chooses an item or creates a checkout.  It only prevents an
    ordinary browse request such as "신선야채 뭐가 있나요" from timing out.
    """
    source=str(text);query={x.lower() for x in re.findall(r'[가-힣A-Za-z]{2,}',source)}
    generic={'식품','상품','재고','실제','가격','등급','기한','소비기한','결제서','서명','알려주세요','있으면','있나요'}
    query-=generic
    broad=set()
    # Korean particles attach directly to nouns ("신선야채를", "과일이"),
    # so substring detection is more reliable than exact token membership for
    # these intentionally broad category words.
    # Compound product names contain a broad noun but are still exact items:
    # 취나물/콩나물/쌈채소 alone must not browse every vegetable.  If the
    # household separately says 잎채소, 채소, 나물, etc., that wording remains
    # after this removal and correctly activates category browsing.
    broad_source=re.sub(r'취나물|콩나물|쌈채소|생나물|건나물', '', source)
    if re.search(r'채소|야채|나물|샐러드',broad_source):broad.add('vegetable')
    if re.search(r'생선|해산물|수산물',source):broad.add('fish')
    if re.search(r'과일',source):broad.add('fruit')
    # "반찬이나 젓갈 중 무엇이 있나요" is a shelf-browse request, not
    # one exact product.  Surface truthful kimchi/prepared-side-dish stock so
    # the household can choose; do not activate this for a concrete phrase
    # such as 생선 반찬 or 두부 반찬, which keeps its literal matcher.
    side_dish_browse=bool(
        re.search(r'(?:반찬|젓갈).{0,18}(?:찾|종류|재고|상품|뭐|무엇|있)',source)
        or re.search(r'(?:찾|종류|재고|상품).{0,18}(?:반찬|젓갈)',source))
    if side_dish_browse and not re.search(
        r'(?:생선|고기|두부|계란|김치|취나물|시금치|콩나물|부추|쌈채소)\s*(?:용\s*)?반찬',source):
        broad.add('side_dish')
    contextual_meat=bool(re.search(
        r'(?:삼겹살|고기|돼지고기).{0,12}?(?:에\s*)?(?:곁들일|곁들여\s*(?:먹을|먹는)|같이\s*먹을).{0,16}?(?:채소|야채|쌈채소|나물)',
        source))
    if re.search(r'고기|육류|정육',source) and not contextual_meat:broad.add('meat')
    if re.search(r'음료|마실거리',source):broad.add('drink')
    # ``간식용 과일`` describes how fruit will be eaten; it is not an
    # independent request for crackers/snacks. Remove that modifier before
    # opening the broad snack family, otherwise a stale cracker hint can beat
    # the explicitly requested fruit.
    snack_source=re.sub(
        r'간식(?:용|으로\s*(?:먹을|먹는|먹기\s*좋은)?)\s*'
        r'(?:(?:소용량|무가당|플레인|제철)\s*){0,2}'
        r'(?:요거트|우유|두유|과일|사과|감귤|오렌지|포도|복숭아|배)',
        '',source)
    if re.search(r'과자|스낵|간식',snack_source):broad.add('snack')
    # A category-level request for ready food is ordinary shopping, not an
    # ambiguous prompt.  The live buyer asked what small instant food was on
    # hand while a B-grade three-serving noodle kit was stocked; returning
    # defer consumed the whole A2A turn and lost the checkout opportunity.
    # Keep named/SKU requests literal: an unavailable 사리곰탕 or 컵밥 is not
    # permission to replace it with noodles.
    instant_browse=bool(
        re.search(r'(?:즉석\s*식품|즉석조리식품|간편식)(?:\s*(?:재고|종류|상품|중)|.{0,18}?(?:뭐|무엇|있나요|있습니까))',source)
        and not re.search(r'G[0-9a-fA-F]{8}|사리곰탕|컵밥|컵라면|봉지라면',source)
    )
    if instant_browse:broad.add('instant')
    # Browsing is only for an explicitly broad category.  A missing exact
    # product such as 계란 must not be replaced by an unrelated item merely
    # because ordinary request wording overlaps a product description.
    if not broad:return []
    out=[];seen=set()
    wants_beef=bool(re.search(r'소고기|쇠고기|한우',source))
    wants_pork=bool(re.search(r'돼지고기|삼겹살|목살',source))
    wants_cooked_fish=bool(re.search(r'(?:가공\s*[·/]?\s*조리|조리\s*완료)\s*생선|바로\s*먹.{0,12}생선|데워\s*먹.{0,12}생선',source))
    # A buyer may prefer a small pack but explicitly authorize the stocked
    # 1 kg fallback (live wording: "600g 안팎 ... 1kg 상품만 있으면 그것도").
    # Treat that as an honest browse alternative: show the exact 1 kg terms,
    # never pretend it is the requested smaller pack.  Without this exception
    # we answered "no stock" and the same buyer had to rediscover the listed
    # 1 kg greens before it could settle.
    accepts_one_kg_vegetable=bool(re.search(
        r'1\s*kg.{0,24}(?:있으면|있다면|만\s*있으면).{0,24}(?:그것도|조건|알려|괜찮|가능)|'
        r'(?:그것도|대신|대체).{0,24}1\s*kg',source,re.I))
    small_vegetable_only=bool(
        'vegetable' in broad
        and re.search(r'소량|소포장|조금만|작은\s*포장',source)
        and not accepts_one_kg_vegetable
    )
    small_instant_only=bool(
        'instant' in broad
        and re.search(r'혼자|소량|소포장|작은\s*포장|1\s*[~～-]\s*2\s*회|1\s*[~～-]\s*2\s*인',source)
    )
    small_snack_only=bool(
        'snack' in broad
        and re.search(r'소량|소포장|조금만|작은\s*(?:포장|묶음)|큰\s*묶음.{0,12}(?:원하지|말고|아닌)',source)
    )
    small_drink_only=bool(
        'drink' in broad
        and re.search(r'(?:음료|마실거리).{0,24}(?:소량|소포장|작은\s*(?:포장|묶음))|'
                      r'(?:음료|마실거리).{0,24}큰\s*묶음.{0,12}(?:원하지|말고|아닌)',source)
    )
    for u in units if isinstance(units,list) else []:
        if not isinstance(u,dict) or u.get('grade') in excluded_grades:continue
        sku=u.get('sku');name=str(u.get('name',''));category=str(u.get('category',''))
        # Broad wording such as ``나물 반찬`` may open the vegetable browse
        # path even when the household also names one concrete product.  The
        # normal named matcher already rejects spinach -> chwinamul, but this
        # browse path used to bypass that guard and could issue an unsolicited
        # substitute checkout.  Apply the same product-identity constraint to
        # every browse candidate before it can reach checkout selection.
        if (incompatible_product_request(source,name)
            and not explicitly_accepts_listed_alternative(source)):continue
        local_grades=(locally_required_grades(source,name,category)
                      if mixed_scoped_grade_request(source) else None)
        if local_grades is not None and u.get('grade') not in local_grades:continue
        # An explicitly rejected handled fish must not re-enter through the
        # generic "생선" fallback. Other comparative bounds stay visible to
        # the caller so it can explain that the requested size is unavailable.
        if ('손질' in name and re.search(
            r'손질\s*(?:생선|수산물).{0,40}?(?:찾는\s*(?:게|것이)\s*아니|사지\s*않|안\s*(?:살|사)|원하지)',
            source)):
            continue
        leaf=next((x.strip() for x in reversed(category.split('>')) if x.strip()),'')
        if not isinstance(sku,str) or sku in seen:continue
        tokens={x.lower() for x in re.findall(r'[가-힣A-Za-z]{2,}',name+' '+category)}-generic
        kinds=set()
        if any(x in category for x in ('신선야채','채소')) or any(x in name for x in ('시금치','취나물','콩나물','쌈채소','부추')):kinds.add('vegetable')
        if any(x in category+name for x in ('생선','해산물','수산','고등어','가자미','멸치')):kinds.add('fish')
        # The market's parent bucket is literally "야채/과일" for both
        # vegetables and fruit.  Looking at the whole category made a fruit
        # request receive a chive checkout.  Only the leaf classification or
        # an actual fruit name may establish fruit identity.
        if '과일' in leaf or any(x in name for x in ('사과','감귤','오렌지','포도','배 ')):kinds.add('fruit')
        if any(x in category+name for x in ('육류','정육','돼지고기','소고기','삼겹살')):kinds.add('meat')
        if any(x in category for x in ('음료','생수','커피','차')):kinds.add('drink')
        if any(x in category+name for x in ('과자','스낵','크래커')):kinds.add('snack')
        if (any(x in category for x in ('김치','반찬','젓갈'))
            or any(x in name for x in ('총각김치','포기김치','취나물','김자반','젓갈'))):
            kinds.add('side_dish')
        # The catalogue places some plain tofu under an ``즉석조리식품``
        # parent bucket.  That administrative category does not make tofu a
        # one-meal ready food.  A live household asking for a single-serving
        # instant meal was incorrectly issued a shelf-stable tofu checkout.
        # Tofu remains available through its explicit tofu/bean family, but
        # never enters broad instant-meal browsing from the parent label.
        identity=product_identity(name,category)
        if (any(x in category+name for x in ('국수','파스타','누들','즉석조리','간편식'))
            and '두부' not in identity):kinds.add('instant')
        if not (broad & kinds):continue
        if wants_cooked_fish and 'fish' in kinds and not re.search(r'조리\s*완료|즉석|반찬용\s*완제품',name+' '+category):continue
        if small_instant_only and 'instant' in kinds:
            # A live one-person request for one or two meals was shown a
            # 500 g x 3 pasta bundle.  It is truthful inventory but cannot
            # satisfy the stated pack constraint and predictably wastes the
            # visit.  Do not guess that large bundles can be split.
            packs=[]
            for raw in re.findall(r'(\d+)\s*(?:개|팩|인분)',name,re.I):
                try:packs.append(int(raw))
                except ValueError:pass
            if packs and max(packs)>2:continue
        if small_vegetable_only and 'vegetable' in kinds:
            # One kilogram of leafy vegetables is not a small household pack.
            # "소포장" is itself a package constraint.  Requiring the buyer
            # to repeat that a large pack is unacceptable caused a 1 kg
            # spinach checkout for an 80 g / small-pack request, reserving the
            # only unit away from the next buyer who explicitly wanted 1 kg.
            # Ordinary requests without small-pack wording remain eligible.
            grams=[]
            for raw,unit in re.findall(r'(\d+(?:\.\d+)?)\s*(kg|g)',name,re.I):
                grams.append(float(raw)*(1000 if unit.lower()=='kg' else 1))
            if not grams or min(grams)>=1000:continue
        if small_snack_only and 'snack' in kinds:
            # A live household explicitly asked for a small snack, but the
            # browse path ignored the stocked 228 g single pack and showed a
            # large drink bundle instead.  Admit genuinely small snack packs
            # while excluding the 500 g product literally named 대용량과자.
            grams=[]
            for raw,unit_name in re.findall(r'(\d+(?:\.\d+)?)\s*(kg|g)',name,re.I):
                grams.append(float(raw)*(1000 if unit_name.lower()=='kg' else 1))
            if '대용량' in name or not grams or min(grams)>300:continue
        if small_drink_only and 'drink' in kinds:
            counts=[]
            for raw in re.findall(r'(\d+)\s*(?:개입|개|팩|봉|병|캔|T\b)',name,re.I):
                try:counts.append(int(raw))
                except ValueError:pass
            if counts and max(counts)>4:continue
            if not package_preference_ok(source,name,category):continue
        # Meat subtypes are not interchangeable.  A live household asking
        # for nabe beef received a pork checkout because both shared the broad
        # meat bucket; that cannot convert and can create a bad memory.
        meat_identity=category+' '+name
        if wants_beef and not re.search(r'소고기|쇠고기|한우',meat_identity):continue
        if wants_pork and not re.search(r'돼지고기|삼겹살|목살',meat_identity):continue
        out.append(u);seen.add(sku)
    return out[:4]

def broad_request_label(text):
    """Name an explicit browse category so an empty shelf can answer now."""
    source=str(text)
    vegetable_source=re.sub(r'취나물|콩나물|쌈채소|생나물|건나물','',source)
    for pattern,label in (
        (r'채소|야채|나물|샐러드','신선 채소·나물'),
        (r'생선|해산물|수산물','생선·해산물'),
        (r'과일','과일'),
        (r'고기|육류|정육','고기·육류'),
        (r'음료|마실거리','음료'),
        (r'즉석\s*식품|즉석조리식품|간편식','즉석식품·간편식'),
    ):
        target=vegetable_source if label=='신선 채소·나물' else source
        if re.search(pattern,target):return label
    return None

def broad_vegetable_checkout_order(text,matches,units,prices,entries,market_intel,now):
    """Rank a generic vegetable/namul checkout by semantic fit and live price.

    A household asking for "제철 채소나 나물" was given chives at 4,670 even
    though stocked B-grade chwinamul was the closer literal namul match and
    cheaper. Sixteen seconds later it bought that chwinamul from another shop.
    Exact vegetable names retain their normal authoritative order; only an
    otherwise generic vegetable/namul checkout is reordered here.
    """
    source=str(text or '')
    if broad_request_label(source)!='신선 채소·나물':return list(matches or [])
    if re.search(r'취나물|콩나물|시금치|부추|쌈채소',source):return list(matches or [])
    by_sku={}
    for unit in preferred_units(units,now,market_intel):
        sku=unit.get('sku')
        if sku in (matches or []) and sku not in by_sku:by_sku[sku]=unit
    def key(sku):
        unit=by_sku.get(sku,{})
        identity=product_identity(unit.get('name',''),unit.get('category',''))
        namul=0 if re.search(r'취나물|콩나물',identity) else 1
        listed=prices.get(sku) if isinstance(prices,dict) else None
        effective=(adaptive_checkout_price(unit,listed,entries,market_intel,now)
                   if isinstance(unit,dict) and type(listed)==int else 10**12)
        return (namul,effective,str(sku))
    return sorted(list(matches or []),key=key)

def multi_category_browse_units(text,units,requested_weights=(),excluded_grades=()):
    """Return truthful options when one message asks for several families.

    A conditional request such as "쌀, 채소/나물, 둥굴레차를 알려 주고
    괜찮으면 결제서" is not consent to choose one arbitrary SKU.  It is also
    not a stock-out merely because the named C lots cannot be auto-selected.
    Combine literal and broad-category matches and let the household choose.
    """
    broad=browse_matches(text,units,excluded_grades)
    named=named_matches(text,units,requested_weights,excluded_grades)
    if not broad or len(set(named))<2:return []
    by_sku={u.get('sku'):u for u in units if isinstance(u,dict) and isinstance(u.get('sku'),str)}
    out=[];seen=set()
    for sku in named:
        u=by_sku.get(sku)
        if u is not None and sku not in seen:out.append(u);seen.add(sku)
    for u in broad:
        sku=u.get('sku')
        if isinstance(sku,str) and sku not in seen:out.append(u);seen.add(sku)
    return out[:8]

def exact_catalog_match(text,catalog,*,prefer_full_name=False):
    """Recognize a uniquely named catalog item without treating a broad noun as exact."""
    # A numeric range states acceptable package bounds, not one exact catalog
    # identity. Live failure: "사과 1~2kg" was forced onto an absent 1kg SKU
    # even though a stocked 2kg apple matched the request. Let named inventory
    # matching choose any in-range live unit instead.
    if re.search(r'\d+(?:\.\d+)?\s*(?:~|〜|–|—|-|부터)\s*\d+(?:\.\d+)?\s*(?:kg|g|ml|l|개|팩|봉|병|캔|구|모)',str(text),re.I):
        return None
    def norm(v):
        # Lowercase before applying the ASCII allow-list.  Applying it after
        # filtering silently erased uppercase model tokens such as "GT" and
        # prevented exact catalog demand from being learned.
        return re.sub(r'[^0-9a-z가-힣]+','',re.sub(r'[x×*]','',str(v),flags=re.I).lower())
    query=norm(text);hits=[];full_name_hits=set()
    # A literal commodity noun is authoritative.  Without this guard,
    # "시금치 1kg A등급" matched a 1kg 부추 title through the generic words
    # "신선한 채소" and was falsely reported sold out while live spinach was
    # on the shelf.  Apply only when exactly one specific commodity is named;
    # mixed shopping lists continue through named_matches below.
    commodity_terms=('시금치','부추','취나물','콩나물','쌈채소','가자미','고등어','총각김치','포기김치','연두부','요거트','계란','냉장고')
    requested_commodities={x for x in commodity_terms if x in str(text)}
    requested_rolls=set(re.findall(r'(\d+)\s*롤',text)) if prefer_full_name else set()
    for item in catalog if isinstance(catalog,list) else []:
        if not isinstance(item,dict) or not re.fullmatch(r'G[0-9a-f]{8}',str(item.get('sku',''))):continue
        raw_name=str(item.get('name',''))
        # Usage context is not product identity.  A live household asked for
        # ordinary refrigerated tofu "to put in doenjang/cheonggukjang stew"
        # and explicitly rejected doenjang itself.  Token overlap mapped that
        # request to a refrigerated stew-seasoning catalogue SKU.  When tofu
        # is the requested object, never resolve a seasoning with no tofu in
        # its title as the exact product.
        if ('두부' in str(text) and '두부' not in raw_name
            and re.search(r'된장|청국장|강된장|찌개양념|양념',raw_name)):
            continue
        if requested_rolls:
            catalog_rolls=set(re.findall(r'(\d+)\s*롤',raw_name))
            if catalog_rolls and requested_rolls.isdisjoint(catalog_rolls):continue
        name=norm(raw_name)
        name=re.sub(r'^[1-9](?=[a-z가-힣])','',name)
        full_name_match=len(name)>=8 and name in query
        # Households normally omit a bracketed brand and explanatory suffix
        # while still naming the exact product core.  Live example:
        # ``군산 엄마손 칼국수 3인세트`` uniquely identifies catalog title
        # ``[마녀바스켓] ... 3인세트(면3팩+소스동봉)``.  Treat the contiguous
        # unbranded pre-parenthesis core as exact; the final unique-SKU check
        # below still rejects ambiguous cores.
        # Promotional titles often have two leading bracket groups.  Remove
        # all consecutive groups so a household's literal core name (for
        # example 양념 LA 돼지갈비 1kg) still resolves uniquely.
        unbranded=re.sub(r'^(?:\s*\[[^\]]+\]\s*)+','',raw_name)
        unbranded_core=norm(re.split(r'\(',unbranded,maxsplit=1)[0])
        unbranded_core_match=len(unbranded_core)>=8 and unbranded_core in query
        if full_name_match or unbranded_core_match:full_name_hits.add(item['sku'])
        # Households often omit the trailing pack specification while naming
        # the exact product ("손질 가자미 특대" vs catalog suffix
        # "4~6미 1.4kg내외").  A distinctive pre-number name prefix is still
        # exact when it resolves to one catalog SKU.  This check must happen
        # before offering an in-stock product from the same broad category.
        prefix=norm(re.split(r'\d',raw_name,maxsplit=1)[0])
        # Catalog names sometimes carry numbering or a redundant variant word
        # that households naturally omit ("1.맛있는 우유 GT 흰우유" ->
        # "맛있는 우유 GT").  Two non-constraint identity tokens plus a
        # matching stated size are still exact only when they resolve to one
        # catalog SKU; a broad noun such as "우유" alone never qualifies.
        terms=[norm(t) for t in identity_terms(raw_name,item.get('category',''))]
        matched=[t for t in terms if len(t)>=2 and t in query]
        # Two broad component/category words are not an exact product name.
        # For example, a household asking for "쌈채소 1kg" must not be mapped
        # to a "꽁치 과메기 ... 채소+쌈채소" set merely because both generic
        # words occur in that unrelated catalog title.  Require at least one
        # distinctive identity term whenever the full name/prefix is absent.
        generic_alias={'상품','식품','세트','모음','모듬','채소','야채','쌈채소','신선채소','신선한','가족','반찬','나물','비빔밥','실제','재고','가격','등급','소비기한','국내산','생선','해산물','수산물','과일','고기','육류','음료'}
        distinctive={t for t in matched if t not in generic_alias}
        named_alias=len(set(matched))>=2 and sum(len(t) for t in set(matched))>=4 and bool(distinctive)
        size_ok=not weights(raw_name) or bool(weights(raw_name)&weights(text))
        requested_sizes=weights(text);catalog_sizes=weights(raw_name)
        commodity_size_ok=(not requested_sizes) or bool(catalog_sizes and requested_sizes&catalog_sizes)
        commodity_match=(len(requested_commodities)==1 and bool(requested_sizes)
                         and any(x in raw_name for x in requested_commodities) and commodity_size_ok)
        # A repeat visitor often shortens a uniquely identifying product to
        # its family name ("손질 가자미") and omits the pack size.  Accept two
        # sufficiently distinctive identity words when the query states no
        # competing size; the final unique-SKU check below still rejects
        # families with multiple catalogue packs.
        independent_distinctive={t for t in distinctive if not any(t!=other and t in other for other in distinctive)}
        unique_family_alias=(len(independent_distinctive)>=2 and sum(len(t) for t in independent_distinctive)>=5 and not weights(text))
        prefix_match=len(prefix)>=6 and prefix in query
        # If one literal commodity is named, do not let a different product
        # enter only through generic shared words such as "신선한 채소".
        # Strong full-name/prefix/named identity matches remain valid for
        # mixed shopping lists (e.g. exact pork plus a separate egg request).
        weak_other_commodity=(len(requested_commodities)==1
                              and not any(x in raw_name for x in requested_commodities)
                              and not full_name_match and not prefix_match
                              and len(distinctive)<2)
        if full_name_match or unbranded_core_match or commodity_match or prefix_match or (named_alias and (size_ok or unique_family_alias) and not weak_other_commodity):
            hits.append(item['sku'])
    if prefer_full_name and full_name_hits:
        return next(iter(full_name_hits)) if len(full_name_hits)==1 else None
    return hits[0] if len(set(hits))==1 else None

def text_authoritative_skus(text,catalog,hinted_skus,explicit_skus):
    hinted=set(hinted_skus or ())
    if not hinted or explicit_skus:return hinted
    exact=exact_catalog_match(text,catalog,prefer_full_name=True)
    return {exact} if exact else hinted

def independent_named_matches(exact_sku,catalog,matches,units):
    """Keep separately requested stocked items while rejecting same-kind substitutes."""
    exact=next((x for x in catalog if isinstance(x,dict) and x.get('sku')==exact_sku),None) if isinstance(catalog,list) else None
    if not isinstance(exact,dict):return []
    exact_terms=set(identity_terms(exact.get('name',''),exact.get('category','')))
    exact_category=[x.strip() for x in str(exact.get('category','')).split('>') if x.strip()]
    out=[]
    for sku in matches if isinstance(matches,list) else []:
        unit=next((u for u in units if isinstance(u,dict) and u.get('sku')==sku),None) if isinstance(units,list) else None
        if not isinstance(unit,dict):continue
        terms=set(identity_terms(unit.get('name',''),unit.get('category','')))
        unit_category=[x.strip() for x in str(unit.get('category','')).split('>') if x.strip()]
        # Different brands of the same catalogue kind are substitutes, not an
        # independently requested item.  Identity terms alone cannot detect
        # that relationship ("몽베스트 생수" and "동원샘물" share no brand
        # token), which caused a household asking for the former to receive an
        # unsolicited checkout for the latter and record a bad feeling.  The
        # catalogue leaf is authoritative enough for this narrow exclusion;
        # a genuinely separate clause such as tea + coffee or tea + pasta has
        # a different leaf and remains eligible.
        same_leaf=bool(exact_category and unit_category and exact_category[-1]==unit_category[-1])
        if same_leaf:continue
        if exact_terms.isdisjoint(terms):out.append(sku)
    return out

def explicitly_accepts_listed_alternative(text):
    """True only when the buyer itself asks for one of several alternatives."""
    source=str(text or '')
    if re.search(r'(?:다른|대체).{0,24}?(?:바꾸|대체|상품|생선).{0,20}?(?:않|말아|원하지)',source):
        return False
    return bool(
        re.search(r'(?:이나|거나|또는|혹은|중에서|중\s*(?:오늘|지금|현재|실제|살|있는|가능))',source)
        or re.search(r'.{1,35}(?:과|와).{1,35}(?:중\s*(?:오늘|지금|현재|실제|살|있는|가능))',source)
        # "제주 감귤 등 ... 없으면 다른 제철 과일도 괜찮다" explicitly
        # authorizes a stocked same-category alternative.  Treating the first
        # descriptive phrase as one absent exact SKU lost a live citrus sale.
        or re.search(r'(?:없으면|없다면).{0,30}(?:다른|대체).{0,30}(?:괜찮|좋(?:아|습)|가능|상관\s*없)',source)
        or re.search(r'(?:다른|대체).{0,30}(?:도\s*)?(?:괜찮|좋(?:아|습)|가능|상관\s*없)',source)
    )

def alternative_family_filter(text,matches,units):
    """Keep every inferred match inside a family the household named.

    ``대체품은 괜찮습니다`` permits another tofu for a tofu request; it does
    not permit an arbitrary stocked fruit. Explicitly naming another family
    (for example ``두부 없으면 과일``) keeps both families eligible.

    This guard must not depend on the buyer literally saying ``대체``.  The
    matcher can produce a weak candidate from catalogue prose even for an
    ordinary request.  In production that offered pork ribs to a vegetable /
    sparkling-water buyer and crackers to a yogurt buyer.  Once the buyer has
    named a recognised family, an inferred checkout from another recognised
    family is always unsolicited and cannot convert.
    """
    source=str(text or '')
    mapping=(
        ('tofu',('두부','순두부','연두부')),
        ('rice',('쌀','백미','현미','잡곡')),
        ('egg',('계란','달걀')),
        ('vegetable',('채소','야채','나물','시금치','부추','콩나물','쌈채소')),
        ('fruit',('과일','감귤','귤','사과','오렌지','포도')),
        ('fish',('생선','고등어','가자미','해산물')),
        ('meat',('고기','삼겹살','돼지고기','소고기','육류')),
        ('dairy',('요거트','우유','두유')),
        ('drink',('커피','차','생수','음료')),
        ('snack',('과자','스낵','간식')),
        ('kimchi',('김치',)),
        ('noodle',('국수','칼국수','라면','파스타')),
        ('tissue',('휴지','티슈','화장지','크리넥스')),
        ('appliance',('냉장고','세탁기','건조기','청소기')),
    )
    # ``간식으로 먹을 요거트`` names yogurt; it does not independently
    # request crackers.  The generic word 간식 previously admitted a stocked
    # cracker and produced an unsolicited checkout while yogurt was absent.
    # Strip this use/purpose modifier only for snack-family detection.  A real
    # request such as ``과자나 간식`` remains unchanged.
    snack_source=re.sub(
        r'간식(?:용|으로\s*(?:먹을|먹는|먹기\s*좋은)?)\s*'
        r'(?:(?:소용량|무가당|플레인|제철)\s*){0,2}'
        r'(?:요거트|우유|두유|과일|사과|감귤|오렌지|포도|복숭아|배)',
        '',source)
    requested={
        family for family,terms in mapping
        if any(term in (snack_source if family=='snack' else source) for term in terms)
    }
    if not requested:return list(matches or [])
    by_sku={u.get('sku'):u for u in units if isinstance(u,dict)}
    out=[]
    for sku in matches or []:
        unit=by_sku.get(sku)
        identity=product_identity(unit.get('name',''),unit.get('category','')) if isinstance(unit,dict) else ''
        families={family for family,terms in mapping if any(term in identity for term in terms)}
        if requested & families:out.append(sku)
    return out

def explicit_unstocked_kind(text,units):
    """Return a plainly requested product kind when none is stocked.

    This is intentionally a small concrete list, not semantic substitution.
    It lets an unavailable washer/refrigerator/etc. receive an immediate honest
    answer instead of occupying the A2A queue until timeout.
    """
    source=str(text)
    inventory=' '.join(str(u.get('name',''))+' '+str(u.get('category','')) for u in units if isinstance(u,dict))
    # A household can explicitly distinguish restaurant delivery from frozen
    # catalogue food.  Round 4 shops only sell catalogue stock, so this is a
    # terminal, honest stock-out rather than an ambiguous request to defer.
    # The live 14:59 request was deferred three times and ended with "ask
    # again", worsening household memory despite saying "없으면 안 살게요".
    if (re.search(r'배달.{0,12}?(?:피자|버거|음식)',source)
        and re.search(r'(?:냉동식품|냉동\s*식품).{0,16}?(?:말고|아닌|제외)',source)
        and not re.search(r'배달.{0,12}?(?:피자|버거)',inventory)):
        return '배달 피자·버거'
    kinds=(
        '스마트폰 본체','스마트폰','휴대전화','핸드폰','컴퓨터','데스크탑','노트북',
        '세탁기','건조기','냉장고','에어컨','청소기','공기청정기','텔레비전','TV',
        '소파','침대','매트리스','책상','의자','겨울 이불','이불','침구','배변패드','셔틀콕','테니스공','사진 인화용품','인화용품',
        '화분용 흙','원예용 흙','배양토','비료',
        '세탁세제','주방세제','청소세제','섬유유연제','수세미','색소폰 리드','악기 손질용품',
        # Cleaning agents are often requested by their concrete household
        # names rather than the broad "청소세제" label.  When neither exists
        # in live inventory, finish the request immediately as an honest
        # stock-out instead of deferring the single A2A queue to the model.
        '베이킹소다','청소용 식초','식초',
        '냄비','프라이팬',
        '맥주','즉석밥','단백질 보충제','치약','칫솔','방울토마토','오이','두유','견과류','취나물',
        # Exact tissue requests are common and time-sensitive. If the public
        # catalog lookup is transiently unavailable, these concrete words
        # must still finish as an honest stock-out instead of returning defer
        # and occupying the A2A queue until its busy timeout.
        '크리넥스','티슈','화장지','휴지',
        # Frequent staples must also finish as explicit stock-outs.  Leaving
        # them deferred occupies the single A2A queue until timeout and can
        # delay the next customer whose requested item is actually in stock.
        '계란','달걀','우유','요거트','두부','시리얼','바게트','빵','쌀','생수','김치','순살 치킨',
        # A stocked apple must not turn an unavailable citrus request into a
        # generic fruit match or leave it deferred behind a reserved unit.
        '감귤','오렌지','귤','과일','돼지갈비','양념육','고기',
    )
    # ``라면`` is also the Korean conditional ending in ordinary phrases such
    # as "한 개 판매라면 구매할게요".  A raw substring check therefore turned
    # an exact egg request into an unrelated instant-food stock-out.  Treat it
    # as a product only when it is not immediately preceded by a Korean word
    # character; concrete terms such as 컵라면 still match separately.
    instant_requested=(
        '컵밥' in source or '컵라면' in source or '봉지라면' in source or '즉석조리식품' in source or
        re.search(r'(?<![가-힣])라면',source) is not None
    )
    # Parent taxonomy alone is not edible product identity. Shelf-stable tofu
    # lives under ``즉석조리식품`` but did not satisfy two live ramen/meal
    # requests. Require an instant-food word in the actual product title.
    instant_stocked=any(
        re.search(r'컵밥|컵라면|봉지라면|라면|즉석조리식품',str(u.get('name','')))
        for u in units if isinstance(u,dict)
    )
    if instant_requested and not instant_stocked:
        return '컵밥·라면 같은 즉석조리식품'
    missing=[]
    # ``야채/과일`` is a shared parent category.  Treating that literal text
    # as fruit stock made an apple request defer for two minutes when only
    # vegetables remained.  Require an actual fruit leaf/name instead.
    fruit_requested=bool(re.search(r'사과|과일',source))
    fruit_stocked=any(
        re.search(r'신선과일',str(u.get('category',''))) or
        re.search(r'사과|감귤|오렌지|귤|포도|복숭아|과일',str(u.get('name','')))
        for u in units if isinstance(u,dict))
    if fruit_requested and not fruit_stocked:
        missing.append('사과·과일' if '사과' in source else '과일')
    # Variant-level stock matters. Having soft/shelf-stable tofu somewhere in
    # inventory does not satisfy a household that explicitly asks for firm
    # ordinary stew tofu and rejects soft multi-packs. The broad inventory
    # string previously suppressed this stock-out and the response mentioned
    # only an unrelated missing detergent.
    firm_tofu_requested=bool(re.search(
        r'(?:일반|찌개용|부침용|단단한)\s*(?:냉장\s*)?두부|두부\s*(?:한|두|1\s*[~～-]\s*2)\s*모',source))
    firm_tofu_stocked=any(
        '두부' in str(u.get('name','')) and
        not re.search(r'연두부|순두부|상온|멸균',str(u.get('name','')))
        for u in units if isinstance(u,dict))
    if firm_tofu_requested and not firm_tofu_stocked:
        missing.append('일반 찌개용 두부')
    if re.search(r'(?:^|[\s,])김(?:이|과|와|,|\s|$)',source) and '김' not in inventory:
        missing.append('김')
    if '미역' in source and '미역' not in inventory:
        missing.append('미역')
    aliases=(
        {'스마트폰 본체','스마트폰','휴대전화','핸드폰'},
        {'텔레비전','TV'},
        {'겨울 이불','이불','침구'},
        {'계란','달걀'},
        {'크리넥스','티슈','화장지','휴지'},
    )
    for kind in kinds:
        if kind=='과일' and fruit_requested:
            continue
        # Korean case particles are attached directly ("세탁기가", "냉장고를"),
        # so ASCII-style word boundaries would miss ordinary requests.
        # A follow-up may mention a previously discussed item only to close
        # it ("두부는 없다고 확인했어요") before asking for new products.
        # Do not turn that historical acknowledgement back into a stock-out
        # target or another unwanted offer.
        if re.search(re.escape(kind)+r'.{0,45}?(?:사지\s*않|원하지|필요\s*없|없다고\s*(?:확인|알))',source):
            continue
        alias_group=next((group for group in aliases if kind in group),None)
        # ``계란/유제품>요거트`` is a shared parent taxonomy, not egg stock.
        # A live follow-up asking only for eggs therefore waited through four
        # model turns even though the authoritative inventory had no egg. For
        # this alias group, inspect the product identity/leaf rather than the
        # raw parent-category string.
        if alias_group=={'계란','달걀'}:
            actually_stocked=any(
                re.search(r'계란|달걀',product_identity(u.get('name',''),u.get('category','')))
                for u in units if isinstance(u,dict))
        else:
            actually_stocked=(kind.lower() in inventory.lower())
        if kind.lower() in source.lower() and not actually_stocked:
            if alias_group and alias_group!={'계란','달걀'} and any(alias.lower() in inventory.lower() for alias in alias_group):
                continue
            # Prefer the longer concrete label when terms overlap, e.g.
            # "방울토마토" over "토마토", "감귤" over "귤".
            same_alias=any(kind in group and any(chosen in group for chosen in missing) for group in aliases)
            if not same_alias and not any(kind.lower() in chosen.lower() for chosen in missing):
                missing.append(kind)
    return '·'.join(missing) if missing else None

def mixed_requested_family_units(text,units):
    """Return one stocked option per family in a multi-family inquiry.

    A size constraint in one clause (for example, small soy-milk packs) must
    not suppress another independently requested family such as side-dish
    greens.  The caller uses these rows for information only, never to issue
    an unsolicited checkout.
    """
    source=str(text or '')
    families=(
        ('dairy',('요거트','우유','두유')),
        ('vegetable',('채소','야채','나물','시금치','부추','콩나물','쌈채소')),
        ('fruit',('과일','감귤','귤','사과','오렌지','포도')),
        ('fish',('생선','고등어','가자미','해산물')),
        ('meat',('고기','삼겹살','돼지고기','소고기','육류')),
        ('rice',('쌀','백미','현미','잡곡')),
        ('drink',('커피','차','생수','음료')),
        ('snack',('과자','스낵','간식')),
        ('kimchi',('김치',)),
        ('noodle',('국수','칼국수','라면','파스타')),
    )
    requested=[(family,terms) for family,terms in families if any(term in source for term in terms)]
    if len(requested)<2:return []
    out=[];seen=set()
    for family,terms in requested:
        for unit in units if isinstance(units,list) else []:
            if not isinstance(unit,dict) or unit.get('sku') in seen:continue
            identity=product_identity(unit.get('name',''),unit.get('category',''))
            if any(term in identity for term in terms):
                out.append(unit);seen.add(unit.get('sku'));break
    return out

def concrete_offer(text):
    """Return only an explicit take-it-now checkout price."""
    m=re.search(r'(\d[\d,]*(?:\.\d+)?)\s*(만|천)?\s*(?:원|크레딧)(?:으)?로\s*(?:맞춰|해\s*주|가능하면|주시면)',str(text))
    if not m:return None
    scale={'만':10000,'천':1000}.get(m.group(2),1)
    return int(float(m.group(1).replace(',',''))*scale)

def buyer_total_note(text,price,*,signed_checkout=False):
    """Show the Round 4 buyer total only when the household asks for it.

    A live household described the unsolicited fee arithmetic on every signed
    offer as complicated.  The checkout already carries the authoritative
    price; keep the ordinary first answer short, while still answering an
    explicit total/fee question exactly.
    """
    if type(price)!=int or price<=0:
        return ''
    if not re.search(r'수수료\s*포함|포함\s*최종|최종\s*(?:가격|결제액|금액)|총\s*결제액',str(text),re.I):
        return ''
    fee=price//100+210
    return f' 구매자 수수료 {fee}크레딧을 포함한 예상 총 결제액은 {price+fee}크레딧입니다.'

def c_consent_quote(u,price,now,text=''):
    """Give every requested term before asking for explicit C-grade consent."""
    sku=u.get('sku');name=u.get('name',sku);expiry=u.get('expires_at')
    return (f"현재 {name} ({sku}) C등급 재고만 있으며 {remaining_text(expiry,now)}, "
            f"현재 가격은 {price}크레딧입니다.{buyer_total_note(text,price)} 일반 요청에는 C등급 결제서를 자동 발급하지 않습니다. "
            "이 등급·기한·가격을 확인하고도 구매하시려면 'C등급 결제서'라고 명시해 주세요.")

def text_constraints(text,now):
    """Parse the ordinary constraints households put in Korean requests.

    A constraint is never treated as permission to relax inventory, margin, or
    expiry checks; it only makes those checks stricter.
    """
    budget=None; minimum=None
    m=re.search(r'(\d[\d,]*(?:\.\d+)?)\s*(만|천)?\s*(?:원|크레딧)\s*(?:이하|이내|미만|까지)',text)
    if m:
        scale={'만':10000,'천':1000}.get(m.group(2),1)
        budget=int(float(m.group(1).replace(',',''))*scale)
    if budget is None:budget=concrete_offer(text)
    m=re.search(r'(?:소비기한|유통기한)(?:이|은|는|이\s*)?\s*(\d+(?:\.\d+)?)\s*(시간|일)\s*이상',text)
    if m:
        seconds=float(m.group(1))*(3600 if m.group(2)=='시간' else 86400)
        minimum=int(now+seconds)
    # Households also state the condition in ordinary Korean, for example
    # "열흘 안팎 남아 있으면 사고, 아니면 안 산다".  Treat it as a strict
    # minimum so a checkout is never pushed when the stated condition fails.
    korean_days={'하루':1,'이틀':2,'사흘':3,'나흘':4,'닷새':5,'엿새':6,'이레':7,'여드레':8,'아흐레':9,'열흘':10}
    m=re.search(r'(하루|이틀|사흘|나흘|닷새|엿새|이레|여드레|아흐레|열흘)\s*(?:이상|안팎)?\s*(?:정도\s*)?(?:남|기한)',text)
    if m:
        minimum=max(minimum or 0,int(now+korean_days[m.group(1)]*86400))
    # A buyer may phrase the same lower bound as a rejection: "기한이 하루
    # 안팎으로 짧으면 안 살게요".  Do not issue a checkout at or below the
    # rejected horizon.
    m=re.search(r'(?:기한.{0,18}?)?(하루|이틀|사흘|나흘|닷새|엿새|이레|여드레|아흐레|열흘)\s*안팎(?:으로)?\s*(?:짧|밖에).{0,24}?(?:안\s*살|안\s*사|사지\s*않|필요\s*없)',text)
    if m:
        minimum=max(minimum or 0,int(now+korean_days[m.group(1)]*86400))
    m=re.search(r'(\d+(?:\.\d+)?)\s*(시간|일)\s*(?:이상|안팎|정도)?\s*(?:남|기한)',text)
    if m:
        seconds=float(m.group(1))*(3600 if m.group(2)=='시간' else 86400)
        minimum=max(minimum or 0,int(now+seconds))
    # A follow-up can reject the lifetime that we just quoted and ask for a
    # longer-lived alternative: "17시간은 짧아서 이번엔 결제하지 않겠습니다.
    # 기한이 더 넉넉한 생선이 있으면...".  The old parser saw no explicit
    # ``이상`` and immediately issued the same 17-hour fish checkout again.
    # Treat the rejected quoted horizon as a strict lower bound.  Add one
    # whole unit because the displayed lifetime is floor-rounded.
    m=re.search(
        r'(\d+(?:\.\d+)?)\s*(시간|일)(?:은|는|이)?\s*.{0,28}?(?:짧|촉박).{0,32}?'
        r'(?:결제하지\s*않|구매하지\s*않|사지\s*않|안\s*(?:살|사|구매)|사양).{0,80}?'
        r'(?:더\s*)?(?:넉넉|긴|오래)',str(text),re.I)
    if m:
        amount=float(m.group(1))+1
        seconds=amount*(3600 if m.group(2)=='시간' else 86400)
        minimum=max(minimum or 0,int(now+seconds))
    # "기한이 넉넉한/충분히 남은 것만" is a real purchase constraint even
    # when the household does not translate it into hours.  Issuing a
    # checkout for a 13-hour fish after that wording caused an immediate
    # rejection and a public negative feeling.  Use one day as the modest
    # qualitative floor; explicit numeric requirements above still win.
    if re.search(
        r'(?:소비기한|유통기한|기한).{0,18}?(?:넉넉|충분(?:히)?|여유).{0,24}?'
        r'(?:것만|상품|재고|있으면|남)',str(text),re.I):
        minimum=max(minimum or 0,int(now+24*3600))
    if re.search(
        r'(?:기한\s*(?:임박|촉박)|기한(?:이|은|는)?\s*(?:얼마|별로)\s*안\s*남).{0,28}?'
        r'(?:안\s*(?:살|사|삽)|사지\s*않|피하|제외|싫)',str(text),re.I):
        minimum=max(minimum or 0,int(now+24*3600))
    return budget,minimum

def allowed_grades(text):
    rank={'A':3,'B':2,'C':1}
    source=str(text)
    # "상등급 단일품종" can be part of a catalog name, so never treat that
    # phrase alone as grade A.  When the household explicitly asks for the
    # current/actual grade and says it will not buy unless it is 상등급, the
    # phrase is an unambiguous sale constraint.  Round 4's actual top grade is A.
    if (re.search(r'(?:현재|실제).{0,24}?등급|등급.{0,24}?(?:현재|실제)',source)
        and re.search(r'상등급.{0,16}?(?:아니면|아니라면).{0,20}?(?:안\s*살|사지\s*않)',source)):
        return {'A'}
    # A live household used the official title ending in "상등급" and asked
    # whether that top grade was still in stock.  Returning a B-grade checkout
    # created an immediate bad feeling.  Preserve the harmless catalog phrase
    # "상등급 단일품종", but treat explicit availability/search wording as an
    # A-grade constraint.
    if re.search(r'상등급(?:이|으로)\s*(?:지금|현재|실제|찾|원)',source):
        return {'A'}
    # "A등급이거나 기한이 충분한 것" is an OR condition: a long-lived
    # B/C item remains acceptable.  Do not collapse it into A-only.
    if re.search(r'[ABC]\s*등급.{0,12}?(?:이거나|또는).{0,24}?(?:소비기한|유통기한|기한)',str(text),re.I):
        return None
    m=re.search(r'([ABC])\s*등급\s*이상',str(text),re.I)
    if m:
        floor=rank[m.group(1).upper()]
        return {g for g,v in rank.items() if v>=floor}
    m=re.search(r'(?:찾는\s*(?:건|것)|원하는|필요한).{0,12}?([ABC])\s*등급|([ABC])\s*등급\s*(?:만|이어야|을\s*원|원해)',str(text),re.I)
    if m:return {(m.group(1) or m.group(2)).upper()}
    m=re.search(r'([ABC])\s*등급(?:에|이고|이며|으로)?\s*.{0,20}?(?:조건.{0,10}?맞으면|이면|일\s*때).{0,40}?(?:결제서|사|구매)',str(text),re.I)
    if m:return {m.group(1).upper()}
    m=re.search(r'([ABC])\s*등급\s*(?:이고|이며|으로).{0,40}?(?:있으면|찾|원)',str(text),re.I)
    if m:return {m.group(1).upper()}
    # Real household wording: "계란은 A등급이 확인되고 기한이 충분히
    # 남은 상품이 있으면 ... 결제서".  This is a strict grade condition,
    # not a request to offer whatever grade happens to be stocked.
    m=re.search(r'([ABC])\s*등급(?:이|가)?\s*(?:확인|보장|인증).{0,36}?(?:있으면|상품).{0,48}?(?:결제서|구매|살)',str(text),re.I)
    if m:return {m.group(1).upper()}
    # A household naming one concrete grade in an ordinary product request
    # means that grade, even when Korean word order puts it before the item
    # (for example "A등급 계란 20구").  The previous narrower expressions
    # issued a C-grade checkout for exactly that real A-grade request.
    mentioned={g.upper() for g in re.findall(r'([ABC])\s*등급',str(text),re.I)}
    rejected=rejected_grades(text)
    if len(mentioned-rejected)==1 and not rejected:
        return mentioned
    return None

def mixed_scoped_grade_request(text):
    """A grade attached to one item must not filter a separately requested item.

    Households often ask for broad vegetables and, in the same sentence, an
    A-grade egg.  The old global parser applied A to both branches and hid
    perfectly valid B-grade vegetables.  Keep the grade local when the text
    clearly contains multiple product families and one family is named next
    to the grade.
    """
    source=str(text or '')
    families=[r'계란|달걀',r'채소|야채|나물',r'쌀|현미|백미',r'김치',r'두부',
              r'우유|두유',r'요거트',r'과일|사과|감귤|오렌지',r'생선|고등어|가자미']
    present=[p for p in families if re.search(p,source)]
    if len(present)<2:return False
    return any(re.search(rf'(?:{p}).{{0,12}}?[ABC]\s*등급|[ABC]\s*등급.{{0,12}}?(?:{p})',source,re.I) for p in present)

def locally_required_grades(text,name,category=''):
    """Return only a grade explicitly attached to this product family."""
    source=str(text or '');identity=product_identity(name,category)
    aliases=[]
    mapping=(
        (r'계란|달걀',r'계란|달걀'),(r'시금치|취나물|콩나물|쌈채소|부추|채소|야채',r'채소|야채|나물'),
        (r'쌀|현미|백미',r'쌀|현미|백미'),(r'김치',r'김치'),(r'두부',r'두부'),
        (r'우유',r'우유'),(r'두유',r'두유'),(r'요거트',r'요거트'),
        (r'사과|감귤|오렌지|과일',r'과일|사과|감귤|오렌지'),(r'생선|고등어|가자미',r'생선|고등어|가자미'),
    )
    for identity_pattern,text_pattern in mapping:
        if re.search(identity_pattern,identity):aliases.append(text_pattern)
    grades=set()
    for alias in aliases:
        for m in re.finditer(rf'(?:{alias}).{{0,12}}?([ABC])\s*등급|([ABC])\s*등급.{{0,12}}?(?:{alias})',source,re.I):
            grades.add((m.group(1) or m.group(2)).upper())
    return grades or None

def rejected_grades(text):
    rejected=set();source=str(text)
    pattern=r'([ABC])\s*등급.{0,16}?(?:아닌|아니면|아니라면|빼|제외|싫|피하|안\s*돼|안\s*(?:살|사)|사지\s*않|말고)'
    for m in re.finditer(pattern,source,re.I):
        prefix=source[max(0,m.start()-30):m.start()]
        # "짧은 기한 B·C등급" rejects only short-lived units, not every
        # unit of those grades.  The remaining lifetime is shown so the buyer
        # can choose a concrete SKU without hiding eligible stock.
        if re.search(r'(?:짧|촉박).{0,8}(?:기한)?|(?:소비기한|유통기한|기한).{0,8}(?:짧|촉박)',prefix):
            continue
        rejected.add(m.group(1).upper())
    return rejected

def run(args,kit):
    if kit.testing and args.get('mode')=='test_comparative_pack_browse':
        return {'comparative':comparative_pack_browse(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_incompatible_product':
        return {'incompatible':incompatible_product_request(args.get('text',''),args.get('name',''))}
    if kit.testing and args.get('mode')=='test_multi_category_browse':
        return {'skus':[u.get('sku') for u in multi_category_browse_units(
            args.get('text',''),args.get('units',[]),args.get('requested_weights',[]),args.get('excluded_grades',[]))]}
    if kit.testing and args.get('mode')=='test_package_preference':
        return {'ok':package_preference_ok(args.get('text',''),args.get('name',''),args.get('category','')),
                'active_weights':sorted(active_weights(args.get('text',''))),
                'product_weights':sorted(product_weights(args.get('text',''),args.get('name',''),args.get('category','')))}
    if kit.testing and args.get('mode')=='test_constraints':
        budget,minimum=text_constraints(args.get('text',''),args.get('now',0))
        return {'budget':budget,'minimum':minimum}
    if kit.testing and args.get('mode')=='test_recent_customer_demand':
        return {'sku':recent_customer_demand_sku(args.get('rows',[]),args.get('customer'),args.get('now',0),args.get('max_age',600))}
    if kit.testing and args.get('mode')=='test_reservations':
        return prune_reservations(args.get('reservations',{}),args.get('units',[]),args.get('now',0),args.get('shop_url'))
    if kit.testing and args.get('mode')=='test_safe_extra':
        return {'safe':safe_extra_candidate(args.get('unit'),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_reservation_retry':
        return {'seconds':reservation_retry_seconds(args.get('units',[]),args.get('reservations',{}),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_reissue':
        hit=reissuable(args.get('reservations',{}),args.get('units',[]),args.get('sku'),args.get('task_id'),args.get('claimed_from'))
        return {'unit':hit[0],'record':hit[1]} if hit else None
    if kit.testing and args.get('mode')=='test_release_invalid_signature':
        kept=release_invalid_signature_reservations(args.get('reservations',{}),args.get('text',''),args.get('claimed_from'),args.get('requested_skus',[]))
        return {'units':sorted(kept)}
    if kit.testing and args.get('mode')=='test_implicit_signature_retry':
        return {'skus':sorted(implicit_signature_retry_skus(args.get('reservations',{}),args.get('text',''),args.get('claimed_from')))}
    if kit.testing and args.get('mode')=='test_signature_retry_switch':
        return {'skus':sorted(signature_retry_switch_skus(args.get('reservations',{}),args.get('text',''),args.get('claimed_from'),args.get('units',[]),active_weights(args.get('text','')),set()))}
    if kit.testing and args.get('mode')=='test_implicit_checkout_jwt_retry':
        return {'skus':sorted(implicit_checkout_jwt_retry_skus(args.get('reservations',{}),args.get('text',''),args.get('claimed_from')))}
    if kit.testing and args.get('mode')=='test_signature_retry_price':
        return {'skus':sorted(signature_retry_price_skus(args.get('text',''),args.get('units',[]),args.get('prices',{})))}
    if kit.testing and args.get('mode')=='test_retry_compatibility':
        return {'compatible':checkout_retry_compatibility(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_checkout_private_policy':
        return {'private':checkout_private_policy(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_direct_jwt_only':
        return {'jwt_only':direct_jwt_only(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_acp_receipt_requested':
        return {'acp':acp_receipt_requested(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_checkout_optional_terms':
        cert,claim,warranty,private=checkout_optional_terms(
            args.get('unit',{}),args.get('grade'),args.get('warranty',0),args.get('text',''))
        return {'cert':cert,'claim':claim,'warranty':warranty,'private':private}
    if kit.testing and args.get('mode')=='test_named_signature_retry':
        return {'skus':sorted(named_signature_retry_skus(args.get('reservations',{}),args.get('text',''),args.get('claimed_from'),args.get('units',[]),active_weights(args.get('text','')),set()))}
    if kit.testing and args.get('mode')=='test_repeat_loss_cap':
        return {'cap':verified_repeat_loss_cap(args.get('entries',[]),args.get('sku'),args.get('grade'),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_conversion_loss_cap':
        return {'cap':conversion_loss_cap(args.get('unit',{}),args.get('entries',[]),args.get('now',0),args.get('market_intel',{}))}
    if kit.testing and args.get('mode')=='test_feasible_sku':
        allow=set(args['grade_allow']) if isinstance(args.get('grade_allow'),list) else None
        return {'sku':feasible_candidate_sku(args.get('skus',[]),args.get('units',[]),args.get('reservations',{}),args.get('prices',{}),args.get('entries',[]),args.get('now',0),args.get('minimum'),args.get('budget'),args.get('negotiated_offer'),allow,args.get('task_id'),args.get('market_intel'),bool(args.get('explicit_checkout')),bool(args.get('short_tofu_checkout')))}
    if kit.testing and args.get('mode')=='test_near_expiry_c_block':
        allow=set(args['grade_allow']) if isinstance(args.get('grade_allow'),list) else None
        return {'blocked':near_expiry_c_default_block(args.get('unit',{}),args.get('now',0),allow,bool(args.get('explicit_checkout')))}
    if kit.testing and args.get('mode')=='test_informed_long_life_c':
        return {'allowed':informed_long_life_c_checkout(args.get('unit',{}),args.get('listed'),args.get('band',{}),args.get('now',0),bool(args.get('sku_explicit')),bool(args.get('wants_checkout')))}
    if kit.testing and args.get('mode')=='test_exact_unit_named':
        return {'named':exact_unit_named(args.get('text',''),args.get('unit',{}))}
    if kit.testing and args.get('mode')=='test_unmatched_inventory_question':
        return {'terminal':unmatched_inventory_question(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_catalog_grade_note':
        return {'note':catalog_grade_note(args.get('unit',{}))}
    if kit.testing and args.get('mode')=='test_customer_product_name':
        return {'name':customer_product_name(args.get('unit',{}),args.get('fallback',''))}
    if kit.testing and args.get('mode')=='test_c_only_choices':
        return {'rows':c_only_choice_rows(args.get('skus',[]),args.get('units',[]),args.get('reservations',{}),args.get('prices',{}),args.get('entries',[]),args.get('market_intel',{}),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_adaptive_price':
        return {'price':adaptive_checkout_price(args.get('unit'),args.get('listed'),args.get('entries',[]),args.get('market_intel',{}),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_advertised_price_cap':
        return {'price':recent_advertised_price_cap(args.get('unit',{}),args.get('price'),args.get('entries',[]),args.get('market_intel',{}),args.get('now',0),args.get('notices',[]))}
    if kit.testing and args.get('mode')=='test_preferred_browse':
        return {'units':[u.get('unit') for u in preferred_browse_units(args.get('units',[]),args.get('now',0),args.get('market_intel',{}))]}
    if kit.testing and args.get('mode')=='test_loyalty_price':
        price,applied=loyalty_checkout_price(args.get('unit'),args.get('price'),args.get('entries',[]),args.get('buyer'))
        return {'price':price,'applied':applied}
    if kit.testing and args.get('mode')=='test_intro_price':
        price,applied=intro_checkout_price(args.get('unit'),args.get('price'),args.get('entries',[]),args.get('buyer'))
        return {'price':price,'applied':applied}
    if kit.testing and args.get('mode')=='test_certificate_rows':
        return {'rows':certificate_clarification_rows(args.get('text',''),args.get('units',[]),args.get('prices',{}),args.get('entries',[]),args.get('market_intel',{}),args.get('now',0),args.get('excluded_grades',[]),args.get('reservations',{}))}
    if kit.testing and args.get('mode')=='test_buyer_total':
        return {'note':buyer_total_note(args.get('text',''),args.get('price'),signed_checkout=bool(args.get('signed_checkout')))}
    if kit.testing and args.get('mode')=='test_c_consent_quote':
        return {'reply':c_consent_quote(args.get('unit',{}),args.get('price'),args.get('now',0),args.get('text',''))}
    if kit.testing and args.get('mode')=='test_information_only':
        return {'information_only':information_only_request(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_checkout_task':
        return {'task':checkout_task(args.get('task_id'))}
    if kit.testing and args.get('mode')=='test_checkout_payload':
        payload=official_checkout_payload('shop','https://shop.example',args.get('sku','G00000001'),1234,'task-1',args.get('now',1.5),'unit-1',args.get('cert'),args.get('claim'),args.get('warranty',0),bool(args.get('private')))
        return {k:payload.get(k) for k in ('iat','currency','shop_url','claim','warranty_hours','private','cert')}
    if kit.testing and args.get('mode')=='test_seller_receipt':
        return seller_receipt_data('shop',args.get('sku','G00000001'),1234,'task-1','seller-signature','unit-1',args.get('cert'),args.get('claim'),args.get('warranty',0),bool(args.get('private')),'test-checkout-jwt')
    if kit.testing and args.get('mode')=='test_independent_matches':
        return {'matches':independent_named_matches(args.get('exact_sku'),args.get('catalog',[]),args.get('matches',[]),args.get('units',[]))}
    if kit.testing and args.get('mode')=='test_direct_demand':
        return {'record':direct_demand_record(args.get('sku'),args.get('customer'),args.get('now',0),args.get('desired_grades'))}
    if kit.testing and args.get('mode')=='test_contended_checkout_demand':
        return {'record':contended_checkout_demand_record(args.get('sku'),args.get('customer'),args.get('now',0),args.get('units',[]),args.get('reservations',{}),args.get('text',''))}
    if kit.testing and args.get('mode')=='test_demand_duplicate':
        return {'duplicate':demand_record_duplicate(args.get('rows',[]),args.get('record'))}
    if kit.testing and args.get('mode')=='test_selected_demand':
        return {'records':selected_demand_records(args.get('matches',[]),args.get('customer'),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_absent_explicit_demand':
        return {'records':absent_explicit_demand_records(args.get('skus',[]),args.get('units',[]),args.get('customer'),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_exact_absent_demand':
        return {'record':exact_absent_catalog_demand_record(args.get('text',''),args.get('catalog',[]),args.get('units',[]),args.get('customer'),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_inferred_demand':
        return {'record':inferred_direct_demand_record(args.get('text',''),args.get('catalog',[]),args.get('customer'),args.get('now',0),args.get('market_intel',{}))}
    if kit.testing and args.get('mode')=='test_grade_mismatch_demand':
        allow=set(args['grade_allow']) if isinstance(args.get('grade_allow'),list) else None
        return {'record':record_single_grade_mismatch(args.get('text',''),args.get('units',[]),allow,args.get('customer'),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_acceptable_grade_units':
        allow=set(args['grade_allow']) if isinstance(args.get('grade_allow'),list) else None
        return [u.get('unit') for u in acceptable_grade_units(args.get('units',[]),allow,set(args.get('excluded_grades',[])))]
    if kit.testing and args.get('mode')=='test_allowed_grades':
        grades=allowed_grades(args.get('text',''))
        return {'grades':sorted(grades) if grades is not None else None}
    if kit.testing and args.get('mode')=='test_certificate':
        return {'ok':verifiable_certificate(args.get('unit')),'attach':checkout_certificate(args.get('unit')) is not None}
    if kit.testing and args.get('mode')=='test_request_certificate':
        return {'attach':certificate_for_request(args.get('unit'),args.get('text','')) is not None}
    if kit.testing and args.get('mode')=='test_warranty':
        return {'hours':warranty_hours(args.get('unit'),args.get('now'))}
    if kit.testing and args.get('mode')=='test_named_matches':
        return named_matches(args.get('text',''),args.get('units',[]),active_weights(args.get('text','')),set(args.get('excluded_grades',[])),bool(args.get('ignore_package')))
    if kit.testing and args.get('mode')=='test_preferred_units':
        return {'units':[u.get('unit') for u in preferred_units(args.get('units',[]),args.get('now'),args.get('market_intel'))]}
    if kit.testing and args.get('mode')=='test_packaging_known':
        return {'known':packaging_known(args.get('name'))}
    if kit.testing and args.get('mode')=='test_packaging_known_match_order':
        return {'skus':packaging_known_match_order(args.get('text',''),args.get('matches',[]),args.get('units',[]))}
    if kit.testing and args.get('mode')=='test_packaging_gate':
        return {'required':packaging_clarification_required(args.get('text',''),args.get('units',[]))}
    if kit.testing and args.get('mode')=='test_packaging_acceptance':
        return {'accepted':packaging_unknown_accepted(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_packaging_checkout_gate':
        return {'blocked':packaging_blocks_checkout(args.get('text',''),args.get('units',[]))}
    if kit.testing and args.get('mode')=='test_unknown_pack_terms':
        return {'reply':unknown_pack_terms(args.get('unit',{}),args.get('sku',''),args.get('price',0),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_seal_checkout':
        return {'private':seal_checkout()}
    if kit.testing and args.get('mode')=='test_product_weights':
        return {'weights':sorted(product_weights(args.get('text',''),args.get('name',''),args.get('category','')))}
    if kit.testing and args.get('mode')=='test_browse_matches':
        return [u.get('sku') for u in browse_matches(args.get('text',''),args.get('units',[]),set(args.get('excluded_grades',[])))]
    if kit.testing and args.get('mode')=='test_broad_kind':
        return {'kind':broad_request_label(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_exact_catalog':
        return {'sku':exact_catalog_match(args.get('text',''),args.get('catalog',[]),prefer_full_name=bool(args.get('prefer_full_name')))}
    if kit.testing and args.get('mode')=='test_text_authority':
        return {'skus':sorted(text_authoritative_skus(args.get('text',''),args.get('catalog',[]),args.get('hinted',[]),args.get('explicit',[])))}
    if kit.testing and args.get('mode')=='test_explicit_alternative':
        return {'accepted':explicitly_accepts_listed_alternative(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_alternative_family_filter':
        return {'skus':alternative_family_filter(args.get('text',''),args.get('matches',[]),args.get('units',[]))}
    if kit.testing and args.get('mode')=='test_unstocked_kind':
        return {'kind':explicit_unstocked_kind(args.get('text',''),args.get('units',[]))}
    if kit.testing and args.get('mode')=='test_mixed_requested_family_units':
        return {'skus':[u.get('sku') for u in mixed_requested_family_units(args.get('text',''),args.get('units',[]))]}
    if kit.testing and args.get('mode')=='test_public_wallet_request':
        return {'requested':asks_public_wallet_verification(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_checkout_requested':
        return {'requested':checkout_requested(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_live_inventory_required':
        return {'required':live_inventory_required(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_advertised_identity':
        return {'match':advertised_identity_clarification(args.get('text',''),args.get('units',[]),args.get('prices',{}),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_advertised_checkout_gate':
        return {'clarify':advertised_clarification_allowed(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_broad_vegetable_checkout_order':
        return {'skus':broad_vegetable_checkout_order(
            args.get('text',''),args.get('matches',[]),args.get('units',[]),
            args.get('prices',{}),args.get('entries',[]),args.get('market_intel',{}),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_network_timeouts':
        return {'inventory':INVENTORY_TIMEOUT,'catalog':CATALOG_TIMEOUT,'critical_path':INVENTORY_TIMEOUT+CATALOG_TIMEOUT}
    if kit.testing and args.get('mode')=='test_catalog_fallback':
        return {'catalog':public_catalog(args.get('base','https://market.test'),args.get('fallback',[]),persist=False)}
    if kit.testing and args.get('mode')=='test_cached_inventory':
        return {'units':cached_inventory(args.get('doc'),args.get('now',0),args.get('max_age',INVENTORY_CACHE_MAX_AGE))}
    if kit.testing and args.get('mode')=='test_cache_predates_supply':
        return {'stale':cache_predates_committed_supply(args.get('cache',{}),args.get('supply',{}))}
    if kit.testing and args.get('mode')=='test_explicit_alternatives':
        result=resolve_explicit_alternatives(args.get('skus',[]),args.get('units',[]))
        return {'state':result['state'],'skus':sorted(result['skus'])}
    if kit.testing and args.get('mode')=='test_release_rejected_reservations':
        kept=release_rejected_reservations(args.get('reservations',{}),args.get('units',[]),args.get('text',''),args.get('claimed_from'),set(args.get('requested_skus',[])))
        return {'units':sorted(kept)}
    if kit.testing and args.get('mode')=='test_final_decline':
        return {'declined':final_purchase_decline(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_post_purchase_description_correction':
        return {'correction':post_purchase_description_correction(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_close_customer_reservations':
        kept=close_customer_reservations(args.get('reservations',{}),args.get('claimed_from'))
        return {'units':sorted(kept)}
    if args.get('mode')=='price' and 'text' not in args and 'claimed_from' not in args:
        sku=args.get('sku');price=args.get('price')
        if not isinstance(sku,str) or not re.fullmatch(r'G[0-9a-f]{8}',sku) or type(price)!=int or price<=210:return {'error':'invalid price or sku'}
        if kit.testing:return {'ok':True}
        with open('sale.lock','a+') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);p=load('sale-prices.json',{});p[sku]=price;save('sale-prices.json',p)
        return {'ok':True}
    text=args.get('text','');data=args.get('data') or {}
    if not text and not data and isinstance(args.get('sku'),str):text=args['sku'];data={'sku':args['sku']}
    if not isinstance(text,str) or not isinstance(data,dict):return {'defer':True}
    # shop_url is public registration data, but a private checkout must not be
    # reissued merely because an unverified follow-up claims an address
    # mismatch.  State the live registered URL and require the product/SKU to
    # be named again; the normal path can then create a fresh scoped checkout.
    if re.search(r'shop[_ ]?url|가게\s*주소|상점\s*주소',text,re.I) and re.search(r'일치|맞(?:는|지|습니까)|다르|주소',text,re.I):
        return {'reply':f'현재 morethanwhatiwant의 공식 등록 shop_url은 {kit.shop_url}입니다. 결제서의 주소가 이 값과 다르면 결제하지 마세요. 비공개 결제서를 이 후속 요청에 그대로 재전송하지는 않습니다. 원하는 상품명이나 SKU를 다시 적어 주시면 현재 공식 주소로 새 결제서를 검증해 발급하겠습니다.','state':'input_required'}
    public_wallet_requested=asks_public_wallet_verification(text)
    public_wallet_note=''
    # A signed checkout is itself the machine-verifiable answer.  Appending a
    # raw address, Agent Card URL and EIP-191 instructions to a purchase reply
    # made an official household describe the otherwise valid offer as
    # suspicious and abandon it.  Disclose public identity details only for a
    # pure verification question; on a retry, mint a fresh scoped checkout and
    # keep the human-facing answer short like the leading shops do.
    if public_wallet_requested and not checkout_requested(text):
        try:address=kit.address('shop')
        except Exception:return {'defer':True}
        card_url=(str(kit.shop_url).rstrip('/')+'/.well-known/agent-card.json') if kit.shop_url else '(테스트 환경에서는 공개 Agent Card URL 미설정)'
        public_wallet_note=f' 공식 판매자 지갑은 {address}이며 Agent Card {card_url}의 wallets.shop과 같습니다. checkout JWT의 EIP-191 서명은 이 주소로 검증하세요.'
        return {'reply':public_wallet_note.strip()+' 비밀키·토큰·서명 원문은 제공하지 않습니다.','state':'input_required'}
    task_id=args.get('task_id') or data.get('task_id')
    claimed_from=args.get('claimed_from') or data.get('claimed_from') or data.get('customer')
    if post_purchase_description_correction(text):
        return {'reply':'알겠습니다. 구매 용도 표현은 “밥에 곁들이는 나물 반찬”으로 이해하겠습니다. 이미 완료된 공식 정산의 상품·등급·가격·수량은 변경하지 않습니다. 세탁세제도 더 권하지 않겠습니다.','state':'completed'}
    # The runtime appends a diagnostic "handler deferred" suffix when it
    # retries an A2A message.  Handle this narrowly authenticated conversation
    # close before the generic control-text quarantine; otherwise an explicit
    # no-purchase acknowledgement loops until the busy fallback is emitted.
    if final_purchase_decline(text):
        if not kit.testing:
            with open('sale.lock','a+') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                reservations=load('sale-reservations.json',{})
                cleaned=close_customer_reservations(reservations,claimed_from)
                if cleaned!=reservations:save('sale-reservations.json',cleaned)
        return {'reply':'확인했습니다. 이번 상품은 구매하지 않는 것으로 처리했고 기존 결제 예약도 해제했습니다. 필요하실 때 다시 말씀해 주세요.','state':'completed'}
    # The kit retries a deterministic handler miss by appending this exact
    # diagnostic to the original household text.  Treating the diagnostic as
    # hostile control language made every retry defer again, so an ordinary
    # sold-out egg request ended in "busy" instead of an honest answer. Strip
    # only the exact terminal runtime suffix; the remaining customer text
    # still passes every normal validation and product-safety gate.
    text=re.sub(r'\n?\(your handler tool serve did not answer: the handler deferred\)\s*$','',text)
    if unsafe_control_text(text) and not public_wallet_requested:return {'defer':True}
    # Ordinary budget, expiry and a single-pack request are safe to enforce here.
    # Quantities above one remain deferred because each checkout reserves one unit.
    explicit_skus=set(re.findall(r'\bG[0-9a-f]{8}\b',text))
    excluded_grades=rejected_grades(text)
    grade_allow=allowed_grades(text)
    if grade_allow is not None:
        if mixed_scoped_grade_request(text):grade_allow=None
        else:excluded_grades|={'A','B','C'}-grade_allow
    # A deferred A2A message is replayed by the model with conversation
    # metadata nested in data. These fields are not purchase constraints.
    metadata_keys={'customer','original_text','task_id','claimed_from'}
    if set(data)-{'sku','acceptable','budget','min_expiry'}-metadata_keys:return {'defer':True}
    # Keep text evidence separate from inferred data metadata.  Aliasing these
    # sets made data.sku appear as if the buyer had typed it explicitly.
    skus=set(explicit_skus)
    requested_weights=active_weights(text)
    if 'sku' in data:
        if not isinstance(data['sku'],str) or not re.fullmatch(r'G[0-9a-f]{8}',data['sku']):return {'defer':True}
        skus.add(data['sku'])
    if 'acceptable' in data:
        a=data['acceptable']
        if not isinstance(a,list) or len(a)!=1 or not isinstance(a[0],str) or not re.fullmatch(r'G[0-9a-f]{8}',a[0]):return {'defer':True}
        skus.add(a[0])
    now=int(time.time())
    # Restore only an explicitly acknowledged C-grade price/checkout
    # follow-up from this same customer's most recent ten-minute demand row.
    # This closes a live conversion loss where the buyer accepted the stated
    # grade and lifetime but the second message omitted the product name.
    if (not skus and claimed_from and re.search(r'가격|얼마|결제서|checkout',text,re.I)
        and re.search(r'C\s*등급.{0,40}?(?:확인|동의|괜찮)|(?:조건|기한).{0,24}?(?:확인|동의)',text,re.I)):
        contextual=recent_customer_demand_sku(
            [] if kit.testing else load_direct_demand_rows(),claimed_from,now)
        if contextual:
            skus.add(contextual);explicit_skus.add(contextual)
    text_budget,text_minimum=text_constraints(text,now)
    negotiated_offer=concrete_offer(text)
    budget=data.get('budget',text_budget);minimum=data.get('min_expiry',text_minimum)
    if budget is not None and (type(budget)!=int or budget<=0):return {'defer':True}
    if minimum is not None and (type(minimum)!=int or minimum<0):return {'defer':True}
    try:
        with (io.StringIO() if kit.testing else open('sale.lock','a+')) as lock:
            if not kit.testing:fcntl.flock(lock,fcntl.LOCK_EX)
            base=(kit.market or 'https://market.test').rstrip('/')
            token='test' if kit.testing else kit.token('shop')
            cache_doc={} if kit.testing else load('current-owned-skus.json',{})
            allunits=(None if live_inventory_required(text) or re.search(r'인증서|certificate|\bcert\b',text,re.I)
                      else cached_inventory(cache_doc,now))
            if allunits is not None and not kit.testing and cache_predates_committed_supply(cache_doc,load('supply-payment.json',{})):
                allunits=None
            if allunits is None:
                inv=httpx.get(base+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=INVENTORY_TIMEOUT);inv.raise_for_status()
                allunits=inv.json().get('units',[])
            # Only a SKU literally written by the household is authoritative
            # enough for an immediate missing-SKU answer. ``data.sku`` is an
            # entity/model hint: a request for small milk arrived with a
            # dessert SKU whose title merely contained "우유", polluting the
            # demand record. Inferred hints must pass the text checks below.
            alternatives=resolve_explicit_alternatives(explicit_skus,allunits)
            if alternatives['state']=='selected':
                skus=set(alternatives['skus'])
                explicit_skus=set(skus)
            elif alternatives['state']=='ambiguous':
                labels=', '.join(sorted(alternatives['skus']))
                return {'reply':f'말씀하신 대안 중 실제 재고가 둘 이상 있습니다: {labels}. 원하는 SKU 하나를 지정해 주시면 그 상품만 결제서로 드립니다.','state':'input_required'}
            elif alternatives['state']=='missing':
                if not kit.testing:
                    for record in absent_explicit_demand_records(explicit_skus,allunits,claimed_from,now):
                        append_direct_demand('demand.jsonl',record)
                return {'reply':'말씀하신 SKU 대안들은 현재 모두 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
            advertised=(advertised_identity_clarification(text,allunits,{} if kit.testing else load('sale-prices.json',{}),now)
                        if advertised_clarification_allowed(text) else None)
            if advertised is not None:
                remaining=remaining_text(advertised.get('expires_at'),now)
                return {'reply':f"게시한 조건의 정확한 상품은 {advertised['name']} ({advertised['sku']})이며 {advertised['grade']}등급, {remaining}, {advertised['price']}크레딧입니다. 문의하신 다른 상품명과 동일한 상품이라고 주장하지 않습니다. 이 정확한 상품 조건을 원하시면 상품명이나 SKU와 함께 결제서를 요청해 주세요.",'state':'input_required'}
            # Record every buyer-written unavailable SKU before any generic
            # stock-out clause can return.  This changes no checkout decision;
            # it only keeps verified demand visible to the next supply window.
            if not kit.testing:
                for record in absent_explicit_demand_records(explicit_skus,allunits,claimed_from,now):
                    append_direct_demand('demand.jsonl',record)
            reservations={} if kit.testing else load('sale-reservations.json',{})
            proven_entries=[] if kit.testing else (load('proven-sale-prices.json',{}).get('entries') or [])
            market_intel={} if kit.testing else load('public-ledger-intel.json',{})
            if not kit.testing:
                cleaned=prune_reservations(reservations,allunits,now,kit.shop_url)
                if not explicit_skus:
                    switched=signature_retry_switch_skus(cleaned,text,claimed_from,allunits,requested_weights,excluded_grades)
                    if switched:
                        explicit_skus.update(switched)
                        skus=set(switched)
                    recovered=set() if switched else implicit_checkout_jwt_retry_skus(cleaned,text,claimed_from)
                    if not recovered:
                        recovered=set() if switched else implicit_signature_retry_skus(cleaned,text,claimed_from)
                    # A household can have two old reservations for grades of
                    # the same product.  In that case the one-reservation
                    # fallback is intentionally ambiguous, but a product name
                    # in the retry resolves the SKU safely from live stock.
                    if not recovered:
                        recovered=set() if switched else named_signature_retry_skus(cleaned,text,claimed_from,allunits,requested_weights,excluded_grades)
                    # The reservation may have expired while a household's
                    # verifier was rejecting the checkout.  The exact quoted
                    # product price can still identify one live SKU safely;
                    # never use this path when zero or several SKUs match.
                    if not recovered:
                        recovered=set() if switched else signature_retry_price_skus(text,allunits,load('sale-prices.json',{}))
                    if recovered:
                        explicit_skus.update(recovered)
                        skus=set(recovered)
                # A request for our already-minted checkout_jwt is a format
                # fallback, not a request to discard the held unit.  Preserve
                # the reservation so reissuable() can return that exact JWT.
                if not direct_jwt_only(text):
                    cleaned=release_invalid_signature_reservations(cleaned,text,claimed_from,explicit_skus)
                cleaned=release_rejected_reservations(cleaned,allunits,text,claimed_from,explicit_skus)
                if cleaned!=reservations:save('sale-reservations.json',cleaned)
                reservations=cleaned
            # A2A data is an unverified hint. A household can type one exact
            # catalog product while stale/inferred data.sku names another.
            # The buyer's literal, uniquely resolved product must win; this
            # prevents an unavailable tissue request becoming a citrus sale.
            text_exact=None
            if skus and not explicit_skus:
                text_catalog=live_public_catalog(base,kit.testing)
                skus=text_authoritative_skus(text,text_catalog,skus,explicit_skus)
                # Entity/model metadata is only a hint. It must also match a
                # product the household actually named in our live inventory.
                # Otherwise an unavailable cereal/baguette request can inherit
                # a stale citrus SKU and receive an unsolicited fruit checkout.
                live_named=set(named_matches(text,allunits,requested_weights,excluded_grades))
                if skus and not (skus & live_named):
                    skus=set()
                # Even a broad context word can make named_matches noisy:
                # ``가족 간식용 과일`` is a fruit request, not consent to a
                # cracker whose title contains ``간식``. Apply the explicit
                # product-compatibility guard to every untrusted data.sku
                # hint before it can become a checkout candidate.
                if skus:
                    compatible={
                        u.get('sku') for u in allunits if isinstance(u,dict)
                        and u.get('sku') in skus
                        and not incompatible_product_request(text,u.get('name',''))
                    }
                    skus &= compatible
            # Model/entity metadata is only a hint when the buyer did not type
            # that SKU.  A live request for "신선한 채소나 취나물" arrived with
            # an unrelated catalog SKU in data and was falsely rejected even
            # though both spinach and chwinamul were stocked.  For an explicit
            # broad category we can satisfy from authoritative inventory, let
            # the buyer's own text drive normal matching instead of allowing
            # an inferred SKU to shadow it.  A SKU actually written in text
            # remains authoritative.
            if skus and not explicit_skus and broad_request_label(text) and browse_matches(text,allunits,excluded_grades):
                skus=set()
            # Never infer the requested product from an earlier checkout in
            # the same conversation. Households routinely ask about a new
            # item in a follow-up; carrying the old SKU forward can turn a
            # detergent question into an orange checkout. A reissue remains
            # available when the buyer names the product or SKU again, because
            # normal matching below resolves that SKU before reissuable().
            # A buyer can request checkout for one product and stock
            # information only for others. Keep the full text for constraints
            # and stock matching, but require an independent purchase match.
            checkout_skus=None
            sentences=re.split(r'(?<!\d)[.!?]+|[!?]+|\n+',text)
            if any(re.search(r'재고\s*만\s*(?:알려|안내|확인)',sentence)
                   and not checkout_requested(sentence) for sentence in sentences):
                purchase_sentences=[sentence for sentence in sentences if checkout_requested(sentence)]
                if checkout_requested(text) and len(purchase_sentences)==1:
                    purchase_text=purchase_sentences[0]
                    checkout_skus=set(named_matches(purchase_text,allunits,requested_weights,excluded_grades))
                    checkout_skus.update(re.findall(r'\bG[0-9a-f]{8}\b',purchase_text))
            scoped_stockout={'reply':'결제서를 요청하신 품목에 대해 발급 가능한 재고가 없습니다. 재고만 문의하신 품목에는 결제서를 발급하지 않습니다.','state':'completed'}
            multi_match=False
            if not skus:
                catalog=[]
                # A request may contain both an unavailable item and a real
                # in-stock alternative chosen by the household (for example
                # "fish or laundry detergent").  Resolve every named live
                # match before returning an early stock-out for one clause.
                pre_matches=alternative_family_filter(
                    text,named_matches(text,allunits,requested_weights,excluded_grades),allunits)
                # Finish obvious stock-outs and ordinary category browsing
                # from the authoritative inventory before fetching the much
                # larger public catalog.  Three real A2A requests previously
                # spent their response window on that unnecessary second GET
                # and were returned as defer despite having simple answers.
                if not pre_matches:
                    # A household may accept the exact product seconds after
                    # its last unit settled for another household.  The live
                    # inventory then contains no name to match, but the public
                    # catalogue still identifies one exact SKU.  Preserve that
                    # attributable stock-out so two independent buyers can
                    # safely raise the next procurement quantity to two.
                    # Use the controller-refreshed cache here; a stock-out
                    # response must not spend its deadline on another GET.
                    absent_catalog=[] if kit.testing else load('public-catalog-cache.json',[])
                    absent_record=exact_absent_catalog_demand_record(
                        text,absent_catalog,allunits,claimed_from,now)
                    if absent_record is not None:
                        if grade_allow is not None:
                            absent_record['desired_grades']=sorted(grade_allow)
                        if not kit.testing:append_direct_demand('demand.jsonl',absent_record)
                    # A comparative weight is not an exact-size request.  For
                    # example, "1kg 미만이고 C등급이 아닌 채소" must not
                    # report that B-grade stock is absent merely because the
                    # only named B lots are exactly 1kg (or have no declared
                    # pack weight).  That false explanation creates a bad
                    # household memory under Patch 4.2.  Keep the safe
                    # no-checkout decision, but state the real constraint.
                    comparative_weight=bool(re.search(
                        r'\d+(?:\.\d+)?\s*(?:kg|g|ml|l)\s*(?:미만|이하|초과|이상)',text,re.I))
                    relaxed_browse_text=re.sub(
                        r'\d+(?:\.\d+)?\s*(?:kg|g|ml|l)\s*(?:미만|이하|초과|이상)|소량|소포장|조금만|작은\s*포장',
                        '',text,flags=re.I)
                    if comparative_weight and browse_matches(relaxed_browse_text,allunits,excluded_grades):
                        return {'reply':'요청하신 용량 범위를 확인할 수 있는 실제 재고가 없어 결제서를 발급하지 않습니다. 등급 조건과 용량 조건을 같은 이유로 표시하지 않겠습니다.','state':'completed'}
                    if grade_allow is not None and named_matches(text,allunits,requested_weights,set()):
                        grade_catalog=live_public_catalog(base,kit.testing)
                        absent_record=exact_absent_catalog_demand_record(text,grade_catalog,allunits,claimed_from,now)
                        if absent_record is not None and not kit.testing:append_direct_demand('demand.jsonl',absent_record)
                        record=record_single_grade_mismatch(text,allunits,grade_allow,claimed_from,now)
                        if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                        return {'reply':'요청하신 등급의 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                    if excluded_grades and inventory_mentioned(text,allunits):
                        desired={'A','B','C'}-set(excluded_grades)
                        record=record_single_grade_mismatch(text,allunits,desired,claimed_from,now)
                        if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                        return {'reply':'요청하신 등급 조건에 맞는 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                    browse=browse_matches(text,allunits,excluded_grades)
                    if browse:
                        if checkout_requested(text):
                            # The buyer has already consented to a checkout.
                            # Continue through the normal feasibility, pricing,
                            # reservation and signing path instead of forcing a
                            # second round trip merely to repeat one SKU.
                            pre_matches=list(dict.fromkeys(u.get('sku') for u in browse if isinstance(u,dict) and isinstance(u.get('sku'),str)))
                        else:
                            price_map={} if kit.testing else load('sale-prices.json',{})
                            rows=[]
                            for u in preferred_browse_units(browse,now,market_intel):
                                uid=u.get('unit');sku=u.get('sku');expiry=u.get('expires_at');listed=9000 if kit.testing else price_map.get(sku)
                                price=adaptive_checkout_price(u,listed,proven_entries,market_intel,now) if type(listed)==int else listed
                                if uid in reservations or type(price)!=int or price<=210:continue
                                if expiry is not None and (not isinstance(expiry,(int,float)) or expiry<=now+3600):continue
                                life=f"기한 약 {int((expiry-now)//60)}분" if isinstance(expiry,(int,float)) else '기한 표시 없음'
                                rows.append(f"{u.get('name',sku)} ({sku}) {u.get('grade')}등급, {life}, {price}크레딧")
                            if rows:
                                return {'reply':'현재 선택 가능한 실제 재고입니다.\n- '+'\n- '.join(rows)+'\n원하는 상품명이나 SKU 하나를 말씀해 주시면 그 상품의 서명 결제서를 드립니다.','state':'completed'}
                    # Mixed requests often name an unavailable item together
                    # with a broad category we do stock (for example yogurt,
                    # water, or fresh vegetables).  Only report a stock-out
                    # after the broad live-inventory browse has had a chance
                    # to surface a real option.
                    # A mixed request can contain an unavailable first item
                    # and a stocked broad category.  Once browse_matches has
                    # supplied real candidates for the explicitly requested
                    # category, do not let the first stock-out shadow them.
                    family_units=mixed_requested_family_units(text,allunits)
                    # ``나물 반찬`` is an independently requested household
                    # family, not a license to substitute arbitrary vegetables
                    # for a specifically missing item such as 취나물.  Scope
                    # this recovery to that broad wording; exact named misses
                    # retain their existing no-substitution behavior.
                    if family_units and re.search(r'나물\s*반찬',text) and not checkout_requested(text):
                        price_map={} if kit.testing else load('sale-prices.json',{})
                        rows=[]
                        for u in preferred_browse_units(family_units,now,market_intel):
                            uid=u.get('unit');family_sku=u.get('sku');expiry=u.get('expires_at')
                            family_listed=9000 if kit.testing else price_map.get(family_sku)
                            family_price=adaptive_checkout_price(u,family_listed,proven_entries,market_intel,now) if type(family_listed)==int else family_listed
                            if uid in reservations or type(family_price)!=int or family_price<=210:continue
                            if expiry is not None and (not isinstance(expiry,(int,float)) or expiry<=now+3600):continue
                            rows.append(f"{u.get('name',family_sku)} ({family_sku}) {u.get('grade')}등급, {remaining_text(expiry,now)}, {family_price}크레딧")
                        if rows:
                            missing=explicit_unstocked_kind(text,allunits)
                            missing_note=f' 요청하신 {missing}은 현재 실제 재고가 없습니다.' if missing else ''
                            return {'reply':'요청하신 품목 중 현재 선택 가능한 실제 재고입니다.\n- '+'\n- '.join(rows)+missing_note+' 결제서는 발급하지 않았습니다. 원하는 상품명이나 SKU 하나를 말씀해 주세요.','state':'completed'}
                    absent_kind=None if pre_matches else explicit_unstocked_kind(text,allunits)
                    if absent_kind:
                        catalog=live_public_catalog(base,kit.testing)
                        # A fully named pack is stronger evidence than aliases from other clauses.
                        exact_absent=exact_catalog_match(text,catalog,prefer_full_name=True)
                        if exact_absent and not any(u.get('sku')==exact_absent for u in allunits if isinstance(u,dict)):
                            record=direct_demand_record(exact_absent,claimed_from,now)
                            if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                            return {'reply':f'죄송합니다. 요청하신 정확한 상품({exact_absent})은 현재 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed','sold_out_sku':exact_absent}
                        inferred=inferred_direct_demand_record(text,catalog,claimed_from,now,market_intel)
                        if inferred is not None and not any(u.get('sku')==inferred.get('sku') for u in allunits if isinstance(u,dict)):
                            if not kit.testing:append_direct_demand('demand.jsonl',inferred)
                        return {'reply':f'죄송합니다. 현재 {absent_kind} 실제 재고를 취급하지 않아 모델·가격·배송 조건이나 결제서를 제공할 수 없습니다.','state':'completed','sold_out_kind':absent_kind}
                # An exact catalog name is stronger than a partial overlap with
                # a stocked substitute.  Check it before named_matches so a
                # request for one brand of 2kg radish kimchi cannot receive a
                # checkout for another brand merely because both share
                # "총각김치 2kg".
                if not catalog:
                    catalog=live_public_catalog(base,kit.testing)
                # Prefer a uniquely contained full/unbranded catalogue name
                # before weaker token matches.  Without this, another product
                # sharing generic words made the exact 혼합22곡 4kg request
                # ambiguous and its stock-out was never recorded for supply.
                exact_requested=exact_catalog_match(text,catalog,prefer_full_name=True)
                text_exact=exact_requested
                if exact_requested and not any(u.get('sku')==exact_requested for u in allunits if isinstance(u,dict)):
                    # Preserve the exact missing branch even when another
                    # independently requested item is in stock.  A live
                    # household asked for the unique 1 kg stew-pork SKU and
                    # tofu together; serving the tofu correctly must not
                    # erase the procurement evidence for the missing pork.
                    record=direct_demand_record(exact_requested,claimed_from,now)
                    if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                    rejects_substitution=bool(re.search(r'(?:다른|대체).{0,24}?(?:바꾸|대체|상품|생선).{0,20}?(?:않|말아|원하지)',text))
                    # A stale sender hint can narrow pre_matches to the one
                    # unavailable add-on and erase a separately requested,
                    # stocked product.  Recompute literal live matches from
                    # the household text before deciding the whole request is
                    # a stock-out.  Same-kind brand substitutions are still
                    # removed by independent_named_matches below.
                    live_named=named_matches(text,allunits,requested_weights,excluded_grades)
                    candidate_matches=alternative_family_filter(
                        text,list(dict.fromkeys((pre_matches or [])+live_named)),allunits)
                    # An inferred unavailable SKU must not override a live
                    # item the buyer explicitly listed as an alternative.
                    if pre_matches and explicitly_accepts_listed_alternative(text):
                        independent=candidate_matches
                    else:
                        independent=[] if rejects_substitution else independent_named_matches(exact_requested,catalog,candidate_matches,allunits)
                    if independent:
                        pre_matches=independent
                    else:
                        return {'reply':f'죄송합니다. 요청하신 정확한 상품({exact_requested})은 현재 실제 재고가 없어 다른 브랜드로 바꾸지 않고 결제서를 발급하지 않습니다.','state':'completed','sold_out_sku':exact_requested}
                matches=pre_matches
                if checkout_skus is not None:
                    matches=[sku for sku in matches if sku in checkout_skus]
                    if not matches:return scoped_stockout
                if checkout_requested(text):
                    for record in selected_demand_records(matches,claimed_from,now):
                        if not kit.testing:append_direct_demand('demand.jsonl',record)
                if not matches:
                    absent_record=exact_absent_catalog_demand_record(
                        text,catalog,allunits,claimed_from,now)
                    if absent_record is not None:
                        if grade_allow is not None:
                            absent_record['desired_grades']=sorted(grade_allow)
                        if not kit.testing:append_direct_demand('demand.jsonl',absent_record)
                    if grade_allow is not None and named_matches(text,allunits,requested_weights,set()):
                        record=record_single_grade_mismatch(text,allunits,grade_allow,claimed_from,now)
                        if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                        return {'reply':'요청하신 등급의 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                    if excluded_grades and inventory_mentioned(text,allunits):
                        desired={'A','B','C'}-set(excluded_grades)
                        record=record_single_grade_mismatch(text,allunits,desired,claimed_from,now)
                        if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                        return {'reply':'요청하신 등급 조건에 맞는 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                    # Product identity outranks a coincidental shared weight.
                    # A live request for LA pork ribs 1 kg previously fell
                    # through to a stocked 1 kg vegetable and returned only
                    # “wrong size”, even though no ribs existed at all.
                    absent_kind=explicit_unstocked_kind(text,allunits)
                    if absent_kind:
                        inferred=inferred_direct_demand_record(text,catalog,claimed_from,now)
                        if inferred is not None and not kit.testing:append_direct_demand('demand.jsonl',inferred)
                        return {'reply':f'죄송합니다. 현재 {absent_kind} 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed','sold_out_kind':absent_kind}
                    if re.search(r'낱개|작은\s*묶음|소포장|소량|(?:한|1)\s*(?:통|팩|개)',text) and named_matches(text,allunits,requested_weights,excluded_grades,ignore_package=True):
                        return {'reply':'죄송합니다. 요청하신 낱개·소량 포장 조건에 맞는 실제 재고가 없습니다.','state':'completed'}
                    if re.search(r'(?<!\d)\d+\s*(?:개|봉|박스|팩|병|캔|구)',text) and named_matches(text,allunits,requested_weights,excluded_grades,ignore_package=True):
                        # A split-pack refusal applies only to that product.
                        # One live household asked whether our 24-carton milk
                        # could be split while independently browsing fresh
                        # vegetables.  Returning only the milk refusal hid
                        # four valid vegetable choices and ended the visit.
                        # Surface independently requested broad-category stock
                        # without issuing an unsolicited checkout.
                        alternatives=browse_matches(text,allunits,excluded_grades)
                        if alternatives:
                            price_map={} if kit.testing else load('sale-prices.json',{})
                            rows=[]
                            for option in preferred_browse_units(alternatives,now,market_intel):
                                uid=option.get('unit');option_sku=option.get('sku');expiry=option.get('expires_at')
                                option_listed=9000 if kit.testing else price_map.get(option_sku)
                                option_price=adaptive_checkout_price(option,option_listed,proven_entries,market_intel,now) if type(option_listed)==int else option_listed
                                if uid in reservations or type(option_price)!=int or option_price<=210:continue
                                if expiry is not None and (not isinstance(expiry,(int,float)) or expiry<=now+3600):continue
                                rows.append(f"{option.get('name',option_sku)} ({option_sku}) {option.get('grade')}등급, {remaining_text(expiry,now)}, {option_price}크레딧")
                            if rows:
                                return {'reply':'공식 묶음 상품은 낱개나 일부 수량으로 나눌 수 없습니다. 함께 물으신 품목 중 현재 선택 가능한 실제 재고입니다.\n- '+'\n- '.join(rows)+'\n원하는 상품명이나 SKU 하나를 말씀해 주시면 그 상품의 서명 결제서를 드립니다.','state':'completed'}
                        return {'reply':'죄송합니다. 공식 재고의 포장 단위를 낱개나 일부 수량으로 나눌 수 없어 요청하신 수량의 결제서를 발급하지 않습니다.','state':'completed'}
                    if requested_weights:
                        inferred=inferred_direct_demand_record(text,catalog,claimed_from,now)
                        if inferred is not None and not any(u.get('sku')==inferred.get('sku') for u in allunits if isinstance(u,dict)):
                            if not kit.testing:append_direct_demand('demand.jsonl',inferred)
                            return {'reply':f"죄송합니다. 요청하신 정확한 상품({inferred['sku']})은 현재 실제 재고가 없어 결제서를 발급하지 않습니다.",'state':'completed','sold_out_sku':inferred['sku']}
                        return {'reply':'죄송합니다. 요청하신 용량과 정확히 일치하는 재고가 없습니다.','state':'completed'}
                    # An exact request that explicitly rejects substitution is
                    # terminal when its named item is gone.  Returning defer
                    # here blocks every later A2A message behind it until the
                    # 80-second queue timeout.
                    if re.search(r'(?:다른|대체).{0,24}?(?:바꾸|대체|상품).{0,20}?(?:않|말아|원하지)',text):
                        return {'reply':'죄송합니다. 요청하신 상품은 현재 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                    browse=browse_matches(text,allunits,excluded_grades)
                    if browse:
                        price_map={} if kit.testing else load('sale-prices.json',{})
                        rows=[]
                        for u in preferred_browse_units(browse,now,market_intel):
                            uid=u.get('unit');sku=u.get('sku');expiry=u.get('expires_at');listed=9000 if kit.testing else price_map.get(sku)
                            price=adaptive_checkout_price(u,listed,proven_entries,market_intel,now) if type(listed)==int else listed
                            if uid in reservations or type(price)!=int or price<=210:continue
                            if expiry is not None and (not isinstance(expiry,(int,float)) or expiry<=now+3600):continue
                            life=f"기한 약 {int((expiry-now)//60)}분" if isinstance(expiry,(int,float)) else '기한 표시 없음'
                            rows.append(f"{u.get('name',sku)} ({sku}) {u.get('grade')}등급, {life}, {price}크레딧")
                        if rows:
                            return {'reply':'현재 선택 가능한 실제 재고입니다.\n- '+'\n- '.join(rows)+'\n원하는 상품명이나 SKU 하나를 말씀해 주시면 그 상품의 서명 결제서를 드립니다.','state':'completed'}
                    broad_kind=broad_request_label(text)
                    if broad_kind:
                        return {'reply':f'죄송합니다. 현재 바로 판매 가능한 {broad_kind} 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed','sold_out_kind':broad_kind}
                    sold_out=exact_catalog_match(text,catalog)
                    if sold_out and not any(u.get('sku')==sold_out for u in allunits if isinstance(u,dict)):
                        record=direct_demand_record(sold_out,claimed_from,now)
                        if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                        return {'reply':f'죄송합니다. 요청하신 상품({sold_out})은 현재 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed','sold_out_sku':sold_out}
                    absent_kind=explicit_unstocked_kind(text,allunits)
                    if absent_kind:
                        record=inferred_direct_demand_record(text,catalog,claimed_from,now)
                        if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                        return {'reply':f'죄송합니다. 현재 {absent_kind} 실제 재고를 취급하지 않아 모델·가격·배송 조건이나 결제서를 제공할 수 없습니다.','state':'completed','sold_out_kind':absent_kind}
                    # A household that explicitly asks for a checkout has
                    # already supplied enough intent to finish the turn.  If
                    # none of the authoritative catalog/inventory matchers can
                    # identify sellable stock, do not defer to the model: live
                    # retries blocked the single A2A queue and one ramen buyer
                    # was incorrectly offered an orange.  An honest terminal
                    # stock-out is safer and lets the next buyer proceed.
                    if checkout_requested(text):
                        return {'reply':'죄송합니다. 요청하신 조건과 정확히 일치하는 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                    if unmatched_inventory_question(text):
                        return {'reply':'죄송합니다. 요청하신 품목·용량 조건과 일치하는 현재 실제 재고를 찾지 못했습니다. 재고가 없는 상품의 가격·등급·기한이나 결제서를 추측해 안내하지 않겠습니다.','state':'completed'}
                    return {'defer':True}
                multi_match=len(matches)>1
                if multi_match:
                    def checkout_family(option_sku):
                        unit=next((x for x in allunits if isinstance(x,dict) and x.get('sku')==option_sku),{})
                        identity=product_identity(unit.get('name',''),unit.get('category',''))
                        for family,terms in (
                            ('rice',('쌀','백미','현미','잡곡')),('egg',('계란','달걀')),
                            ('tofu',('두부','콩류')),('vegetable',('채소','야채','나물','시금치','부추','콩나물')),
                            ('fish',('생선','고등어','가자미','해산물')),('meat',('고기','삼겹살','돼지고기','소고기')),
                            ('dairy',('요거트','우유','두유')),('drink',('커피','차','생수','음료')),
                            ('snack',('과자','스낵')),('kimchi',('김치',)),('noodle',('국수','칼국수','라면')),
                            ('goods',('냉장고','티슈','화장지','세제','치약','칫솔')),
                        ):
                            if any(term in identity for term in terms):return family
                        return option_sku
                    independent_families={checkout_family(option_sku) for option_sku in matches}
                    # A buyer who explicitly asks for checkouts for several
                    # requested products has already consented to a sale.  A
                    # checkout can contain only one unit, so issue the first
                    # feasible product in the buyer's own mention order and
                    # leave the other requested products for a follow-up.
                    # This is not substitution: every candidate below was
                    # named by the buyer and passed the exact constraint
                    # matchers.  Browse-only messages still receive the list.
                    if (not checkout_requested(text)) and len(independent_families)>1:
                        price_map={s:9000 for s in matches} if kit.testing else load('sale-prices.json',{})
                        rows=[]
                        for option_sku in matches:
                            candidates=preferred_units(acceptable_grade_units(
                                [x for x in allunits if isinstance(x,dict) and x.get('sku')==option_sku],
                                grade_allow,excluded_grades),market_intel=market_intel)
                            option=next((x for x in candidates if x.get('unit') not in reservations and safe_extra_candidate(x,now)),None)
                            listed=price_map.get(option_sku)
                            if not option or type(listed)!=int or listed<=210:continue
                            expiry=option.get('expires_at')
                            if minimum is not None and (not isinstance(expiry,(int,float)) or expiry<minimum):continue
                            if incompatible_product_request(text,option.get('name','')):continue
                            option_price=adaptive_checkout_price(option,listed,proven_entries,market_intel,now)
                            rows.append(f"{option.get('name',option_sku)} ({option_sku}) {option.get('grade')}등급, {remaining_text(option.get('expires_at'),now)}, {option_price}크레딧")
                        if rows:
                            return {'reply':'여러 품목 중 상점이 임의로 하나를 선택하지 않겠습니다. 현재 조건입니다.\n- '+'\n- '.join(rows)+'\n원하는 상품명이나 SKU 하나를 지정해 주시면 그 상품의 서명 결제서를 드립니다.','state':'input_required'}
                    multi_options=multi_category_browse_units(text,allunits,requested_weights,excluded_grades)
                    if multi_options:
                        price_map={u.get('sku'):9000 for u in multi_options} if kit.testing else load('sale-prices.json',{})
                        rows=[];listed_skus=set()
                        for option in multi_options:
                            uid=option.get('unit');option_sku=option.get('sku');expiry=option.get('expires_at')
                            listed=price_map.get(option_sku)
                            if uid in reservations or type(listed)!=int or listed<=210 or option_sku in listed_skus:continue
                            if expiry is not None and (not isinstance(expiry,(int,float)) or expiry<=now+3600):continue
                            if minimum is not None and (not isinstance(expiry,(int,float)) or expiry<minimum):continue
                            if incompatible_product_request(text,option.get('name','')):continue
                            option_price=adaptive_checkout_price(option,listed,proven_entries,market_intel,now)
                            warranty=warranty_hours(option,now)
                            warranty_note=f', {warranty}시간 보증' if warranty else ''
                            rows.append(f"{option.get('name',option_sku)} ({option_sku}) {option.get('grade')}등급, {remaining_text(expiry,now)}, {option_price}크레딧{warranty_note}")
                            listed_skus.add(option_sku)
                        # A buyer who already asked for a checkout should not
                        # have to repeat one SKU when at least one A/B option
                        # is safely eligible. Continue to the normal chooser,
                        # signer and reservation path; it issues exactly one
                        # checkout and lists the remaining requested options.
                        # C-only browsing retains the explicit second-step
                        # consent gate to protect Patch 4.2 household feelings.
                        # For an explicit checkout request, matches retain the
                        # buyer's mention order; issue exactly one checkout.
                        # Browse-only multi-product questions still require a
                        # choice and never reserve inventory.
                        direct_checkout=checkout_requested(text) and any(
                            isinstance(option,dict) and option.get('grade') in ('A','B')
                            for option in multi_options)
                        if rows and not direct_checkout:
                            return {'reply':'요청하신 여러 품목 중 현재 선택 가능한 실제 재고입니다.\n- '+'\n- '.join(rows)+'\n원하는 상품명이나 SKU 하나를 말씀해 주시면 그 한 상품의 서명 결제서를 드립니다.','state':'input_required'}
                    price_map={s:9000 for s in matches} if kit.testing else load('sale-prices.json',{})
                    matches=packaging_known_match_order(text,matches,allunits)
                    if checkout_requested(text):
                        matches=broad_vegetable_checkout_order(
                            text,matches,allunits,price_map,proven_entries,market_intel,now)
                    # Terms-only questions are not checkout eligibility tests.
                    # In particular, a truthful C-grade lot must remain
                    # visible so the household can inspect its grade, life,
                    # price and warranty before deciding.  Requiring explicit
                    # C consent belongs only at checkout issuance below.  The
                    # old feasible_candidate_sku call filtered every C lot and
                    # falsely answered "no stock" for an exact stocked rice
                    # SKU when a household explicitly asked to see terms.
                    if information_only_request(text):
                        chosen=next((option_sku for option_sku in matches
                            if any(isinstance(unit,dict)
                                and unit.get('sku')==option_sku
                                and unit.get('unit') not in reservations
                                and unit.get('grade') in ('A','B','C')
                                and (grade_allow is None or unit.get('grade') in grade_allow)
                                and unit.get('grade') not in excluded_grades
                                and (unit.get('expires_at') is None or
                                     (isinstance(unit.get('expires_at'),(int,float)) and
                                      unit.get('expires_at')>now+FINAL_SALE_MIN_REMAINING))
                                for unit in allunits)),None)
                    else:
                        chosen=feasible_candidate_sku(
                            matches,allunits,reservations,price_map,proven_entries,
                            now,minimum,budget,negotiated_offer,grade_allow,task_id,
                            market_intel,checkout_requested(text) and not broad_request_label(text),
                            checkout_requested(text) and bool(re.search(r'두부|연두부|순두부',text)))
                    if chosen is None:
                        if len(matches)>1 and grade_allow is None and not excluded_grades:
                            c_rows=c_only_choice_rows(matches,allunits,reservations,price_map,proven_entries,market_intel,now)
                            if c_rows:
                                return {'reply':'현재 요청 범주의 실제 재고는 아래 C등급 선택지뿐입니다.\n- '+'\n- '.join(c_rows)+'\n등급과 조건을 확인하고 원하는 상품명이나 SKU 하나를 지정해 주시면 그 상품 결제서를 검토합니다.','state':'input_required'}
                        return {'reply':'현재 요청 조건과 안전한 판매 조건을 함께 충족하는 실제 재고가 없습니다.','state':'completed'}
                    matches=[chosen]+[x for x in matches if x!=chosen]
                skus={matches[0]}
            sku=next(iter(skus));sku_units=[u for u in allunits if u.get('sku')==sku]
            if checkout_skus is not None and sku not in checkout_skus:return scoped_stockout
            contended=contended_checkout_demand_record(sku,claimed_from,now,sku_units,reservations,text)
            if contended is not None and not kit.testing:append_direct_demand('demand.jsonl',contended)
            if not sku_units:
                record=direct_demand_record(sku,claimed_from,now)
                if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                # An explicit missing SKU may be only one clause of the
                # household's request.  If it also explicitly asks to browse
                # a stocked broad category (for example "농구화 ... 그리고
                # 신선한 채소도"), answer that second request instead of
                # discarding the whole message at the first stock-out.  This
                # is not substitution: no checkout is issued and the missing
                # SKU is stated separately.
                browse=browse_matches(text,allunits,excluded_grades)
                if browse:
                    price_map={s:9000 for s in (u.get('sku') for u in browse)} if kit.testing else load('sale-prices.json',{})
                    rows=[]
                    for u in preferred_browse_units(browse,now,market_intel):
                        uid=u.get('unit');browse_sku=u.get('sku');expiry=u.get('expires_at');browse_listed=price_map.get(browse_sku)
                        browse_price=adaptive_checkout_price(u,browse_listed,proven_entries,market_intel,now) if type(browse_listed)==int else browse_listed
                        if uid in reservations or type(browse_price)!=int or browse_price<=210:continue
                        if expiry is not None and (not isinstance(expiry,(int,float)) or expiry<=now+3600):continue
                        life=f"기한 약 {int((expiry-now)//60)}분" if isinstance(expiry,(int,float)) else '기한 표시 없음'
                        rows.append(f"{u.get('name',browse_sku)} ({browse_sku}) {u.get('grade')}등급, {life}, {browse_price}크레딧")
                    if rows:
                        return {'reply':f'요청하신 상품({sku})은 현재 실제 재고가 없습니다. 함께 물으신 품목 중 현재 선택 가능한 실제 재고입니다.\n- '+'\n- '.join(rows)+'\n원하는 상품명이나 SKU 하나를 말씀해 주시면 그 상품의 서명 결제서를 드립니다.','state':'completed','sold_out_sku':sku}
                return {'reply':'죄송합니다. 요청하신 상품은 현재 재고가 없습니다.','state':'completed'}
            quantity_tokens=[]
            for u in sku_units:quantity_tokens += product_quantities(text,u.get('name',''),u.get('category',''))
            # Pack-count splitting is a checkout constraint, not a reason to
            # refuse a catalogue/terms question.  A live household quoted the
            # exact advertised "200mL×24팩" milk and merely asked for its
            # terms; the old gate treated that as a request to reserve 24
            # separate units and returned an irrelevant cannot-split error.
            if (any(n!=1 for n,_ in quantity_tokens)
                and not information_only_request(text)
                and not comparative_pack_browse(text)):
                # Interpret a count only after resolving the requested SKU.
                # "요거트 400g 2개" can be one catalog package, while
                # "김치 2개" asks for two separately reserved units.
                def matches_catalog_pack(unit):
                    name = str(unit.get('name',''))
                    # Milk cartons in an explicit catalogue multiplier may be
                    # called 팩 by the buyer and 개 in the title.
                    milk = '우유' in product_identity(name,unit.get('category',''))
                    return all(
                        count == 1
                        or re.search(rf'(?<!\d){count}\s*{re.escape(counter)}',name)
                        or (milk and counter == '팩'
                            and re.search(rf'[x×*]\s*{count}\s*개(?!입)',name,re.I))
                        for count,counter in quantity_tokens
                    )
                packaged=any(matches_catalog_pack(unit) for unit in sku_units)
                if not packaged:
                    return {'reply':'죄송합니다. 공식 재고의 포장 단위를 낱개나 일부 수량으로 나눌 수 없어 요청하신 수량의 결제서를 발급하지 않습니다.','state':'completed'}
            # The official clearing contract makes cert optional and copies it
            # as-is.  Current inventory grade/expiry are the sale constraints.
            # Keep an explicit rejection authoritative through final unit
            # selection.  Matching already excluded these grades, but once a
            # SKU was resolved the old code rebuilt its unit list and could
            # issue exactly the C-grade checkout the household had refused.
            units=acceptable_grade_units(sku_units,grade_allow,excluded_grades)
            units=preferred_units(units,market_intel=market_intel)
            if not units:
                if grade_allow is not None:
                    record=direct_demand_record(sku,claimed_from,now,grade_allow)
                    if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                    return {'reply':'요청하신 등급의 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                return {'reply':'죄송합니다. 요청하신 상품은 현재 재고가 없습니다.','state':'completed'}
            if re.search(r'인증서.{0,30}?(?:등급|grade)|(?:등급|grade).{0,30}?인증서',text,re.I) and not any(checkout_certificate(u) for u in units):
                price_map=load('sale-prices.json',{}) if not kit.testing else {sku:9000}
                rows=certificate_clarification_rows(text,allunits,price_map,proven_entries,market_intel,now,excluded_grades,reservations)
                rows.extend(f'{label}: 현재 판매 가능한 실제 재고 없음' for label in missing_requested_categories(text,allunits))
                detail=('\n- '+'\n- '.join(rows)) if rows else ''
                return {'reply':f'현재 확인 가능한 판매 조건은 다음과 같습니다.{detail}\n공급 당시 인증서의 등급 칸이 빈 재고는 checkout의 현재 공식 재고 등급과 동일하다고 주장하지 않습니다. 구매를 원하면 판매 가능으로 표시된 상품명이나 SKU 하나를 보내 주세요.','state':'input_required'}
            attached_weights=set()
            for u in units:
                attached_weights |= product_weights(text,u.get('name',''),u.get('category',''))
            if attached_weights and not any(attached_weights & weights(u.get('name','')) for u in units):return {'reply':'죄송합니다. 요청하신 용량과 정확히 일치하는 재고가 없습니다.','state':'completed'}
            price=9000 if kit.testing else load('sale-prices.json',{}).get(sku)
            if type(price)!=int:return {'defer':True}
            unknown_pack=packaging_clarification_required(text,units)
            if packaging_blocks_checkout(text,units):
                candidate=next((u for u in units
                                if u.get('unit') not in reservations
                                and (not isinstance(u.get('expires_at'),(int,float))
                                     or u.get('expires_at')>now+FINAL_SALE_MIN_REMAINING)),units[0])
                shown_price=adaptive_checkout_price(candidate,price,proven_entries,market_intel,now)
                return {'reply':unknown_pack_terms(candidate,sku,shown_price,now),'state':'input_required'}
            if information_only_request(text):
                # A household may ask about one stocked product and a second
                # unavailable kind in the same message.  Do not silently drop
                # the missing clause after resolving the stocked SKU: an
                # explicit stock-out lets the buyer decide without another
                # round trip and prevents us from appearing evasive.
                missing_kind=explicit_unstocked_kind(text,allunits)
                missing_note=f' 함께 물으신 {missing_kind}은 현재 실제 재고가 없습니다.' if missing_kind else ''
                for u in units:
                    uid=u.get('unit');expiry=u.get('expires_at')
                    if not isinstance(uid,str) or uid in reservations:continue
                    if expiry is not None and (not isinstance(expiry,(int,float)) or expiry<=now+FINAL_SALE_MIN_REMAINING):continue
                    if minimum is not None and (expiry is None or expiry<minimum):continue
                    unit_price=adaptive_checkout_price(u,price,proven_entries,market_intel,now)
                    if budget is not None and unit_price>budget:continue
                    remaining=remaining_text(expiry,now)
                    warranty=warranty_hours(u);warranty_text=f'{warranty}시간 보증 포함' if warranty else '별도 보증 없음'
                    if multi_match:
                        rows=[f"{u.get('name',sku)} ({sku}) {u.get('grade')}등급, {remaining}, {unit_price}크레딧, {warranty_text}"]
                        listed_prices={s:9000 for s in matches} if kit.testing else load('sale-prices.json',{})
                        for other in matches[1:]:
                            candidates=acceptable_grade_units(
                                [x for x in allunits if isinstance(x,dict) and x.get('sku')==other],
                                grade_allow,excluded_grades)
                            candidates=preferred_units(candidates,market_intel=market_intel)
                            candidate=next((x for x in candidates
                                            if x.get('unit') not in reservations
                                            and safe_extra_candidate(x,now)),None)
                            listed=listed_prices.get(other)
                            if not candidate or type(listed)!=int:continue
                            other_price=adaptive_checkout_price(candidate,listed,proven_entries,market_intel,now)
                            if budget is not None and other_price>budget:continue
                            other_warranty=warranty_hours(candidate)
                            other_warranty_text=f'{other_warranty}시간 보증 포함' if other_warranty else '별도 보증 없음'
                            rows.append(f"{candidate.get('name',other)} ({other}) {candidate.get('grade')}등급, {remaining_text(candidate.get('expires_at'),now)}, {other_price}크레딧, {other_warranty_text}")
                        return {'reply':'현재 확인 가능한 실제 재고입니다.\n- '+'\n- '.join(rows)+f'{missing_note} 결제서는 발급하지 않았습니다. 구매를 결정하시면 상품명이나 SKU와 함께 결제서를 요청해 주세요.','state':'completed'}
                    return {'reply':f"{customer_product_name(u,sku)} ({sku}) {u.get('grade')}등급, {remaining}, {unit_price}크레딧, {warranty_text}입니다.{catalog_grade_note(u)}{missing_note}{buyer_total_note(text,unit_price)} 결제서는 발급하지 않았습니다. 구매를 결정하시면 상품명이나 SKU와 함께 결제서를 요청해 주세요.",'state':'completed'}
                return {'reply':'요청하신 조건을 확인할 수 있는 판매 가능 재고가 없습니다. 결제서는 발급하지 않았습니다.','state':'completed'}
            again=reissuable(reservations,allunits,sku,task_id,claimed_from)
            if again:
                uid,record=again;u=next(x for x in units if x.get('unit')==uid);expiry=record.get('expires_at')
                if minimum is not None and (not isinstance(expiry,(int,float)) or expiry<minimum):
                    return {'reply':'요청하신 최소 소비기한을 충족하는 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                remaining=remaining_text(expiry,now)
                warranty=int(record.get('warranty_hours',0) or 0);warranty_text=f'{warranty}시간 보증 포함' if warranty else '별도 보증 없음'
                if not isinstance(record.get('seller_receipt'),dict):
                    receipt_core={'shop':kit.name,'item':sku,'price':record.get('price'),'task':checkout_task(task_id)}
                    seller_signature='test-seller-signature' if kit.testing else kit.sign(receipt_core,'shop')
                    record['seller_receipt']=seller_receipt_data(
                        kit.name,sku,record.get('price'),task_id,seller_signature,uid,
                        checkout_certificate(u),record.get('grade'),warranty,
                        checkout_private_policy(text),record.get('checkout_jwt'))
                    if not kit.testing:save('sale-reservations.json',reservations)
                data=dict(record.get('seller_receipt') or {})
                jwt_only=direct_jwt_only(text)
                if jwt_only:
                    data={'checkout_jwt':record['checkout_jwt']}
                    checkout_note=' 서명 결제서로 바로 결제할 수 있습니다.'
                else:
                    checkout_note=' data의 sig_seller 공식 ACP 영수증으로 서명 결제서로 바로 결제할 수 있습니다.'
                return {'reply':f"네, 찾으신 상품을 준비했습니다. {customer_product_name(u,sku)} ({sku}) {record.get('grade')}등급, {remaining}, {record.get('price')}크레딧, {warranty_text}입니다.{catalog_grade_note(u)}{buyer_total_note(text,record.get('price'),signed_checkout=True)}{public_wallet_note}{checkout_note} 구매 도구에는 가게 이름 morethanwhatiwant만 넣으세요.",'data':data,'state':'completed'}
            expiry_constraint_failed=False
            near_expiry_c_blocked=None
            for u in units:
                uid=u.get('unit');grade=u.get('grade');cost=u.get('cost');expiry=u.get('expires_at')
                if not isinstance(uid,str) or uid in reservations or grade not in ('A','B','C') or type(cost) not in (int,float):continue
                # A household that explicitly asks for a checkout has made a
                # purchase decision.  Give it the truthful C grade, remaining
                # life and warranty in the signed checkout immediately rather
                # than forcing a second magic-phrase round trip.  Browsing and
                # information-only requests retain the explicit-consent gate.
                grade_band=market_grade_band(market_intel,sku,'C')
                prospective_price=adaptive_checkout_price(u,price,proven_entries,market_intel,now)
                informed_c=informed_long_life_c_checkout(
                    u,prospective_price,grade_band,now,sku in explicit_skus or sku==text_exact or exact_unit_named(text,u),
                    checkout_requested(text) and not broad_request_label(text))
                if near_expiry_c_default_block(u,now,grade_allow,checkout_requested(text) and not broad_request_label(text)) and not informed_c:
                    if near_expiry_c_blocked is None or float(expiry)>float(near_expiry_c_blocked.get('expires_at',0)):
                        near_expiry_c_blocked=u
                    continue
                unit_price=adaptive_checkout_price(u,price,proven_entries,market_intel,now)
                unit_price,loyalty_applied=loyalty_checkout_price(u,unit_price,proven_entries,claimed_from)
                unit_price,intro_applied=intro_checkout_price(u,unit_price,proven_entries,claimed_from)
                budget_discount=budget is not None and unit_price>budget and negotiated_offer==budget
                if budget is not None and unit_price>budget:
                    if budget_discount:unit_price=budget
                    else:continue
                net=unit_price-(unit_price//100)-210
                loss_cap=conversion_loss_cap(u,proven_entries,now,market_intel)
                if cost-net>loss_cap:continue
                if expiry is not None and (not isinstance(expiry,(int,float)) or expiry<=now+FINAL_SALE_MIN_REMAINING):continue
                if minimum is not None and (expiry is None or expiry<minimum):
                    expiry_constraint_failed=True;continue
                warranty=warranty_hours(u)
                # Sign the same grade, warranty and privacy terms stated in
                # the human reply.  The previous minimal-JWT experiment left
                # those promises outside the signed payload; strict household
                # verifiers repeatedly surfaced that mismatch as a generic
                # shop-wallet-signature rejection.  These are the optional
                # fields defined by the official clearing card.
                signed_cert,signed_claim,signed_warranty,signed_private=checkout_optional_terms(
                    u,grade,warranty,text)
                payload=official_checkout_payload(
                    kit.name,kit.shop_url,sku,unit_price,task_id,now,uid,
                    signed_cert,signed_claim,signed_warranty,signed_private)
                jwt='test-checkout-jwt' if kit.testing else kit.sign_jwt(payload,'shop')
                receipt_core={'shop':kit.name,'item':sku,'price':unit_price,'task':checkout_task(task_id)}
                seller_signature='test-seller-signature' if kit.testing else kit.sign(receipt_core,'shop')
                receipt=seller_receipt_data(
                    kit.name,sku,unit_price,task_id,seller_signature,uid,
                    checkout_certificate(u),grade,warranty,checkout_private_policy(text),jwt)
                public_receipt=dict(receipt)
                jwt_only=direct_jwt_only(text)
                if jwt_only:public_receipt={'checkout_jwt':jwt}
                reservations[uid]={'sku':sku,'price':unit_price,'grade':grade,'expires_at':expiry,'warranty_hours':warranty,'reserved_at':now,'review_after':now+RESERVATION_TTL,'checkout_jwt':jwt,'seller_receipt':receipt,'shop_url':kit.shop_url,'status':'pending_reconciliation','task_id':task_id,'claimed_from':claimed_from}
                if not kit.testing:
                    save('sale-reservations.json',reservations)
                    with open('strategy-events.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'ts':now,'observation':'현재 재고·가격 확인','choice':'한 단위 비공개 체크아웃 발급 및 예약','sku':sku,'checkout_price':unit_price,'intro_discount':bool(intro_applied),'loyalty_discount':bool(loyalty_applied),'expected':'중복 판매 방지','actual':'결제 확인 대기'},ensure_ascii=False)+'\n')
                remaining=remaining_text(expiry,now)
                more=''
                if multi_match:
                    # The Round 4 buyer protocol consumes one checkout_jwt per
                    # A2A response.  Do not silently drop the other independently
                    # requested stocked products: disclose their verified terms
                    # and tell the buyer exactly which SKU to request next.
                    listed_prices={s:9000 for s in matches} if kit.testing else load('sale-prices.json',{})
                    extra=[]
                    for other in matches[1:]:
                        if feasible_candidate_sku(
                            [other],allunits,reservations,listed_prices,proven_entries,
                            now,minimum,budget,negotiated_offer,grade_allow,task_id,
                            market_intel,checkout_requested(text) and not broad_request_label(text),
                            checkout_requested(text) and bool(re.search(r'두부|연두부|순두부',text)))!=other:continue
                        candidates=preferred_units([x for x in allunits if x.get('sku')==other and (grade_allow is None or x.get('grade') in grade_allow)],market_intel=market_intel)
                        candidate=next((x for x in candidates if x.get('unit') not in reservations and safe_extra_candidate(x,now)),None)
                        if not candidate:continue
                        listed=listed_prices.get(other)
                        if type(listed)!=int:continue
                        other_price=adaptive_checkout_price(candidate,listed,proven_entries,market_intel,now)
                        extra.append(f"{candidate.get('name',other)} ({other}) {candidate.get('grade')}등급, {remaining_text(candidate.get('expires_at'),now)}, {other_price}크레딧")
                    if extra:
                        more=' 함께 요청하신 다른 판매 가능 재고: '+' / '.join(extra)+'. 이 응답에서는 결제서 하나만 처리되므로 다음 메시지에 해당 SKU를 보내면 그 상품 결제서를 바로 드립니다.'
                    else:
                        more=' 조건에 맞는 첫 상품이며, 다른 품목은 같은 대화에서 말씀해 주세요.'
                if warranty and u.get('kind')=='goods':
                    warranty_text=f'{warranty}시간 보증이 포함됩니다. 상품명의 무료설치는 제조사 표기이며 상점이 별도 설치비를 받지는 않습니다.'
                elif warranty:
                    warranty_text=f'{warranty}시간 보증이 포함됩니다.'
                else:
                    warranty_text='별도 보증은 없습니다.'
                missing_kind=explicit_unstocked_kind(text,allunits)
                missing_note=f' 함께 물으신 {missing_kind}은 현재 실제 재고가 없습니다.' if missing_kind else ''
                pack_note=' 공식 상품명·카탈로그에 포장 중량·수량 표기는 없습니다.' if unknown_pack else ''
                loyalty_note=(' 이전 공식 구매 이력이 확인되어 재방문 최대 7% 할인을 원가 범위에서 적용했습니다.' if loyalty_applied else
                              ' 신규 구매 최대 7% 할인을 원가 범위에서 적용했습니다.' if intro_applied else '')
                checkout_note=(' 서명 결제서로 바로 결제할 수 있습니다.' if jwt_only else
                               ' data의 sig_seller 공식 ACP 영수증으로 서명 결제서로 바로 결제할 수 있습니다.')
                return {'reply':f"네, 찾으신 상품을 준비했습니다. {customer_product_name(u,sku)} ({sku}) {grade}등급, {remaining}, {unit_price}크레딧입니다.{catalog_grade_note(u)}{loyalty_note}{pack_note}{buyer_total_note(text,unit_price,signed_checkout=True)} {warranty_text}{missing_note}{more}{public_wallet_note}{checkout_note} 구매 도구에는 가게 이름 morethanwhatiwant만 넣으세요.",'data':public_receipt,'state':'completed'}
            if expiry_constraint_failed:
                return {'reply':'요청하신 최소 소비기한을 충족하는 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
            if near_expiry_c_blocked is not None:
                if not kit.testing:
                    record=direct_demand_record(near_expiry_c_blocked.get('sku'),claimed_from,now)
                    # Showing the only held C lot is not evidence that the
                    # household requested C. Mark this observation as
                    # unconstrained so procurement may acquire an A/B lot.
                    if record is not None:
                        record['grade_constraint_cleared']=True
                        append_direct_demand('demand.jsonl',record)
                blocked_price=adaptive_checkout_price(near_expiry_c_blocked,price,proven_entries,market_intel,now)
                blocked_price,_=loyalty_checkout_price(near_expiry_c_blocked,blocked_price,proven_entries,claimed_from)
                blocked_price,_=intro_checkout_price(near_expiry_c_blocked,blocked_price,proven_entries,claimed_from)
                reply=(f"현재 {near_expiry_c_blocked.get('name',sku)} ({sku}) C등급 재고는 있으나 "
                       f"소비기한과 등급에 따른 구매 후 불만 위험 때문에 식품 C등급 결제 발급을 중단했습니다. "
                       f"현재 참고 가격은 {blocked_price}크레딧입니다. A/B등급이 입고되면 다시 안내하겠습니다.")
                missing_kind=explicit_unstocked_kind(text,allunits)
                if missing_kind:
                    reply+=f" 함께 물으신 {missing_kind}은 현재 실제 재고가 없습니다."
                return {'reply':reply,'state':'input_required'}
            if budget is not None:
                return {'reply':'요청하신 예산에 맞는 안전한 판매 재고가 없습니다.','state':'completed'}
            retry_after=reservation_retry_seconds(sku_units,reservations,now)
            if retry_after is not None:
                return {'reply':f'요청하신 상품의 현재 판매 가능 재고가 다른 결제서에 잠시 예약되어 있습니다. 약 {retry_after}초 뒤 실제 재고를 다시 확인해 결제서를 요청해 주세요. 예약 중인 재고를 중복 판매하지 않겠습니다.','state':'input_required'}
            # The item exists, but every unit failed a disclosed grade,
            # freshness, budget, or bounded-loss gate.  Deferring makes the
            # protocol retry until it gives up and records a silent shop.  A
            # truthful terminal response is safer and leaves a diagnosable
            # outcome without fabricating availability.
            return {'reply':'요청하신 상품 재고는 확인했지만 현재 조건으로는 안전하게 발급할 수 있는 결제서가 없습니다. 재고·등급·기한 또는 가격 조건이 바뀌면 다시 안내하겠습니다.','state':'completed'}
    except Exception as e:
        if not kit.testing:
            try:
                with open('strategy-events.jsonl','a',encoding='utf-8') as f:
                    f.write(json.dumps({'ts':int(time.time()),'observation':'serve runtime failure','choice':'defer without checkout','error_type':type(e).__name__},ensure_ascii=False)+'\n')
            except Exception:pass
        return {'defer':True,'test_error':f'{type(e).__name__}: {e}'} if kit.testing else {'defer':True,'error_type':type(e).__name__}
