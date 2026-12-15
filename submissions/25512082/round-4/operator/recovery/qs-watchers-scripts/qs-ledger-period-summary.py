import hashlib,json
from decimal import Decimal

def group(events,start,end):
    rows=[e for e in events if start<e['ts']<=end]
    return {kind:[e for e in rows if e['kind']==kind] for kind in ('supply','settle','expire')}

def stage_counts(actions):
    agreed=set(); issued=set(); delivered=set()
    for row in actions:
        a=row.get('args') or {}
        if row.get('action') in ('checkout_offer','expiry_discount','expiry_exception'):
            try: result=json.loads(row.get('observation') or '{}').get('result') or {}
            except (ValueError,TypeError):continue
            if not isinstance(result,dict):continue
            if a.get('mode')=='hold' and a.get('agreed') is True and result.get('hold_ref'):
                agreed.add((a.get('unit'),a.get('buyer')))
            token=result.get('checkout_jwt')
            if isinstance(token,str) and token:
                issued.add(hashlib.sha256(token.encode()).digest())
        elif row.get('action')=='reply' and row.get('observation')=='sent' and isinstance(a.get('data'),dict):
            token=a['data'].get('checkout_jwt')
            if isinstance(token,str) and token:
                delivered.add(hashlib.sha256(token.encode()).digest())
    return len(agreed),len(issued),len(delivered)

def amounts(event, receipt, tx, addr, wei):
    if not receipt or receipt.get('status')!='0x1' or not tx:
        return None
    d=event['data']
    if tx.get('from','').lower()!=addr.lower():
        return None
    value=Decimal(int(tx['value'],16))/wei
    if value != Decimal(str(d['total'])):
        return None
    gas=Decimal(int(receipt['gasUsed'],16)*int(receipt['effectiveGasPrice'],16))/wei
    return value+gas
