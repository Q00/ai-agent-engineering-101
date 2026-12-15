def test(run,kit):
 assert run({'mode':'test_latest_commit_unconverted','previous':{'state':'committed','sku':'G00000001','received_at':9000},'units':[{'sku':'G00000001'}],'now':9100},kit)=={'blocked':True}
 assert run({'mode':'test_latest_commit_unconverted','previous':{'state':'committed','sku':'G00000001','received_at':9000},'units':[{'sku':'G00000001'}],'now':10799},kit)=={'blocked':True}
 assert run({'mode':'test_latest_commit_unconverted','previous':{'state':'committed','sku':'G00000001','received_at':9000},'units':[{'sku':'G00000001'}],'now':10801},kit)=={'blocked':False}
 assert run({'mode':'test_latest_commit_unconverted','previous':{'state':'committed','sku':'G00000001','received_at':9000},'units':[],'now':9100},kit)=={'blocked':False}
 assert run({'mode':'test_latest_commit_unconverted','previous':{'state':'committed','sku':'G00000001','received_at':9000},'units':[{'sku':'G00000001'}],'now':12601},kit)=={'blocked':False}
 import datetime,time
 now=time.time(); sku='G3c4127d8'
 def check(d,l): return run({'mode':'test_evidence','sku':sku,'demand':d,'ledger':l,'now':now},kit)['ok']
 def ledger(age,n=5,b=5): return {'observed_at_kst':datetime.datetime.fromtimestamp(now-age,datetime.timezone.utc).isoformat(),'hot_products':[{'sku':sku,'deals_6h':n,'unique_buyers_6h':b,'price_p25':5000}]}
 assert check([{'sku':sku,'source':'forum:1','customer':'a'}],{})
 assert check([],ledger(5))
 assert not check([],ledger(601))
 assert not check([],ledger(5,2,3))
 assert not check([],ledger(5,3,2))
 assert not check([],{'observed_at_kst':datetime.datetime.now(datetime.timezone.utc).isoformat(),'hot_products':[{'sku':sku,'deals_6h':9,'unique_buyers':9}]})
 assert 'error' in run({'mode':'commit','sku':sku},kit)
 assert 'error' in run({'mode':'quote','sku':'bad'},kit)
 assert run({'mode':'quote','sku':sku,'max_qty':3},kit)['error']=='invalid max qty'
 assert run({'mode':'auto','sku':sku,'max_qty':3},kit)['error']=='invalid max qty'
 assert run({'mode':'auto_many','skus':[sku]},kit)=={'candidates':[sku],'max_candidates':6,'max_qty_per_candidate':2}


def test_grade_policy(run,kit):
 p={'price_p25':9999,'grades':{'C':{'price_p25':3819,'deals_6h':3,'unique_buyers_6h':3},'A':{'price_p25':6000,'deals_6h':5,'unique_buyers_6h':5}}}
 r=run({'mode':'test_grade_policy','product':p,'grade':'C','sale_price':3819},kit)
 assert r=={'grade_p25':3819,'grade_ceiling':3819,'grade_deals_6h':3,'grade_buyers_6h':3,'grade_recent_sparse':False}
 assert run({'mode':'test_grade_policy','product':p,'grade':'C','sale_price':3820},kit)['error']=='sale price above current grade ceiling'
 two_each=run({'mode':'test_grade_policy','product':{'grades':{'C':{'price_p25':3819,'deals_6h':2,'unique_buyers_6h':2}}},'grade':'C','sale_price':3819},kit)
 assert two_each['grade_recent_sparse'] is False and two_each['grade_ceiling']==3819
 sparse={'deals_6h':12,'unique_buyers_6h':11,'grades':{'A':{'public_deals':25,'price_p25':3800,'deals_6h':1,'unique_buyers_6h':1}}}
 allowed=run({'mode':'test_grade_policy','product':sparse,'grade':'A','sale_price':3800},kit)
 assert allowed['grade_recent_sparse'] is True and allowed['grade_ceiling']==3800
 assert run({'mode':'test_grade_policy','product':{'deals_6h':12,'unique_buyers_6h':11,'grades':{'A':{'public_deals':19,'price_p25':3800,'deals_6h':1,'unique_buyers_6h':1}}},'grade':'A','sale_price':3800},kit)['error']=='insufficient grade demand'
 assert run({'mode':'test_grade_policy','product':p,'grade':'B','sale_price':3000},kit)['error']=='fresh grade p25 unavailable'
 assert run({'mode':'test_grade_policy','product':p,'grade':'D','sale_price':3000},kit)['error']=='invalid quoted grade'
 attributable={'deals_6h':0,'unique_buyers_6h':0,'grades':{'B':{'public_deals':3,'deals_6h':0,'unique_buyers_6h':0,'price_p25':7000}}}
 assert run({'mode':'test_grade_policy','product':attributable,'grade':'B','sale_price':7000},kit)['error']=='insufficient grade demand'
 assert run({'mode':'test_grade_policy','product':attributable,'grade':'B','sale_price':7000,'attributable_exact':True},kit)['grade_p25']==7000

_old_test=test
def test(run,kit):
 import time
 _old_test(run,kit)
 test_grade_policy(run,kit)
 assert run({'mode':'test_cap','sku':'G3c4127d8','total':14104},kit)=={'ok':True}
 assert run({'mode':'test_cap','sku':'G3c4127d8','total':25001},kit)['error']=='quote above pay cap'
 assert run({'mode':'test_cap','sku':'G3c4127d8','total':25001,'qty':2},kit)=={'error':'quote above pay cap','retry_qty':1}
 assert run({'mode':'test_rank_one','name':'ours','board':{'shops':[{'name':'ours','rank':1}]}},kit)=={'preserve':True}
 assert run({'mode':'test_rank_one','name':'ours','board':{'shops':[{'name':'ours','rank':2},{'name':'other','rank':1}]}},kit)=={'preserve':False}
 assert run({'mode':'test_transient_quote_wait','status':429,'body':{'wait':0.5}},kit)=={'wait':0.5}
 assert run({'mode':'test_transient_quote_wait','status':429,'body':{'wait':99}},kit)=={'wait':2.0}
 assert run({'mode':'test_transient_quote_wait','status':200,'body':{}},kit)=={'wait':None}
 assert run({'mode':'test_board_rank','name':'ours','board':{'shops':[{'name':'ours','rank':2},{'name':'other','rank':1}]}},kit)=={'rank':2}
 assert run({'mode':'test_board_rank','name':'missing','board':{'shops':[{'name':'ours','rank':2}]}},kit)=={'rank':None}
 assert run({'mode':'test_emergency_owned_block','rank_two_single':True,'held':[{'sku':'G08f8a849'}]},kit)=={'blocked':True}
 assert run({'mode':'test_emergency_owned_block','rank_two_single':True,'held':[]},kit)=={'blocked':False}
 assert run({'mode':'test_emergency_owned_block','rank_two_single':False,'held':[{'sku':'G08f8a849'}]},kit)=={'blocked':False}
 p={'grades':{'A':{'price_p25':17800}}}
 assert run({'mode':'test_grade_sale_price','sku':'G3c4127d8','product':p,'grade':'A'},kit)=={'sale_price':17800}
 assert run({'mode':'test_grade_sale_price','sku':'G3c4127d8','product':p,'grade':'B'},kit)=={'sale_price':None}
 now=time.time(); entries=[{'sku':'G6e208aec','grade':'B','price':8904,'settled_at':now-60,'ledger_seq':17498,'settled':True}]
 assert run({'mode':'test_proven_sale_price','sku':'G6e208aec','grade':'B','now':now,'entries':entries},kit)=={'sale_price':8904}
 newer=[dict(entries[0],price=7490,settled_at=now-30,ledger_seq=17500)]
 assert run({'mode':'test_proven_sale_price','sku':'G6e208aec','grade':'B','now':now,'entries':entries+newer},kit)=={'sale_price':7490}
 assert run({'mode':'test_verified_price','market_price':8072,'proven_price':7490},kit)=={'sale_price':7490}
 assert run({'mode':'test_verified_price','market_price':8072,'proven_price':None},kit)=={'sale_price':8072}
 assert run({'mode':'test_commit_price_registration','succeeded':True,'sku':'G6e208aec','price':8072},kit)=={'register':True}
 assert run({'mode':'test_commit_price_registration','succeeded':False,'sku':'G6e208aec','price':8072},kit)=={'register':False}
 assert run({'mode':'test_commit_price_registration','succeeded':True,'sku':'bad','price':8072},kit)=={'register':False}
 assert run({'mode':'test_commit_price_registration','succeeded':True,'sku':'G6e208aec','price':210},kit)=={'register':False}
 assert run({'mode':'test_proven_sale_price','sku':'G6e208aec','grade':'A','now':now,'entries':entries},kit)=={'sale_price':None}
 assert run({'mode':'test_proven_sale_price','sku':'G6e208aec','grade':'B','now':now+21601,'entries':entries},kit)=={'sale_price':None}
 assert run({'mode':'test_proven_sale_price','sku':'G6e208aec','grade':'B','now':now,'entries':[dict(entries[0],settled=False)]},kit)=={'sale_price':None}
 entries[0]['target_qty']=2
 assert run({'mode':'test_proven_target_qty','sku':'G6e208aec','now':now,'entries':entries},kit)=={'qty':2}
 assert run({'mode':'test_proven_target_qty','sku':'G6e208aec','now':now+21601,'entries':entries},kit)=={'qty':1}
 assert run({'mode':'test_proven_target_qty','sku':'G00000000','now':now,'entries':entries},kit)=={'qty':1}
 repeated=entries+[dict(entries[0],ledger_seq=17499,settled_at=now-10)]
 assert run({'mode':'test_proven_count','sku':'G6e208aec','grade':'B','now':now,'entries':entries},kit)=={'count':1}
 assert run({'mode':'test_proven_count','sku':'G6e208aec','grade':'B','now':now,'entries':repeated},kit)=={'count':2}
 assert run({'mode':'test_proven_count','sku':'G6e208aec','grade':'A','now':now,'entries':repeated},kit)=={'count':0}
 strong={'deals_1h':4,'unique_buyers_6h':20,'grades':{'B':{'deals_6h':10,'unique_buyers_6h':10}}}
 assert run({'mode':'test_global_batch','product':strong},kit)=={'ok':True}
 assert run({'mode':'test_global_batch','product':strong,'grade':'B'},kit)=={'ok':True}
 assert run({'mode':'test_global_batch','product':dict(strong,deals_1h=3)},kit)=={'ok':False}
 assert run({'mode':'test_global_batch','product':strong,'grade':'A'},kit)=={'ok':False}
 recovery={'sku':'G0467ce40','deals_1h':4,'deals_6h':9,'unique_buyers_6h':9,'grades':{'B':{'public_deals':78,'deals_1h':3,'deals_6h':5,'unique_buyers_6h':5,'price_p25':14460,'price_median':15423}}}
 assert run({'mode':'test_global_batch','product':recovery,'grade':'B'},kit)=={'ok':True}
 assert run({'mode':'test_global_batch','product':dict(recovery,deals_1h=3),'grade':'B'},kit)=={'ok':False}
 assert run({'mode':'test_global_batch','product':recovery,'grade':'C'},kit)=={'ok':False}
 active={'deals_1h':2,'unique_buyers_6h':12,'grades':{'B':{'deals_6h':10,'unique_buyers_6h':10,'price_p25':4870,'price_median':5525}}}
 assert run({'mode':'test_strong_grade','product':active,'grade':'B'},kit)=={'ok':True}
 assert run({'mode':'test_strong_grade','product':dict(active,deals_1h=1),'grade':'B'},kit)=={'ok':False}
 held_c=[{'sku':'G35745411','kind':'food','grade':'C'}]
 regrade={'grades':{'C':{'deals_6h':1,'unique_buyers_6h':1},'B':{'deals_6h':8,'unique_buyers_6h':8}}}
 assert run({'mode':'test_owned_regrade','held':held_c,'product':regrade},kit)=={'ok':True}
 assert run({'mode':'test_owned_regrade','held':held_c,'product':{'grades':{'C':{'deals_6h':2,'unique_buyers_6h':2},'B':{'deals_6h':8,'unique_buyers_6h':8}}}},kit)=={'ok':False}
 assert run({'mode':'test_owned_regrade','held':held_c*2,'product':regrade},kit)=={'ok':False}
 assert run({'mode':'test_owned_regrade','held':[],'product':regrade},kit)=={'ok':False}
 dominant={'deals_1h':12,'deals_6h':51,'unique_buyers_6h':51,'grades':{'C':{'deals_6h':4,'unique_buyers_6h':4}}}
 assert run({'mode':'test_loss_cap','product':dominant,'grade':'C','qty':1},kit)=={'credits':1200}
 assert run({'mode':'test_loss_cap','product':dict(dominant,deals_1h=9),'grade':'C','qty':1},kit)=={'credits':300}
 assert run({'mode':'test_loss_cap','product':dict(dominant,deals_1h=4),'grade':'C','qty':1},kit)=={'credits':0}
 assert run({'mode':'test_loss_cap','product':active,'grade':'B','qty':1},kit)=={'credits':300}
 assert run({'mode':'test_loss_cap','product':dominant,'grade':'C','qty':2},kit)=={'credits':0}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':0,'qty':1},kit)=={'credits':0}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':1,'qty':1},kit)=={'credits':750}
 assert run({'mode':'test_effective_loss_cap','market_cap':300,'proven_count':1,'qty':1},kit)=={'credits':750}
 assert run({'mode':'test_effective_loss_cap','market_cap':300,'proven_count':0,'qty':1,'sku':'G159be1f8','sku_sale_verified':True},kit)=={'credits':700}
 assert run({'mode':'test_effective_loss_cap','market_cap':300,'proven_count':0,'qty':1,'sku':'G159be1f8','sku_sale_verified':False},kit)=={'credits':300}
 assert run({'mode':'test_effective_loss_cap','market_cap':300,'proven_count':1,'qty':1,'sku':'G0746760c'},kit)=={'credits':750}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':2,'qty':1},kit)=={'credits':750}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':2,'qty':2},kit)=={'credits':0}
 assert run({'mode':'test_grade_sale_price','product':active,'grade':'B'},kit)=={'sale_price':5525}
 strong['grades']['B'].update({'price_p25':7490,'price_median':8138})
 assert run({'mode':'test_grade_sale_price','product':strong,'grade':'B'},kit)=={'sale_price':8138}
 assert run({'mode':'test_grade_policy','product':strong,'grade':'B','sale_price':8138},kit)['grade_ceiling']==8138
 assert run({'mode':'test_grade_policy','product':strong,'grade':'B','sale_price':8139},kit)['error']=='sale price above current grade ceiling'
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':3,'unique_buyers_6h':5},'qty':1},kit)=={'seconds':43200}
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':1,'deals_6h':10,'unique_buyers_6h':10},'qty':1},kit)=={'seconds':43200}
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':1,'deals_6h':5,'unique_buyers_6h':5},'qty':1},kit)=={'seconds':43200}
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':2,'deals_6h':4,'unique_buyers_6h':9},'qty':1},kit)=={'seconds':43200}
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':1,'deals_6h':2,'unique_buyers_6h':2},'qty':1},kit)=={'seconds':172800}
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':9,'unique_buyers_6h':9},'qty':2},kit)=={'seconds':172800}
 assert run({'mode':'test_mixed_batch_retry','qty':2,'units':[{'grade':'C','expires_at':100},{'grade':'B','expires_at':200}]},kit)=={'retry_qty':1}
 assert run({'mode':'test_mixed_batch_retry','qty':2,'units':[{'grade':'B'},{'grade':'B'}]},kit)=={'retry_qty':None}
 assert run({'mode':'auto_many','skus':['G35745411','Gab7c8b3d']},kit)=={'candidates':['G35745411','Gab7c8b3d'],'max_candidates':6,'max_qty_per_candidate':2}
 assert run({'mode':'auto_many','skus':['G35745411','G35745411']},kit)['error']=='skus must be 1-6 unique valid SKUs'
 assert run({'mode':'auto_many','skus':['bad']},kit)['error']=='skus must be 1-6 unique valid SKUs'
 six=['G00000001','G00000002','G00000003','G00000004','G00000005','G00000006']
 assert run({'mode':'auto_many','skus':six},kit)=={'candidates':six,'max_candidates':6,'max_qty_per_candidate':2}
 assert run({'mode':'auto_many','skus':six+['G00000007']},kit)['error']=='skus must be 1-6 unique valid SKUs'
 assert run({'mode':'test_resolve_sku','saved':{'sku':'G3c4127d8'}},kit)=={'sku':'G3c4127d8'}
 assert run({'mode':'test_resolve_sku','sku':'G00c60e91','saved':{'sku':'G3c4127d8'}},kit)=={'sku':'G00c60e91'}
 assert run({'mode':'test_stop_batch','result':{'error':'stock or window'}},kit)=={'stop':False}
 assert run({'mode':'test_stop_batch','result':{'error':'unresolved previous payment'}},kit)=={'stop':True}
 assert run({'mode':'test_stop_batch','result':{'error':'general attempt already used in this supply window'}},kit)=={'stop':True}
 assert run({'mode':'test_stop_batch','result':{'error':'rank-one preservation'}},kit)=={'stop':True}
 assert run({'mode':'test_stop_batch','result':{'error':'rank preservation unavailable'}},kit)=={'stop':True}
 first=run({'mode':'test_window_attempt','state':{},'opens_at':1000,'sku':'G00000001'},kit)
 assert first['ok'] and first['state']['general_skus']==['G00000001']
 second=run({'mode':'test_window_attempt','state':first['state'],'opens_at':1000,'sku':'G00000002'},kit)
 assert second['ok'] and second['state']['general_skus']==['G00000001','G00000002']
 third=run({'mode':'test_window_attempt','state':second['state'],'opens_at':1000,'sku':'G00000003'},kit)
 assert third['ok'] and third['state']['general_skus']==['G00000001','G00000002','G00000003']
 fourth=run({'mode':'test_window_attempt','state':third['state'],'opens_at':1000,'sku':'G00000004'},kit)
 assert fourth['ok'] and fourth['state']['general_skus'][-1]=='G00000004'
 assert run({'mode':'test_window_attempt','state':first['state'],'opens_at':1000,'sku':'G00000001'},kit)['ok'] is False
 assert run({'mode':'test_window_attempt','state':first['state'],'opens_at':1000,'sku':'G00000001','retry_same':True},kit)['ok'] is True
 full={'opens_at':1000,'general_skus':['G00000001','G00000002','G00000003','G00000004','G00000005','G00000006']}
 assert run({'mode':'test_window_attempt','state':full,'opens_at':1000,'sku':'G00000007'},kit)['ok'] is False
 assert run({'mode':'test_window_attempt','state':first['state'],'opens_at':2000,'sku':'G00000002'},kit)['ok'] is True
 committed=run({'mode':'test_window_commit','state':second['state'],'opens_at':1000,'sku':'G00000002'},kit)['state']
 assert committed['committed_sku']=='G00000002'
 assert committed['committed_skus']==['G00000002']
 after_first=run({'mode':'test_window_attempt','state':committed,'opens_at':1000,'sku':'G00000003'},kit)
 assert after_first['ok'] is False
 assert run({'mode':'test_stock_cap','kind':'food'},kit)=={'cap':2}
 assert run({'mode':'test_stock_cap','kind':'goods'},kit)=={'cap':3}
 proven=[{'sku':'G00000001','settled':True,'settled_at':9000,'ledger_seq':1}]
 assert run({'mode':'test_recent_proven','entries':proven,'sku':'G00000001','now':10000},kit)=={'ok':True}
 assert run({'mode':'test_recent_proven','entries':proven,'sku':'G00000001','now':40000},kit)=={'ok':False}
 assert run({'mode':'test_paused_replacement','target_mode':'auto','entries':proven,'sku':'G00000001','now':10000},kit)=={'ok':True}
 assert run({'mode':'test_paused_replacement','target_mode':'quote','entries':proven,'sku':'G00000001','now':10000},kit)=={'ok':False}
 assert run({'mode':'test_paused_replacement','target_mode':'auto','entries':proven,'sku':'G00000002','now':10000},kit)=={'ok':False}
 assert run({'mode':'test_paused_replacement','target_mode':'auto','entries':proven,'sku':'G00000001','now':40000},kit)=={'ok':False}
 assert run({'mode':'test_paused_replacement','target_mode':'auto','entries':[],'sku':'G0467ce40','now':10000},kit)=={'ok':True}
 assert run({'mode':'test_paused_replacement','target_mode':'auto','entries':[],'sku':'G0467ce40','now':10000,'recovery_attempted':True},kit)=={'ok':False}
 assert run({'mode':'test_paused_replacement','target_mode':'quote','entries':[],'sku':'G0467ce40','now':10000},kit)=={'ok':False}
 assert run({'mode':'test_paused_small_recovery','target_mode':'auto','max_qty':1,'units':[{'sku':'G4e4eabdb'}]},kit)=={'ok':True}
 assert run({'mode':'test_paused_small_recovery','target_mode':'auto','max_qty':2,'units':[{'sku':'G4e4eabdb'}]},kit)=={'ok':False}
 assert run({'mode':'test_paused_small_recovery','target_mode':'quote','max_qty':1,'units':[{'sku':'G4e4eabdb'}]},kit)=={'ok':False}
 assert run({'mode':'test_paused_small_recovery','target_mode':'auto','max_qty':1,'units':[{'sku':'G159be1f8'}]},kit)=={'ok':False}
 now=int(time.time())
 village={'in_town':[{'name':'h1','thinking':'냉장고가 고장 나서 교체가 필요해요'}]}
 forum=[{'role':'buyer','author':f'b{i}','ts':now-60,'text':'삼성 298L 냉장고 재고를 확인했고 구매하려고 합니다'} for i in range(3)]
 assert run({'mode':'test_durable_demand','village':village,'forum':forum,'now':now},kit)=={'current_households':1,'forum_buyers':3,'ok':True}
 assert run({'mode':'test_durable_demand','village':{'in_town':[]},'forum':forum,'now':now},kit)['ok'] is False
 forum5=[{'role':'buyer','author':f'b{i}','ts':now-60,'text':'삼성 298L 냉장고 재고를 확인했고 구매하려고 합니다'} for i in range(5)]
 assert run({'mode':'test_durable_demand','village':{'in_town':[]},'forum':forum5,'now':now},kit)=={'current_households':0,'forum_buyers':5,'ok':True}
 closed=[{'role':'buyer','author':f'c{i}','ts':now-60,'text':'삼성 298L 냉장고를 다른 가게에서 샀어요. 큰돈이지만 결제했어요.'} for i in range(5)]
 assert run({'mode':'test_durable_demand','village':{'in_town':[]},'forum':closed,'now':now},kit)=={'current_households':0,'forum_buyers':0,'ok':False}
 mixed=closed+[{'role':'buyer','author':'open','ts':now-60,'text':'삼성 298L 냉장고 649000원은 비싸서 안 샀어요.'}]
 assert run({'mode':'test_durable_demand','village':{'in_town':[]},'forum':mixed,'now':now},kit)=={'current_households':0,'forum_buyers':1,'ok':False}
 unit=[{'sku':'G4e4eabdb','kind':'goods','grade':'A'}]
 # A quote that cannot clear the latest proven 456,231 conversion price is rejected.
 assert 'error' in run({'mode':'test_durable_policy','sku':'G4e4eabdb','units':unit,'total':451459},kit)
 assert run({'mode':'test_durable_policy','sku':'G4e4eabdb','units':unit,'total':372215},kit)=={'ok':True,'sale_price':456231,'grade':'A'}
 assert run({'mode':'test_durable_policy','sku':'G4e4eabdb','units':[dict(unit[0],grade='B')],'total':267083},kit)=={'ok':True,'sale_price':456231,'grade':'B'}
 assert run({'mode':'test_pause_applies','target_mode':'durable_probe'},kit)=={'paused':False}
 assert run({'mode':'test_pause_applies','target_mode':'auto'},kit)=={'paused':True}
 assert run({'mode':'test_rank_recovery_freeze','rank':17},kit)=={'frozen':True}
 assert run({'mode':'test_rank_recovery_freeze','rank':17,'recent_exact_request':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':12,'recent_exact_request':True,'available_stock':16},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':19,'recent_verified_replacement':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':10},kit)=={'frozen':True}
 assert run({'mode':'test_rank_recovery_freeze','rank':4,'strong_public_demand':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':6,'strong_public_demand':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':19,'strong_public_demand':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':17,'recent_verified_replacement':True,'available_stock':17},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':17,'recent_verified_replacement':True,'available_stock':11},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':1},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':None},kit)=={'frozen':True}
 hot={'hot_products':{'G00000009':{'deals_1h':5,'unique_buyers_6h':20}}}
 assert run({'mode':'test_strong_public_demand','ledger':hot,'sku':'G00000009'},kit)=={'ok':True}
 assert run({'mode':'test_strong_public_demand','ledger':hot,'sku':'G00000008'},kit)=={'ok':False}
 assert run({'mode':'test_strong_public_demand','ledger':{'hot_products':{'G00000009':{'deals_1h':4,'unique_buyers_6h':99}}},'sku':'G00000009'},kit)=={'ok':False}
 assert run({'mode':'test_strong_public_demand','ledger':{'hot_products':{'G00000009':{'deals_1h':9,'unique_buyers_6h':19}}},'sku':'G00000009'},kit)=={'ok':False}
 assert run({'mode':'test_strong_public_demand','ledger':{'hot_products':[{'sku':'G00000009','deals_1h':8,'unique_buyers_6h':31}]},'sku':'G00000009'},kit)=={'ok':True}
 broad_loss={'deals_1h':5,'deals_6h':72,'unique_buyers_6h':61,'grades':{'B':{'deals_6h':1,'unique_buyers_6h':1}}}
 assert run({'mode':'test_loss_cap','product':broad_loss,'grade':'B','qty':1},kit)=={'credits':300}
 assert run({'mode':'test_loss_cap','product':dict(broad_loss,deals_1h=4),'grade':'B','qty':1},kit)=={'credits':0}
 live_loss={'active_needs':6,'deals_1h':3,'deals_6h':7,'unique_buyers_6h':7,'grades':{'C':{'deals_6h':1,'unique_buyers_6h':1}}}
 assert run({'mode':'test_loss_cap','product':live_loss,'grade':'C','qty':1},kit)=={'credits':300}
 assert run({'mode':'test_loss_cap','product':dict(live_loss,active_needs=2),'grade':'C','qty':1},kit)=={'credits':0}
 assert run({'mode':'test_loss_cap','product':live_loss,'grade':'C','qty':2},kit)=={'credits':0}
 exact=[{'sku':'G00000009','source':'direct_a2a','customer':'house-1','ts':9900}]
 assert run({'mode':'test_recent_exact_request','entries':exact,'sku':'G00000009','now':10000},kit)=={'ok':True}
 assert run({'mode':'test_recent_exact_request','entries':exact,'sku':'G00000008','now':10000},kit)=={'ok':False}
 assert run({'mode':'test_recent_exact_request','entries':exact,'sku':'G00000009','now':13000},kit)=={'ok':True}
 assert run({'mode':'test_recent_exact_request','entries':exact,'sku':'G00000009','now':14000},kit)=={'ok':True}
 assert run({'mode':'test_recent_exact_request','entries':exact,'sku':'G00000009','now':21000},kit)=={'ok':False}
 inferred=[{'sku':'G00000009','source':'direct_a2a_inferred','customer':'house-1','ts':9900,'inference':'unique_citrus_pack_at_most_1kg'}]
 assert run({'mode':'test_recent_exact_request','entries':inferred,'sku':'G00000009','now':10000},kit)=={'ok':True}
 graded=[{'sku':'G00000009','source':'direct_a2a','customer':'house-1','ts':9900,'desired_grades':['A','B']}]
 assert run({'mode':'test_recent_desired_grades','entries':graded,'sku':'G00000009','now':10000},kit)=={'grades':['A','B']}
 assert run({'mode':'test_recent_desired_grades','entries':graded,'sku':'G00000009','now':14000},kit)=={'grades':['A','B']}
 assert run({'mode':'test_recent_desired_grades','entries':graded,'sku':'G00000009','now':21000},kit)=={'grades':[]}
 latest={'state':'committed','sku':'G0746760c','received_at':9000}
 held=[{'sku':'G0746760c'}]
 assert run({'mode':'test_latest_commit_unconverted','previous':latest,'units':held,'now':10000},kit)=={'blocked':True}
 assert run({'mode':'test_latest_commit_unconverted','previous':latest,'units':held,'now':10000,'recent_verified_replacement':True},kit)=={'blocked':False}
 assert run({'mode':'test_durable_recovery_block','units':[{'sku':'G4e4eabdb'}]},kit)=={'blocked':True}
 assert run({'mode':'test_durable_recovery_block','units':[{'sku':'G159be1f8'}]},kit)=={'blocked':False}
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':25000},kit)=={'ok':True}
 assert run({'mode':'test_durable_recovery_cap','active':False,'total':25001},kit)=={'ok':True}
 over=run({'mode':'test_durable_recovery_cap','active':True,'total':25001},kit)
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':25000,'demanded_regrade':True},kit)=={'ok':True}
 regrade_over=run({'mode':'test_durable_recovery_cap','active':True,'total':25001,'demanded_regrade':True},kit)
 assert regrade_over['error']=='candidate above durable recovery cap' and regrade_over['cap']==25000
 assert over=={'error':'candidate above durable recovery cap','candidate_total':25001,'cap':25000,'retry_other_candidate':True}
 rec=run({'mode':'test_durable_record','policy':{'error':'durable probe requires a publicly proven A/B grade'},'units':[dict(unit[0],grade='C',unit='secret-unit')],'total':400000,'demand':{'current_households':1,'forum_buyers':11},'now':1000},kit)
 assert rec=={'ts':1000.0,'error':'durable probe requires a publicly proven A/B grade','grade':'C','total':400000,'current_households':1,'forum_buyers':11} and 'unit' not in rec
 settled_fridges=[{'sku':'G4e4eabdb','settled':True} for _ in range(5)]
 assert run({'mode':'test_durable_cycle','entries':settled_fridges[:4]},kit)=={'exhausted':False}
 assert run({'mode':'test_durable_cycle','entries':settled_fridges},kit)=={'exhausted':True}
 assert run({'mode':'test_durable_preemption','entries':settled_fridges[:3]},kit)=={'ready':False}
 assert run({'mode':'test_durable_preemption','entries':settled_fridges[:4]},kit)=={'ready':True}
 assert run({'mode':'test_durable_preemption','entries':settled_fridges},kit)=={'ready':False}
 assert 'error' in run({'mode':'test_durable_policy','sku':'G4e4eabdb','units':[dict(unit[0],grade='C')],'total':300000},kit)
 assert 'error' in run({'mode':'test_durable_policy','sku':'G4e4eabdb','units':unit,'total':500001},kit)
 assert run({'mode':'durable_probe','sku':'G4e4eabdb'},kit)=={'sku':'G4e4eabdb','qty':1,'max_total':500000,'required_grades':['A','B']}
