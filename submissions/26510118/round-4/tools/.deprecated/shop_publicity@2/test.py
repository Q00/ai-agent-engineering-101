from logic import BRAND,NAME,make,card,first_price

def test(run,kit):
 t=1795785500;s='G59e3e5ff';s2='G84e88e11';u=dict(sku=s,name='LG 청소기',unit='u',kind='goods',category='생활가전>청소기',grade='A',supplied_at=t-60,list_price=200000,cost=100000);v=dict(u,sku=s2,name='삼성 건조기',unit='v',grade='B',supplied_at=t-90)
 p={'fixed':dict(warranty_hours=72,fee_pct=1,refund_risk_pct=3,fee_flat=210,holding_bp_per_hour=50,retail_cap_pct=100,late_pct_of_retail=80,late_markdown_hours=40,first_markdown_pct_of_retail=90,clear_before_hours=48,checkout_order_grace_seconds=120),'adjustable':dict(first_markdown_hours=24,haggle_pct=80,display_min_retail=100000,forum_interval_minutes=10)}
 m=lambda units,sku='',held=None,rows=None:make({'units':units},sku,p,['생활가전>'],held or {},rows or [],t)
 x=m([u]);assert x['ok'] and x['text'].startswith(BRAND+' |') and '200,000원 · 현재 A등급' in x['text'] and '72시간 보증, 배송·설치비 없음' in x['text'] and len(x['text'])<=160
 assert m([u,v],rows=[dict(at=t-599,sku=s,text=x['text'])])['wait']==1
 y=m([u,v],rows=[dict(at=t-600,sku=s,text=x['text'])]);assert y['sku']==s2 and '현재 B등급' in y['text']
 y=m([u],rows=[dict(at=t-600,unit='u',text=x['text'])]);assert y['ok'] and y['text']!=x['text']
 assert not m([u],held={'u':{'expires_at':t-30}})['ok']
 assert not m([dict(u,expires_at=t)])['ok'] and not m([dict(u,kind='food')])['ok'] and not m([dict(u,list_price=99999)])['ok']
 assert not m([dict(u,cost=195000)])['ok'] and not m([dict(u,supplied_at=t-48*3600)])['ok']
 assert first_price(dict(u,supplied_at=t-25*3600),p,t)==180000
 assert first_price(dict(u,supplied_at=t-41*3600),p,t)==160000
 assert card()['name']==NAME and run({'op':'card'},kit)['persisted'] is False and not run({'op':'post'},kit)['ok']
