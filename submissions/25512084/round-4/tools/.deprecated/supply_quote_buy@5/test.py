import time
class C:
    def __init__(self,kit):self._k=kit;self.calls=0
    def __getattr__(self,n):return getattr(self._k,n)
    def pay(self,*a,**k):self.calls+=1;return ['0xdead']
def q(tag,tot=3000,exp_d=48,sup=None,cat=None):
    now=time.time()
    u={'unit':'u-'+tag,'sku':'G1','grade':'B','supplied_at':sup or now,'expires_at':None if exp_d is None else now+exp_d*3600}
    if cat:u['category']=cat
    return {'quote':tag,'total':tot,'units':[u],'pay':{'to':'0x1','wei':tot*10**15,'data':'0xab'}}
def test(run,kit):
    K=C(kit);now=time.time()
    try:open('data/purchase_guards_test.json','w').write('{\"settled\": []}')
    except Exception:pass
    inv=[{'unit':'i%d'%i,'expires_at':now+99999} for i in range(5)]
    big=[{'unit':'i%d'%i,'expires_at':now+99999} for i in range(20)]
    B={'sku':'G1','grade':'B','sale_price':9000,'_inventory_override':inv}
    assert run({**B,'_quote_override':q('T1'),'_inventory_override':big},K)['reason']=='max_units'
    assert run({**B,'_quote_override':q('T2',exp_d=10)},K)['reason']=='shelf_too_short'
    assert run({**B,'_quote_override':q('T3',exp_d=None)},K)['reason']=='food_no_expiry_not_buyable'
    assert run({**B,'_quote_override':q('T3b',exp_d=None,cat='생활용품')},K).get('dry_run')
    assert run({**B,'sale_price':3500,'_quote_override':q('T4',3000)},K)['reason'] in ('profit_too_low','profit_too_low_net')
    assert K.calls==0,'pay on rejection'
    d=run({**B,'dry_run':True,'_quote_override':q('T6')},K)
    assert d.get('dry_run') and K.calls==0
    o=run({**B,'execute':True,'_quote_override':q('T7')},K)
    assert o.get('ok') and o.get('key') and K.calls==1,o
    o2=run({**B,'execute':True,'_quote_override':q('T7')},K)
    assert o2['reason'] in ('duplicate_quote_already_paid','duplicate_or_lock_held') and K.calls==1,o2
    assert run({**B,'_quote_override':q('T8',sup=now-5000)},K)['reason']=='quote_stale'
    return {'ok':True}
