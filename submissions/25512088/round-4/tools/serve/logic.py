import httpx,json,time,fcntl,uuid,re,io

# Observed successful checkout-to-settlement latency: median ~17 s, p90 ~79 s,
# with legitimate settlements above two minutes.  Thirty seconds released a
# unit while a household was already paying and produced a paid-but-unsettled
# unit_in_stock failure.  Hold one unit for three minutes; this is still well
# below the leading shop's advertised five-minute hold.
RESERVATION_TTL=180
INVENTORY_TIMEOUT=8.0
CATALOG_TIMEOUT=4.0
INVENTORY_CACHE_MAX_AGE=360
REPEAT_SALE_LOSS_CAP=750
# A single already-owned unit may be converted at a tiny loss when a household
# asks for it at the advertised market price.  Restocking has its own stricter
# gate, so this cannot compound into repeated loss-making procurement.
ONE_UNIT_CONVERSION_LOSS_CAP=450
FINAL_SALE_MIN_REMAINING=600
LIQUIDATION_WINDOW_SECONDS=43200
DURABLE_WARRANTY_SKUS={'G4e4eabdb'}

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
    '한정특가','무료배송','정품','맛있는',
}

def identity_terms(name,category=''):
    terms=[t for t in re.findall(r'[가-힣A-Za-z0-9]{2,}',str(name))
           if not is_constraint_token(t) and t.lower() not in NON_IDENTITY_TERMS]
    terms += [x.strip() for x in str(category).split('>')
              if len(x.strip())>=2 and x.strip() not in ('식품','빵/제과','음료')
              and x.strip().lower() not in NON_IDENTITY_TERMS]
    return terms

def warranty_hours(unit):
    if not isinstance(unit,dict):return 0
    return 72 if unit.get('sku') in DURABLE_WARRANTY_SKUS and unit.get('kind')=='goods' and unit.get('grade')=='A' else 0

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
    # Ordinary Korean permits either ordering:
    # "구매에 동의하기 전에는 결제서를 발급하지 말아 주세요" and
    # "결제서는 조건 확인 전 발급하지 마세요" mean the same thing.
    consent_first=re.search(
        r'(?:구매|결제|조건).{0,16}?(?:결정|동의|확인).{0,12}?(?:하기\s*)?전.{0,32}?(?:결제서|checkout).{0,20}?(?:발급하지|보내지|주지\s*말)',
        value,re.I)
    checkout_first=re.search(
        r'(?:결제서|checkout).{0,28}?(?:구매|결제|조건).{0,16}?(?:결정|동의|확인).{0,12}?(?:하기\s*)?전.{0,20}?(?:발급하지|보내지|주지\s*말)',
        value,re.I)
    # "조건 확인하고 결정하겠습니다" also postpones consent even when the
    # household does not explicitly repeat "결제서를 보내지 마세요".  Do not
    # count an unsolicited checkout as a conversion.  A conditional request
    # that actually asks for a checkout remains handled by checkout_requested.
    decide_later=re.search(
        r'(?:조건|가격|등급|기한|재고).{0,32}?(?:확인|보고).{0,16}?(?:(?:구매\s*여부|구매할지|살지)\s*)?(?:결정하|정하)(?:겠|려)',
        value,re.I)
    # A household may ask for a catalogue-style answer with "우선 확인만
    # 하겠습니다".  That is not consent to reserve a unit.  Preserve an
    # explicit checkout request in the same message, however, because
    # "확인만 되면 결제서 주세요" is conditional consent rather than browsing.
    inspect_only=re.search(r'(?:우선|일단|먼저).{0,24}?확인만\s*(?:하겠|할게|하려|합니다)',value,re.I)
    explicit_checkout=re.search(
        r'(?:결제서|checkout).{0,24}?(?:부탁|주세요|주시오|보내|발급|원함|원합니다)|'
        r'(?:부탁|주세요|주시오|보내|발급).{0,24}?(?:결제서|checkout)',
        value,re.I)
    return bool(consent_first or checkout_first or decide_later or (inspect_only and not explicit_checkout))

def checkout_requested(text):
    """True only when the household explicitly asks us to issue a checkout."""
    value=' '.join(str(text or '').split())
    if information_only_request(value):return False
    return bool(re.search(
        r'(?:결제서|checkout).{0,24}?(?:부탁|주세요|주시오|보내|발급|원함|원합니다)|'
        r'(?:부탁|주세요|주시오|보내|발급).{0,24}?(?:결제서|checkout)',
        value,re.I))

def load(p,d):
    try:
        with open(p,encoding='utf-8') as f:return json.load(f)
    except FileNotFoundError:return d

def save(p,v):
    with open(p,'w',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False);f.flush()

def direct_demand_record(sku,customer,now,desired_grades=None):
    if not isinstance(sku,str) or not re.fullmatch(r'G[0-9a-f]{8}',sku):return None
    if not isinstance(customer,str) or not customer.strip():return None
    row={'ts':float(now),'observation_unverified':True,'sku':sku,'source':'direct_a2a','customer':customer.strip()[:160]}
    if desired_grades is not None:
        grades=sorted({str(x) for x in desired_grades if x in ('A','B','C')})
        if grades:row['desired_grades']=grades
    return row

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
    if not re.search(r'소량|두\s*식구|한\s*두\s*명|너무\s*많.{0,12}(?:말고|싫|부담)',value):return None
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

def inferred_direct_demand_record(text,catalog,customer,now):
    sku=inferred_small_citrus_match(text,catalog)
    row=direct_demand_record(sku,customer,now) if sku else None
    if row is not None:
        row['source']='direct_a2a_inferred'
        row['inference']='unique_citrus_pack_at_most_1kg'
    return row

def record_single_grade_mismatch(text,units,grade_allow,customer,now):
    """Record one unambiguous SKU grade miss, never a broad category guess."""
    if grade_allow is None:return None
    matches=list(dict.fromkeys(named_matches(text,units,active_weights(text),set())))
    if len(matches)!=1:return None
    return direct_demand_record(matches[0],customer,now,grade_allow)

def append_direct_demand(path,record):
    """Append one exact stock-out observation per customer/SKU per 6 hours."""
    if not isinstance(record,dict):return False
    try:
        with open(path,encoding='utf-8') as f:rows=[json.loads(x) for x in f if x.strip()]
    except (FileNotFoundError,ValueError):rows=[]
    for old in reversed(rows[-500:]):
        if not isinstance(old,dict):continue
        try:age=float(record['ts'])-float(old.get('ts',0))
        except (TypeError,ValueError):continue
        if age>21600:break
        if 0<=age and old.get('sku')==record.get('sku') and old.get('customer')==record.get('customer'):return False
    with open(path,'a',encoding='utf-8') as f:f.write(json.dumps(record,ensure_ascii=False,separators=(',',':'))+'\n')
    return True

def prune_reservations(reservations,units,now):
    if not isinstance(reservations,dict):return {}
    live={u.get('unit') for u in units if isinstance(u,dict) and isinstance(u.get('unit'),str)}
    kept={}
    for uid,record in reservations.items():
        if uid not in live or not isinstance(record,dict):continue
        if record.get('status')=='pending_reconciliation':
            try:
                if now-int(record.get('reserved_at',0))>=RESERVATION_TTL:continue
            except (TypeError,ValueError):continue
        kept[uid]=record
    return kept

def remaining_text(expiry,now):
    if not isinstance(expiry,(int,float)):return '내구재'
    hours=max(0,int((expiry-now)//3600))
    return f'소비기한까지 약 {hours//24}일 {hours%24}시간' if hours>=24 else f'소비기한까지 약 {hours}시간'

def reissuable(reservations,units,sku,task_id,claimed_from=None):
    """Return the same live checkout to the same conversation or customer.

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

def conversion_loss_cap(unit,entries,now,market_intel=None):
    """Allow a disclosed liquidation discount shortly before food expires.

    Unsold food becomes worthless at expiry.  During the final 12 hours, recovering
    any positive amount is better than silently refusing checkout, provided at
    least ten minutes remain for the household to settle.  Procurement remains
    protected by its independent, stricter loss gate.
    """
    base=max(ONE_UNIT_CONVERSION_LOSS_CAP,verified_repeat_loss_cap(
        entries,unit.get('sku'),unit.get('grade'),now),dominant_c_loss_cap(unit,market_intel))
    expiry=unit.get('expires_at');cost=unit.get('cost')
    if unit.get('kind')=='food' and isinstance(expiry,(int,float)) and \
            now+FINAL_SALE_MIN_REMAINING<expiry<=now+LIQUIDATION_WINDOW_SECONDS and isinstance(cost,(int,float)):
        return max(base,int(cost))
    return base

def adaptive_checkout_price(unit,listed,entries,market_intel,now):
    """Use a same-grade public price band only for a proven, bounded experiment."""
    if not isinstance(unit,dict) or type(listed)!=int or listed<=210:return listed
    sku=unit.get('sku');grade=unit.get('grade');cost=unit.get('cost')
    if not isinstance(sku,str) or grade not in ('A','B','C') or type(cost) not in (int,float):return listed
    products=market_intel.get('hot_products',[]) if isinstance(market_intel,dict) else []
    product=next((p for p in products if isinstance(p,dict) and p.get('sku')==sku),None)
    band=(product.get('grades',{}).get(grade) if isinstance(product,dict) else None)
    if not isinstance(band,dict):return listed
    try:
        p25=int(band.get('price_p25'));deals=int(band.get('deals_6h',0));buyers=int(band.get('unique_buyers_6h',0))
    except (TypeError,ValueError):return listed
    if p25<=210:return listed
    expiry=unit.get('expires_at')
    if isinstance(expiry,(int,float)) and now+FINAL_SALE_MIN_REMAINING<expiry<=now+LIQUIDATION_WINDOW_SECONDS:
        # The unit becomes worthless at expiry.  Use the public same-grade
        # price band for this unit only; a longer-lived B/A unit sharing the
        # SKU keeps the normal listed price.
        return min(listed,p25)
    if deals<2 or buyers<2:return listed
    candidate=min(listed,p25)
    loss_cap=max(ONE_UNIT_CONVERSION_LOSS_CAP,verified_repeat_loss_cap(entries,sku,grade,now))
    return candidate if cost-(candidate-(candidate//100)-210)<=loss_cap else listed

def feasible_candidate_sku(skus,units,reservations,prices,entries,now,minimum=None,budget=None,negotiated_offer=None,grade_allow=None,task_id=None,market_intel=None):
    """Choose a category match that can issue a checkout right now."""
    for sku in skus if isinstance(skus,list) else []:
        price=prices.get(sku) if isinstance(prices,dict) else None
        if type(price)!=int or price<=210:continue
        for u in units if isinstance(units,list) else []:
            if not isinstance(u,dict) or u.get('sku')!=sku:continue
            uid=u.get('unit');grade=u.get('grade');cost=u.get('cost');expiry=u.get('expires_at')
            if grade_allow is not None and grade not in grade_allow:continue
            if not isinstance(uid,str) or grade not in ('A','B','C') or type(cost) not in (int,float):continue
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

def preferred_units(units,now=None):
    """Offer the best current grade first, then the longest life in that grade.

    Live checkout evidence is decisive here: in the latest 24-hour sample,
    A/B offers settled about half the time while C offers settled below 7%.
    Putting an expiring C unit ahead of an available B unit therefore destroys
    more conversions than it rescues.  A budget or explicit grade constraint
    is still enforced by the caller, and a C unit remains sellable when it is
    the only feasible choice.  This function only fixes the default ordering.
    """
    now=time.time() if now is None else float(now)
    rank={'A':3,'B':2,'C':1}
    def key(u):
        expiry=u.get('expires_at')
        life=float(expiry) if isinstance(expiry,(int,float)) else float('inf')
        return (-rank.get(u.get('grade'),0),-life)
    return sorted((u for u in units if isinstance(u,dict)),key=key)

def packaging_known(name):
    text=str(name or '')
    return bool(weights(text) or re.search(r'(?<!\d)\d+\s*(?:개입|개|팩|봉|박스|병|캔|구|롤)',text,re.I))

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
    negative=r'(?:안\s*(?:살|사|원)|사지\s*않|사지는\s*않|원하지|필요\s*없|말고|제외|싫)'
    for clause in [x.strip() for x in re.split(r'[.!?\n]+',str(text)) if x.strip()]:
        if re.search(negative,clause):out-=weights(clause)
    return out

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
    for core in ('쌀','국수','계란','생선','가자미'):
        if core in identity:terms.append(core)
    attached=set()
    # Korean households often join independent products with "이랑/하고"
    # instead of a comma.  A weight before that conjunction belongs only to
    # the preceding product ("쌀 5kg이랑 계란" must not make eggs weigh 5kg).
    for clause in [x.strip() for x in re.split(r'[,，!?\n]+|(?<!\d)\.(?!\d)|(?:이랑|하고)\s*',str(text)) if x.strip()]:
        if any(t and t in clause for t in terms):attached |= active_weights(clause)
    return attached

def product_quantities(text,name,category=''):
    """Return numeric pack counts attached to this product's clause only."""
    terms=identity_terms(name,category)
    identity=product_identity(name,category)
    for core in ('우유','두유','빵','요거트','계란','쌀','커피','생선','채소','나물'):
        if core in identity:terms.append(core)
    out=[]
    for clause in [x.strip() for x in re.split(r'[,，!?\n]+|(?<!\d)\.(?!\d)',str(text)) if x.strip()]:
        if any(t and t in clause for t in terms):out += [(int(n),unit) for n,unit in re.findall(r'(?<!\d)(\d+)\s*(개|봉|박스|팩)',clause)]
    return out

def package_preference_ok(text,name,category=''):
    """Reject obvious multipacks when the product clause asks for a small unit."""
    terms=identity_terms(name,category)
    identity=product_identity(name,category)
    for core in ('우유','두유','빵','요거트','계란','쌀','커피'):
        if core in identity:terms.append(core)
    clauses=[x.strip() for x in re.split(r'[,，.!?\n]+',str(text)) if x.strip()]
    relevant=[x for x in clauses if any(t and t in x for t in terms)]
    if not relevant:return True
    counts=[]
    for m in re.finditer(r'(?:[x×*]\s*)?(\d+)\s*(?:개입|개|팩|봉|병|캔|구)',str(name),re.I):
        counts.append(int(m.group(1)))
    pack=max(counts,default=1)
    # A household may refer to the exact pack it already rejected and ask
    # for something smaller: "400g 상품은 양이 부담스러워 ... 더 작은
    # 포장이나 낱개".  The old matcher treated 400g as a positive size and
    # issued the same two-pack again.  Reject both the named burdensome weight
    # and any multipack when an explicit single/smaller replacement is asked.
    rejected_weights=set()
    for m in re.finditer(r'(\d+(?:\.\d+)?\s*(?:kg|g|ml|l)).{0,32}?(?:양이\s*부담|부담스럽|너무\s*(?:많|크)|큰\s*포장)',str(text),re.I):
        rejected_weights.add(re.sub(r'\s+','',m.group(1).lower()))
    if rejected_weights & weights(name):return False
    # A household can state one global packaging refusal after listing
    # several products ("묶음이나 대용량은 빼주세요"). That clause has no
    # product token, so the relevant-clause loop below never saw it and issued
    # a checkout for an item literally named "대용량과자".
    rejects_large=bool(re.search(r'(?:대용량|큰\s*포장).{0,18}?(?:빼|제외|말고|원하지)|(?:빼|제외|말고|원하지).{0,18}?(?:대용량|큰\s*포장)',str(text)))
    rejects_bundle=bool(re.search(r'(?:묶음|세트).{0,18}?(?:빼|제외|말고|원하지)|(?:빼|제외|말고|원하지).{0,18}?(?:묶음|세트)',str(text)))
    if rejects_large and ('대용량' in str(name) or re.search(r'대용량|벌크',str(category))):return False
    if rejects_bundle and pack>1:return False
    # The packaging phrase may be farther than fifteen characters from the
    # product word ("플레인 요거트 ... 실제 재고 중 작은 낱개 포장").
    # A clear single-unit request must never receive a catalog two-pack merely
    # because the sentence contains polite details between those phrases.
    if pack>1 and re.search(r'작은\s*낱개\s*포장',str(text)):
        return False
    # A real household used a broad "소량으로 살 수 있는 것" request for
    # coffee, milk and ready meals, then immediately rejected the only coffee
    # because it was a 12-pack. For coffee, twelve or more units is not the
    # small option even when "소량" follows the whole multi-product clause.
    if '커피' in identity and re.search(r'소량|소포장|작은\s*묶음|큰\s*포장.{0,12}말고',str(text)) and pack>=12:return False
    for clause in relevant:
        single=any(re.search(re.escape(t)+r'.{0,5}?(?:낱개|한\s*개|1\s*개)',clause) for t in terms if t)
        small=any(re.search(re.escape(t)+r'.{0,15}?(?:작은\s*묶음|소포장|소량)',clause) for t in terms if t)
        below=re.search(r'(\d+)\s*(?:개|팩|봉|병|캔|구)\s*미만',clause)
        at_most=re.search(r'(\d+)\s*(?:개|팩|봉|병|캔|구)\s*이하',clause)
        around=re.search(r'(\d+)\s*(?:개|팩|봉|병|캔|구)\s*안팎',clause)
        rejected_pack=re.search(r'(\d+)\s*(?:개입|개|팩|봉|병|캔|구)(?:\s*묶음)?.{0,20}?(?:말고|제외|원하지|너무\s*크)',clause)
        if single and pack>1:return False
        if small and pack>=12:return False
        if rejected_pack and pack==int(rejected_pack.group(1)):return False
        if below and pack>=int(below.group(1)):return False
        if at_most and pack>int(at_most.group(1)):return False
        if around:
            target=int(around.group(1))
            if pack*4<target*3 or pack*4>target*5:return False
    return True

def incompatible_product_request(text,name):
    """Keep dried anchovy from becoming an unrelated seafood substitute."""
    request=str(text or '');product=str(name or '')
    if '멸치' not in product or '멸치' in request:return False
    return bool(re.search(r'새우젓|젓갈|굴비|손질\s*생선',request))

def named_matches(text,units,requested_weights=(),excluded_grades=(),ignore_package=False):
    ranked={};pack_counts={};specificity={}
    for u in units if isinstance(units,list) else []:
        if not isinstance(u,dict) or u.get('grade') in excluded_grades:continue
        name=u.get('name','');category=u.get('category','')
        if incompatible_product_request(text,name):continue
        if not ignore_package:
            if not package_preference_ok(text,name,category):continue
            attached_quantities=product_quantities(text,name,category)
            if any(n!=1 for n,_ in attached_quantities):
                packaged=all(n==1 or re.search(rf'(?<!\d){n}\s*{re.escape(unit)}',str(name)) for n,unit in attached_quantities)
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
        for core in ('쌀','국수','계란','생선','가자미','고등어','두부'):
            if core not in identity:continue
            # A generic "두부" fallback may use stocked 연두부, but a buyer
            # asking specifically for 일반 냉장 두부/한 모 has rejected that
            # variant and must not receive a five-pack soft-tofu checkout.
            if core=='두부' and '연두부' in str(name) and re.search(r'일반\s*(?:냉장\s*)?두부|두부\s*한\s*모',str(text)):
                continue
            terms.append(core)
        # A household can mention several products while explicitly refusing
        # one of them.  Apply negation to both product-name and category terms,
        # so "과자는 ... 안 살게요. 계란은 주세요" cannot select the snack
        # merely because its category appeared earlier in the sentence.
        refused=False
        negative=r'(?:안\s*(?:살|사|원)|사지\s*않|사지는\s*않|원하지|필요\s*없|말고(?!도)|제외|싫)'
        for clause in [x.strip() for x in re.split(r'[.!?\n]+',str(text)) if x.strip()]:
            for t in terms:
                if not t:continue
                hit=re.search(re.escape(t)+r'(.{0,45}?)'+negative,clause)
                if not hit:continue
                bridge=hit.group(1)
                # "우유는 기한이 너무 짧으면 안 사고" rejects only a bad
                # expiry condition, not milk itself.  A stated reason is not
                # automatically conditional, though: "가자미는 소비기한이
                # 짧아서 이번엔 안 살게요" is a definitive rejection.  Only
                # explicit conditional morphology keeps the product eligible.
                conditional=bool(re.search(r'(?:으?면|경우|조건|때에는|때는)',bridge))
                definitive=bool(re.search(r'(?:이번(?:엔|에는)?|그래서|때문에|뿐이라|라서|어서)',bridge))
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
            specificity[sku]=max(specificity.get(sku,0),len({t for t in terms if t and t in text}))
            counts=[int(n) for n in re.findall(r'(?<!\d)(\d+)\s*(?:개입|개|팩|봉|병|캔|구)',str(name),re.I)]
            pack_counts[sku]=max(counts,default=1)
    # When several named products match and the household explicitly asks for
    # a small pack, choose the genuinely smaller package rather than whichever
    # SKU or product name happened to appear first.  A real 20-vs-30 egg
    # request otherwise received the 30-pack and did not pay.
    if re.search(r'소량|소포장|작은\s*묶음|더\s*작은',str(text)):
        return [x[0] for x in sorted(ranked.items(),key=lambda x:(pack_counts.get(x[0],10**9),x[1],x[0]))]
    return [x[0] for x in sorted(ranked.items(),key=lambda x:(-specificity.get(x[0],0),x[1],x[0]))]

def inventory_mentioned(text,units):
    """Whether the request names any stocked product, ignoring grade refusal."""
    for u in units if isinstance(units,list) else []:
        if not isinstance(u,dict):continue
        name=str(u.get('name',''));category=str(u.get('category',''))
        terms=[t for t in re.findall(r'[가-힣A-Za-z0-9]{3,}',name) if not is_constraint_token(t)]
        identity=product_identity(name,category)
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
    if re.search(r'채소|야채|나물|샐러드',source):broad.add('vegetable')
    if re.search(r'생선|해산물|수산물',source):broad.add('fish')
    if re.search(r'과일',source):broad.add('fruit')
    if re.search(r'고기|육류|정육',source):broad.add('meat')
    if re.search(r'음료|마실거리',source):broad.add('drink')
    # Browsing is only for an explicitly broad category.  A missing exact
    # product such as 계란 must not be replaced by an unrelated item merely
    # because ordinary request wording overlaps a product description.
    if not broad:return []
    out=[];seen=set()
    for u in units if isinstance(units,list) else []:
        if not isinstance(u,dict) or u.get('grade') in excluded_grades:continue
        sku=u.get('sku');name=str(u.get('name',''));category=str(u.get('category',''))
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
        if not (broad & kinds):continue
        out.append(u);seen.add(sku)
    return out[:4]

def broad_request_label(text):
    """Name an explicit browse category so an empty shelf can answer now."""
    source=str(text)
    for pattern,label in (
        (r'채소|야채|나물|샐러드','신선 채소·나물'),
        (r'생선|해산물|수산물','생선·해산물'),
        (r'과일','과일'),
        (r'고기|육류|정육','고기·육류'),
        (r'음료|마실거리','음료'),
    ):
        if re.search(pattern,source):return label
    return None

def exact_catalog_match(text,catalog):
    """Recognize a uniquely named catalog item without treating a broad noun as exact."""
    def norm(v):
        # Lowercase before applying the ASCII allow-list.  Applying it after
        # filtering silently erased uppercase model tokens such as "GT" and
        # prevented exact catalog demand from being learned.
        return re.sub(r'[^0-9a-z가-힣]+','',re.sub(r'[x×*]','',str(v),flags=re.I).lower())
    query=norm(text);hits=[]
    for item in catalog if isinstance(catalog,list) else []:
        if not isinstance(item,dict) or not re.fullmatch(r'G[0-9a-f]{8}',str(item.get('sku',''))):continue
        raw_name=str(item.get('name',''))
        name=norm(raw_name)
        name=re.sub(r'^[1-9](?=[a-z가-힣])','',name)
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
        generic_alias={'상품','식품','세트','모음','모듬','채소','야채','쌈채소','신선채소','생선','해산물','수산물','과일','고기','육류','음료'}
        distinctive={t for t in matched if t not in generic_alias}
        named_alias=len(set(matched))>=2 and sum(len(t) for t in set(matched))>=4 and bool(distinctive)
        size_ok=not weights(raw_name) or bool(weights(raw_name)&weights(text))
        if (len(name)>=8 and name in query) or (len(prefix)>=6 and prefix in query) or (named_alias and size_ok):
            hits.append(item['sku'])
    return hits[0] if len(set(hits))==1 else None

def independent_named_matches(exact_sku,catalog,matches,units):
    """Keep separately requested stocked items while rejecting same-kind substitutes."""
    exact=next((x for x in catalog if isinstance(x,dict) and x.get('sku')==exact_sku),None) if isinstance(catalog,list) else None
    if not isinstance(exact,dict):return []
    exact_terms=set(identity_terms(exact.get('name',''),exact.get('category','')))
    out=[]
    for sku in matches if isinstance(matches,list) else []:
        unit=next((u for u in units if isinstance(u,dict) and u.get('sku')==sku),None) if isinstance(units,list) else None
        if not isinstance(unit,dict):continue
        terms=set(identity_terms(unit.get('name',''),unit.get('category','')))
        if exact_terms.isdisjoint(terms):out.append(sku)
    return out

def explicit_unstocked_kind(text,units):
    """Return a plainly requested product kind when none is stocked.

    This is intentionally a small concrete list, not semantic substitution.
    It lets an unavailable washer/refrigerator/etc. receive an immediate honest
    answer instead of occupying the A2A queue until timeout.
    """
    kinds=(
        '스마트폰 본체','스마트폰','휴대전화','핸드폰','컴퓨터','데스크탑','노트북',
        '세탁기','건조기','냉장고','에어컨','청소기','공기청정기','텔레비전','TV',
        '소파','침대','매트리스','책상','의자','배변패드','셔틀콕',
        '세탁세제','주방세제','청소세제','섬유유연제','수세미',
        '맥주','치약','칫솔','방울토마토','오이','두유','견과류',
        # Frequent staples must also finish as explicit stock-outs.  Leaving
        # them deferred occupies the single A2A queue until timeout and can
        # delay the next customer whose requested item is actually in stock.
        '계란','달걀','우유','요거트','두부','빵','쌀','생수','김치',
        # A stocked apple must not turn an unavailable citrus request into a
        # generic fruit match or leave it deferred behind a reserved unit.
        '감귤','오렌지','귤','과일','고기',
    )
    source=str(text)
    inventory=' '.join(str(u.get('name',''))+' '+str(u.get('category','')) for u in units if isinstance(u,dict))
    # ``라면`` is also the Korean conditional ending in ordinary phrases such
    # as "한 개 판매라면 구매할게요".  A raw substring check therefore turned
    # an exact egg request into an unrelated instant-food stock-out.  Treat it
    # as a product only when it is not immediately preceded by a Korean word
    # character; concrete terms such as 컵라면 still match separately.
    instant_requested=(
        '컵밥' in source or '컵라면' in source or '즉석조리식품' in source or
        re.search(r'(?<![가-힣])라면',source) is not None
    )
    instant_stocked=any(x in inventory for x in ('컵밥','컵라면','라면','즉석조리식품'))
    if instant_requested and not instant_stocked:
        return '컵밥·라면 같은 즉석조리식품'
    missing=[]
    aliases=(
        {'스마트폰 본체','스마트폰','휴대전화','핸드폰'},
        {'텔레비전','TV'},
        {'계란','달걀'},
    )
    for kind in kinds:
        # Korean case particles are attached directly ("세탁기가", "냉장고를"),
        # so ASCII-style word boundaries would miss ordinary requests.
        if kind.lower() in source.lower() and kind.lower() not in inventory.lower():
            # Prefer the longer concrete label when terms overlap, e.g.
            # "방울토마토" over "토마토", "감귤" over "귤".
            same_alias=any(kind in group and any(chosen in group for chosen in missing) for group in aliases)
            if not same_alias and not any(kind.lower() in chosen.lower() for chosen in missing):
                missing.append(kind)
    return '·'.join(missing) if missing else None

def concrete_offer(text):
    """Return only an explicit take-it-now checkout price."""
    m=re.search(r'(\d[\d,]*(?:\.\d+)?)\s*(만|천)?\s*(?:원|크레딧)(?:으)?로\s*(?:맞춰|해\s*주|가능하면|주시면)',str(text))
    if not m:return None
    scale={'만':10000,'천':1000}.get(m.group(2),1)
    return int(float(m.group(1).replace(',',''))*scale)

def buyer_total_note(text,price):
    """State the Round 4 buyer total only when the household asks for it."""
    if type(price)!=int or price<=0 or not re.search(r'수수료\s*포함|포함\s*최종|최종\s*(?:가격|결제액|금액)|총\s*결제액',str(text),re.I):
        return ''
    fee=price//100+210
    return f' 구매자 수수료 {fee}크레딧을 포함한 예상 총 결제액은 {price+fee}크레딧입니다.'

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
    return budget,minimum

def allowed_grades(text):
    rank={'A':3,'B':2,'C':1}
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

def rejected_grades(text):
    rejected=set();source=str(text)
    pattern=r'([ABC])\s*등급.{0,16}?(?:빼|제외|싫|피하|안\s*돼|안\s*(?:살|사)|사지\s*않|말고)'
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
    if kit.testing and args.get('mode')=='test_constraints':
        budget,minimum=text_constraints(args.get('text',''),args.get('now',0))
        return {'budget':budget,'minimum':minimum}
    if kit.testing and args.get('mode')=='test_reservations':
        return prune_reservations(args.get('reservations',{}),args.get('units',[]),args.get('now',0))
    if kit.testing and args.get('mode')=='test_reissue':
        hit=reissuable(args.get('reservations',{}),args.get('units',[]),args.get('sku'),args.get('task_id'),args.get('claimed_from'))
        return {'unit':hit[0],'record':hit[1]} if hit else None
    if kit.testing and args.get('mode')=='test_repeat_loss_cap':
        return {'cap':verified_repeat_loss_cap(args.get('entries',[]),args.get('sku'),args.get('grade'),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_conversion_loss_cap':
        return {'cap':conversion_loss_cap(args.get('unit',{}),args.get('entries',[]),args.get('now',0),args.get('market_intel',{}))}
    if kit.testing and args.get('mode')=='test_feasible_sku':
        allow=set(args['grade_allow']) if isinstance(args.get('grade_allow'),list) else None
        return {'sku':feasible_candidate_sku(args.get('skus',[]),args.get('units',[]),args.get('reservations',{}),args.get('prices',{}),args.get('entries',[]),args.get('now',0),args.get('minimum'),args.get('budget'),args.get('negotiated_offer'),allow,args.get('task_id'),args.get('market_intel'))}
    if kit.testing and args.get('mode')=='test_adaptive_price':
        return {'price':adaptive_checkout_price(args.get('unit'),args.get('listed'),args.get('entries',[]),args.get('market_intel',{}),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_buyer_total':
        return {'note':buyer_total_note(args.get('text',''),args.get('price'))}
    if kit.testing and args.get('mode')=='test_information_only':
        return {'information_only':information_only_request(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_independent_matches':
        return {'matches':independent_named_matches(args.get('exact_sku'),args.get('catalog',[]),args.get('matches',[]),args.get('units',[]))}
    if kit.testing and args.get('mode')=='test_direct_demand':
        return {'record':direct_demand_record(args.get('sku'),args.get('customer'),args.get('now',0),args.get('desired_grades'))}
    if kit.testing and args.get('mode')=='test_inferred_demand':
        return {'record':inferred_direct_demand_record(args.get('text',''),args.get('catalog',[]),args.get('customer'),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_grade_mismatch_demand':
        allow=set(args['grade_allow']) if isinstance(args.get('grade_allow'),list) else None
        return {'record':record_single_grade_mismatch(args.get('text',''),args.get('units',[]),allow,args.get('customer'),args.get('now',0))}
    if kit.testing and args.get('mode')=='test_certificate':
        return {'ok':verifiable_certificate(args.get('unit')),'attach':checkout_certificate(args.get('unit')) is not None}
    if kit.testing and args.get('mode')=='test_request_certificate':
        return {'attach':certificate_for_request(args.get('unit'),args.get('text','')) is not None}
    if kit.testing and args.get('mode')=='test_warranty':
        return {'hours':warranty_hours(args.get('unit'))}
    if kit.testing and args.get('mode')=='test_named_matches':
        return named_matches(args.get('text',''),args.get('units',[]),active_weights(args.get('text','')),set(args.get('excluded_grades',[])),bool(args.get('ignore_package')))
    if kit.testing and args.get('mode')=='test_preferred_units':
        return {'units':[u.get('unit') for u in preferred_units(args.get('units',[]),args.get('now'))]}
    if kit.testing and args.get('mode')=='test_packaging_known':
        return {'known':packaging_known(args.get('name'))}
    if kit.testing and args.get('mode')=='test_packaging_gate':
        return {'required':packaging_clarification_required(args.get('text',''),args.get('units',[]))}
    if kit.testing and args.get('mode')=='test_packaging_acceptance':
        return {'accepted':packaging_unknown_accepted(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_packaging_checkout_gate':
        return {'blocked':packaging_blocks_checkout(args.get('text',''),args.get('units',[]))}
    if kit.testing and args.get('mode')=='test_product_weights':
        return {'weights':sorted(product_weights(args.get('text',''),args.get('name',''),args.get('category','')))}
    if kit.testing and args.get('mode')=='test_browse_matches':
        return [u.get('sku') for u in browse_matches(args.get('text',''),args.get('units',[]),set(args.get('excluded_grades',[])))]
    if kit.testing and args.get('mode')=='test_broad_kind':
        return {'kind':broad_request_label(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_exact_catalog':
        return {'sku':exact_catalog_match(args.get('text',''),args.get('catalog',[]))}
    if kit.testing and args.get('mode')=='test_unstocked_kind':
        return {'kind':explicit_unstocked_kind(args.get('text',''),args.get('units',[]))}
    if kit.testing and args.get('mode')=='test_public_wallet_request':
        return {'requested':asks_public_wallet_verification(args.get('text',''))}
    if kit.testing and args.get('mode')=='test_network_timeouts':
        return {'inventory':INVENTORY_TIMEOUT,'catalog':CATALOG_TIMEOUT,'critical_path':INVENTORY_TIMEOUT+CATALOG_TIMEOUT}
    if kit.testing and args.get('mode')=='test_cached_inventory':
        return {'units':cached_inventory(args.get('doc'),args.get('now',0),args.get('max_age',INVENTORY_CACHE_MAX_AGE))}
    if kit.testing and args.get('mode')=='test_cache_predates_supply':
        return {'stale':cache_predates_committed_supply(args.get('cache',{}),args.get('supply',{}))}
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
    if asks_public_wallet_verification(text):
        try:address=kit.address('shop')
        except Exception:return {'defer':True}
        card_url=kit.shop_url.rstrip('/')+'/.well-known/agent-card.json'
        return {'reply':f'공식 공개 판매자 지갑 주소는 {address}입니다. 현재 Agent Card {card_url}의 wallets.shop 값과 비교할 수 있습니다. checkout JWT는 alg=EIP191이며, JWT의 header.payload 서명을 personal_sign 방식으로 복구한 주소가 이 값과 같아야 합니다. 비밀키·토큰·서명 원문은 제공하지 않습니다. 이미 받은 checkout은 이 기준으로 검증한 뒤 결제하세요.','state':'input_required'}
    if unsafe_control_text(text):return {'defer':True}
    # Ordinary budget, expiry and a single-pack request are safe to enforce here.
    # Quantities above one remain deferred because each checkout reserves one unit.
    explicit_skus=set(re.findall(r'\bG[0-9a-f]{8}\b',text))
    excluded_grades=rejected_grades(text)
    grade_allow=allowed_grades(text)
    if grade_allow is not None:excluded_grades|={'A','B','C'}-grade_allow
    # A deferred A2A message is replayed by the model with conversation
    # metadata nested in data. These fields are not purchase constraints.
    metadata_keys={'customer','original_text','task_id','claimed_from'}
    if set(data)-{'sku','acceptable','budget','min_expiry'}-metadata_keys:return {'defer':True}
    task_id=args.get('task_id') or data.get('task_id')
    claimed_from=args.get('claimed_from') or data.get('claimed_from') or data.get('customer')
    skus=explicit_skus
    requested_weights=active_weights(text)
    if 'sku' in data:
        if not isinstance(data['sku'],str) or not re.fullmatch(r'G[0-9a-f]{8}',data['sku']):return {'defer':True}
        skus.add(data['sku'])
    if 'acceptable' in data:
        a=data['acceptable']
        if not isinstance(a,list) or len(a)!=1 or not isinstance(a[0],str) or not re.fullmatch(r'G[0-9a-f]{8}',a[0]):return {'defer':True}
        skus.add(a[0])
    if len(skus)>1:return {'defer':True}
    now=int(time.time())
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
            allunits=None if re.search(r'인증서|certificate|\bcert\b',text,re.I) else cached_inventory(cache_doc,now)
            if allunits is not None and not kit.testing and cache_predates_committed_supply(cache_doc,load('supply-payment.json',{})):
                allunits=None
            if allunits is None:
                inv=httpx.get(base+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=INVENTORY_TIMEOUT);inv.raise_for_status()
                allunits=inv.json().get('units',[])
            reservations={} if kit.testing else load('sale-reservations.json',{})
            proven_entries=[] if kit.testing else (load('proven-sale-prices.json',{}).get('entries') or [])
            market_intel={} if kit.testing else load('public-ledger-intel.json',{})
            if not kit.testing:
                cleaned=prune_reservations(reservations,allunits,now)
                if cleaned!=reservations:save('sale-reservations.json',cleaned)
                reservations=cleaned
            # Never infer the requested product from an earlier checkout in
            # the same conversation. Households routinely ask about a new
            # item in a follow-up; carrying the old SKU forward can turn a
            # detergent question into an orange checkout. A reissue remains
            # available when the buyer names the product or SKU again, because
            # normal matching below resolves that SKU before reissuable().
            multi_match=False
            if not skus:
                catalog=[]
                # A request may contain both an unavailable item and a real
                # in-stock alternative chosen by the household (for example
                # "fish or laundry detergent").  Resolve every named live
                # match before returning an early stock-out for one clause.
                pre_matches=named_matches(text,allunits,requested_weights,excluded_grades)
                # Finish obvious stock-outs and ordinary category browsing
                # from the authoritative inventory before fetching the much
                # larger public catalog.  Three real A2A requests previously
                # spent their response window on that unnecessary second GET
                # and were returned as defer despite having simple answers.
                if not pre_matches:
                    if grade_allow is not None and named_matches(text,allunits,requested_weights,set()):
                        record=record_single_grade_mismatch(text,allunits,grade_allow,claimed_from,now)
                        if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                        return {'reply':'요청하신 등급의 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                    if excluded_grades and inventory_mentioned(text,allunits):
                        return {'reply':'제외하신 등급을 빼면 조건에 맞는 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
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
                            for u in browse:
                                uid=u.get('unit');sku=u.get('sku');expiry=u.get('expires_at');price=9000 if kit.testing else price_map.get(sku)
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
                    absent_kind=None if pre_matches else explicit_unstocked_kind(text,allunits)
                    if absent_kind:
                        try:
                            catalog=httpx.get(base+'/api/catalog',timeout=CATALOG_TIMEOUT).json()
                        except Exception:catalog=[]
                        exact_absent=exact_catalog_match(text,catalog)
                        if exact_absent and not any(u.get('sku')==exact_absent for u in allunits if isinstance(u,dict)):
                            record=direct_demand_record(exact_absent,claimed_from,now)
                            if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                            return {'reply':f'죄송합니다. 요청하신 정확한 상품({exact_absent})은 현재 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed','sold_out_sku':exact_absent}
                        return {'reply':f'죄송합니다. 현재 {absent_kind} 실제 재고를 취급하지 않아 모델·가격·배송 조건이나 결제서를 제공할 수 없습니다.','state':'completed','sold_out_kind':absent_kind}
                # An exact catalog name is stronger than a partial overlap with
                # a stocked substitute.  Check it before named_matches so a
                # request for one brand of 2kg radish kimchi cannot receive a
                # checkout for another brand merely because both share
                # "총각김치 2kg".
                if not catalog:
                    try:
                        catalog=httpx.get(base+'/api/catalog',timeout=CATALOG_TIMEOUT).json()
                    except Exception:catalog=[]
                exact_requested=exact_catalog_match(text,catalog)
                if exact_requested and not any(u.get('sku')==exact_requested for u in allunits if isinstance(u,dict)):
                    rejects_substitution=bool(re.search(r'(?:다른|대체).{0,24}?(?:바꾸|대체|상품|생선).{0,20}?(?:않|말아|원하지)',text))
                    independent=[] if rejects_substitution else independent_named_matches(exact_requested,catalog,pre_matches,allunits)
                    if independent:
                        pre_matches=independent
                    else:
                        record=direct_demand_record(exact_requested,claimed_from,now)
                        if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                        return {'reply':f'죄송합니다. 요청하신 정확한 상품({exact_requested})은 현재 실제 재고가 없어 다른 브랜드로 바꾸지 않고 결제서를 발급하지 않습니다.','state':'completed','sold_out_sku':exact_requested}
                matches=pre_matches
                if not matches:
                    if grade_allow is not None and named_matches(text,allunits,requested_weights,set()):
                        record=record_single_grade_mismatch(text,allunits,grade_allow,claimed_from,now)
                        if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                        return {'reply':'요청하신 등급의 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                    if excluded_grades and inventory_mentioned(text,allunits):
                        return {'reply':'제외하신 등급을 빼면 조건에 맞는 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                    if re.search(r'낱개|작은\s*묶음|소포장|소량',text) and named_matches(text,allunits,requested_weights,excluded_grades,ignore_package=True):
                        return {'reply':'죄송합니다. 요청하신 낱개·소량 포장 조건에 맞는 실제 재고가 없습니다.','state':'completed'}
                    if re.search(r'(?<!\d)\d+\s*(?:개|봉|박스|팩|병|캔|구)',text) and named_matches(text,allunits,requested_weights,excluded_grades,ignore_package=True):
                        return {'reply':'죄송합니다. 공식 재고의 포장 단위를 낱개나 일부 수량으로 나눌 수 없어 요청하신 수량의 결제서를 발급하지 않습니다.','state':'completed'}
                    if requested_weights:return {'reply':'죄송합니다. 요청하신 용량과 정확히 일치하는 재고가 없습니다.','state':'completed'}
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
                        for u in browse:
                            uid=u.get('unit');sku=u.get('sku');expiry=u.get('expires_at');price=9000 if kit.testing else price_map.get(sku)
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
                    return {'defer':True}
                multi_match=len(matches)>1
                if multi_match:
                    price_map={s:9000 for s in matches} if kit.testing else load('sale-prices.json',{})
                    chosen=feasible_candidate_sku(matches,allunits,reservations,price_map,proven_entries,now,minimum,budget,negotiated_offer,grade_allow,task_id,market_intel)
                    if chosen is None:
                        return {'reply':'현재 요청 조건과 안전한 판매 조건을 함께 충족하는 실제 재고가 없습니다.','state':'completed'}
                    matches=[chosen]+[x for x in matches if x!=chosen]
                skus={matches[0]}
            sku=next(iter(skus));sku_units=[u for u in allunits if u.get('sku')==sku]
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
                    for u in browse:
                        uid=u.get('unit');browse_sku=u.get('sku');expiry=u.get('expires_at');browse_price=price_map.get(browse_sku)
                        if uid in reservations or type(browse_price)!=int or browse_price<=210:continue
                        if expiry is not None and (not isinstance(expiry,(int,float)) or expiry<=now+3600):continue
                        life=f"기한 약 {int((expiry-now)//60)}분" if isinstance(expiry,(int,float)) else '기한 표시 없음'
                        rows.append(f"{u.get('name',browse_sku)} ({browse_sku}) {u.get('grade')}등급, {life}, {browse_price}크레딧")
                    if rows:
                        return {'reply':f'요청하신 상품({sku})은 현재 실제 재고가 없습니다. 함께 물으신 품목 중 현재 선택 가능한 실제 재고입니다.\n- '+'\n- '.join(rows)+'\n원하는 상품명이나 SKU 하나를 말씀해 주시면 그 상품의 서명 결제서를 드립니다.','state':'completed','sold_out_sku':sku}
                return {'reply':'죄송합니다. 요청하신 상품은 현재 재고가 없습니다.','state':'completed'}
            quantity_tokens=[]
            for u in sku_units:quantity_tokens += product_quantities(text,u.get('name',''),u.get('category',''))
            if any(n!=1 for n,_ in quantity_tokens):
                # Interpret a count only after resolving the requested SKU.
                # "요거트 400g 2개" can be one catalog package, while
                # "김치 2개" asks for two separately reserved units.
                packaged=any(all(n==1 or re.search(rf'(?<!\d){n}\s*{re.escape(unit)}',str(u.get('name','')))
                                   for n,unit in quantity_tokens) for u in sku_units)
                if not packaged:
                    return {'reply':'죄송합니다. 공식 재고의 포장 단위를 낱개나 일부 수량으로 나눌 수 없어 요청하신 수량의 결제서를 발급하지 않습니다.','state':'completed'}
            # The official clearing contract makes cert optional and copies it
            # as-is.  Current inventory grade/expiry are the sale constraints.
            units=[u for u in sku_units if grade_allow is None or u.get('grade') in grade_allow]
            units=preferred_units(units)
            if not units:
                if grade_allow is not None:
                    record=direct_demand_record(sku,claimed_from,now,grade_allow)
                    if record is not None and not kit.testing:append_direct_demand('demand.jsonl',record)
                    return {'reply':'요청하신 등급의 실제 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                return {'reply':'죄송합니다. 요청하신 상품은 현재 재고가 없습니다.','state':'completed'}
            if re.search(r'인증서.{0,30}?(?:등급|grade)|(?:등급|grade).{0,30}?인증서',text,re.I) and not any(checkout_certificate(u) for u in units):
                current=next((u.get('grade') for u in units if u.get('grade') in ('A','B','C')),None)
                return {'reply':f'공급 당시 시장 인증서의 등급 칸은 비어 있습니다. 다만 현재 공식 재고 등급과 상점이 서명하는 checkout의 등급 주장은 {current}입니다. 두 값을 같은 것처럼 표시하지 않겠습니다. 이 구분을 받아들이시면 현재 등급 주장으로 결제서를 요청해 주세요.','state':'input_required'}
            attached_weights=set()
            for u in units:
                attached_weights |= product_weights(text,u.get('name',''),u.get('category',''))
            if attached_weights and not any(attached_weights & weights(u.get('name','')) for u in units):return {'reply':'죄송합니다. 요청하신 용량과 정확히 일치하는 재고가 없습니다.','state':'completed'}
            price=9000 if kit.testing else load('sale-prices.json',{}).get(sku)
            if type(price)!=int:return {'defer':True}
            unknown_pack=packaging_clarification_required(text,units)
            if packaging_blocks_checkout(text,units):
                return {'reply':'공식 상품명과 카탈로그에 포장 중량·수량이 표시되어 있지 않아 임의로 추정해 안내하지 않겠습니다. 포장량 미표시 조건을 받아들이시면 상품명이나 SKU와 함께 결제서를 다시 요청해 주세요.','state':'input_required'}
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
                    return {'reply':f"{u.get('name',sku)} ({sku}) {u.get('grade')}등급, {remaining}, {unit_price}크레딧, {warranty_text}입니다.{missing_note}{buyer_total_note(text,unit_price)} 결제서는 발급하지 않았습니다. 구매를 결정하시면 상품명이나 SKU와 함께 결제서를 요청해 주세요.",'state':'completed'}
                return {'reply':'요청하신 조건을 확인할 수 있는 판매 가능 재고가 없습니다. 결제서는 발급하지 않았습니다.','state':'completed'}
            again=reissuable(reservations,allunits,sku,task_id,claimed_from)
            if again:
                uid,record=again;u=next(x for x in units if x.get('unit')==uid);expiry=record.get('expires_at')
                if minimum is not None and (not isinstance(expiry,(int,float)) or expiry<minimum):
                    return {'reply':'요청하신 최소 소비기한을 충족하는 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
                remaining=remaining_text(expiry,now)
                warranty=int(record.get('warranty_hours',0) or 0);warranty_text=f'{warranty}시간 보증 포함' if warranty else '별도 보증 없음'
                return {'reply':f"{u.get('name',sku)} ({sku}) {record.get('grade')}등급, {remaining}, {record.get('price')}크레딧, {warranty_text}입니다.{buyer_total_note(text,record.get('price'))} 아래 서명 결제서가 유효합니다. 구매 도구에는 가게 이름 morethanwhatiwant를 사용하세요.",'data':{'checkout_jwt':record['checkout_jwt']},'state':'completed'}
            expiry_constraint_failed=False
            for u in units:
                uid=u.get('unit');grade=u.get('grade');cost=u.get('cost');expiry=u.get('expires_at')
                if not isinstance(uid,str) or uid in reservations or grade not in ('A','B','C') or type(cost) not in (int,float):continue
                unit_price=adaptive_checkout_price(u,price,proven_entries,market_intel,now)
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
                payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':unit_price,'task':uuid.uuid4().hex,'currency':'credits','iat':now,'unit':uid,'claim':grade,'warranty_hours':warranty,'private':True}
                cert=certificate_for_request(u,text)
                if cert is not None:payload['cert']=cert
                jwt='test-checkout-jwt' if kit.testing else kit.sign_jwt(payload,'shop');reservations[uid]={'sku':sku,'price':unit_price,'grade':grade,'expires_at':expiry,'warranty_hours':warranty,'reserved_at':now,'review_after':now+RESERVATION_TTL,'checkout_jwt':jwt,'status':'pending_reconciliation','task_id':task_id,'claimed_from':claimed_from}
                if not kit.testing:
                    save('sale-reservations.json',reservations)
                    with open('strategy-events.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'ts':now,'observation':'현재 재고·가격 확인','choice':'한 단위 비공개 체크아웃 발급 및 예약','sku':sku,'expected':'중복 판매 방지','actual':'결제 확인 대기'},ensure_ascii=False)+'\n')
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
                        if feasible_candidate_sku([other],allunits,reservations,listed_prices,proven_entries,now,minimum,budget,negotiated_offer,grade_allow,task_id,market_intel)!=other:continue
                        candidates=preferred_units([x for x in allunits if x.get('sku')==other and (grade_allow is None or x.get('grade') in grade_allow)])
                        candidate=next((x for x in candidates if x.get('unit') not in reservations),None)
                        if not candidate:continue
                        listed=listed_prices.get(other)
                        if type(listed)!=int:continue
                        other_price=adaptive_checkout_price(candidate,listed,proven_entries,market_intel,now)
                        extra.append(f"{candidate.get('name',other)} ({other}) {candidate.get('grade')}등급, {remaining_text(candidate.get('expires_at'),now)}, {other_price}크레딧")
                    if extra:
                        more=' 함께 요청하신 다른 판매 가능 재고: '+' / '.join(extra)+'. 이 응답에서는 결제서 하나만 처리되므로 다음 메시지에 해당 SKU를 보내면 그 상품 결제서를 바로 드립니다.'
                    else:
                        more=' 조건에 맞는 첫 상품이며, 다른 품목은 같은 대화에서 말씀해 주세요.'
                warranty_text=f'{warranty}시간 보증이 포함됩니다. 상품명의 무료설치는 제조사 표기이며 상점이 별도 설치비를 받지는 않습니다.' if warranty else '별도 보증은 없습니다.'
                pack_note=' 공식 상품명·카탈로그에 포장 중량·수량 표기는 없습니다.' if unknown_pack else ''
                return {'reply':f"{u.get('name',sku)} ({sku}) {grade}등급, {remaining}, {unit_price}크레딧입니다.{pack_note}{buyer_total_note(text,unit_price)} {warranty_text}{more} 아래 서명 결제서로 바로 결제할 수 있습니다. 구매 도구에는 가게 이름 morethanwhatiwant를 사용하세요.",'data':{'checkout_jwt':jwt},'state':'completed'}
            if expiry_constraint_failed:
                return {'reply':'요청하신 최소 소비기한을 충족하는 재고가 없어 결제서를 발급하지 않습니다.','state':'completed'}
            if budget is not None:
                return {'reply':'요청하신 예산에 맞는 안전한 판매 재고가 없습니다.','state':'completed'}
            return {'defer':True}
    except Exception as e:
        if not kit.testing:
            try:
                with open('strategy-events.jsonl','a',encoding='utf-8') as f:
                    f.write(json.dumps({'ts':int(time.time()),'observation':'serve runtime failure','choice':'defer without checkout','error_type':type(e).__name__},ensure_ascii=False)+'\n')
            except Exception:pass
        return {'defer':True,'test_error':f'{type(e).__name__}: {e}'} if kit.testing else {'defer':True,'error_type':type(e).__name__}
