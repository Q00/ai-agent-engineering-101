import json,re,runpy,time
from pathlib import Path
import httpx

CORE=runpy.run_path('tools/shop_query_guard_core/logic.py')
declined=CORE['declined']
NO_CHECKOUT=CORE['NO_CHECKOUT']
guard_food=CORE['guard_food']
active=CORE['active']
selection=CORE['selection']
no_replacement=CORE['no_replacement']
CODE=CORE['CODE']
requested_food=CORE['requested_food']
food_matches=CORE['food_matches']


def payment_replacement_attested(offer,holds,task,started,now):
    hold=holds.get(offer.get('unit'))
    if not isinstance(hold,dict) or not isinstance(task,str) or not task:
        return False
    at=hold.get('reissued_at')
    origin=hold.get('reissued_from')
    return (hold.get('task')==task and type(at) is int and started<=at<=now+1
            and hold.get('until',0)>now and isinstance(origin,str)
            and bool(re.fullmatch(r'[a-f0-9]{64}',origin)) and origin!=offer.get('digest'))



def attested_mixed_retry(offers,stock,scope,intent,task,started,now):
    target=scope['retry_target_95']
    local=Path('state')
    try:
        holds=json.loads((local/'checkout-reservations.json').read_bytes())
        if not isinstance(holds,dict):
            return []
        recovery=runpy.run_path('tools/shop_signature_recovery/logic.py')
        prior,_=recovery['previous_records'](local,task,scope['allowed'][target],now)
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return []
    if not prior:
        return []
    selected=[]
    other=[]
    for offer in offers:
        row=stock.get(offer.get('unit'),{})
        if intent['turn_item_matches'](row,target):
            if (offer.get('sku')==prior['item'] and offer.get('grade')==prior['grade']
                    and offer.get('price')==prior['price'] and payment_replacement_attested(offer,holds,task,started,now)
                    and holds[offer['unit']]['reissued_from']==prior['digest']):
                selected.append(offer)
        else:
            other.append(offer)
    return selected[:1]+other if selected else []


def run(args,kit):
    check=runpy.run_path('tools/shop_p1_quote_checks/logic.py')
    if args.get('op')=='p1_clearance_fixture' and kit.testing:return check['clearance_fixture']()
    op=args.get('op');text=str(args.get('text') or '')[:1500]
    if op not in ('scope','guard'):return {'error':'unsupported checkout guard operation'}
    intent=runpy.run_path('tools/shop_checkout_intent_filter/logic.py')
    server_turn = getattr(kit, "checkout_turn", None)
    native_final = op == 'guard' and server_turn is not None and args.get("task") == server_turn.task
    current_scope = None if native_final else intent.get('turn_checkout_scope',lambda _:None)(text)
    current_scope=explicit_form_scope_95(text,intent,current_scope)
    membership=intent.get('checkout_field_membership_95',lambda _:())(text) if not current_scope else ()
    referent=bool(current_scope and current_scope.get('prior_rice_refs'))
    if referent and op=='guard':
        current_scope=intent['bound_rice_reference'](current_scope,text,args.get('task'),Path('state'),int(time.time()))
    if current_scope and current_scope.get('terms_text') and not current_scope['hold']:
        text=current_scope['terms_text']
    last=intent['last_purchase_77'](text)
    now=int(time.time())
    text=intent.get('contract_context',lambda t,*_:t)(text,args.get('task'),Path('state'),now)
    contracts=intent.get('checkout_contract',lambda _:())(text)
    boundary=intent.get('order_boundary',lambda _:None)(text)
    if not native_final and (intent.get('verification_first',lambda _:False)(text)
            or intent.get('deferred_status_query',lambda _:None)(text) is not None):
        return {'named_skus':[],'scope_skus':[],'groups':{}} if op=='scope' else {'allow':[],'scope_skus':[]}
    payment_replacement=bool(current_scope and current_scope.get('payment_replacement'))
    mixed_retry=bool(current_scope and current_scope.get('retry_target_95'))
    if (payment_replacement or mixed_retry) and op=='scope':
        return {'named_skus':[],'scope_skus':[],'groups':{}}
    paired=intent['selected_pair_79'](text)
    if not native_final and ((last and last['closed']) or intent.get('confirmation_only',lambda _:False)(text) or (boundary and boundary[0]=='refund')
            or (not paired and declined(text)) or op=='guard' and NO_CHECKOUT.search(text)):
        return {'named_skus':[],'scope_skus':[],'groups':{}} if op=='scope' else {'allow':[],'scope_skus':[]}
    matcher=runpy.run_path('tools/shop_match/logic.py')
    with httpx.Client(base_url=kit.market,timeout=4,trust_env=False,follow_redirects=False) as c:
        def get(path):
            auth={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
            resp=c.get(path,headers=auth);resp.raise_for_status();return resp.json()
        raw_stock=active(get('/api/inventory')['units'],now)
        if native_final:
            from checkout_native_providers import record_final
            history = runpy.run_path('tools/supply_ledger/logic.py')['history']
            pages = list(history(get, now-900))
            if not pages or not pages[-1][2]:
                return {"allow": [], "error": "settlement ledger incomplete"}
            try:
                holds = json.loads(Path('state/checkout-reservations.json').read_bytes())
            except (OSError, ValueError):
                return {"allow": [], "error": "reservation view unavailable"}
            if not isinstance(holds, dict):
                return {"allow": [], "error": "reservation view invalid"}
            offered_units = {offer.get("unit") for offer in args.get("offers") or []}
            inventory = [row for row in raw_stock if row.get("unit") in offered_units]
            relevant_holds = {unit: hold for unit, hold in holds.items() if unit in offered_units}
            settled = check['receipt_keys'](row for batch, _, _ in pages for row in batch)
            record_final(kit, inventory, relevant_holds, settled)
            return {"allow": [], "scope_skus": [], "native_final_view": True}
        stock=raw_stock if current_scope or last and (last['codes'] or last['families']) else guard_food(text,raw_stock)
        stock=[row for row in stock if not intent['request_failure_77'](row,last,row.get('grade'))
               and intent.get('unit_intent_ok',lambda *_:True)(row,text,now)]


        if current_scope:
            stock=[row for row in stock if form_permits_95(row,row,current_scope,intent,False)]
        members={row['sku'] for row in stock if any(intent['turn_item_matches'](row,t) for t in membership)}
        scope_text=(intent.get('same_checkout_scope_text',lambda *_:None)(
            text,args.get('task'),Path('state'),now) if op=='guard' else None)
        terms=intent.get('item_order_terms',lambda _:())(text)
        term_skus=set()
        if current_scope:
            groups={label:sorted({row['sku'] for row in stock if (actual:=form_catalog_target_95(row,target,current_scope,intent))
                                  and intent['turn_item_matches'](row,actual)})
                    for target in current_scope['allowed'] for label in (target[1],)}
            scoped_skus={sku for skus in groups.values() for sku in skus}
            fixed,allowed=set(scoped_skus),set(scoped_skus)
        elif contracts:
            groups=intent['contract_groups'](stock,contracts)
            term_skus={sku for skus in groups.values() for sku in skus}
            fixed,allowed=set(term_skus),set(term_skus)
        elif terms:
            matches=intent['matches_order_item']
            groups={term['subject']:sorted({row['sku'] for row in stock if matches(row,term)})
                    for term in terms}
            term_skus={sku for skus in groups.values() for sku in skus}
            fixed,allowed=set(term_skus),set(term_skus)
        else:
            groups=intent['explicit_groups_77'](last,stock)
            if groups:
                fixed={sku for choices in groups.values() for sku in choices}
                allowed=set(fixed)
            else:
                fixed,allowed,groups=selection(scope_text or text,stock,matcher)
        if Path('state/checkout-suppression-policy.json').is_file():
            bridge=runpy.run_path('tools/shop_suppression_scope/logic.py')
            blocked=bridge['suppression_items'](Path('state'),now)
            if blocked:
                try:catalog=json.loads(Path('state/catalog_index.json').read_bytes()).get('items',{})
                except (OSError,ValueError,AttributeError):catalog={}
                original_groups,original_allowed=groups,set(allowed)
                fixed,allowed,groups,stock,_=bridge['suppress_scope'](fixed,allowed,groups,stock,catalog,blocked)
                allowed &= original_allowed
                groups=no_replacement(original_groups,groups,allowed)
        denied=intent['denied_skus'](text,args.get('task'),Path('state'),now,stock)
        fixed-=denied
        allowed-=denied
        groups={label:[sku for sku in skus if sku not in denied] for label,skus in groups.items()
                if not skus or any(sku not in denied for sku in skus)}
        bounded=intent['boundary_members'](text,boundary,stock) if boundary is not None else None
        if bounded is not None:
            fixed &= bounded
            allowed &= bounded
            groups=no_replacement(groups,groups,bounded)
        live={u['sku'] for u in stock}
        if op=='scope':
            # The A2A entry point appends one sole named SKU to the utterance.
            # A category with one eligible SKU is still a category request.
            inferred=membership or current_scope and (current_scope.get('conditional_items_95')
                                                        or current_scope.get('mixed_information_95')
                                                        or current_scope.get('required_product_95')
                                                        or current_scope.get('evidence_forms_95')
                                                        or current_scope.get('fish_category_118'))
            return {'named_skus':[] if referent or inferred else sorted(fixed&live),
                    'scope_skus':sorted(allowed&live),'groups':groups}
        if not allowed and not CODE.search(text) and Path('tools/shop_signature_recovery/logic.py').is_file():
            recovery=runpy.run_path('tools/shop_signature_recovery/logic.py')
            if recovery['reported'](text):
                old=recovery['original_items'](Path('state'),args.get('previous_digests') or [])
                allowed=old&{u['sku'] for u in stock}
        conditions=intent['checkout_conditions'](text,args.get('task'),Path('state'),now) if 'checkout_conditions' in intent else (None,None)
        by_unit={row['unit']:row for row in stock}
        offers=[offer for offer in (args.get('offers') or [])
                if intent.get('checkout_terms_ok',lambda *_:True)(offer,conditions)
                and intent.get('item_checkout_ok',lambda *_:True)(offer,by_unit.get(offer.get('unit')),terms,text)
                and (not current_scope or form_permits_95(by_unit.get(offer.get('unit'),{}),offer,current_scope,intent))
                and intent.get('fish_checkout_ok',lambda *_:True)(by_unit.get(offer.get('unit')) or {},offer,text)
                and (not contracts or intent['contract_checkout_ok'](
                     by_unit.get(offer.get('unit'),{}),contracts,offer.get('price'),True))]
        precise_drinks=any(intent.get('product_constraints',lambda *_:(None,None,False))(text)[:2])
        priorities=() if current_scope or terms or precise_drinks or contracts else requested_food(text)
        if priorities:
            rows={u['sku']:u for u in stock}
            explicit_products=bool(re.search(r'계란|달걀|김치|두부|콩나물|쌈채소|시금치|취나물|가자미|고등어|생수|과일|라면|스파게티',text))
            if not explicit_products:
                allowed={sku for sku in allowed if sku in rows and any(food_matches(rows[sku],label,key)
                                                                      for label,key in priorities)}
        task=args.get('task')
        promo=Path('tools/shop_clearance_offer/logic.py')
        if offers and isinstance(task,str) and promo.is_file():
            evidence=runpy.run_path(str(promo)).get('authorized')
            if evidence:
                matched=evidence(Path('state'),task,text,offers,now)
                allowed|={o['sku'] for o in offers if o.get('digest') in matched}
        if isinstance(task,str) and Path('tools/shop_query_scope/logic.py').is_file():
            mini=runpy.run_path('tools/shop_query_scope/logic.py')
            approved=mini['authorizations'](Path('state'),task,text,offers,now)
            if approved:
                offers=[o for o in offers if o.get('sku') in allowed or o.get('digest') in approved]
                allowed=allowed|{o['sku'] for o in offers if o.get('digest') in approved}
        allowed-=denied
        if current_scope:allowed &= scoped_skus
        elif terms or contracts:allowed &= term_skus
        if membership:
            allowed &= members
        if bounded is not None:allowed &= bounded
        if last:
            allowed &= {u['sku'] for u in stock if not intent['request_failure_77'](u,last,u.get('grade'))}
        started=args.get('started')
        if type(started) is not int or not offers:
            empty={'allow':[],'scope_skus':sorted(allowed)}
            if (args.get('presentation') is True and current_scope and current_scope.get('acknowledged_egg_95')
                    and not scoped_skus):
                days = intent['acknowledged_egg_minimum'](text)
                pack = intent['EGG_AMOUNT'].search(text)
                label = f'계란 {pack[1]}~{pack[2]}구(남은 기한 {days}일 이상)'
                empty['facts'] = {offer['digest']: {'name':label}
                                  for offer in args.get('offers') or []
                                  if isinstance(offer.get('digest'),str)}
            if args.get('presentation') is True and current_scope and current_scope.get('evidence_forms_95') and not scoped_skus:
                label=" · ".join(dict.fromkeys(FORM_LABEL_95[form] for form in current_scope["evidence_forms_95"].values()))
                empty["facts"]={offer["digest"]:{"name":label} for offer in (args.get("offers") or [])
                                if isinstance(offer.get("digest"),str)}
            return empty
        history=runpy.run_path('tools/supply_ledger/logic.py')['history']
        pages=list(history(get,now-900))
        if not pages or not pages[-1][2]:return {'allow':[],'error':'settlement ledger incomplete'}
    if mixed_retry:
        offers=attested_mixed_retry(offers,by_unit,current_scope,intent,task,started,now)
    if payment_replacement:
        try:
            holds=json.loads(Path('state/checkout-reservations.json').read_bytes())
        except (OSError,ValueError):
            return {'allow':[],'scope_skus':[]}
        if not isinstance(holds,dict):
            return {'allow':[],'scope_skus':[]}
        offers=[offer for offer in offers if payment_replacement_attested(offer,holds,task,started,now)]
    before_evidence=list(args.get('offers') or [])
    settled=check['receipt_keys'](row for batch,_,_ in pages for row in batch)
    allowed_digests=check['filter_offers'](offers,stock,allowed,settled,set(args.get('previous_digests') or []),started,now,text)
    if current_scope and args.get('presentation') is not True:
        allowed_digests=form_limit_95(offers,by_unit,allowed_digests,current_scope,intent)
    outcome={'allow':allowed_digests,'scope_skus':sorted(allowed)}
    if args.get('presentation') is True:
        try:
            holds=json.loads(Path('state/checkout-reservations.json').read_bytes())
        except (OSError,ValueError):
            holds={}
        facts=check['presentation'](offers,stock,holds if isinstance(holds,dict) else {},args.get('task'),
                           set(allowed_digests),text,now)
        allowed_digests=form_limit_95(offers,by_unit,facts,current_scope,intent) if current_scope else list(facts)
        displayed={key:facts[key] for key in allowed_digests}
        if not displayed and current_scope and current_scope.get("evidence_forms_95") and not scoped_skus:
            label=" · ".join(dict.fromkeys(FORM_LABEL_95[form] for form in current_scope["evidence_forms_95"].values()))
            displayed={offer["digest"]:{"name":label} for offer in before_evidence
                       if isinstance(offer.get("digest"),str)}
        outcome.update(allow=allowed_digests,facts=displayed)
    return outcome

GRADE_CERTIFICATE = re.compile(r"cert\.cert\.grade|(?:시장\s*(?:서명\s*)?)?(?:인증서|확인서).{0,24}등급", re.I)

PROCESSED_FISH = re.compile(r"가공(?:된|한)?\s*(?:생선|수산물|해산물)|(?:생선|수산물|해산물)\s*가공품")

FRESH_VEGETABLES = re.compile(r"신선(?:한|식품)?\s*(?:채소|야채)")

PROCESSED_FISH_CATEGORY = re.compile(r"가공(?:생선|수산|해산)|(?:수산|해산|생선)\s*가공")

FISH_SPECIES = r"(?:고등어|가자미|생선|갈치|삼치|연어|참치|꽁치|정어리|명태|대구|광어|조기)"

FISH_PACK = r"(?:[\s()×x*+-]*\d+(?:\.\d+)?\s*(?:kg|g|ml|l|캔|개|팩|통))*[\s()]*"

PROCESSED_FISH_NAME = re.compile(
    rf"{FISH_SPECIES}{FISH_PACK}(?:(?:캔|병)\s*)?(?:통조림|조림|절임)"
    rf"|(?:훈제|염장|절인)\s*{FISH_SPECIES}", re.IGNORECASE
)

FISH_AS_INGREDIENT = re.compile(r"주먹밥|김밥|볶음밥|덮밥|도시락|샌드위치|피자|파스타|만두")

RAW_FISH_NAME = re.compile(r"(?:구이|조림|훈제)용|미조리|비조리|생물")

FRESH_VEGETABLE_CATEGORY = re.compile(r"(?:^|>)\s*(?:신선)?(?:채소|야채)(?=$|[/>·])")

MATCHING_DOCUMENT_REQUEST = re.compile(
    r"^\s*(?:서명(?:된)?\s*)?(?:결제서|checkout(?:_jwt)?)(?:도|는|를|만)?\s*"
    r"[^.!?]{0,110}?(?:일치하게|맞게|맞춰서|일치하는\s*(?:것|걸)로)"
    r"\s*(?:부탁|보내\s*주|발급해\s*주)",
    re.IGNORECASE,
)

DEFERRED_DOCUMENT_REQUEST = re.compile(
    r"(?:조건|가격|등급|기한|상품|내용|재고)(?:을|를)?\s*확인\s*(?:하고|한\s*뒤|한\s*후)"
    r"[^.!?。\n]{0,55}?(?:결제서|checkout(?:_jwt)?)"
    r"[^.!?。\n]{0,20}?(?:부탁(?:드릴게|하겠)|요청(?:드릴게|하겠)|달라고\s*하겠)",
    re.IGNORECASE,
)

def _matching_document_scope(text, intent):
    clauses = tuple(intent["turn_clauses"](text))
    targets = intent["turn_mentions"](text)
    if len(targets) != 1 or not clauses:
        return None
    if any(intent[name].search(text) for name in ("EXPLICIT_CHECKOUT_HOLD", "NO_CHECKOUT_YET_84",
                                                  "DECIDE_AFTER_FACTS", "TURN_DECLINE", "TURN_DEFER")):
        return None
    requests = [clause for clause in clauses if MATCHING_DOCUMENT_REQUEST.search(clause)]
    if len(requests) != 1:
        return None
    return {"allowed": {targets[0]: text}, "matching_document": True}

def _requested_form(target, clause):
    family, label = target
    if family in ("fish", "fish_choice", "named_fish") and PROCESSED_FISH.search(clause):
        return "processed_fish"
    if family == "vegetable" and label in ("채소", "야채") and FRESH_VEGETABLES.search(clause):
        return "fresh_vegetable"
    return None

def _catalog_target(row, target, form, intent):
    """Keep the form of the requested product even for broad category mentions."""
    if form is None:
        return target
    if row.get("kind") != "food":
        return None
    category = str(row.get("category") or "")
    if form == "processed_fish":
        label = target[1]
        name = str(row.get("name") or "")
        processed = (not RAW_FISH_NAME.search(name) and not FISH_AS_INGREDIENT.search(name) and (
            PROCESSED_FISH_CATEGORY.search(category) or intent["cooked_fish_matches"](row)
            or PROCESSED_FISH_NAME.search(name)
        ))
        if not processed or label not in ("생선", "조개류") and label not in name:
            return None
    elif not FRESH_VEGETABLE_CATEGORY.search(category):
        return None
    return "sku", row["sku"].casefold()

def _certificate_targets(text, selected, intent):
    """Bind a certificate question to the product it describes."""
    targets = set()
    mentioned = ()
    for part in intent["turn_clauses"](text):
        explicit = intent["turn_mentions"](part)
        if explicit:
            mentioned = explicit
        if not GRADE_CERTIFICATE.search(part):
            continue
        exact = {target for target in mentioned if target in selected}
        if exact:
            targets.update(exact)
        elif len(selected) == 1:
            only = next(iter(selected))
            if not mentioned or all(target[0] == only[0] for target in mentioned):
                targets.add(only)
    return targets


FORM_LABEL_95 = {"fresh_vegetable": "신선 채소", "processed_fish": "가공 생선"}


def explicit_form_scope_95(text, intent, scope):
    if (not FRESH_VEGETABLES.search(text) or PROCESSED_FISH.search(text)
            or re.search(r"확인서|인증서|증명서|\bcert\b", text, re.I)
            or re.search(r"[0-9]|[ABC]\s*등급|(?:한|두|세|네|다섯)\s*(?:개|팩|봉|단|시간|일)"
                         r"|소포장|대용량|임박|오늘뿐|내일까지|기한.{0,18}(?:짧|길|넉넉)", text, re.I)):
        return scope
    deferred = (DEFERRED_DOCUMENT_REQUEST.search(text) or
                any(intent[key].search(text) for key in ("EXPLICIT_CHECKOUT_HOLD", "NO_CHECKOUT_YET_84", "DECIDE_AFTER_FACTS")))
    parsed = scope or intent["turn_checkout_scope_base"](text, force=True)
    if not parsed or parsed.get("prior_rice_refs") or parsed.get("retry_target_95"):
        return scope
    if deferred and not parsed.get("hold"):
        return scope
    targets = parsed["allowed"]
    if parsed.get("hold") or len(targets)!=1 or parsed["info"] or parsed["refused"]:
        return scope
    single = len(targets) == 1 and not parsed["info"] and not parsed["refused"]
    forms = {target: value for target, clause in targets.items()
             if (value := _requested_form(target, text if single else clause))}
    for clause in intent["turn_clauses"](text):
        for target in intent["turn_mentions"](clause):
            if target in parsed["info"] and (value := _requested_form(target, clause)):
                forms[target] = value
    if not forms:
        return scope
    return {**parsed, "precise": True, "evidence_forms_95": forms}


def form_catalog_target_95(row, target, scope, intent):
    form = scope.get("evidence_forms_95", {}).get(target)
    if not form:
        return target
    category = str(row.get("category") or "").removesuffix("(부패주의)")
    if not row.get("sku"):
        return None
    return _catalog_target({**row, "category": category}, target, form, intent)


def form_permits_95(row, offer, scope, intent, check_price=True):
    if not scope.get("evidence_forms_95"):
        return intent["turn_permitted"](row, offer, scope, check_price)
    if any(intent["turn_item_matches"](row, target) for target in scope["refused"]):
        return False
    return any(actual and intent["turn_item_matches_terms"](row, offer, actual, clause, check_price)
               for target, clause in scope["allowed"].items()
               if (actual := form_catalog_target_95(row, target, scope, intent)))


def form_limit_95(offers, rows, digests, scope, intent):
    if not scope.get("evidence_forms_95"):
        return intent["turn_limit_digests"](offers, rows, digests, scope)
    authorized = set(digests)
    chosen = []
    consumed_offers = set()
    for target, clause in scope["allowed"].items():
        candidates = [
            (offer, actual) for offer in offers
            if offer.get("digest") in authorized and offer["digest"] not in consumed_offers
            and (row := rows.get(offer.get("unit")))
            and (actual := form_catalog_target_95(row,target,scope,intent))
            and intent["turn_item_matches_terms"](row, offer, actual, clause)
        ]
        if not candidates:
            continue
        if target in scope["evidence_forms_95"]:
            exact = candidates[0][1]
            candidates = [(offer, actual) for offer, actual in candidates if actual == exact]
        else:
            exact = target
        limit_scope = {**scope, "allowed": {exact: clause}, "itemized_single": True}
        approved = intent["turn_limit_digests"]([offer for offer,_ in candidates], rows, authorized, limit_scope)
        chosen.extend(approved)
        consumed_offers.update(approved)
    return chosen
