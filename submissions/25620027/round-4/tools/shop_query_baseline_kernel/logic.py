import json, re, runpy
from pathlib import Path
import httpx

def deliver(args,kit,now,fetch,root,scope,matcher,fulfill,policy,quote,bargain,recovery,helpers):
    info,responds,visit_variant,named_c_policy,mod,GRADE,ONLY,ASK_SMALL=helpers
    text=str(args.get('text') or '')
    ai=args.get('_r4_ai_plan')
    facts=mod('shop_query_answer_facts')
    explicit_products=facts['explicit_products']
    supplemental_groups=facts['supplemental_groups']
    availability_label=facts['availability_label']
    preview_prices=facts['preview_prices']
    DISPLAY_ASK,NON_ORDER=facts['DISPLAY_ASK'],facts['NON_ORDER']
    safety=mod('shop_checkout_guard')
    preview=bool(DISPLAY_ASK.search(text) and NON_ORDER.search(text))
    if not args.get('task_id') or not responds(text) and not preview:return {}
    if safety.get('NO_CHECKOUT') is not None and safety['NO_CHECKOUT'].search(text) and not preview:return {}
    intent=mod('shop_checkout_intent_filter')
    selected_contract=(intent.get('washed_rice_selection',lambda _:None)(text)
                       or intent.get('explicit_gt_pack',lambda _:None)(text))
    requested=[] if selected_contract else explicit_products(text)
    fresh=not ai and bool(scope.get('fresh_meal') and scope['fresh_meal'](text))
    multi=not ai and len(requested)>1
    inventory=fetch('/api/inventory')['units']
    catalog=info(fulfill,root/'catalog_index.json',{}).get('items',{})
    if not isinstance(catalog,dict):catalog={}
    focus=runpy.run_path('tools/shop_named_focus/logic.py')
    focused=None if ai or multi or fresh or selected_contract else focus['current_focus'](text,[*catalog.values(),*inventory])
    if focused:
        text=focus['focus_text'](focused)
    live=[u for u in inventory if u.get('status','stock')=='stock' and u.get('grade') in ('A','B','C')
          and (u.get('expires_at') or now+1)>now]
    if ai:
        unfiltered=live
        if ai.get('avoid_c'):
            live=[u for u in live if u['grade']!='C']
        if ai.get('avoid_before_hours'):
            through=now+3600*ai['avoid_before_hours']
            live=[u for u in live if u.get('kind')!='food' or (u.get('expires_at') or 0)>=through]
        if ai.get('small_only'):
            small=matcher.get('small_pack')
            live=[u for u in live if small and small(u,str(u.get('category') or '').split('>')[-1].strip())]
    if 'guard_food' in safety:
        live=safety['guard_food'](text,live)
        focus=safety['requested_food'](text)
        if focus and not selected_contract and not multi and not re.search(r'계란|달걀|김치|두부|콩나물|쌈채소|시금치|취나물|가자미|고등어|생수|과일|라면|스파게티',text):
            selected=[u for u in live if any(safety['food_matches'](u,label,key) for label,key in focus)]
            if not selected:
                return {'reply':'·'.join(label for label,_ in focus)+' 상품은 지금 없습니다.',
                        'state':'input_required'}
            live=selected
            permitted={u['sku'].casefold() for u in live}
            text=re.sub(r'\bG[0-9a-f]{8}\b',lambda m:m[0] if m[0].casefold() in permitted else '',text,flags=re.I)
    available_inventory=live
    profile=None if ai else visit_variant(root,args['task_id'],args.get('r4_customer_profile'),now)
    if profile:
        policy=mod('customer_card_read')['profile_policy'](policy,profile,now)
    if ai:
        wanted_skus=set(ai['matching'])
        scoped=[u for u in live if u['sku'] in wanted_skus]
        allowed={u['sku'] for u in scoped}
        fixed=set(allowed)
        groups={ai['item']:sorted(allowed)}
    else:
        fixed,allowed,groups=scope['choose'](text,live,matcher,list(catalog.values()))
        if multi or preview:
            groups=supplemental_groups(text,requested,live,groups,matcher)
            allowed={sku for group in groups.values() for sku in group}
    hits=set()
    if (root/'checkout-suppression-policy.json').is_file():
        bridge=mod('shop_suppression_scope')
        original_groups,original_allowed=groups,set(allowed)
        fixed,allowed,groups,live,hits=bridge['suppress_scope'](
            fixed,allowed,groups,live,catalog,bridge['suppression_items'](root,now))
        if 'no_replacement' in safety:
            allowed &= original_allowed
            groups=safety['no_replacement'](original_groups,groups,allowed)
    if not groups:return {}
    if not preview and not hits and not profile and not fixed and not fresh and len(groups)<2 and not ASK_SMALL.search(text):return {}
    known={u['sku'] for u in live}
    wanted=[(label,[s for s in skus if s in known]) for label,skus in groups.items()]
    missing=[label for label,skus in wanted if not skus]
    choices=[skus for _,skus in wanted if skus]
    if preview:
        holds=info(fulfill,root/'checkout-reservations.json',{})
        lines=preview_prices(fetch,wanted,live,policy,quote,bargain,now,text,catalog,holds,args['task_id'])
        return {'reply':'\n'.join(dict.fromkeys(lines)),'state':'input_required'}
    if not choices:
        if ai and not hits:
            reason='conditions' if any(u['sku'] in ai['matching'] for u in unfiltered) else 'stockout'
            return {'data':{'inventory_checks':[{'sku':ai['item'],'reason':reason}]}}
        if hits or multi or fresh:
            labels=missing or [key for key,_ in wanted]
            return {'reply':'\n'.join(f"{availability_label(label,catalog,inventory)}: 지금 없습니다."
                                      for label in labels),
                    'data':{'inventory_checks':[{'sku':label,'reason':'conditions' if label in hits else 'stockout'}
                                                for label in labels]},'state':'input_required'}
        if profile:
            return {'reply':'요청하신 품목은 지금 없습니다.','data':{'inventory_checks':[
                    {'sku':label,'reason':'stockout'} for label in missing]},'state':'input_required'}
        return {}
    return mod('shop_query_answer_finish')['complete'](args, kit, now, fetch, root, matcher, fulfill, policy, quote, bargain, recovery, helpers, text, ai, focused, fixed, choices, wanted, catalog, inventory, profile, live, available_inventory, missing, hits, availability_label)

def run(args,kit):
    return {'mode':'operating rules for candidate and ordinary checkout'}
