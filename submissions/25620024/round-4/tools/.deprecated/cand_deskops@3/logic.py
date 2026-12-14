import time
_ns={'__name__':'_original_deskops'}
exec(compile(open('tools/deskops/logic.py',encoding='utf-8').read(),'tools/deskops/logic.py','exec'),_ns)
_original_run=_ns['run']

def _followups(rows):
    out=[]
    for r in rows if isinstance(rows,list) else []:
        if not isinstance(r,dict): continue
        # Accept normalized records or A2A-style message histories.
        if r.get('answered') or r.get('replied') or r.get('paid') or r.get('completed'): continue
        asked_other = r.get('asked_other_stock') or r.get('different_stock') or r.get('other_inventory')
        if not asked_other:
            text=' '.join(str(r.get(k,'')) for k in ('text','message','request','customer_text')).lower()
            asked_other=any(x in text for x in ('다른 재고','다른 상품','다른 물건','other stock','another'))
        if not asked_other: continue
        if not (r.get('quote_id') or r.get('quote') or r.get('quoted') or r.get('after_quote')): continue
        if r.get('reply') or r.get('response') or r.get('tx_hash') or r.get('payment'): continue
        out.append({'customer':r.get('customer') or r.get('from') or r.get('claimed_from'),
                    'sku':r.get('sku') or r.get('requested_sku'),
                    'name':r.get('name') or r.get('item_name'),
                    'quote_id':r.get('quote_id') or (r.get('quote') if isinstance(r.get('quote'),str) else None),
                    'created_at':r.get('created_at') or r.get('timestamp') or r.get('time') or 0})
    out.sort(key=lambda x: str(x.get('created_at',0)))
    return out[:3]

def run(args,kit):
    if args.get('op')!='list_unanswered_quote_followups': return _original_run(args,kit)
    rows=args.get('conversations',args.get('history',args.get('rows',[])))
    return {'items':_followups(rows)}
