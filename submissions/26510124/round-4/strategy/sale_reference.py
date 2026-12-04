"""Independent verification of the generated evaluator's recent-sale provenance."""
import math


def number(value):
    return type(value) in (int,float) and math.isfinite(value)


def recent_reference(raw,sku,grade,now,_collect=None):
    market=raw['raw']['restock']; received=raw['restock_received_at']
    if (type(market['round'])!=int or market['round']!=4 or not number(market['now']) or market['now']<=0
            or not number(received) or not raw['observed_at']<=received<=now):
        raise ValueError('Verified market clock required')
    market_now=market['now']+now-received
    unique={}
    for row in raw['raw']['ledger']:
        d=row.get('data',{})
        at=row.get('ts',d.get('ts'))
        if (row.get('kind')!='settle' or (d.get('sku')!=sku and d.get('item')!=sku)
                or d.get('grade')!=grade or type(row.get('seq'))!=int or row['seq']<=0
                or type(d.get('amount'))!=int or d['amount']<=0
                or not number(at) or not 0<=market_now-at<=21600
                or not isinstance(d.get('shop'),str) or not d['shop'].strip()):continue
        value=(at,d['amount'],d['shop'])
        if row['seq'] in unique and unique[row['seq']]!=value:
            raise ValueError('Conflicting sale sequence')
        unique[row['seq']]=value
    if _collect is not None: _collect.update(unique)
    latest=sorted(unique,key=lambda seq:(unique[seq][0],seq),reverse=True)[:5]
    if not latest:return {'sale_seqs':[],'sale_seq':None,'actual_sale_price':None}
    ordered=sorted(latest,key=lambda seq:(unique[seq][1],seq))
    median=len(latest)>=3 and len({unique[seq][2] for seq in latest})>=2
    chosen=ordered[(len(ordered)-1)//2 if median else 0]
    return {'sale_seqs':latest,'sale_seq':chosen,'actual_sale_price':unique[chosen][1]}


def premium_reference(raw,sku,grade,now,min_sales=3):
    """A high price that several buyers really paid: the min_sales-th highest same-grade settlement of the
    last six market hours. None when fewer than min_sales such sales exist. One outlier never sets it.

    2026-12-01: B-grade 새청무 쌀 5kg sold at a lower median of 11,170 while one shop settled 29 sales a day
    at 16,000 or more. The owner chose to try that end of the market for rice.
    """
    if type(min_sales)!=int or min_sales<2:raise ValueError('Invalid premium sample size')
    sales={}
    recent_reference(raw,sku,grade,now,sales)
    amounts=sorted((row[1] for row in sales.values()),reverse=True)
    return amounts[min_sales-1] if len(amounts)>=min_sales else None


def own_reference(root,raw,sku,grade,now,hours=48,min_sales=3):
    """What this shop itself was paid for the product at this grade: the lower median of its own settlements
    in the last `hours` market hours, or None with fewer than min_sales of them.

    2026-12-04, owner's decision. The purchase cap stood 10-25% under the prices our own customers pay; of 51
    lots refused as over the cap, 30 would have been in profit at those prices. Our own sales are recognised by
    the shop addresses the ledger archive has recorded for us (.local/ledger-archive.json).
    """
    import json
    from pathlib import Path
    if type(min_sales)!=int or min_sales<2 or not number(hours) or hours<=0:raise ValueError('Invalid own-sale sample')
    try:urls={str(u).rstrip('/') for u in json.loads((Path(root)/'.local/ledger-archive.json').read_text())['urls']}
    except (OSError,ValueError,KeyError,TypeError):return None
    market=raw['raw']['restock']; received=raw['restock_received_at']
    if (type(market['round'])!=int or market['round']!=4 or not number(market['now']) or market['now']<=0
            or not number(received) or not raw['observed_at']<=received<=now):
        raise ValueError('Verified market clock required')
    market_now=market['now']+now-received; amounts={}
    for row in raw['raw']['ledger']:
        d=row.get('data',{}); at=row.get('ts',d.get('ts'))
        if (row.get('kind')!='settle' or (d.get('sku')!=sku and d.get('item')!=sku) or d.get('grade')!=grade
                or type(row.get('seq'))!=int or type(d.get('amount'))!=int or d['amount']<=0 or not number(at)
                or not 0<=market_now-at<=hours*3600 or not isinstance(d.get('shop'),str)
                or d['shop'].rstrip('/') not in urls):continue
        amounts[row['seq']]=d['amount']
    ordered=sorted(amounts.values())
    return ordered[(len(ordered)-1)//2] if len(ordered)>=min_sales else None
