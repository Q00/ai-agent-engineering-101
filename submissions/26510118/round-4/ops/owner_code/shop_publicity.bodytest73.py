from logic import make,first_price,CAP
# v7.3 (12/10): a 120-hour B unit is now 60% of list (shop_bstep).
# Short registration test for forum v7 (owner side, 12/4, C grade 12/7): v7 = v6 + the fridge first-offer cap, the main-line
# floor without holding, and C-grade units at 50% of list. The full test (shop_publicity.v7cfull.test.py) passed on the VM's kit Python before delivery.
def test(run,kit):
 t=1795785500;u=dict(sku='G59e3e5ff',name='LG 청소기',unit='u',category='가전/청소기',grade='A',kind='goods',list_price=195000,cost=95000,supplied_at=t-3600,expires_at=None)
 p={'fixed':{'warranty_hours':72,'late_markdown_hours':40,'clear_before_hours':48,'holding_bp_per_hour':50,'checkout_order_grace_seconds':120,'fee_flat':210,'fee_pct':1,'refund_risk_pct':3,'retail_cap_pct':100,'late_pct_of_retail':80,'first_markdown_pct_of_retail':90},'adjustable':{'first_markdown_hours':24,'haggle_pct':80,'forum_interval_minutes':10,'display_min_retail':100000}}
 x=make({'units':[u]},'G59e3e5ff',p,['가전'],{},[],t);assert x['ok'] and '195,000원' in x['text']
 assert first_price(dict(u,supplied_at=t-24*3600),p,t)==175500 and CAP=={'G4e4eabdb':558140}
 assert first_price(dict(u,sku='G4e4eabdb',list_price=649000,cost=401327),p,t)==558140
 assert first_price(dict(u,sku='G84e88e11',list_price=767250,cost=498405,supplied_at=t-113*3600),p,t)==613800
 c=dict(u,sku='G84e88e11',unit='c',name='삼성 건조기',grade='C',list_price=767250,cost=498405,supplied_at=t-120*3600)
 assert first_price(c,p,t)==383625 and first_price(dict(c,grade='B'),p,t)==460350
 assert first_price(c,p,1796619805+86400)==230175
 x=make({'units':[c]},'G84e88e11',p,['가전'],{},[],t);assert x['ok'] and '383,625원' in x['text'] and 'C등급(보관 중 하락·할인)' in x['text']
 assert run({'op':'post'},kit)['error']=='sandbox_no_publish'
 return True
