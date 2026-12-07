from logic import BRAND,NAME,make,card,first_price,MAIN,CATS_FIX,CLEAR,CAP

def test(run,kit):
 t=1795785500;s='G59e3e5ff';u=dict(sku=s,name='LG 청소기',unit='u',category='가전/청소기',grade='A',kind='goods',list_price=195000,cost=95000,supplied_at=t-3600,expires_at=None)
 p={'fixed':{'warranty_hours':72,'late_markdown_hours':40,'clear_before_hours':48,'holding_bp_per_hour':50,'checkout_order_grace_seconds':120,'fee_flat':210,'fee_pct':1,'refund_risk_pct':3,'retail_cap_pct':100,'late_pct_of_retail':80,'first_markdown_pct_of_retail':90},'adjustable':{'first_markdown_hours':24,'haggle_pct':80,'forum_interval_minutes':10,'display_min_retail':100000}}
 run_make=lambda unit=u,held=None,rows=None,sku=s:make({'units':[unit]},sku,p,['가전'],held or {},rows or [],t)
 regular=run_make();assert regular['ok'] and '195,000원' in regular['text'] and '현재 A등급' in regular['text'] and '72시간 보증' in regular['text'] and len(regular['text'])<=160
 assert first_price(dict(u,supplied_at=t-24*3600),p,t)==175500
 p2=dict(p,adjustable=dict(p['adjustable'],restock_targets={'G9718023b':{'target':1,'expected_price':1890000}}))
 assert first_price(dict(u,sku='G9718023b',list_price=2699000,cost=1681498),p2,t)==1600000 and CLEAR=={('G9718023b',1681498):1600000}
 assert first_price(dict(u,sku='G9718023b',list_price=2699000,cost=1681499),p2,t)==1984500
 assert first_price(dict(u,sku='G9c9f8f94',list_price=599000,cost=429323),p,t)==539100 and 'G59e3e5ff' in MAIN and CATS_FIX['컴퓨터>']=='컴퓨터/비디오게임>'
 assert first_price(dict(u,supplied_at=t-40*3600),p,t)==156000
 assert first_price(dict(u,sku='G4e4eabdb',list_price=649000,cost=401327),p,t)==558140 and CAP=={'G4e4eabdb':558140}
 assert first_price(dict(u,sku='G84e88e11',list_price=767250,cost=498405,supplied_at=t-113*3600),p,t)==613800
 for age in (48*3600-1,48*3600,48*3600+1):
  old=dict(u,supplied_at=t-age,grade='B');x=run_make(old);assert x['ok'] and '현재 B등급' in x['text'] and '156,000원' in x['text']
  assert not run_make(dict(old,expires_at=t))['ok']
  assert not run_make(old,held={'u':{'expires_at':t-119}})['ok']
  assert not run_make(dict(old,cost=194999))['ok']
 assert not run_make(dict(u,kind='food'))['ok']
 assert not run_make(dict(u,name='세탁기'))['ok']
 assert not run_make(sku='G84e88e11')['ok']
 assert run_make(rows=[dict(regular,at=t-599)])['error']=='cooldown'
 assert run_make(rows=[dict(regular,at=t-600)])['text']!=regular['text']
 row=dict(regular,at=t-600);other=dict(u,sku='G84e88e11',unit='v',name='삼성 건조기')
 assert make({'units':[u,other]},'',p,['가전'],{},[row],t)['sku']==other['sku']
 assert card()['name']==NAME and BRAND in card()['description'] and not run({'op':'card'},kit)['persisted']
 c=dict(u,sku='G84e88e11',unit='c',name='삼성 건조기',grade='C',list_price=767250,cost=498405,supplied_at=t-120*3600)
 assert first_price(c,p,t)==383625 and first_price(dict(c,grade='B'),p,t)==613800
 assert first_price(c,p,1796619805+86400)==230175
 x=make({'units':[c]},'G84e88e11',p,['가전'],{},[],t);assert x['ok'] and '383,625원' in x['text'] and 'C등급(보관 중 하락·할인)' in x['text']
 assert run({'op':'post'},kit)['error']=='sandbox_no_publish'