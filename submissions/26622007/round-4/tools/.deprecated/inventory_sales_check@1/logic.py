import httpx
from collections import defaultdict

def run(args, kit):
    base=kit.market.rstrip('/')
    inv=httpx.get(base+'/api/inventory',timeout=10).json()
    units=inv.get('units', []) if isinstance(inv,dict) else []
    led=httpx.get(base+'/api/ledger?after=-500',timeout=10).json()
    rows=led if isinstance(led,list) else led.get('rows', led.get('ledger', [])) if isinstance(led,dict) else []
    prices=defaultdict(list)
    for row in rows:
        if not isinstance(row,dict) or row.get('kind')!='settle': continue
        d=row.get('data') or {}
        sku=d.get('sku'); grade=d.get('grade')
        p=d.get('price', d.get('unit_price'))
        if sku and grade and isinstance(p,(int,float)): prices[(sku,grade)].append(p)
    items=[]
    for u in units:
        sku=u.get('sku'); grade=u.get('grade')
        vals=prices.get((sku,grade),[])
        items.append({'unit':u.get('unit'),'sku':sku,'name':u.get('name'),'grade':grade,'cost':u.get('cost'),'expires_at':u.get('expires_at'),'price': sorted(vals)[len(vals)//2] if vals else None,'settles':len(vals)})
    return {'balance':inv.get('balance'),'restock':inv.get('restock'),'items':items}
