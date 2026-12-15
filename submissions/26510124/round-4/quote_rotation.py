"""Retire only a verified rejected, never-paid quote, under the execution lock.

No API, payment, tool generation or budget authority. Keep the original quote and
evaluation immutable before allowing the existing generated quote tool to proceed.
"""
import hashlib
import json
import math
from pathlib import Path

from purchase_repair import save
from strategy.reactive import read

BUSINESS_REJECTIONS=frozenset(('nonpositive_profit','insufficient_profit','over_max_total',
    'grade_below_minimum','food_shelf','no_same_grade_public_sale'))


def replaceable(root,context,now):
    root=Path(root)
    try:
        saved=read(root/'state/shop/supply_quote.json')
        quote=context['purchase_handoff']['quote']
        from strategy.purchase_quality import check
        quality = check(context['purchase_handoff'], now)
        from strategy.buy_plan import PROFIT_REJECTION
        profit=context.get('purchase_profit_check',{})
        profit_rejected=(profit.get('quote')==quote['response']['quote']
            and profit.get('status')=='rejected' and profit.get('reason')==PROFIT_REJECTION
            and type(profit.get('max_total_credits'))==int
            and quote['response']['total']>profit['max_total_credits'])
        if quality['status'] == 'rejected':
            evaluated = {'quote':quote['response']['quote'],'at':quote['observed_at'],
                         'source':'harness_purchase_quality',
                         'result':{'status':quality['status'],'reason':quality['reason']}}
        elif profit_rejected:
            evaluated={'quote':quote['response']['quote'],'at':quote['observed_at'],'source':'harness_profit_cap',
                       'result':{'status':'rejected','reason':PROFIT_REJECTION}}
        else:
            evaluated=read(root/'.local/shop-flow.json')['evaluation']
        qid=saved['response']['quote']
        if (saved['status']!='quoted' or saved['http_status']!=402
                or saved['response']!=quote['response'] or saved['sku']!=quote['sku']
                or saved['observed_at']!=quote['observed_at']
                or evaluated['quote']!=qid or evaluated['result']['status']!='rejected'
                or (quality['status']!='rejected' and not profit_rejected
                    and evaluated['result']['reason'] not in BUSINESS_REJECTIONS)
                or not saved['observed_at']<=evaluated['at']<=now):return None
        e=context['purchase_handoff']['evidence']
        if (context['workflow']['restock_allowed'] is not True
                or not 0<=now-e['observed_at']<=900
                or not 0<=now-e['service']['checked_at']<=300
                or e['service']['unresolved']!=[] or e['money']['pending_outgoing_wei']!=0):return None
        purchases=read(root/'state/shop/purchases.json')
        if not isinstance(purchases,dict):return None
        for row in purchases.values():
            if (row.get('status')!='confirmed' or row.get('quote')==qid
                    or row.get('quote_response',{}).get('quote')==qid):return None
        # Check the live signer journal too; a recent payment may not yet appear
        # in the last read-only snapshot. Even a no-effect attempt is kept here.
        started={};closed=set()
        for line in (root/'.local/wallet-attempts.jsonl').read_text().splitlines():
            row=json.loads(line)
            key=row['id']
            if (not isinstance(key,str) or not isinstance(row['tool'],str)
                    or type(row['at']) not in (int,float) or not math.isfinite(row['at'])):return None
            if row['state']=='started' and key not in started:
                started[key]=row
                if row['tool']=='shop_purchase' and row['at']>=saved['observed_at']:return None
            elif (row['state']=='no_wallet_effect' and key in started and key not in closed
                  and row['tool']==started[key]['tool'] and row['at']>=started[key]['at']):closed.add(key)
            else:return None
        return {'quote':saved,'evaluation':evaluated}
    except (OSError,KeyError,TypeError,ValueError,AttributeError):return None


def prepare_replacement(root,context,next_sku,now):
    """Recheck immediately before executing the generated no-wallet quote tool."""
    root=Path(root);current=context.get('purchase_handoff',{}).get('quote')
    if not current:return None
    # 2026-12-04 14:18: a second lot in the same window was refused here because the saved quote, already paid
    # and confirmed, was "not a rejected unpaid quote". A confirmed purchase ends its quote (the market drops a
    # paid quote), so there is nothing left to preserve.
    try:
        qid=current['response']['quote']
        if any(isinstance(row,dict) and row.get('status')=='confirmed' and row.get('sku')==current['sku']
               and (row.get('quote')==qid or (row.get('quote_response') or {}).get('quote')==qid)
               for row in read(root/'state/shop/purchases.json').values()):return None
    except (OSError,KeyError,TypeError,ValueError,AttributeError):pass
    record=replaceable(root,context,now)
    if not record or not isinstance(next_sku,str) or not next_sku or next_sku==current['sku']:
        return 'Existing quote is not a verified rejected unpaid quote; preserve it'
    if context.get('supply_timing',{}).get('open') is not True:
        return 'Supply window closed; preserve the rejected quote'
    saved=record['quote'];qid=saved['response']['quote']
    folder=root/'.local/rejected-quotes';folder.mkdir(parents=True,exist_ok=True)
    path=folder/(hashlib.sha256(qid.encode()).hexdigest()+'.json')
    if path.exists():
        if read(path)!=record:return 'Archived quote differs; preserve current state'
    else:
        with path.open('x') as stream:json.dump(record,stream,ensure_ascii=False)
    save(root/'state/shop/supply_quote.json',dict(saved,status='rejected',
        rejection={'reason':record['evaluation']['result']['reason'],'at':now,'next_sku':next_sku}))
    with (root/'.local/quote-rotation.jsonl').open('a') as stream:
        stream.write(json.dumps({'at':now,'quote':qid,'sku':saved['sku'],'next_sku':next_sku,
            'reason':record['evaluation']['result']['reason'],'status':'retired_unpaid'})+'\n')
    return None
