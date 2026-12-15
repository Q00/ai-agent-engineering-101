"""Independent boundary probes against staged engineering; no production mutation."""
import json,sys
from pathlib import Path
S=Path(__file__).resolve().parent
sys.path.insert(0,str(S))
import test_scope_amendment as t
r={}
x=t.Base()
x.setUp()
try:
 x.clock.t=(int(x.clock.t)//1800+1)*1800-1
 first=x.clock.t
 x.buy_old(t.A,1,100)
 x.clock.t+=2
 try:
  x.buy_new(t.X,1,100)
  r['elapsed_spacing']={'first_at':first,'second_at':x.clock.t,'elapsed_s':x.clock.t-first,'second_admitted':True,'violates_review_minimum_1800':True}
 except Exception as e:
  r['elapsed_spacing']={'first_at':first,'second_at':x.clock.t,'elapsed_s':x.clock.t-first,'second_admitted':False,'error':str(e)}
finally:x.doCleanups()
x=t.Base()
x.setUp()
try:
 cat,dem=x.snaps(dem={'observations':[{'ref':'handler_in:aaaa','src':'ops_memory:a2a_handler','at':x.clock.t-60,'text':'Fixture customer asks exclusively for X; model decision selected X, not Y','data':{'selected_by_fixture_market_ai':t.X}}],'sources':{},'collected_at':x.clock.t})
 try:
  x.buy_new(t.Y,1,100,snap=(cat,dem))
  r['caller_substitutes_other_valid_catalog_sku']={'demand_selected_sku':t.X,'caller_sku':t.Y,'admitted':True,'selection_binding':'absent; citation existence alone is insufficient'}
 except Exception as e:r['caller_substitutes_other_valid_catalog_sku']={'admitted':False,'error':str(e)}
finally:x.doCleanups()
import scope_quote_gate as q
base_dm={'obs':['handler_in:aaaa'],'sku':t.X,'grade':None,'max_credits':None,'min_life_s':3600,'resale_credits':1000}
r['explicit_life_on_goods']={'expected':'HOLD: explicit life cannot be verified from null expiry','actual':q.quote_gate(base_dm,{'sku':t.X,'unit':'u-abc','kind':'goods','expires_at':None},100,'q1',200,1,now=100)}
r['unknown_kind']={'expected':'HOLD: catalog/unit kind not goods or food','actual':q.quote_gate(dict(base_dm,min_life_s=None),{'sku':t.X,'unit':'u-abc','kind':'invented','expires_at':None},100,'q1',200,1,now=100)}
(S/'PARENT_BOUNDARY_PROBES.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print(json.dumps(r,indent=2))
