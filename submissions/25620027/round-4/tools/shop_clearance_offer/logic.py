import fcntl,hashlib,json,re,runpy,time
from pathlib import Path
import httpx

INSIDE='_r4_clearance56_inside'
WAIT='지금은 그 임박 할인 단위의 결제서를 발급할 수 없습니다.'

def tool(name):
    return runpy.run_path('tools/'+name+'/logic.py')

def api(client,kit):
    def get(path):
        headers={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
        response=client.get(path,headers=headers)
        response.raise_for_status()
        return response.json()
    return get

def write(path,doc):
    stage=path.with_suffix('.tmp')
    stage.write_text(json.dumps(doc,ensure_ascii=False)+'\n')
    stage.replace(path)

def blocked(root,task,now,rule,events):
    intent=tool('shop_checkout_intent_filter')
    return intent['denied_skus']('',task,root,now,[v['row'] for v in events])

def allowed_deal(deal,profile,card):
    unit=deal['row']
    profile=profile or {}
    if unit.get('grade')=='C' and (profile.get('hide_c') or card.get('never_c')):
        return False
    earliest=profile.get('earliest_expiry')
    return type(earliest) not in (int,float) or unit['expires_at']>=earliest


def exact_brand(text, row):
    # Preserve an explicit branded selection independently of the beverage family.
    brands=tool('shop_checkout_intent_filter').get('TURN_WATER_NAMES',())
    requested={brand for brand in brands if brand in text}
    return not requested or any(brand in str(row.get('name') or '') for brand in requested)


def exact_checkout(args,kit,root,now,pointer,rules,profile,card):
    task=args['task_id']
    with (root/'checkout-reservations.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        with httpx.Client(base_url=kit.market,timeout=2,trust_env=False,follow_redirects=False) as client:
            get=api(client,kit)
            current=rules['available'](root,get('/api/inventory')['units'],now,task)
            deal=next((x for x in current if x['unit']==pointer['unit'] and x['price']==pointer['price']),None)
            if (not deal or not exact_brand(str(args.get('text') or ''),deal['row'])
                    or not allowed_deal(deal,profile,card)
                    or deal['row']['expires_at']<pointer.get('minimum_expiry_109',0)
                    or deal['sku'] in blocked(root,task,now,rules,[deal])):
                return None
            row=deal['row']
            fulfill=tool('shop_fulfill')
            kernel=tool('shop_checkout_fulfill_kernel')
            policy=tool('shop_checkout_pricing')
            quote=tool('shop_quote')['price']
            bargain=tool('shop_bargain')['decide']
            final=policy['final_price']
            def require_price(u,*rest):
                price=final(u,*rest)
                return price if (u.get('unit')==deal['unit'] and price
                             and price.get('reference')=='disposal_auto_45' and price.get('price')==deal['price']) else None
            def verify(jwt,payload,address):
                return (payload.get('unit')==deal['unit'] and payload.get('item')==deal['sku']
                        and payload.get('price')==deal['price'] and payload.get('claim')==row['grade']
                        and fulfill['verify'](jwt,payload,address))
            request={'scope':{'groups':[[deal['sku']]]},'trusted_groups':True,
                     'text':f"{deal['sku']} {row['grade']}등급 임박 상품 주세요. 오늘 먹을 거예요.",
                     'grade':row['grade'],'qty':1,'budget':deal['price']}
            functions=(fulfill['read'],fulfill['save'],verify,fulfill['reservation'],fulfill['block'],fulfill['sale_life'])
            result=kernel['issue'](kit,task,request,[row],{},None,now,root,get,
                                       {**policy,'final_price':require_price},quote,bargain,functions)
            data=result.get('data',{})
            if not data.get('checkout_jwt'):
                return None
            return {'reply':'\n'.join(result['lines']),'data':data,'state':'input_required'}

def event(root,now,kind,deal,*,digest=None,post=None,task=None,text=None):
    row={'at':now,'kind':kind,'unit':deal['unit'],'sku':deal['sku'],'price':deal['price']}
    if deal.get('row'):row['grade']=deal['row'].get('grade')
    if digest:row['digest']=digest
    if task:row['task_hash']=hashlib.sha256(task.encode()).hexdigest()
    if post:row['post']=post
    if text is not None:row['purchase_intent_109']=intent_hash(text,deal['sku'])
    with (root/'clearance-56-events.jsonl').open('a') as f:
        f.write(json.dumps(row)+'\n')

DISCOUNT_EXCLUDED=re.compile(r'(?:기한\s*)?임박.{0,20}(?:빼|제외|말고|안\s*사|사지\s*않|필요\s*없)')
DISCOUNT_LINE=re.compile(r'^\s*임박\s*할인(?:\s*[:·]|\s*$)')


def without_discount(result):
    if not isinstance(result,dict) or not isinstance(result.get('reply'),str):
        return result
    return {**result,'reply':'\n'.join(line for line in result['reply'].splitlines() if not DISCOUNT_LINE.match(line))}


def authorized(root,task,text,offers,now):
    if not isinstance(task,str) or not task:
        return set()
    legacy=tool('shop_clearance_rules')['ACCEPT'].fullmatch(text)
    active=strategy_on(root,'clearance_109','clearance-109.json')
    if not legacy and not active:return set()
    key=hashlib.sha256(task.encode()).hexdigest()
    found={(o.get('digest'),o.get('unit'),o.get('sku'),o.get('price')) for o in offers if isinstance(o,dict)}
    try:
        with (root/'clearance-56-events.jsonl').open('rb') as source:
            length=source.seek(0,2)
            source.seek(max(0,length-8192))
            if length>8192:source.readline()
            data=source.read(8192)
    except OSError:
        return set()
    for line in reversed(data.splitlines()):
        try:row=json.loads(line)
        except (ValueError,UnicodeError):continue
        match=(row.get('digest'),row.get('unit'),row.get('sku'),row.get('price'))
        if row.get('kind')=='checkout' and row.get('task_hash')==key and match in found and now-8<=row['at']<=now+1:
            if legacy or active and row.get('purchase_intent_109')==intent_hash(text,row.get('sku')):
                return {match[0]}
    return set()


def promotion(args,kit,original,root=None,now=None):
    if args.get(INSIDE) or not args.get('task_id'):
        return original(args)
    actual=Path('state') if root is None else root
    now=int(time.time()) if now is None else int(now)
    if not (actual/'clearance-56-policy.json').is_file():
        return original(args)
    args={**args,INSIDE:True}
    result=None
    dispatched=False
    accepting=False
    try:
        rules=tool('shop_clearance_rules')
        text=str(args.get('text') or '')
        customer=str(args.get('claimed_from') or '')
        by=actual/'customer-cards'/f'{customer}.json' if rules['CUSTOMER'].fullmatch(customer) else None
        card=rules['read'](by,{}) if by else {}
        profile=args.get('r4_customer_profile')
        enabled=strategy_on(actual,'clearance_109','clearance-109.json')
        if method_only(text):
            return {'reply':'구매할 상품을 정하신 뒤 결제서를 요청하시면, 확인된 상품의 서명 결제서를 보내드릴게요.',
                    'state':'input_required'}
        allowed=rules['eligible_request'](text,None) and not DISCOUNT_EXCLUDED.search(text)
        declined = bool(CLEARANCE_DECLINE.search(text))
        if declined:allowed=False
        path=actual/'clearance-56-reminders.json'
        key=hashlib.sha256(args['task_id'].encode()).hexdigest()
        buyer=hashlib.sha256(customer.casefold().encode()).hexdigest()
        with (actual/'clearance-56-reminders.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            saved=rules['read'](path,{})
            prior=saved.get('turns',{}).pop(key,None)
            saved={'turns':{k:v for k,v in saved.get('turns',{}).items() if now<v.get('until',0)},
                   'buyers':{k:v for k,v in saved.get('buyers',{}).items() if now-v<21600}}
            if prior:
                write(path,saved)
        if allowed and prior and prior.get('buyer')==buyer:
            legacy_accept = rules['ACCEPT'].fullmatch(text)
            matched_prior = prior_accepts(args,actual,rules,prior,now)
            if matched_prior and not enabled and not legacy_accept:
                return {'reply':WAIT,'state':'input_required'}
            if legacy_accept or enabled and matched_prior:
                accepting=True
                if now>=prior['until']:
                    return {'reply':WAIT,'state':'input_required'}
                sale=exact_checkout(args,kit,actual,now,prior,rules,profile,card)
                if sale:
                    event(actual,now,'checkout',prior,digest=hashlib.sha256(sale['data']['checkout_jwt'].encode()).hexdigest(),task=args['task_id'],text=text if enabled else None)
                    return sale
                return {'reply':WAIT,'state':'input_required'}
        dispatched=True
        request=args
        if declined:
            request={**args,'text':text+' C등급 제외.'}
        result=original(request)
        if not allowed:return without_discount(result)
        if not isinstance(result,dict) or not isinstance(result.get('reply'),str) or not result['reply'].strip():
            return result
        doc,_=rules['current'](actual,now)
        if not doc:return result
        with httpx.Client(base_url=kit.market,timeout=2,trust_env=False,follow_redirects=False) as client:
            options=rules['available'](actual,api(client,kit)('/api/inventory')['units'],now,args['task_id'])
        if not options:return result
        denied=blocked(actual,args['task_id'],now,rules,options)
        options=[o for o in options if o['sku'] not in denied and allowed_deal(o,profile,card)]
        if not options:return result
        matcher=tool('shop_match')
        scope=tool('shop_query_scope')
        items=matcher['analyze'](text).get('items',[])
        choices=tool('shop_stockout_choice')
        requested=choices['families'](text)
        listen=tool('shop_reply_listen')
        recommendation_text=re.sub(r'임박\s*할인','',text)
        named_families=[listen['BY_LABEL'][label] for label,_,_ in listen['asked'](recommendation_text)]
        named_skus={code.casefold() for code in SKU.findall(text)}
        options=[o for o in options if o['sku'].casefold() in named_skus
                 or any(listen['member'](o['row'],family) for family in named_families)]
        timing=matcher['parse']({'text':text},{},{},now)
        if (not requested or choices['LIFE_WISH'].search(text)
                or re.search(r'A\s*(?:나|또는|와|[·/,])\s*B\s*등급',text,re.I)):
            return without_discount(result)
        ready_after=max(now+max(0,timing.get('need_hours') or 0)*3600,timing.get('deadline') or now)
        options=[o for o in options if o['row'].get('expires_at',0)>ready_after
                 and choices['alternative_member'](o['row'],requested,text,text)
                 and rules['matches'](text,o['row'],items,scope,matcher)]
        if not options:return without_discount(result)
        with (actual/'clearance-56-reminders.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            saved=rules['read'](path,{'buyers':{},'turns':{}})
            offers=saved.setdefault('turns',{})
            reminders=saved.setdefault('buyers',{})
            latest=reminders.get(buyer)
            personal=None
            if type(latest) is not int or now-latest>=21600:
                personal=next((o for o in options if rules['previous_purchase'](actual,customer,o['sku'])),None)
            deal=next(iter(options),None)
            if not deal:return result
            reminder=personal is not None and deal['unit']==personal['unit']
            if reminder:reminders[buyer]=now
            offers[key]={k:deal[k] for k in ('sku','unit','price','until')}
            offers[key]['until']=min(offers[key]['until'],now+600)
            offers[key]['buyer']=buyer
            write(path,saved)
            event(actual,now,'visit_reminder' if reminder else 'category_exposure',deal,task=args['task_id'])
        remaining=rules['ALREADY'].sub('임박 할인:',result['reply'])
        lines=[line for line in remaining.splitlines() if not DISCOUNT_LINE.match(line)]
        notice='\n'.join([*lines,rules['line'](deal,now)])
        if (enabled and exact_brand(text,deal['row']) and explicit_discount_purchase(text,deal)
                and not has_checkout(result.get('data'))
                and timing.get('qty',1) in (1,None) and not GRADE_AB.search(text)):
            sale=exact_checkout(args,kit,actual,now,{**deal,'minimum_expiry_109':ready_after},rules,profile,card)
            if sale:
                token=sale['data']['checkout_jwt']
                event(actual,now,'checkout',deal,digest=hashlib.sha256(token.encode()).hexdigest(),task=args['task_id'],text=text)
                return {**result,'reply':'\n'.join([notice,sale['reply']]),'data':sale['data']}
        return {**result,'reply':notice}
    except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
        if accepting:return {'reply':WAIT,'state':'input_required'}
        if dispatched:return result
        return original(args)

def run(args,kit):
    return {'mode':'one current discount unit, existing checkout control'}


CLEARANCE = re.compile(r"임박|할인|C\s*등급", re.IGNORECASE)
PREVIOUS = re.compile(r"아까|방금|그대로|같은\s*조건")
PURCHASE = re.compile(
    r"(?:살게요|사겠(?:어요|습니다)|살\s*테니|구매하겠(?:어요|습니다)|"
    r"결제할게요|결제하겠(?:어요|습니다)|(?:결제서|체크아웃)(?:를)?\s*"
    r"(?:다시\s*)?(?:보내|발급해|주(?:세요|시겠)|부탁))"
)
WAIT_OR_DECLINE = re.compile(
    r"(?:확인|보고|검토|상의)(?:한|하고)?\s*(?:뒤|후|나서)|"
    r"(?:가격|값|기한|등급|조건|정보)만|안내만|"
    r"일단|보류|나중에|않겠|않을|안\s*(?:살|사|할)|"
    r"(?:임박|할인|C\s*등급).{0,10}(?:아니|말고|제외|피하)|"
    r"(?:결제서|체크아웃).{0,14}(?:필요\s*없|보내지\s*말|발급하지\s*말)",
    re.IGNORECASE,
)
PRICE = re.compile(r"([0-9][0-9,]*)\s*(?:원|credits\b)", re.IGNORECASE)
SKU = re.compile(r"\bG[0-9a-f]{8}\b", re.IGNORECASE)
BASE_DIGEST = "3ffa9d2133ff822fd2a8adb49fdb1003ada8780aad93c123806e4482368f58dc"


METHOD = re.compile(r'구매\s*방법|결제\s*방법|어떻게\s*(?:사|구매|결제|주문)|(?:사|구매|결제|주문).{0,8}어떻게|라고\s*하면\s*되|하면\s*되나요')
CLEARANCE_DECLINE = re.compile(r'(?:기한\s*)?임박.{0,18}(?:피하|사지\s*않|안\s*살|안\s*사|말고|제외|아니)|C\s*등급.{0,10}(?:아니|안\s*사|안\s*살|말고|제외)',re.I)
REJECT_OLD = re.compile(r'(?:결제서|그\s*값).{0,12}(?:쓰지\s*않|사용하지\s*않|보내지\s*말)')
GRADE_AB = re.compile(r'(?<![A-Za-z])[AB]\s*등급',re.I)


LIFE_LEFT = re.compile(r'(?:남은\s*)?(?:소비|유통)?\s*기한\s*(\d+)\s*시간(?:\s*(\d+)\s*분)?')


def method_only(text):
    if not METHOD.search(text):return False
    parts=re.split(r'[.!?。\n]',text)
    return not any(PURCHASE.search(part) and not METHOD.search(part) and not WAIT_OR_DECLINE.search(part)
                   for part in parts)


def intent_hash(text,sku):
    text=str(text or '').strip()
    if sku and text.endswith(' '+sku):text=text[:-len(sku)].rstrip()
    return hashlib.sha256(' '.join(text.split()).encode()).hexdigest()


def purchase_clauses(text,price):
    if METHOD.search(text) or CLEARANCE_DECLINE.search(text):
        return ''
    parts=[]
    for part in re.split(r'(?<!\d)[.!?。]|[.!?。](?!\d)|\n',text):
        amounts={int(x.replace(',','')) for x in PRICE.findall(part)}
        if amounts and price not in amounts and REJECT_OLD.search(part):
            continue
        parts.append(part)
    return ' '.join(parts)


def has_checkout(data):
    return isinstance(data,dict) and (any(data.get(k) for k in ('checkout_jwt','checkout_jwts')) or
        any(has_checkout(v) for v in data.values() if isinstance(v,dict)))


def explicit_discount_purchase(text,offer):
    clause=purchase_clauses(text,offer['price'])
    if not clause or not PURCHASE.search(clause) or WAIT_OR_DECLINE.search(clause):
        return False
    amounts={int(x.replace(',','')) for x in PRICE.findall(clause)}
    return not amounts or amounts=={offer['price']}


def accepts_previous(text, offer, mentions, already_allowed, now):
    if not already_allowed or now >= offer['until'] or not explicit_discount_purchase(text,offer):
        return False
    clause=purchase_clauses(text,offer['price'])
    return bool(CLEARANCE.search(clause) and PREVIOUS.search(clause)
                and all(sku.casefold()==offer['sku'].casefold() for sku in mentions))


def prior_accepts(args, root, rules, prior, now):
    text=str(args.get('text') or '')
    if GRADE_AB.search(purchase_clauses(text,prior['price'])) or not accepts_previous(text,prior,(),True,now):
        return False
    subject=purchase_clauses(text,prior['price'])
    catalog=rules['read'](root/'catalog_index.json',{}).get('items',{})
    if prior['sku'] not in catalog:
        return False
    matcher=tool('shop_match')
    row={**catalog[prior['sku']],'sku':prior['sku']}
    if any(not matcher['matches'](row,item) and item.get('label') not in str(row.get('name',''))
           for item in matcher['analyze'](subject).get('items',()) if item.get('label')):
        return False
    mentions=set(SKU.findall(subject))
    data=args.get('data')
    if isinstance(data,dict) and isinstance(data.get('sku'),str):mentions.add(data['sku'])
    conditions=matcher['parse']({'text':subject},{},{},now)
    if conditions.get('qty',1) not in (1,None) or conditions.get('grade') not in (None,'','C'):
        return False
    if not accepts_previous(text,prior,mentions,True,now):
        return False
    stated=list(LIFE_LEFT.finditer(subject))
    hours=max((int(m[1])+int(m[2] or 0)/60 for m in stated),default=conditions.get('need_hours') or 0)
    prior['minimum_expiry_109']=max(now+max(0,hours)*3600,conditions.get('deadline') or now)
    return True


def strategy_on(root, flag, marker):
    if not (root/'strategy-flags.json').is_file():
        return (root/marker).is_file()
    import runpy
    try:
        return runpy.run_path('tools/strategy_flags/logic.py')['enabled'](root,flag,marker)
    except (OSError, ValueError, TypeError, KeyError):
        return (root/marker).is_file()
