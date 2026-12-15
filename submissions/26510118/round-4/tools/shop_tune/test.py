from pathlib import Path
def test(run,kit):
 g=run.__globals__;tb,tc=g['tuned_bounds'],g['tuned_core']
 for n in ('shop_core_a','shop_trial_price3'):exec(compile(Path('tools/'+n+'/logic.py').read_bytes(),'<'+n+'>','exec'),g)
 old=g['bounds'];g['_prev_bounds2']=old;g['bounds']=tb;g['_prev_core']=lambda a,k:'PREV';g['_core']=tc;g['shop_intake']=lambda a:'SHOP' if a.get('claimed_from')=='X' else None
 T=1795920000;P={'fixed':{'fee_flat':210,'fee_pct':1,'refund_risk_pct':3,'holding_bp_per_hour':50,'retail_cap_pct':100,'first_markdown_pct_of_retail':90,'late_markdown_hours':40,'late_pct_of_retail':80},'adjustable':{'first_markdown_hours':24,'haggle_pct':80,'restock_targets':{'G9718023b':{'target':1,'expected_price':1890000},'G9c9f8f94':{'target':1,'expected_price':539100},'G0667d440':{'target':3,'expected_price':313065}}}}
 U=lambda s,r,c,h:dict(sku=s,list_price=r,cost=c,supplied_at=T-h*3600)
 for h in (1,25,41):
  f=U('G4e4eabdb',649000,401327,h);lo,hi=old(f,P,T);assert tb(f,P,T)==(lo,max(lo,min(hi,558140))),h
  for u in (U('G84e88e11',767250,471545,h),U('G0667d440',347850,215114,h),U('G9c9f8f94',599000,410478,h)):assert tb(u,P,T)==old(u,P,T),(u,h)
 assert tb(U('G4e4eabdb',649000,401327,1),P,T)==(519200,558140)
 no=lambda s,d=None:tc(dict(text=s,data=d or {}),None)
 r=no('식탁과 의자가 고장 나서 식탁·의자 세트를 찾아요. 매트리스는 필요 없어요');assert r['reply']==g['NO_TABLE'] and r['state']=='completed'
 assert no('식탁과 식탁용 의자 세트 있나요?')['reply']==g['NO_TABLE']
 for s in ('사무용 의자 있나요?','클라우드백 T800MQ 식탁 의자로 써도 되나요?','삼성 냉장고 살게요','식탁보 말고 소파'):assert no(s)=='PREV',s
 assert no('식탁 세트',{'sku':'G2cb8041b'})=='PREV' and tc({'op':'prune_locks'},None)=='PREV' and tc(dict(text='식탁 세트 있나요',claimed_from='X'),None)=='SHOP'
 return True
