import time

def run(a,kit):
    sku=a.get('sku'); qty=a.get('qty'); units=a.get('units',[]); typ=a.get('buyer_type')
    if not isinstance(sku,str) or not sku or type(qty)!=int or qty<1: return {'error':'invalid_request'}
    if typ not in ('customer','agent'): return {'error':'unverified_type'}
    if not isinstance(units,list): return {'error':'invalid_stock'}
    matches=[]
    now=time.time()
    for u in units:
        if not isinstance(u,dict) or u.get('sku')!=sku: continue
        if u.get('expires_at') is not None and (not isinstance(u['expires_at'],(int,float)) or u['expires_at']<=now): continue
        if type(u.get('cost'))!=int or u['cost']<0: continue
        matches.append(u)
    if len(matches)<qty: return {'error':'stock_or_sku_mismatch'}
    cost=sum(u['cost'] for u in matches[:qty])
    bps=a.get('market_fee_bps',100); network=a.get('network_fee_credits',420)
    if type(bps)!=int or not 0<=bps<10000 or type(network)!=int or network<0: return {'error':'invalid_fees'}
    factor=1110 if typ=='customer' else 1118
    def meets(p): return (p-p*bps//10000-(network+1)//2)*1000>=cost*factor
    low=0; high=max(1,cost*3+network+100)
    while not meets(high): high*=2
    while low<high:
        mid=(low+high)//2
        if meets(mid): high=mid
        else: low=mid+1
    minimum=low
    out={'assumed_type':typ,'cost':cost,'minimum':minimum,'fee_bps':bps,'network_fee':(network+1)//2,'not_an_approval':True}
    ref=a.get('reference_price')
    if a.get('reference_sku')==sku and a.get('reference_qty')==qty and type(ref)==int and ref>0:
        alpha=2000
        while (ref*(10000+alpha)+9999)//10000<=minimum: alpha+=50
        out.update({'alpha_bps':alpha,'initial_price':(ref*(10000+alpha)+9999)//10000})
    else: out['initial_price_error']='invalid_reference'
    if 'offer' in a:
        p=a['offer']
        if type(p)!=int or p<0: out['offer_error']='invalid_offer'
        else: out['offer_meets_minimum']=meets(p)
    return out