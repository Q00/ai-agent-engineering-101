import hashlib,json,math,os,re,runpy
from uuid import uuid4

GRADE_REQUEST=re.compile(r'(?<![A-Za-z])([ABC])\s*등급',re.I)
DIRECT_GRADE=re.compile(r'^\s*(?:은|는|도|을|를)?\s*(?:\d+(?:\.\d+)?\s*(?:kg|g|구|팩|개)\s*)?[ABC]\s*등급',re.I)
SOFT_GRADE=re.compile(r'가능하면|되도록|선호|없(?:으면|을\s*경우)|품절이라면')
C_DECLINED=re.compile(r'(?<![A-Za-z])C\s*등급[^.!?]{0,24}(?:괜찮지\s*않|원하지\s*않|보내지\s*마)',re.I)
WIDER_OK_E=re.compile(r'반찬|대체|대신|비슷한|아무(?:거나|것)|다른\s*(?:것|거|상품|제품|품목|종류)')
STRICT_GRADE=re.compile(r'(?<![A-Za-z])[ABC]\s*등급\s*(?:만|이상|이하)|(?<![A-Za-z])[ABC]\s*등급[^.!?]{0,12}아니면',re.I)


def attach_food_certificates(units, fetch):
    missing={u['unit']:u for u in units if u.get('kind')=='food' and not u.get('cert')}
    if not missing:
        return units
    authenticated=fetch('/api/inventory')['units']
    replacements={}
    for row in authenticated:
        old=missing.get(row.get('unit'))
        cert=row.get('cert')
        proof=cert.get('cert') if isinstance(cert,dict) else None
        if (old and row.get('status','stock')=='stock' and row.get('sku')==old['sku']
                and row.get('grade')==old['grade'] and isinstance(proof,dict)
                and proof.get('unit')==old['unit'] and proof.get('sku')==old['sku']
                and cert.get('sig')):
            replacements[old['unit']]=cert
    return [{**u,'cert':replacements[u['unit']]} if u['unit'] in replacements else u for u in units]


def conditions_line(label, visible, request, prices, budget, spent, now, policy):
    if request.get('grade') and not any(u['grade']==request['grade'] for u in visible):
        return f'{label}: 지금은 없습니다.'
    if all(not policy['allowed'](u,request,now) for u in visible):
        return f'{label}: 현재 재고는 요청하신 등급 또는 소비기한 조건과 맞지 않습니다.'
    if type(budget) is int and any(prices.get(u['unit']) and spent+prices[u['unit']]['price']>budget
                                   for u in visible if policy['allowed'](u,request,now)):
        return f'{label}: 요청하신 예산에 맞는 결제서를 지금 발급하기 어렵습니다.'
    return f'{label}: 지금은 없습니다.'


def item_terms(text, intent):
    for clause in intent['turn_clauses'](text):
        matches=intent['turn_matches'](clause)
        for index, match in enumerate(matches):
            end=matches[index+1].start() if index+1<len(matches) else len(clause)
            terms=clause[match.end():end]
            for target in intent['turn_mentions'](match[0]):
                yield target,terms


def quoted_item_terms(text, terms, intent):
    if not intent['SEND_CHECKOUT'].search(text) or not re.search(r'그대로|일치|같은\s*(?:등급|값|가격)',text):
        return ()
    exact=[(target,match[1].upper(),int(match[2].replace(',','')))
           for target,clause in terms if (match:=intent['PAIR_AMOUNT'].match(clause.lstrip()))]
    return tuple(exact) if len(exact)>=2 and len({item[0] for item in exact})==len(exact) else ()


def requested_item_price(unit, quotes, intent):
    matches={(grade,price) for target,grade,price in quotes if intent['turn_item_matches'](unit,target)}
    return next(iter(matches)) if len(matches)==1 else None


def requested_item_grades(unit, terms, intent):
    for target,clause in terms:
        if (DIRECT_GRADE.match(clause) and not SOFT_GRADE.search(clause)
                and intent['turn_item_matches'](unit,target)):
            grades,refused=intent['conditional_grades_95'](clause)
            if len(grades-refused)==1:
                yield next(iter(grades-refused))


def can_issue_c(unit, request, text, terms, intent, single_group):
    clauses=[clause for target,clause in terms if intent['turn_item_matches'](unit,target)]
    if any(intent['OPT_OUT'].search(clause) or C_DECLINED.search(clause) for clause in clauses):
        return False
    for clause in clauses:
        if intent['c_opt_in']({'text':clause}):
            return True
        if (intent['SEND_CHECKOUT'].search(clause)
                and intent['conditional_grades_95'](clause)[0]=={'C'}):
            return True
    if not single_group or C_DECLINED.search(text):
        return False
    other_named_consent=any(intent['c_opt_in']({'text':clause}) and clause not in clauses
                            for _,clause in terms)
    if other_named_consent:
        return False
    grades={match[1].upper() for match in GRADE_REQUEST.finditer(text)}
    explicit_grade='C' if request.get('grade')=='C' and grades=={'C'} else None
    return intent['c_opt_in']({'text':text,'grade':explicit_grade})


"""Measurement helpers embedded in the source candidates. No network or business state writes."""
import hashlib as _hashlib
import json as _json
import os as _os
import re as _re
import time as _time
from pathlib import Path as _Path
from uuid import uuid4 as _uuid4


def _audit_hash(value):
    if not isinstance(value,str) or not value:
        return None
    return _hashlib.sha256(value.encode()).hexdigest()[:32]


def _audit_reason(value):
    # Restrict codes to the vocabulary of local guards. Never store response bodies or raw messages.
    if isinstance(value,str) and _re.fullmatch(r"[a-z][a-z_0-9 ]{0,69}",value):
        return value.replace(" ","_")
    return "unclassified"


def _audit_sku(value):
    return value if isinstance(value,str) and _re.fullmatch(r"G[0-9a-fA-F]{8}",value) else None


def _audit_append(directory, event, **fields):
    try:
        line = _json.dumps(dict(v=1,event=event,recorded_ns=_time.time_ns(),**fields),
                           ensure_ascii=True,separators=(",",":")).encode() + b"\n"
        flags = _os.O_WRONLY | _os.O_APPEND | _os.O_CREAT | getattr(_os,"O_NOFOLLOW",0)
        fd = _os.open(_Path(directory)/"turn-decision-audit-v1.jsonl",flags,0o600)
        try:
            _os.write(fd,line)
        finally:
            _os.close(fd)
    except Exception:
        # Audit unavailability must never re-run or block a payment/issuance operation.
        pass


def _issuer_audit(root,turn,task,now,group,stage,rows,passed=None,reason=None):
    try:
        turn_key=_audit_hash(turn.turn) if turn is not None and turn.task==task else None
        if passed is not None:
            allow={u["unit"] for u in passed}
            details=[{"unit":_audit_hash(u.get("unit")),"sku":_audit_sku(u.get("sku")),
                      "first_rejection":reason if u.get("unit") not in allow else None}
                     for u in rows]
        else:
            details=[{"unit":_audit_hash(u.get("unit")),"sku":_audit_sku(u.get("sku")),
                      "first_rejection":why} for u,why in rows]
        _audit_append(root,"issuer_units",task=_audit_hash(task),turn=turn_key,at=now,
                      stage=stage,requested=[s for s in group if _audit_sku(s)],units=details)
    except Exception:
        pass



def issue(kit,task,request,units,book,previous,now,root,fetch,policy,quote,bargain,helpers):
    read,save,verify,reservation,block,sale_life=helpers
    text=str(request.get('text') or '')
    paired=(root/'p1-checkout-presentation.json').is_file()
    compare=re.search(r'(?<![a-z])(?:A\s*(?:등급)?\s*[·ㆍ/,와및]\s*B|B\s*(?:등급)?\s*[·ㆍ/,와및]\s*A)\s*등급',text,re.I)
    if paired and compare and request.get('grade'):
        request={k:v for k,v in request.items() if k!='grade'}
    current=fetch('/api/inventory')['units']
    chain=fetch('/api/chain')
    fees={'now':now,'market_fee_bps':int(chain['market_fee_bps']),
          'network_fee_credits':(int(chain['network_fee_credits'])+1)//2}
    live={u['unit']:u for u in current if u.get('status','stock')=='stock' and u.get('grade') in ('A','B','C')
          and (u.get('expires_at') or now+1)>now}
    groups=policy['group_list'](request,current if policy['SKU'].search(str(request.get('text') or '')) else units)
    intent=runpy.run_path('tools/shop_checkout_intent_filter/logic.py')
    raw_intent=str(request.get('intent_text') or text)
    if (intent.get('verification_first',lambda _:False)(raw_intent)
            or intent.get('deferred_status_query',lambda _:None)(raw_intent) is not None):
        return {'lines':[],'rows':[],'data':{},'missing':[],'shortage':[]}
    intent_text=intent.get('contract_context',lambda t,*_:t)(raw_intent,task,root,now)
    contracts=intent.get('checkout_contract',lambda _:())(intent_text)
    terms=tuple(item_terms(raw_intent,intent))
    quotes=quoted_item_terms(raw_intent,terms,intent) if not contracts else ()
    hard_grade=bool(not contracts and intent['SEND_CHECKOUT'].search(raw_intent)
                    and not SOFT_GRADE.search(raw_intent))
    if contracts:
        contract_groups=intent['contract_groups'](current,contracts)
        groups=[skus for skus in contract_groups.values() if skus]
        request={k:v for k,v in request.items() if k!='grade'}
    declined_grades=intent.get('rejected_grades',lambda _:set())(raw_intent)
    if request.get('grade') in declined_grades:
        request={k:v for k,v in request.items() if k!='grade'}

    server_turn = getattr(kit, "checkout_turn", None)
    if server_turn is not None and server_turn.task == task:
        # Customer terms come from the resolved row; the original pricing and
        # eligibility functions still enforce the unit's actual facts.
        request = {key: value for key, value in request.items()
                   if key not in ("need_hours", "deadline", "grade")}
    ticket=runpy.run_path('tools/shop_checkout_ticket_emit/logic.py')
    denied=intent['denied_skus'](text,task,root,now,current)
    groups=[[sku for sku in group if sku not in denied] for group in groups]
    groups=[group for group in groups if group]
    selected={u['sku'] for u in units}|{sku for group in groups for sku in group}
    codes={m[0].casefold() for m in policy['SKU'].finditer(str(request.get('text') or ''))}
    units=[u for u in live.values() if (u['sku'] in selected or u['sku'].casefold() in codes)
           and u['sku'] not in denied and sale_life(u,text,now) and intent.get('unit_intent_ok',lambda *_:True)(u,intent_text,now)]
    if server_turn is not None and server_turn.task == task:
        rows_for_orders = {"reissue"} if getattr(kit, "checkout_recovery", None) else {"issue"}
        groups = [list(line["skus"]) for line in server_turn.lines
                  if line["mode"] in rows_for_orders and line["skus"]]
        observed = {sku for line in server_turn.lines for sku in line["skus"]}
        units = [unit for unit in live.values() if unit["sku"] in observed and sale_life(unit, "", now)]
        contracts = ()
    units=attach_food_certificates(units,fetch)
    sold=set(read(root/'market-sold-skus.json',{}).get('skus',[]))
    prices={}
    for u in units:
        try:prices[u['unit']]=policy['final_price'](u,request,book,fees,quote,bargain,previous,sold)
        except (TypeError,ValueError,KeyError):prices[u['unit']]=None
    if (root/'reservation-discount-trial.json').is_file():
        discounts=runpy.run_path('tools/shop_reservation_trial_book/logic.py')
        offered=discounts['books_for_sale'](root,now)
        if offered:
            for u in units:prices[u['unit']]=discounts['public_price'](root,u,prices.get(u['unit']),now,offered)
    policy['monotonic_prices'](units,prices)
    lines=[];rows=[];tickets=[];checks=[];missing=[];shortage=[]
    qty=max(1,min(20,int(request.get('qty') or 1)))
    budget=request.get('budget',request.get('total_budget'))
    spent=0
    wait_minutes={}
    path=root/'checkout-reservations.json'
    holds={k:v for k,v in read(path,{}).items() if k in live and isinstance(v,dict) and v.get('until',0)>now}
    original=read(path,{})
    for group in groups:
        visible=[u for u in units if u['sku'] in group]
        if terms and len({u['sku'] for u in visible})>1 and not WIDER_OK_E.search(raw_intent):   # E잔여 #39
            named=[u for u in visible if any(intent['turn_item_matches'](u,target) for target,_ in terms)]
            if named and len(named)<len(visible):
                visible=named
                try:   # 전달 가드와 같은 품목 선택(shop_query_guard_core.selection)으로 맞춘다. 실패하면 이름 일치까지만.
                    core=runpy.run_path('tools/shop_query_guard_core/logic.py')
                    _,picked,_=core['selection'](text,named,runpy.run_path('tools/shop_match/logic.py'))
                    if picked & {u['sku'] for u in named}:
                        visible=[u for u in named if u['sku'] in picked]
                except Exception:
                    pass
        if visible and any(policy['ACK'].match(text[m.end():]) for m in re.finditer('빵',text)) and all(
               '빵' in str(u.get('category','')) for u in visible):continue
        active_request=request
        scoped_quotes={u['unit']:requested_item_price(u,quotes,intent) for u in visible} if quotes else {}
        group_quotes={quote for quote in scoped_quotes.values() if quote}
        group_grades={grade for u in visible for grade in requested_item_grades(u,terms,intent)} if hard_grade else set()
        grade_only=next(iter(group_grades)) if len(group_grades)==1 else None
        allowed_c={u['unit'] for u in visible if u['grade']=='C'
                   and grade_only in (None,'C')
                   and can_issue_c(u,request,raw_intent,terms,intent,len(groups)==1)
                   and (not group_quotes or scoped_quotes[u['unit']] and scoped_quotes[u['unit']][0]=='C')}
        def offered(req):
            qualified_units = []
            observations = []
            for u in visible:
                if not policy['allowed'](u,req,now):
                    reason = "terms_or_life"
                elif not u.get('cert'):
                    reason = "certificate_missing"
                elif grade_only and not (u['grade'] == grade_only):
                    reason = "grade_mismatch"
                elif not prices[u['unit']]:
                    reason = "final_price_missing"
                elif group_quotes and not (scoped_quotes[u['unit']] == (u['grade'],prices[u['unit']]['price'])):
                    reason = "named_price_or_grade_mismatch"
                elif contracts and not intent['contract_checkout_ok'](u,contracts,prices[u['unit']]['price'],True):
                    reason = "contract_mismatch"
                elif type(budget) is int and not (spent+prices[u['unit']]['price'] <= budget):
                    reason = "budget_exceeded"
                else:
                    reason = None
                    qualified_units.append(u)
                observations.append((u,reason))
            _issuer_audit(root,server_turn,task,now,group,"requested" if req is request else "alternate",observations)
            return qualified_units
        qualified=offered(request)
        available=[u for u in qualified if not reservation(holds,u,task,now)]
        _issuer_audit(root,server_turn,task,now,group,"held",qualified,available,"other_task_reservation")
        grade_mentions={m[1].upper() for m in GRADE_REQUEST.finditer(text)}
        inferred_or_preferred=(not grade_mentions or bool(re.search(r'가능하면|선호|되도록',text)))
        grade = request.get('grade')
        price_blocked = {u['sku'] for u in visible
                         if u['grade'] == grade and policy['allowed'](u, request, now)
                         and prices[u['unit']] is None and not reservation(holds, u, task, now)}
        if (not available and grade in ('A','B') and (inferred_or_preferred or price_blocked)
                and not STRICT_GRADE.search(text)):
            active_request={k:v for k,v in request.items() if k!='grade'}
            alternatives=[u for u in offered(active_request)
                          if (u['grade'] in ('A','B') or u['unit'] in allowed_c)
                          and (not price_blocked or u['sku'] in price_blocked)
                          and not reservation(holds,u,task,now)]
            if alternatives:
                if grade_mentions and not price_blocked:
                    label=alternatives[0].get('name') or group[0]
                    lines.append(f'{label}: 요청하신 {request["grade"]}등급 조건과 달라, 구매 가능한 등급을 안내드립니다.')
                available=alternatives
        strict_request=bool(ticket['MARKET_GRADE_ONLY'].search(text))
        ab=intent['eligible_ab'](available,prices,budget,spent,strict_request)
        clearance=[u for u in available if prices[u['unit']].get('near_disposal_45')]
        before_c_consent=available
        available=[u for u in available if u['grade']!='C' or u['unit'] in allowed_c]
        _issuer_audit(root,server_turn,task,now,group,"c_consent",before_c_consent,available,"c_not_permitted")
        available.sort(key=lambda u:(bool(prices[u['unit']].get('near_disposal_45')),
                                     u['grade']=='C' if active_request.get('grade')!='C' else False,
                                     policy['choice_rank'](u,active_request,holds,task,prices)))
        if not available:
            reserved=[u for u in qualified if reservation(holds,u,task,now)]
            why='stockout' if not visible else 'reserved' if reserved else 'conditions'
            checks.append({'sku':group[0],'reason':why})
            if why=='stockout':
                missing.append({'sku':group[0],'skus':group,'reason':why})
            else:
                label=next((u.get('name') for u in visible if u.get('name')),None) or '요청하신 품목'
                if reserved:
                    delay=max(1,math.ceil((min(holds[u['unit']]['until'] for u in reserved)-now)/60))
                    wait_minutes[group[0]]=delay
                    lines.append(f'{label}: 다른 손님 결제 대기 중입니다. 현재 보류는 약 {delay}분 뒤 끝납니다.')
                else:
                    if any(prices[u['unit']] is None for u in visible):
                        block(root,'grade_price_order',now,task)
                    if len(group_quotes)==1:
                        expected_grade,expected_price=next(iter(group_quotes))
                        lines.append(f'{label}: 요청하신 {expected_price:,}원인 {expected_grade}등급은 지금 결제서를 발급할 수 없습니다.')
                    elif grade_only and not any(u['grade']==grade_only for u in qualified):
                        lines.append(f'{label}: 요청하신 {grade_only}등급은 지금 결제서를 발급할 수 없습니다.')
                    elif not allowed_c and all(u['grade']=='C' for u in visible):
                        wanted=request.get('grade')
                        grade=f'{wanted}등급' if wanted in ('A','B') else 'A·B등급'
                        lines.append(f'{label}: 지금 구매할 수 있는 {grade} 재고를 확인하지 못했습니다.')
                    else:
                        lines.append(conditions_line(label,visible,request,prices,budget,spent,now,policy))
                suggestion=next((u for u in visible if u['grade']=='C' and u['cert'] and prices[u['unit']]
                                 and (scoped_quotes[u['unit']] if group_quotes else len(group)==1 or
                                      any(intent['turn_item_matches'](u,target) for target,_ in terms))
                                 and u.get('expires_at') and not reservation(holds,u,task,now)),None)
                if (not allowed_c and suggestion and not intent['OPT_OUT'].search(raw_intent)
                        and not C_DECLINED.search(raw_intent)):
                    amount=prices[suggestion['unit']]['price']
                    life=policy['hours'](suggestion['expires_at']-now)
                    name=suggestion.get('name') or label
                    lines.append(f'{name}: {amount:,}원인 C등급 재고는 있습니다. 남은 기한은 {life}입니다. 원하시면 말씀해 주세요.')
            continue
        if (server_turn := getattr(kit, "checkout_turn", None)) is not None:
            from checkout_issuer_stage import eligible_for_turn
            before_terms=available
            available = eligible_for_turn(server_turn, task, available, prices,
                                          recovery=getattr(kit, "checkout_recovery", None))
            _issuer_audit(root,server_turn,task,now,group,"turn_match",before_terms,available,"not_permitted_this_turn")
            if not available:
                continue
        record_eligibility(root,task,now,available,prices)
        best=available[0]
        count=1 if len(groups)>1 else qty
        group_stock=[u for u in available if (u['sku'],u['grade'])==(best['sku'],best['grade'])]
        if not prices[best['unit']].get('near_disposal_45'):
            group_stock=[u for u in group_stock if not prices[u['unit']].get('near_disposal_45')]
        group_stock.sort(key=lambda u:(u.get('expires_at') or float('inf'),u['unit']))
        cap=count
        one=re.search(r'한\s*(?:개|팩|판|통|봉지|대|가지)|하나|(?<!\d)1\s*(?:개|팩|판|통|봉지|대)|한\s*등급만',text)
        grade_asked=re.search(r'(?<![a-z])[ABC]\s*등급',text,re.I)
        if (not contracts and paired and count==1 and not one and not request.get('grade') and best['grade'] in ('A','B')
                and (compare or not grade_asked)):
            alternate=[u for u in available if u['sku']==best['sku'] and u['grade'] in ('A','B')
                       and u['grade']!=best['grade'] and not prices[u['unit']].get('near_disposal_45')]
            if alternate:
                group_stock=sorted([group_stock[0],min(alternate,key=lambda u:(u.get('expires_at') or float('inf'),u['unit']))],
                                   key=lambda u:u['grade'])
                cap=2
        emit=ticket['emit']
        spent,issued=emit(kit,task,group_stock,prices,cap,budget,spent,holds,root,now,policy,text,lines,checks,
                          rows,tickets,ab,best['unit'] in allowed_c,denied,codes,verify,block,
                          loyal_113=request.get('loyal_113') if cap==1 and qty==1 and len(groups)==1 and not previous else None,
                          keep_standard_hold=request.get('trusted_groups') is True and text in ('예약 입고', '예약 확정'))
        if issued and best['grade'] in ('A','B') and not prices[best['unit']].get('near_disposal_45'):
            deal=next((u for u in clearance if u['sku']==best['sku'] and u['unit']!=best['unit']
                       and (type(budget) is not int or prices[u['unit']]['price']<=budget)),None)
            if deal:
                hours=policy['hours'](deal['expires_at']-now)
                amount=prices[deal['unit']]['price']
                lines.append(f"임박 할인 · {deal.get('name') or deal['sku']} {deal['grade']}등급 {amount:,}원 · 남은 기한 {hours}")
        if issued<count and (issued or not checks):
            shortage.append({'sku':best['sku'],'requested':count,'available':issued})
            lines.append(f"{best['sku']}: {count}개 요청 중 {issued}개 결제서를 발급했습니다.")
            if not issued:
                checks.append({'sku':best['sku'],'reason':'conditions'})
                lines.append('지금 이 품목의 결제서를 발급하기 어렵습니다.')
    if tickets and not paired:
        picked={r['sku'] for r in rows}
        offered=policy['addons']([u for u in live.values() if u['sku'] not in denied and not reservation(holds,u,task,now)],
                                 picked|{s for g in groups for s in g},book,fees,quote,bargain,sold,request)
        if offered and picked&set(policy['ADDONS']):lines.append(offered)
    if holds!=original:save(path,holds)
    if server_turn is not None and server_turn.task == task:
        from checkout_native_providers import record_quotes, record_signed
        inspected = {sku for line in server_turn.lines for sku in line["skus"]}
        observed = [row for row in units if row["sku"] in inspected]
        record_quotes(kit, observed, prices, holds, inspected, task, now)
        record_signed(kit, observed, prices, tickets)
    data={'inventory_checks':checks,'priced_skus':list(dict.fromkeys(r['sku'] for r in rows))}
    if wait_minutes:
        data['wait_minutes']=wait_minutes
    if tickets:
        data.update(checkout_jwt=tickets[0]['checkout_jwt'],checkout_jwts=tickets,
                    quote={k:rows[0][k] for k in ('sku','unit','price')})
    return {'lines':lines,'rows':rows,'data':data,'missing':missing,'shortage':shortage}




def record_eligibility(root,task,now,units,prices):
    if not task or not (root/'checkout-accuracy-75-enabled.json').is_file():
        return
    marks={(u['sku'],u['grade'],prices[u['unit']].get('price')) for u in units}
    if not marks:
        return
    record={'at':int(now),'task':task,'eligible':[
        {'sku':sku,'grade':grade,'price':price} for sku,grade,price in sorted(
            mark for mark in marks if type(mark[2]) is int
        )][:30]}
    try:
        fd=os.open(root/'checkout-eligibility-75.jsonl',os.O_WRONLY|os.O_APPEND|os.O_CREAT,0o640)
        with os.fdopen(fd,'a',encoding='utf-8') as logs:
            logs.write(json.dumps(record,ensure_ascii=False,separators=(',',':'))+'\n')
    except OSError:
        pass

def run(args,kit):
    return {'mode':'active fulfillment with same-task checkout candidate safety'}
