import json,re
import httpx

RICE_GRADE_CHOICE = re.compile(
    r'(?:새청무(?:\s*쌀)?(?:\s*5\s*kg)?\s*(?:이나|나|또는|혹은)\s*씻어\s*나온\s*쌀|'
    r'씻어\s*나온\s*쌀(?:\s*5\s*kg)?\s*(?:이나|나|또는|혹은)\s*새청무(?:\s*쌀)?)'
    r'\s*(?:5\s*kg\s*)?(?:중(?:에서)?\s*)?(?P<grade>[ABC])\s*등급', re.I)
RICE_FIVE_KG = re.compile(r'(?<![\d.])5\s*kg(?![a-z0-9])', re.I)
OTHER_GRADE_ACCEPTED = re.compile(
    r'(?P<grade>[ABC])\s*등급(?:(?:도|이라도)\s*(?:괜찮습니다|괜찮아요|가능합니다|좋아요)|'
    r'(?:으?로)\s*(?:구매하겠습니다|구매할게요|사겠습니다|살게요))|'
    r'(?:또는|혹은|이나|[·/])\s*(?P<other>[ABC])\s*등급', re.I)


def rice_choice_grades(raw, choices, catalog):
    if len(choices)!=1 or not RICE_FIVE_KG.search(raw) or '각각' in raw:
        return ()
    match=RICE_GRADE_CHOICE.search(raw)
    if not match:
        return ()
    names=[(catalog.get(sku,{}) or {}).get('name') or '' for sku in choices[0]]
    if not names or not all(RICE_FIVE_KG.search(name) and re.search(r'새청무|씻어\s*나온\s*쌀',name) for name in names):
        return ()
    grade=match['grade'].upper()
    alternatives=((allowed['grade'] or allowed['other']).upper()
                  for allowed in OTHER_GRADE_ACCEPTED.finditer(raw[match.end():]))
    return tuple(dict.fromkeys((grade,*alternatives)))


def complete(args, kit, now, fetch, root, matcher, fulfill, policy, quote, bargain, recovery, helpers, text, ai, focused, fixed, choices, wanted, catalog, inventory, profile, live, available_inventory, missing, hits, availability_label):
    _,_,_,named_c_policy,mod,GRADE,ONLY,ASK_SMALL=helpers
    selected={sku for group in choices for sku in group}
    live=[u for u in live if u['sku'] in selected]
    current=recovery.get('current_request')
    parsed=current(matcher,text,now) if current else matcher['parse']({'text':text},{},{},now)
    wanted_grade=GRADE.search(text)
    request={'scope':{'groups':choices},'trusted_groups':True,'text':text,'qty':parsed.get('qty') or 1}
    request['intent_text']=str(args.get('text') or text)
    if (root/'loyal-discount-113.json').is_file() and isinstance(args.get('claimed_from'),str):
        stated_price=bool(re.search(r"(?<!\w)(?:[0-9][0-9,]*\s*(?:원|credits|크레딧)|₩\s*[0-9])",
                                   request['intent_text'],re.I))
        request['loyal_113']={'name':args['claimed_from'],'exact_price':stated_price}

    rice_grades=rice_choice_grades(request['intent_text'],choices,catalog)
    fixed_rice_grade=len(rice_grades)==1
    rice_priority=(rice_grades==('A','B') and
                   mod('shop_checkout_intent_filter').get('rice_conditional_b_106',lambda _:False)(request['intent_text']))
    price_cap=recovery['MAXIMUM'].search(text)
    if price_cap:request['budget']=int((price_cap[1] or price_cap[2]).replace(',',''))
    elif recovery.get('ASKED_AMOUNT') and (exact:=recovery['ASKED_AMOUNT'].search(text)):
        request['budget']=int(exact[1].replace(',',''))
    elif type(parsed.get('budget')) is int:request['budget']=parsed['budget']
    for key in ('deadline','need_hours'):
        if parsed.get(key) is not None: request[key]=parsed[key]
    if len(choices)==1 and wanted_grade and not re.search(r'가능하면|선호|되도록',text):
        request['grade']=wanted_grade[1].upper()
    if ai:
        request['qty']=ai['quantity']
        request.pop('deadline',None)
        request.pop('need_hours',None)
        request.pop('grade',None)
        if ai.get('life_hours'):
            request['need_hours']=ai['life_hours']
        if ai.get('budget') is not None:
            request['budget']=ai['budget']
        if ai.get('grade') in ('A','B','C'):
            request['grade']=ai['grade']
    policy=named_c_policy(fixed,live,request,policy,profile,now)
    if rice_grades:
        if fixed_rice_grade or rice_priority:
            request['grade']=rice_grades[0]
        permitted=policy['allowed']
        policy={**policy,'allowed':lambda unit,req,stamp:unit['grade'] in rice_grades and permitted(unit,req,stamp)}
    elif ai and ai.get('grade')=='AB':
        permitted=policy['allowed']
        policy={**policy,'allowed':lambda unit,req,stamp:unit['grade'] in ('A','B') and permitted(unit,req,stamp)}
    issue=fulfill['issue']
    result=issue(kit,args['task_id'],request,live,{},None,now,root,fetch,policy,quote,bargain)
    retry=recovery.get('recover_eligible')
    if retry:
        result=retry(result,kit,args['task_id'],request,live,root,now,fetch,policy,quote,bargain,fulfill)
    data=result.get('data') or {}
    priority=mod('shop_p1_priority')
    result,waiting=priority['finish_named'](result,args['task_id'],text,request,fixed,selected,live,
                                           policy,issue,root,now,fetch,kit,quote,bargain)
    if waiting:
        if ai:
            return waiting
        try:
            waiting=mod('shop_waiting_options')['enrich'](waiting,root,args,request,available_inventory,policy,matcher,
                                                         fetch,quote,bargain,now,fulfill['sale_life'])
            missing_lines=[f"{availability_label(label,catalog,inventory)}: 지금 없습니다." for label in missing]
            if missing_lines:
                waiting={**waiting,'reply':'\n'.join([waiting.get('reply',''),*missing_lines])}
            return waiting
        except (httpx.HTTPError,OSError,ValueError,KeyError,TypeError):
            return waiting
    data=result.get('data') or {}
    if rice_priority and not (data.get('checkout_jwts') or data.get('checkout_jwt')):
        alt=issue(kit,args['task_id'],{**request,'grade':rice_grades[1]},live,{},None,now,root,fetch,policy,quote,bargain)
        if (alt.get('data') or {}).get('checkout_jwts'):
            result,data=alt,alt['data']
    elif not rice_priority and not fixed_rice_grade and not ai and not focused and not data.get('checkout_jwts') and 'grade' in request and not ONLY.search(text):
        retry={k:v for k,v in request.items() if k!='grade'}
        retry['text']=GRADE.sub('',text)
        alt=issue(kit,args['task_id'],retry,live,{},None,now,root,fetch,policy,quote,bargain)
        if (alt.get('data') or {}).get('checkout_jwts'):
            result=alt
            data=result['data']
    lines=result.get('lines') or []
    fish_skus={sku for label,skus in wanted if label=='대신 가능한 생선' for sku in skus}
    fish_names={catalog.get(sku,{}).get('name') or next((u.get('name') for u in live
                if u.get('sku')==sku),None) for sku in fish_skus}
    if fish_skus:
        lines=[f'대신 {line}' if any(name and line.startswith(name) for name in fish_names)
               and '등급' in line and ('원' in line or ' credits' in line) else line for line in lines]
    if ASK_SMALL.search(text) and result.get('rows'):
        lines=['지금 준비된 가장 작은 포장부터 안내드립니다.',*lines]
    for label in missing:
        name=availability_label(label,catalog,inventory)
        lines.append(f'{name}: 지금 없습니다.')
    if missing:
        if not profile and not hits:lines.append(policy['next_window'](fetch('/api/restock'),now))
        data['inventory_checks']=[*(data.get('inventory_checks') or []),
            *({'sku':label,'reason':'conditions' if label in hits else 'stockout'} for label in missing)]
    if profile:
        lines=[line for line in lines if line and not re.search(r'곧 들어|입고 약속|다음 (?:공급 )?창|예약',line)]
        if not data.get('checkout_jwts') and not data.get('checkout_jwt'):
            lines=['요청하신 조건에 맞는 판매 가능 재고는 지금 없습니다.',*lines]
    if recovery.get('clean_customer_lines'):lines=recovery['clean_customer_lines'](lines)
    if rice_grades and not (data.get('checkout_jwts') or data.get('checkout_jwt')):
        grades='·'.join(rice_grades)
        lines=[f'새청무·씻어나온쌀 5kg {grades}등급 중 지금 결제 가능한 상품을 확인하지 못했습니다.']
    if focused and not (data.get('checkout_jwts') or data.get('checkout_jwt')):
        stock_grade=any(u['sku']==focused['sku'] and u['grade']==focused['grade'] for u in live)
        if stock_grade:
            label,grade,price=(focused[k] for k in ('label','grade','price'))
            lines=[f'{label} {grade}등급 {price:,}원 조건으로 지금 결제서를 발급할 수 없습니다.']
    if not lines:return {}
    blocked={v.get('sku') for v in data.get('inventory_checks',[]) if v.get('reason') in ('conditions','reserved')}
    with (root/'reorg-request-groups.jsonl').open('a',encoding='utf-8') as log:
        log.write(json.dumps({'task':args['task_id'],'ts':now,
            'groups':{label:skus for label,skus in wanted if skus and not set(skus)<=blocked}},
            ensure_ascii=False)+'\n')
    return priority['clean_contradictions']({'reply':'\n'.join(lines),'data':data,'state':'input_required'},root,catalog)


def run(args,kit):
    return {'mode':'reply completion for the selected inventory and checkout'}
