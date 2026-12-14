import fcntl, hashlib,json,re,runpy

WAIT='찾으시는 품목이나 포장을 한 번만 더 말씀해 주세요.'
PLAN='_r4_ai_plan'


def keep(root,reader,scope,task,text,proof,now):
    path=root/scope['SCOPES']
    query=hashlib.sha256(text.strip().encode()).hexdigest()
    with (root/'mini-understanding'/'approval.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        old=reader['read'](path,{})
        active={k:v for k,v in old.items() if now-70<=v.get('at',0)<=now+2}
        active.update({r['digest']:{**r,'query':query} for r in proof})
        reader['write'](path,active)
        with (root/'mini-understanding-checkout.jsonl').open('a',encoding='utf-8') as f:
            for r in proof:
                f.write(json.dumps({**r,'at':now,'source':'mini','inventory_group_valid':True},ensure_ascii=False)+'\n')


def a_b_alternatives(plan,items,scope,intent,card):
    category=plan['category']
    if category not in scope['FOOD'] or category in ('술','소주','맥주'):
        return []
    choices=[]
    rejects=intent['refused_labels'](plan['rejects'])
    for alt in plan['accepted_alts']:
        if category=='생선' and alt!='생선':
            continue
        skus={k for k,v in items.items() if scope['category_matches'](v,alt) and k not in plan['matching']
              and not any(x in intent['compact'](v.get('name')) for x in rejects)}
        if skus:
            choices.append({**plan,'item':alt,'category':alt,'matching':skus,'grade':'AB','quantity':1})
    if card and not plan['accepted_alts']:
        for sku in card.get('top3_skus',[]):
            row=items.get(sku,{})
            if category=='생선' and ('신선생선' not in str(row.get('category') or '')
                                    or not scope['category_matches'](row,'생선')):
                continue
            if row.get('kind')=='food' and sku not in plan['matching'] and not any(x in intent['compact'](row.get('name')) for x in rejects):
                choices.append({**plan,'item':row['name'][:45],'matching':{sku},'grade':'AB','quantity':1})
    return choices


def run_quote(root,now,args,plans,items,text,task,arm,card,model,original,reader,scope,intent,prefs,prices):
    delivery, tickets, lines, checks, reorder = [], [], [], [], []
    cap=prices['MAXIMUM'].search(text)
    exact=prices.get('ASKED_AMOUNT')
    asked=exact.search(text) if exact else None
    budget=int((cap[1] or cap[2]).replace(',','')) if cap else int(asked[1].replace(',','')) if asked else None
    def quote(plan, extra=False):
        plan=prefs['prefer'](plan,card,model,text,extra)
        matching={sku for sku in plan['matching']
                  if sku in items and not checkout['latest_stock_failure'](items[sku],text)}
        matching={sku for sku in matching if not checkout['request_failure_77'](items[sku],last)}
        matching-={r['sku'] for r in delivery}
        limits=[n for n in (budget,plan.get('price_cap')) if type(n) is int]
        limit=min(limits) if limits else None
        if not matching or limit==0:
            return {},[]
        if (grade:=checkout['scoped_fish_grade'](text)) and all(
                checkout['is_fresh_fish'](items[sku]) for sku in matching):
            plan={**plan,'grade':grade}
        body={**plan,'matching':sorted(matching),'budget':limit}
        result=original({**args,'text':intent['order_text'](plan),PLAN:body}) or {}
        return result,scope['proofs'](result,task,[{**plan,'matching':matching}],now)
    def take(ans,proofs):
        nonlocal budget
        batch=(ans.get('data') or {}).get('checkout_jwts') or []
        delivery.extend(proofs)
        tickets.extend(batch)
        if budget is not None:
            budget=max(0,budget-sum(scope['payload'](ticket['checkout_jwt'])['price'] for ticket in batch))
    checkout=runpy.run_path('tools/shop_checkout_intent_filter/logic.py')
    last=checkout['last_purchase_77'](text)
    boundary=checkout['order_boundary'](text)
    terms=checkout['checkout_contract'](text)
    stock=list(items.values())
    if not boundary and positive_fruit_request(text,checkout):
        boundary=('order',('fruit',))
    trusted=sorted(checkout['boundary_members'](text,boundary,stock)
                   if boundary and boundary[0]!='refund' else
                   {sku for skus in checkout['contract_groups'](stock,terms).values() for sku in skus}
                   if terms else ())
    refused=sorted(checkout['named_declines'](text,stock,set()))
    stockout57=(root/'stockout-57-policy.json').is_file()
    already=False
    history=root/'mini-understanding-arm.jsonl'
    if card and history.is_file():
        with history.open('rb') as log:
            log.seek(max(0,history.stat().st_size-64000))
            if log.tell():
                log.readline()
            latest=log.read().decode('utf-8',errors='ignore').splitlines()
        marker=hashlib.sha256(task.encode()).hexdigest()
        for line in latest:
            if marker in line:
                entry=json.loads(line)
                if entry.get('repurchase'):
                    already=True
                    break
    for plan in plans:
        ans,valid=quote(plan)
        findings=(ans.get('data') or {}).get('inventory_checks') or []
        if valid:
            for row in valid:
                row['interpretation']={'selected_by':'model_item','model_sku':row['sku'],
                      'model_category':plan['category'],'trusted_request_skus':trusted,
                      'explicitly_rejected':refused}
            take(ans,valid)
            lines.append(str(ans.get('reply') or ''))
            if plan.get('catalog_category') and reader.get('remember'):
                reader['remember'](root,task,{**plan,'sold_category':True},{plan['category']},int(now))
            continue
        checks.extend(findings)
        if valid is None or budget==0 or any(r.get('reason') in ('reserved','conditions') for r in findings):
            lines.append(str(ans.get('reply') or '') if valid is not None and ans.get('reply') else
                         f"{plan['item']}는 요청하신 조건으로 결제서를 드리기 어려워요.")
            continue
        lines.append(f"{plan['item']}는 없어요.")
        if stockout57 or len(plans)!=1 or last and (last['codes'] or last['families'] or last['closed']):
            continue
        for alternate in a_b_alternatives(plan,items,scope,intent,card):
            substitute,verified=quote(alternate,True)
            if not verified:
                continue
            take(substitute,verified)
            sku=verified[0]['sku']
            lines[-1]+=f" 대신 {items[sku]['name'][:45]}는 어떠세요?"
            lines.extend(x for x in str(substitute.get('reply') or '').splitlines() if '있습니다' not in x and '있어요' not in x)
            break
    due_eligible=not stockout57 or now < 1795879200
    extra=prefs['due_sku'](card,model,text,{s for plan in plans for s in plan['matching']}|{o['sku'] for o in delivery}) if due_eligible else None
    if extra and plans and all(plan.get('category')=='생선' for plan in plans):
        extra_row=items.get(extra,{})
        if ('신선생선' not in str(extra_row.get('category') or '')
                or not scope['category_matches'](extra_row,'생선')):
            extra=None
    if extra and not already and plans and not (last and (last['codes'] or last['families'])) and items.get(extra,{}).get('kind')=='food':
        plan={'item':items[extra]['name'][:45],'matching':{extra},'quantity':1,'grade':'AB','life_hours':None}
        ans,valid=quote(plan,True)
        if valid:
            take(ans,valid)
            amount=scope['payload'](tickets[-1]['checkout_jwt'])['price']
            lines.append(f"지난번 사신 {items[extra]['name'][:40]}도 오늘 {amount:,}원에 있어요. 결제서를 같이 드립니다.")
            reorder=[v['digest'] for v in valid]
    if delivery:
        keep(root,reader,scope,task,text,delivery,int(now))
    reply='\n'.join(x for x in lines if x) or WAIT
    reply_hash=hashlib.sha256(' '.join(reply.split()).encode()).hexdigest()
    with (root/'mini-understanding-reply-outcomes.jsonl').open('a',encoding='utf-8') as stream:
        stream.write(json.dumps({'at':int(now),'visit':hashlib.sha256(task.encode()).hexdigest(),
                     'model_applied':True,'reply_hash':reply_hash,
                     'parsed':[{k:plan[k] for k in ('category','grade','quantity','pack','life_hours')}
                               for plan in plans]})+'\n')
    with (root/'mini-understanding-arm.jsonl').open('a',encoding='utf-8') as stream:
        stream.write(json.dumps({'at':int(now),'arm':arm,'visit':hashlib.sha256(task.encode()).hexdigest(),
                     'digests':[r['digest'] for r in delivery],'repurchase':reorder})+'\n')
    reader['app_log'](root,{'at':int(now),'source':'mini','outcome':'verified' if delivery else 'no_ticket','items':len(delivery)})
    data={'inventory_checks':checks}
    if tickets:
        data.update(checkout_jwt=tickets[0]['checkout_jwt'],checkout_jwts=tickets,
                    priced_skus=list(dict.fromkeys(x['sku'] for x in delivery)))
    return {'reply':reply,'data':data,'state':'input_required','_r4_ai_understood':True}


def run(args,kit):
    return {'mode':'trusted catalogue, cohort guards and verified repurchase checkout'}

FRUIT_REQUEST = re.compile(
    r'(?:과일.{0,23}(?:사려|사고|사고자|구매|재고|찾|판매|있(?:나|습|을|어요)|결제서)|'
    r'(?:재고|판매|찾는).{0,15}과일|^\s*(?:신선한\s*)?과일[?.!\s]*$)')
OTHER_FOOD = re.compile(
    r'김치|계란|달걀|유정란|두부|채소|야채|나물|쌀|현미|우유|두유|요거트|생선|'
    r'가자미|고등어|커피|보리차|둥굴레|라면|국수|파스타|휴지|세제|생수|견과|냉장고|'
    r'고기|햇반|빵|치즈|과자|김밥|반찬')
FRUIT_JOIN = re.compile(r'과일\s*(?:이랑|랑|하고|과(?!일)|와|도)|같이|함께|및|둘\s*다')


def positive_fruit_request(text,checkout):
    clauses=[part for part in checkout['CLAUSES'].split(text)
             if not checkout['REPLACEMENT_REFUSAL'].search(part)]
    positive = [part for part in clauses if not checkout['REFUSED'].search(part)]
    return (any(FRUIT_REQUEST.search(part) for part in positive)
            and not any(OTHER_FOOD.search(part) or FRUIT_JOIN.search(part) for part in positive))



