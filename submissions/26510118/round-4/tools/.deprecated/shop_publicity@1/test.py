from logic import make,card
def test(run,kit):
 t=1795785500;s='G59e3e5ff';u=dict(sku=s,name='LG 청소기',unit='u',kind='goods',category='생활가전>청소기',grade='A',supplied_at=t-60,list_price=200000,cost=100000)
 d=dict(units=[u],restock={'open':False,'opens_at':t+60});p={'fixed':dict(warranty_hours=72,fee_pct=1,refund_risk_pct=3,fee_flat=210,holding_bp_per_hour=50,retail_cap_pct=100),'adjustable':dict(first_markdown_hours=24)}
 x=make(d,s,p,{},t);assert x['ok'] and '200,000원' in x['text'] and '72시간 보증' in x['text'] and len(x['text'])<=160
 assert not make(d,s,p,{'u':{'expires_at':t+10}},t)['ok']
 u['grade']='B';assert not make(d,s,p,{},t)['ok']
 assert '현재 등급' in card()['description'] and run({'op':'card'},kit)['ok']
