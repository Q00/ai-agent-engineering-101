import time,json,os
class C:
    def __init__(self,kit):self._k=kit;self.calls=0
    def __getattr__(self,n):return getattr(self._k,n)
    def pay(self,*a,**k):self.calls+=1;return ['0xdead']
def q(tag,tot=3000,exp_d=48,sku='G1',g='B',sup=None):
    now=time.time()
    return {'quote':tag,'total':tot,'units':[{'unit':'u-'+tag,'sku':sku,'grade':g,'supplied_at':sup or now,'expires_at':None if exp_d is None else now+exp_d*3600}],'pay':{'to':'0x1','wei':tot*10**15,'data':'0xab'}}
def test(run,kit):
    K=C(kit);now=time.time()
    try:open('data/purchase_guards_test.json','w').write('{"settled": []}')
    except Exception:pass
    inv=[{'unit':'i%d'%i,'sku':'x','expires_at':now+99999} for i in range(5)]
    big=[{'unit':'i%d'%i,'expires_at':now+99999} for i in range(20)]
    assert run({'sku':'G1','grade':'B','sale_price':9000,'_quote_override':q('T1'),'_inventory_override':big},K)['reason']=='max_units'
    assert run({'sku':'G1','grade':'B','sale_price':9000,'_quote_override':q('T2',exp_d=10),'_inventory_override':inv},K)['reason']=='shelf_too_short'
    assert run({'sku':'G1','grade':'B','sale_price':9000,'_quote_override':q('T3',exp_d=None),'_inventory_override':inv},K)['reason']=='no_expiry_not_buyable'
    assert run({'sku':'G1','grade':'B','sale_price':3500,'_quote_override':q('T4',3000),'_inventory_override':inv},K)['reason']=='profit_too_low'
    bq={'quote':'T5','total':3000,'units':[{'unit':'u1','sku':'G1','grade':'B','supplied_at':now,'expires_at':now+48*3600}],'pay':{'to':'0x1','wei':1,'data':'0xab'}}
    assert run({'sku':'G1','grade':'B','sale_price':9000,'_quote_override':bq,'_inventory_override':inv},K)['reason']=='bad_pay_terms'
    assert K.calls==0,'pay on rejection'
    d=run({'sku':'G1','grade':'B','sale_price':9000,'dry_run':True,'_quote_override':q('T6'),'_inventory_override':inv},K)
    assert d.get('dry_run') and K.calls==0,d
    o=run({'sku':'G1','grade':'B','sale_price':9000,'_quote_override':q('T7'),'_inventory_override':inv},K)
    assert K.calls==1 and o.get('ok') and o.get('key'),o
    o2=run({'sku':'G1','grade':'B','sale_price':9000,'_quote_override':q('T7'),'_inventory_override':inv},K)
    assert o2['reason']=='duplicate_quote_already_paid' and K.calls==1,o2
    assert run({'sku':'G1','grade':'B','sale_price':9000,'_quote_override':q('T8',sup=now-5000),'_inventory_override':inv},K)['reason']=='quote_stale'
    return {'ok':True}
