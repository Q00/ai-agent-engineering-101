from pathlib import Path
def test(run,kit):
 g=run.__globals__;mine=g['clear_bounds']
 for n in ('shop_core_a','shop_trial_price2'):exec(compile(Path('tools/'+n+'/logic.py').read_bytes(),'<'+n+'>','exec'),g)
 old=g['bounds'];g['_prev_bounds']=old;g['bounds']=mine
 T=1795920000;P={'fixed':{'fee_flat':210,'fee_pct':1,'refund_risk_pct':3,'holding_bp_per_hour':50,'retail_cap_pct':100,'first_markdown_pct_of_retail':90,'late_markdown_hours':40,'late_pct_of_retail':80},'adjustable':{'first_markdown_hours':24,'haggle_pct':80,'restock_targets':{'G9718023b':{'target':1,'expected_price':1714286},'G9c9f8f94':{'target':1,'expected_price':539100},'G0667d440':{'target':3,'expected_price':313065}}}}
 U=lambda s,r,c,h:dict(sku=s,list_price=r,cost=c,supplied_at=T-h*3600)
 for h in (1,5,25,41,49):
  for u in (U('G0667d440',347850,219860,h),U('G4e4eabdb',649000,444177,h),U('G84e88e11',767250,438080,h),U('G59e3e5ff',195010,116654,h),
            U('G9c9f8f94',599000,429323,h),U('G9718023b',2699000,1700000,h)):assert mine(u,P,T)==old(u,P,T),(u,h)
  assert mine(U('G9718023b',2699000,1681498,h),P,T)==(1600000,1600000),h
 assert old(U('G9718023b',2699000,1681498,30),P,T)[0]>1700000
 assert mine(dict(U('G9718023b',2699000,1681498,1),supplied_at=T+60),P,T) is None
 return True
