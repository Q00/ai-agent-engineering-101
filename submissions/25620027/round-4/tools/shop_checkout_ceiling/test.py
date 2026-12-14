def test(run,kit):
    wrap=run.__globals__['_fulfill']
    captured=[]
    class Mock:
        def sign_jwt(self,payload,role): captured.append(payload); return 'mock'
    def decide(q,p,u,r,a):
        assert not r.get('a_inquiry_with_b_fallback')
        return {'price':r.get('bid') or q['price'],'kind':'accepted' if r.get('bid') else 'list'}
    def loader(name):
        if name=='shop_quote': return {'stamp':lambda x:x,'food':lambda u:False}
        return {'terms':lambda t:{'bid':12500},'decide':decide}
    def native(c,k):
        r=c['request']; assert 'bid' not in r and 'grade_bids' not in r
        out=[]
        for u in c['units']:
            q={'price':2665,'ladder':2665,'floor':200}
            p=c.get('previous',{}).get('sticky',{})
            d=load('shop_bargain')['decide'](q,p,u,dict(r),c.get('alternative',False))
            if d['price'] is None: continue
            k.sign_jwt({'claim':{'item':c.get('wrong',u['sku']),'unit':u['unit'],'price':d['price']}},'shop')
            out.append(d)
        return out
    native.__globals__['load']=loader
    def unit(s,g='B',cost=200,lp=4000): return {'sku':s,'unit':s+g,'grade':g,'cost':cost,'list_price':lp}
    def call(us,**kw): return dict({'units':us,'now':10,'request':{'bid':12500,'grade_bids':{'B':12500}}},**kw)
    def scoped(t,s,i,p):
        return {'grade_bids':{'B':9000},'upgrade_a':True,'a_inquiry_with_b_fallback':True} if t=='high' and s=='X' else {}
    def go(t,c):
        out=wrap(t,c,Mock(),native,scoped)
        assert native.__globals__['load'] is loader
        return out
    assert go('three SKU total 12500',call([unit('X'),unit('Y'),unit('Z')]))==[{'price':2665,'kind':'list'}]*3
    assert go('high',call([unit('X')],alternative=True))==[{'price':2665,'kind':'list'}]
    assert go('',call([unit('X','C',100)],_ceiling_units=[unit('X','B',500)]))[0]['price']==520
    assert go('',call([unit('X',lp=700)]))[0]['price']==700
    assert go('',call([unit('X',cost=1000,lp=700)]))==[]
    assert go('',call([unit('X')],previous={'sticky':{'sku':'X','unit':'XB','price':12500}}))[0]['price']==2665
    assert captured[-1]['claim']['price']==2665
    n=len(captured)
    assert go('',call([unit('X')],wrong='Y'))['state']=='input_required' and len(captured)==n
