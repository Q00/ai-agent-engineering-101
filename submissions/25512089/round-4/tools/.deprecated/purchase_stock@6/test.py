import os

def test(run,kit):
    if os.path.exists('purchase_attempt.json'): os.remove('purchase_attempt.json')
    a=run({'skus':['G08f8a849'],'qty':1},kit)
    assert a.get('ok') and a.get('mode')=='quote-only'
    b=run({'skus':['G08f8a849'],'qty':1},kit)
    assert not b.get('ok') and 'exclusive' in b.get('error','')
    os.remove('purchase_attempt.json')
    c=run({'skus':['G08f8a849'],'qty':1,'live':True,'expected_sale_price':13228,'owner_authorization':{'approval_id':'a','approved_sku':'G08f8a849','approved_qty':1,'max_cost':11294}},kit)
    assert c.get('ok') and c.get('payment_blocked')
    os.remove('purchase_attempt.json')
    d=run({'skus':['G08f8a849'],'qty':1,'live':True,'expected_sale_price':100,'owner_authorization':{'approval_id':'a','approved_sku':'G08f8a849','approved_qty':1}},kit)
    assert not d.get('ok') and 'ROI' in d.get('error','')
