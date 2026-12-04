from pathlib import Path
def test(run,kit):
 g=run.__globals__;mine=g['bounds']
 exec(compile(Path('tools/shop_trial_price2/logic.py').read_bytes(),'<shop_trial_price2>','exec'),g);old=g['bounds'];g['bounds']=mine
 T=1795920000;P={'fixed':{'fee_flat':210,'fee_pct':1,'refund_risk_pct':3,'holding_bp_per_hour':50,'retail_cap_pct':100,'first_markdown_pct_of_retail':90,'late_markdown_hours':40,'late_pct_of_retail':80},'adjustable':{'first_markdown_hours':24,'haggle_pct':80,'restock_targets':{'G9718023b':{'target':1,'expected_price':1890000},'G9c9f8f94':{'target':1,'expected_price':539100},'G0667d440':{'target':3,'expected_price':313065}}}}
 U=lambda s,r,c,h:dict(sku=s,list_price=r,cost=c,supplied_at=T-h*3600);up=lambda x,y:(x+y-1)//y
 M=[('G0667d440',347850,219860),('G4e4eabdb',649000,444177),('G84e88e11',767250,438080),('G59e3e5ff',195010,116654)]
 for h in (1,5,23):
  for s,r,c in M:assert mine(U(s,r,c,h),P,T)==old(U(s,r,c,h),P,T),(s,h)
 for h in (25,41,113):
  for s,r,c in M:
   lo=up(100*(1+c+210),96);pct=80 if h>=40 else 90;assert mine(U(s,r,c,h),P,T)==(lo,min(r,max(lo,r*pct//100))),(s,h)
  for u in (U('G9c9f8f94',599000,429323,h),U('G9718023b',2699000,1681498,h)):assert mine(u,P,T)==old(u,P,T),(u,h)
 assert old(U('G84e88e11',767250,498405,113),P,T) is None and mine(U('G84e88e11',767250,498405,113),P,T)==(519392,613800)
 return True
