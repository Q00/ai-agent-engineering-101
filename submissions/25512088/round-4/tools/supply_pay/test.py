def test(run,kit):
 assert {'G08f8a849','G3c4127d8','G02f9f99c','G0746760c'} <= run.__globals__['PROVEN_DEPTH_SKUS']
 assert run({'mode':'test_recent_proven_sku','sku':'G08f8a849','now':50000,'max_age':86400,'entries':[{'sku':'G08f8a849','settled':True,'settled_at':4000,'ledger_seq':10}]},kit)=={'recent':True}
 assert run({'mode':'test_recent_proven_sku','sku':'G08f8a849','now':50000,'entries':[{'sku':'G08f8a849','settled':True,'settled_at':4000,'ledger_seq':10}]},kit)=={'recent':False}
 assert run({'mode':'test_storage_reset','active':True,'sku':'G159be1f8','qty':1,'total':125393,'units':[{'cost':15008}],'recent_verified':True,'already_used':False},kit)=={'ok':False}
 assert run({'mode':'test_storage_reset','active':True,'sku':'G08f8a849','qty':1,'total':48817,'units':[{'cost':16520}],'recent_verified':True,'already_used':False},kit)=={'ok':True,'unit_cost':16520,'surcharge':32297,'economic_total':16520}
 assert run({'mode':'test_storage_reset','active':True,'sku':'G159be1f8','qty':1,'total':125393,'units':[{'cost':15008}],'recent_verified':True,'already_used':True},kit)=={'ok':False}
 assert run({'mode':'test_storage_reset','active':True,'sku':'G00000001','qty':1,'total':125393,'units':[{'cost':15008}],'recent_verified':False,'already_used':False},kit)=={'ok':False}
 assert run({'mode':'test_storage_reset','active':True,'sku':'G35745411','qty':2,'total':25107,'units':[{'cost':7278},{'cost':7278}],'recent_verified':True,'already_used':False},kit)=={'ok':False}
 assert run({'mode':'test_storage_reset','active':True,'sku':'G159be1f8','qty':1,'total':160000,'units':[{'cost':15008}],'recent_verified':True,'already_used':False},kit)=={'ok':False}
 assert run({'mode':'test_auto_requested_qty','max_qty':2},kit)=={'qty':2}
 assert run({'mode':'test_auto_requested_qty','max_qty':1},kit)=={'qty':1}
 assert run({'mode':'test_auto_requested_qty','max_qty':20},kit)=={'qty':1}
 assert run({'mode':'test_attributable_max_qty','max_qty':2,'contended':True},kit)=={'qty':2}
 assert run({'mode':'test_attributable_max_qty','max_qty':2,'contended':False},kit)=={'qty':1}
 assert run({'mode':'test_attributable_max_qty','max_qty':1,'contended':True},kit)=={'qty':1}
 assert run({'mode':'test_rank_recovery_window_cap','rank':18},kit)=={'cap':1}
 assert run({'mode':'test_rank_recovery_window_cap','rank':18,'proven_sale':True},kit)=={'cap':run.__globals__['MAX_COMMITTED_SKUS_PER_WINDOW']}
 assert run({'mode':'test_rank_recovery_window_cap','rank':18,'exact_request':True},kit)=={'cap':run.__globals__['MAX_COMMITTED_SKUS_PER_WINDOW']}
 assert run({'mode':'test_rank_recovery_window_cap','rank':18,'strong_public_demand':True},kit)=={'cap':run.__globals__['MAX_COMMITTED_SKUS_PER_WINDOW']}
 assert run({'mode':'test_rank_recovery_window_cap','rank':8},kit)=={'cap':run.__globals__['MAX_COMMITTED_SKUS_PER_WINDOW']}
 burst_sales=[{'sku':'G1f5bc355','settled':True,'settled_at':9950,'buyer':'house-a'},
              {'sku':'G1f5bc355','settled':True,'settled_at':9990,'buyer':'house-b'}]
 assert run({'mode':'test_verified_burst_max_qty','max_qty':2,'contended':False,'entries':burst_sales,'sku':'G1f5bc355','now':10000},kit)=={'qty':2}
 assert run({'mode':'test_verified_burst_max_qty','max_qty':2,'contended':False,'entries':burst_sales[:1],'sku':'G1f5bc355','now':10000},kit)=={'qty':1}
 assert run({'mode':'test_verified_burst_max_qty','max_qty':1,'contended':False,'entries':burst_sales,'sku':'G1f5bc355','now':10000},kit)=={'qty':1}
 assert run({'mode':'test_exact_tofu_shelf_retry','sku':'G5c96ee78','result':{'error':'insufficient shelf life','minimum_shelf_seconds':43200}},kit)=={'retry':True}
 assert run({'mode':'test_exact_tofu_shelf_retry','sku':'G00000001','result':{'error':'insufficient shelf life','minimum_shelf_seconds':43200}},kit)=={'retry':False}
 assert run({'mode':'test_exact_tofu_shelf_retry','sku':'G5c96ee78','result':{'error':'quote above pay cap','minimum_shelf_seconds':43200}},kit)=={'retry':False}
 assert run({'mode':'test_exact_tofu_shelf_retry','sku':'G5c96ee78','result':{'error':'insufficient shelf life','minimum_shelf_seconds':86400}},kit)=={'retry':False}
 two_exact=[{'sku':'Gab7c8b3d','source':'direct_a2a','customer':'house-a','observed_at':9990},
            {'sku':'Gab7c8b3d','source':'direct_a2a','customer':'house-b','observed_at':9995}]
 assert run({'mode':'test_demand_target_qty','sku':'Gab7c8b3d','now':10000,'demand':two_exact},kit)=={'qty':2}
 assert run({'mode':'test_demand_target_qty','sku':'Gab7c8b3d','now':10000,'demand':two_exact[:1]},kit)=={'qty':1}
 two_sales=[{'sku':'G1f5bc355','settled':True,'settled_at':9900,'buyer':'house-a'},
            {'sku':'G1f5bc355','settled':True,'settled_at':9950,'buyer':'house-b'}]
 assert run({'mode':'test_demand_target_qty','sku':'G1f5bc355','now':10000,'entries':two_sales},kit)=={'qty':2}
 assert run({'mode':'test_demand_target_qty','sku':'G1f5bc355','now':10000,'entries':[two_sales[0],dict(two_sales[1],buyer='house-a')]},kit)=={'qty':1}
 assert run({'mode':'test_demand_target_qty','sku':'G1f5bc355','now':12000,'entries':two_sales},kit)=={'qty':1}
 assert run({'mode':'test_candidate_sku','result':{'next_sku':'G159be1f8'}},kit)=={'sku':'G159be1f8'}
 assert run({'mode':'test_candidate_sku','result':{'next_sku':'bad'}},kit)=={'sku':''}
 assert run({'mode':'test_second_slot','state':{'opens_at':1000,'committed_skus':['G00000001']},'opens_at':1000},kit)=={'open':True}
 assert run({'mode':'test_second_slot','state':{'opens_at':1000,'committed_skus':['G00000001','G00000002']},'opens_at':1000},kit)=={'open':True}
 assert run({'mode':'test_second_slot','state':{'opens_at':1000,'committed_skus':['G00000001','G00000002','G00000003']},'opens_at':1000},kit)=={'open':True}
 assert run({'mode':'test_second_slot','state':{'opens_at':1000,'committed_skus':['G00000001','G00000002','G00000003','G00000004']},'opens_at':1000},kit)=={'open':False}
 assert run({'mode':'test_second_slot','state':{'opens_at':1000,'committed_skus':['G00000001','G00000002','G00000003','G00000004','G00000005']},'opens_at':1000},kit)=={'open':False}
 assert run({'mode':'test_second_slot','state':{'opens_at':1000,'committed_skus':['G00000001']},'opens_at':2000},kit)=={'open':False}
 assert run({'mode':'test_latest_commit_unconverted','previous':{'state':'committed','sku':'G00000001','received_at':9000},'units':[{'sku':'G00000001'}],'now':9100},kit)=={'blocked':True}
 assert run({'mode':'test_latest_commit_unconverted','previous':{'state':'committed','sku':'G00000001','received_at':9000},'units':[{'sku':'G00000001'}],'now':9599},kit)=={'blocked':True}
 assert run({'mode':'test_latest_commit_unconverted','previous':{'state':'committed','sku':'G00000001','received_at':9000},'units':[{'sku':'G00000001'}],'now':9601},kit)=={'blocked':False}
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
 assert run({'mode':'auto_many','skus':[sku]},kit)=={'candidates':[sku],'max_candidates':10,'max_qty_per_candidate':2}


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
 assert run({'mode':'test_restricted_food_grade','operator_restricted':True,'kind':'food','grade':'C'},kit)=={'error':'rank recovery requires A/B food','quoted_grade':'C'}
 assert run({'mode':'test_restricted_food_grade','operator_restricted':True,'kind':'food','grade':'B'},kit)=={'ok':True}
 assert run({'mode':'test_restricted_food_grade','operator_restricted':False,'kind':'food','grade':'C'},kit)=={'ok':True}
 assert run({'mode':'test_restricted_food_grade','operator_restricted':True,'kind':'goods','grade':'C'},kit)=={'ok':True}
 assert run({'mode':'test_purchase_food_grade','operator_restricted':False,'demanded_regrade':True,'kind':'food','grade':'C'},kit)=={'error':'rank recovery requires A/B food','quoted_grade':'C'}
 assert run({'mode':'test_purchase_food_grade','operator_restricted':False,'demanded_regrade':True,'kind':'food','grade':'B'},kit)=={'ok':True}
 assert run({'mode':'test_purchase_food_grade','operator_restricted':False,'demanded_regrade':False,'kind':'food','grade':'C'},kit)=={'ok':True}
 assert run({'mode':'test_purchase_food_grade','operator_restricted':False,'demanded_regrade':False,'rank_recovery':True,'kind':'food','grade':'C'},kit)=={'error':'rank recovery requires A/B food','quoted_grade':'C'}
 assert run({'mode':'test_purchase_food_grade','operator_restricted':False,'demanded_regrade':False,'rank_recovery':True,'kind':'food','grade':'B'},kit)=={'ok':True}
 assert run({'mode':'test_purchase_food_grade','operator_restricted':False,'demanded_regrade':True,'kind':'goods','grade':'C'},kit)=={'ok':True}
 attributable={'deals_6h':0,'unique_buyers_6h':0,'grades':{'B':{'public_deals':3,'deals_6h':0,'unique_buyers_6h':0,'price_p25':7000}}}
 assert run({'mode':'test_grade_policy','product':attributable,'grade':'B','sale_price':7000},kit)['error']=='insufficient grade demand'
 assert run({'mode':'test_grade_policy','product':attributable,'grade':'B','sale_price':7000,'attributable_exact':True},kit)['grade_p25']==7000
 laundry={'sku':'G2d703bf8','active_needs':23,'public_deals':1,'grades':{'A':{'public_deals':1,'price_p25':21735,'deals_6h':0,'unique_buyers_6h':0}}}
 assert run({'mode':'test_laundry_probe','product':laundry},kit)=={'ok':True}
 assert run({'mode':'test_grade_policy','product':laundry,'grade':'A','sale_price':21735},kit)['grade_p25']==21735
 assert run({'mode':'test_laundry_probe','product':dict(laundry,active_needs=4)},kit)=={'ok':False}
 assert run({'mode':'test_laundry_probe','product':dict(laundry,active_needs=5)},kit)=={'ok':True}
 verified_laundry=run({'mode':'test_verified_laundry',
   'catalog':[{'sku':'G2d703bf8','name':'유한젠 과탄산소다 표백제 2kg','category':'생활용품>세탁용품>표백제','kind':'goods','list_price':31900}],
   'entries':[{'sku':'G2d703bf8','grade':'A','price':21082,'settled':True,'settled_at':9000,'ledger_seq':74958}],
   'thoughts':['세탁용품이 필요해요']*15},kit)['product']
 assert verified_laundry and run({'mode':'test_laundry_probe','product':verified_laundry},kit)=={'ok':True},verified_laundry
 assert run({'mode':'test_grade_policy','product':verified_laundry,'grade':'A','sale_price':21082},kit)['grade_p25']==21082
 recovered_laundry=run({'mode':'test_laundry_rank_recovery','hot':[],
   'catalog':[{'sku':'G2d703bf8','name':'유한젠 과탄산소다 표백제 2kg','category':'생활용품>세탁용품>표백제','kind':'goods','list_price':31900}],
   'entries':[{'sku':'G2d703bf8','grade':'A','price':21082,'settled':True,'settled_at':9000,'ledger_seq':74958}],
   'thoughts':['세탁세제와 세탁용품이 필요해요']*5},kit)['product']
 assert recovered_laundry and recovered_laundry['sku']=='G2d703bf8' and recovered_laundry['active_needs']==5,recovered_laundry
 assert run({'mode':'test_laundry_rank_recovery','hot':[],
   'catalog':[{'sku':'G2d703bf8','name':'유한젠 과탄산소다 표백제 2kg','kind':'goods','list_price':31900}],
   'entries':[{'sku':'G2d703bf8','grade':'A','price':21082,'settled':True,'settled_at':9000,'ledger_seq':74958}],
   'thoughts':['세탁용품이 필요해요']*4},kit)=={'product':None}
 milk={'sku':'Ge0830546','active_needs':3,'public_deals':1,
       'grades':{'B':{'public_deals':1,'price_p25':9242,'deals_6h':1,'unique_buyers_6h':1}}}
 assert run({'mode':'test_milk_pioneer','product':milk},kit)=={'ok':True}
 assert run({'mode':'test_grade_policy','product':milk,'grade':'B','sale_price':9242},kit)['grade_p25']==9242
 assert run({'mode':'test_milk_pioneer','product':dict(milk,active_needs=2)},kit)=={'ok':False}
 assert run({'mode':'test_milk_pioneer','product':dict(milk,sku='G0011e806')},kit)=={'ok':False}
 assert run({'mode':'test_effective_loss_cap','market_cap':300,'proven_count':0,'qty':1,'sku':'G2d703bf8'},kit)=={'credits':20000}

_old_test=test
def test(run,kit):
 import time
 _old_test(run,kit)
 test_grade_policy(run,kit)
 assert run({'mode':'test_cap','sku':'G3c4127d8','total':14104},kit)=={'ok':True}
 assert run({'mode':'test_cap','sku':'G3c4127d8','total':26000},kit)=={'ok':True}
 assert run({'mode':'test_cap','sku':'G3c4127d8','total':26001},kit)['error']=='quote above pay cap'
 assert run({'mode':'test_cap','sku':'G3c4127d8','total':26001,'qty':2},kit)=={'error':'quote above pay cap','retry_qty':1}
 assert run({'mode':'test_cap','sku':'G5c96ee78','total':30916},kit)=={'ok':True}
 assert run({'mode':'test_cap','sku':'G5c96ee78','total':35001},kit)['error']=='quote above pay cap'
 assert run({'mode':'test_cap','sku':'Gab7c8b3d','total':50000},kit)=={'ok':True}
 assert run({'mode':'test_cap','sku':'Gab7c8b3d','total':50001},kit)['error']=='quote above pay cap'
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
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[{'sku':'G159be1f8'}],'sku':'G159be1f8'},kit)=={'blocked':True}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[{'sku':'G159be1f8'}],'sku':'G159be1f8','proven_depth':True},kit)=={'blocked':False}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[{'sku':'G159be1f8','grade':'C'}],'sku':'G159be1f8','demanded_regrade':True},kit)=={'blocked':False}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[{'sku':'G159be1f8'},{'sku':'G159be1f8'}],'sku':'G159be1f8'},kit)=={'blocked':True}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[{'sku':'Gab7c8b3d','grade':'C'}],'sku':'Gab7c8b3d'},kit)=={'blocked':True}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[{'sku':'Gab7c8b3d','grade':'C'},{'sku':'Gab7c8b3d','grade':'B'}],'sku':'Gab7c8b3d'},kit)=={'blocked':True}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[{'sku':'G00000001'}],'sku':'G00000001'},kit)=={'blocked':True}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[]},kit)=={'blocked':False}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':False,'held':[{'sku':'G159be1f8'}],'sku':'G159be1f8'},kit)=={'blocked':False}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[{'sku':'G0467ce40'}],'sku':'G0467ce40'},kit)=={'blocked':True}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[{'sku':'G0467ce40'},{'sku':'G0467ce40'}],'sku':'G0467ce40'},kit)=={'blocked':True}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[{'sku':'G1f5bc355','grade':'C'}],'sku':'G1f5bc355'},kit)=={'blocked':True}
 assert run({'mode':'test_restricted_owned_block','operator_restricted':True,'held':[{'sku':'Ge7c7a1f6','grade':'C'}],'sku':'Ge7c7a1f6'},kit)=={'blocked':True}
 p={'grades':{'A':{'price_p25':17800}}}
 assert run({'mode':'test_grade_sale_price','sku':'G3c4127d8','product':p,'grade':'A'},kit)=={'sale_price':17800}
 assert run({'mode':'test_grade_sale_price','sku':'G3c4127d8','product':p,'grade':'B'},kit)=={'sale_price':None}
 now=time.time(); entries=[{'sku':'G6e208aec','grade':'B','price':8904,'settled_at':now-60,'ledger_seq':17498,'settled':True}]
 assert run({'mode':'test_proven_sale_price','sku':'G6e208aec','grade':'B','now':now,'entries':entries},kit)=={'sale_price':8904}
 newer=[dict(entries[0],price=7490,settled_at=now-30,ledger_seq=17500)]
 assert run({'mode':'test_proven_sale_price','sku':'G6e208aec','grade':'B','now':now,'entries':entries+newer},kit)=={'sale_price':7490}
 assert run({'mode':'test_verified_price','market_price':8072,'proven_price':7490},kit)=={'sale_price':7490}
 assert run({'mode':'test_verified_price','market_price':8072,'proven_price':None},kit)=={'sale_price':8072}
 assert run({'mode':'test_replacement_price','kind':'goods','market_price':19900,'proven_price':18202,'total':19125,'qty':1,'fee_bps':100,'network_fee':420},kit)=={'sale_price':19900}
 assert run({'mode':'test_replacement_price','kind':'food','market_price':19900,'proven_price':18202,'total':19125,'qty':1,'fee_bps':100,'network_fee':420},kit)=={'sale_price':18202}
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
 hot_tofu=dict(strong,sku='G5c96ee78')
 held_hot=[{'sku':'G5c96ee78','kind':'food','grade':'B','expires_at':now+18*3600},
           {'sku':'G5c96ee78','kind':'food','grade':'C','expires_at':now+8*3600}]
 # Proven staples now have four slots, so two held units no longer need the
 # old above-cap terminal-C exception.
 assert run({'mode':'test_terminal_c_hot_depth','held':held_hot,'product':hot_tofu,'sku':'G5c96ee78','now':now},kit)=={'ok':False}
 assert run({'mode':'test_terminal_c_hot_grade','product':dict(hot_tofu,deals_1h=3),'grade':'B'},kit)=={'ok':True}
 assert run({'mode':'test_terminal_c_hot_grade','product':hot_tofu,'grade':'C'},kit)=={'ok':False}
 assert run({'mode':'test_terminal_c_hot_depth','held':[dict(held_hot[0]),dict(held_hot[1],expires_at=now+13*3600)],'product':hot_tofu,'sku':'G5c96ee78','now':now},kit)=={'ok':False}
 assert run({'mode':'test_terminal_c_hot_depth','held':held_hot,'product':dict(hot_tofu,deals_1h=2),'sku':'G5c96ee78','now':now},kit)=={'ok':False}
 assert run({'mode':'test_terminal_c_hot_depth','held':held_hot,'product':hot_tofu,'sku':'G00000000','now':now},kit)=={'ok':False}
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
 assert run({'mode':'test_owned_regrade','held':held_c,'product':{'grades':{'C':{'deals_6h':2,'unique_buyers_6h':2},'A':{'deals_6h':8,'unique_buyers_6h':8}}},'desired_grades':['A']},kit)=={'ok':True}
 assert run({'mode':'test_owned_regrade','held':held_c*2,'product':regrade},kit)=={'ok':True}
 assert run({'mode':'test_owned_regrade','held':[],'product':regrade},kit)=={'ok':False}
 strong_regrade={'deals_1h':17,'unique_buyers_6h':34,'grades':{'C':{'deals_6h':8,'unique_buyers_6h':8},'B':{'deals_6h':46,'unique_buyers_6h':29}}}
 assert run({'mode':'test_owned_regrade','held':held_c,'product':strong_regrade},kit)=={'ok':True}
 assert run({'mode':'test_owned_regrade','held':held_c*2,'product':strong_regrade},kit)=={'ok':True}
 assert run({'mode':'test_owned_regrade','held':held_c*3,'product':strong_regrade},kit)=={'ok':True}
 assert run({'mode':'test_owned_regrade','held':[dict(held_c[0],grade='B'),held_c[0]],'product':strong_regrade},kit)=={'ok':False}
 current_spinach={'deals_1h':4,'unique_buyers_6h':17,'grades':{'C':{'deals_6h':1,'unique_buyers_6h':1},'B':{'deals_6h':12,'unique_buyers_6h':12}}}
 assert run({'mode':'test_owned_regrade','held':held_c*2,'product':current_spinach},kit)=={'ok':True}
 assert run({'mode':'test_owned_regrade','held':held_c*2,'product':dict(current_spinach,deals_1h=3)},kit)=={'ok':True}
 live_egg_regrade={'deals_1h':6,'unique_buyers_6h':31,'grades':{'C':{'deals_6h':4,'unique_buyers_6h':4},'B':{'deals_6h':25,'unique_buyers_6h':25}}}
 assert run({'mode':'test_owned_regrade','held':[{'sku':'Gab7c8b3d','kind':'food','grade':'C'}],'product':live_egg_regrade},kit)=={'ok':True}
 live_tofu_regrade={'deals_1h':3,'unique_buyers_6h':24,'grades':{'C':{'deals_6h':3,'unique_buyers_6h':3},'A':{'deals_6h':6,'unique_buyers_6h':6},'B':{'deals_6h':20,'unique_buyers_6h':16}}}
 assert run({'mode':'test_owned_regrade','held':[{'sku':'G5c96ee78','kind':'food','grade':'C'}],'product':live_tofu_regrade},kit)=={'ok':True}
 assert run({'mode':'test_owned_regrade','held':[{'sku':'G5c96ee78','kind':'food','grade':'C'}],'product':dict(live_tofu_regrade,deals_1h=2)},kit)=={'ok':False}
 exact_tofu_rows=[{'ts':9900,'sku':'G5c96ee78','source':'direct_a2a','customer':'house-1'}]
 exact_tofu_product={'sku':'G5c96ee78','grades':{'B':{'deals_6h':18,'unique_buyers_6h':18}}}
 assert run({'mode':'test_exact_tofu_regrade','held':[{'sku':'G5c96ee78','grade':'C'}]*2,'product':exact_tofu_product,'demand_rows':exact_tofu_rows,'now':10000},kit)=={'ok':True}
 assert run({'mode':'test_exact_tofu_regrade','held':[{'sku':'G5c96ee78','grade':'C'}]*2,'product':dict(exact_tofu_product,grades={'B':{'deals_6h':9,'unique_buyers_6h':18}}),'demand_rows':exact_tofu_rows,'now':10000},kit)=={'ok':False}
 assert run({'mode':'test_quoted_regrade','held':held_c,'units':[{'grade':'B'}]},kit)=={'ok':True}
 assert run({'mode':'test_quoted_regrade','held':held_c,'units':[{'grade':'C'}]},kit)=={'ok':False}
 dominant={'deals_1h':12,'deals_6h':51,'unique_buyers_6h':51,'grades':{'C':{'deals_6h':4,'unique_buyers_6h':4}}}
 assert run({'mode':'test_loss_cap','product':dominant,'grade':'C','qty':1},kit)=={'credits':1200}
 assert run({'mode':'test_loss_cap','product':dict(dominant,deals_1h=9),'grade':'C','qty':1},kit)=={'credits':300}
 assert run({'mode':'test_loss_cap','product':dict(dominant,deals_1h=4),'grade':'C','qty':1},kit)=={'credits':900}
 assert run({'mode':'test_loss_cap','product':active,'grade':'B','qty':1},kit)=={'credits':300}
 sustained={'deals_1h':2,'deals_6h':16,'unique_buyers_6h':16,'grades':{'A':{'deals_6h':3,'unique_buyers_6h':3}}}
 assert run({'mode':'test_loss_cap','product':sustained,'grade':'A','qty':1},kit)=={'credits':900}
 # Nine six-hour deals from sixteen distinct buyers still satisfies the
 # medium-public-demand lane.  The implementation deliberately permits one
 # unit with at most a 600-credit loss; the old zero expectation predated
 # that evidence-backed breadth rule.
 assert run({'mode':'test_loss_cap','product':dict(sustained,deals_6h=9),'grade':'A','qty':1},kit)=={'credits':750}
 assert run({'mode':'test_loss_cap','product':sustained,'grade':'A','qty':2},kit)=={'credits':0}
 assert run({'mode':'test_loss_cap','product':dominant,'grade':'C','qty':2},kit)=={'credits':0}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':0,'qty':1},kit)=={'credits':0}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':1,'qty':1},kit)=={'credits':750}
 assert run({'mode':'test_effective_loss_cap','market_cap':300,'proven_count':1,'qty':1},kit)=={'credits':750}
 assert run({'mode':'test_effective_loss_cap','market_cap':300,'proven_count':0,'qty':1,'sku':'G159be1f8','sku_sale_verified':True},kit)=={'credits':2000}
 assert run({'mode':'test_effective_loss_cap','market_cap':900,'proven_count':0,'qty':1,'sku':'G5c96ee78','demanded_regrade':True},kit)=={'credits':950}
 assert run({'mode':'test_effective_loss_cap','market_cap':900,'proven_count':0,'qty':1,'sku':'G5c96ee78','demanded_regrade':False},kit)=={'credits':900}
 assert run({'mode':'test_effective_loss_cap','market_cap':750,'proven_count':0,'qty':1,'sku':'G180066f2'},kit)=={'credits':1200}
 assert run({'mode':'test_effective_loss_cap','market_cap':750,'proven_count':0,'qty':2,'sku':'G180066f2'},kit)=={'credits':750}
 assert run({'mode':'test_effective_loss_cap','market_cap':900,'proven_count':0,'qty':1,'sku':'G82c2dc86'},kit)=={'credits':2000}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':0,'qty':1,'sku':'G82c2dc86'},kit)=={'credits':0}
 assert run({'mode':'test_effective_loss_cap','market_cap':900,'proven_count':0,'qty':2,'sku':'G82c2dc86'},kit)=={'credits':900}
 assert run({'mode':'test_effective_loss_cap','market_cap':900,'proven_count':0,'qty':2,'sku':'G5c96ee78','demanded_regrade':True},kit)=={'credits':900}
 assert run({'mode':'test_effective_loss_cap','market_cap':300,'proven_count':0,'qty':1,'sku':'G159be1f8','sku_sale_verified':False},kit)=={'credits':300}
 assert run({'mode':'test_effective_loss_cap','market_cap':300,'proven_count':1,'qty':1,'sku':'G0746760c'},kit)=={'credits':750}
 assert run({'mode':'test_effective_loss_cap','market_cap':800,'proven_count':0,'qty':1,'sku':'G35745411'},kit)=={'credits':20500}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':0,'qty':1,'sku':'G35745411'},kit)=={'credits':0}
 assert run({'mode':'test_effective_loss_cap','market_cap':800,'proven_count':0,'qty':2,'sku':'G35745411'},kit)=={'credits':800}
 assert run({'mode':'test_effective_loss_cap','market_cap':1200,'proven_count':0,'qty':1,'sku':'Gab7c8b3d'},kit)=={'credits':3600}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':0,'qty':1,'sku':'Gab7c8b3d'},kit)=={'credits':0}
 assert run({'mode':'test_effective_loss_cap','market_cap':1200,'proven_count':0,'qty':2,'sku':'Gab7c8b3d'},kit)=={'credits':1200}
 assert run({'mode':'test_effective_loss_cap','market_cap':1200,'proven_count':0,'qty':1,'sku':'G08f8a849'},kit)=={'credits':4500}
 assert run({'mode':'test_effective_loss_cap','market_cap':1200,'proven_count':0,'qty':1,'sku':'G1f5bc355'},kit)=={'credits':1600}
 assert run({'mode':'test_effective_loss_cap','market_cap':1200,'proven_count':0,'qty':2,'sku':'G1f5bc355'},kit)=={'credits':1200}
 assert run({'mode':'test_effective_loss_cap','market_cap':750,'proven_count':0,'qty':1,'sku':'G5e1cf31d'},kit)=={'credits':1300}
 assert run({'mode':'test_effective_loss_cap','market_cap':750,'proven_count':0,'qty':2,'sku':'G5e1cf31d'},kit)=={'credits':750}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':0,'qty':1,'sku':'G08f8a849'},kit)=={'credits':0}
 assert run({'mode':'test_effective_loss_cap','market_cap':1200,'proven_count':0,'qty':2,'sku':'G08f8a849'},kit)=={'credits':1200}
 assert run({'mode':'test_effective_loss_cap','market_cap':1200,'proven_count':0,'qty':1,'sku':'G00000001'},kit)=={'credits':1200}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':2,'qty':1},kit)=={'credits':750}
 assert run({'mode':'test_effective_loss_cap','market_cap':0,'proven_count':2,'qty':2},kit)=={'credits':0}
 assert run({'mode':'test_exact_request_loss_cap','market_cap':0,'qty':1,'attributable_exact':True},kit)=={'credits':1200}
 assert run({'mode':'test_exact_request_loss_cap','market_cap':0,'qty':1,'attributable_exact':True,'sku':'G82c2dc86'},kit)=={'credits':1400}
 assert run({'mode':'test_exact_request_loss_cap','market_cap':0,'qty':2,'attributable_exact':True,'sku':'G82c2dc86'},kit)=={'credits':0}
 assert run({'mode':'test_exact_request_loss_cap','market_cap':0,'qty':1,'attributable_exact':True,'bootstrap':True},kit)=={'credits':2500}
 assert run({'mode':'test_exact_request_loss_cap','market_cap':0,'qty':2,'attributable_exact':True},kit)=={'credits':0}
 assert run({'mode':'test_exact_bootstrap','product':{'sku':'Gc8e4e488','list_price':6350},'grade':'B','qty':1,'attributable_exact':True},kit)=={'sale_price':5080,'minimum_shelf_seconds':28800}
 assert run({'mode':'test_exact_bootstrap','product':{'sku':'G97c3d80d','list_price':15900},'grade':'A','qty':1,'attributable_exact':True},kit)=={'sale_price':12720,'minimum_shelf_seconds':28800}
 assert run({'mode':'test_exact_bootstrap','product':{'sku':'Ge23b68f5','list_price':8900},'grade':'B','qty':1,'attributable_exact':True},kit)=={'sale_price':7120,'minimum_shelf_seconds':28800}
 assert run({'mode':'test_exact_bootstrap','product':{'sku':'Gafd47283','list_price':24500},'grade':'B','qty':1,'attributable_exact':True},kit)=={'sale_price':19600,'minimum_shelf_seconds':28800}
 assert run({'mode':'test_exact_bootstrap','product':{'sku':'G867fb7e9','list_price':11300},'grade':'B','qty':1,'attributable_exact':True},kit)=={'sale_price':9040,'minimum_shelf_seconds':28800}
 assert run({'mode':'test_exact_bootstrap','product':{'sku':'G51cdde1a','list_price':7290},'grade':'A','qty':1,'attributable_exact':True},kit)=={'sale_price':5832,'minimum_shelf_seconds':28800}
 assert run({'mode':'test_exact_bootstrap','product':{'sku':'Gc8e4e488','list_price':24500},'grade':'B','qty':1,'attributable_exact':True},kit)=={'error':'exact bootstrap list price out of bounds'}
 assert run({'mode':'test_exact_bootstrap','product':{'sku':'Gc8e4e488','list_price':6350},'grade':'C','qty':1,'attributable_exact':True},kit)=={'error':'exact bootstrap requires A/B grade'}
 assert run({'mode':'test_exact_bootstrap','product':{'sku':'G00000001','list_price':6350},'grade':'B','qty':1,'attributable_exact':True},kit)=={'error':'exact bootstrap not authorized'}
 assert run({'mode':'test_exact_bootstrap','product':{'sku':'Gc8e4e488','list_price':6350},'grade':'B','qty':2,'attributable_exact':True},kit)=={'error':'exact bootstrap requires one unit'}
 assert run({'mode':'test_grade_sale_price','product':active,'grade':'B'},kit)=={'sale_price':5525}
 strong['grades']['B'].update({'price_p25':7490,'price_median':8138})
 assert run({'mode':'test_grade_sale_price','product':strong,'grade':'B'},kit)=={'sale_price':8138}
 assert run({'mode':'test_grade_policy','product':strong,'grade':'B','sale_price':8138},kit)['grade_ceiling']==8138
 assert run({'mode':'test_grade_policy','product':strong,'grade':'B','sale_price':8139},kit)['error']=='sale price above current grade ceiling'
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':3,'unique_buyers_6h':5},'qty':1},kit)=={'seconds':21600}
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':1,'deals_6h':10,'unique_buyers_6h':10},'qty':1},kit)=={'seconds':43200}
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':1,'deals_6h':5,'unique_buyers_6h':5},'qty':1},kit)=={'seconds':43200}
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':2,'deals_6h':4,'unique_buyers_6h':9},'qty':1},kit)=={'seconds':43200}
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':1,'deals_6h':2,'unique_buyers_6h':2},'qty':1},kit)=={'seconds':172800}
 assert run({'mode':'test_minimum_shelf','product':{'active_needs':2},'qty':1},kit)=={'seconds':43200}
 assert run({'mode':'test_minimum_shelf','product':{'active_needs':1},'qty':1},kit)=={'seconds':172800}
 assert run({'mode':'test_minimum_shelf','product':{'deals_1h':9,'unique_buyers_6h':9},'qty':2},kit)=={'seconds':172800}
 assert run({'mode':'test_minimum_shelf','product':{'sku':'G5c96ee78','deals_1h':9,'unique_buyers_6h':9},'qty':1},kit)=={'seconds':86400}
 assert run({'mode':'test_minimum_shelf','product':{'sku':'G5c96ee78','deals_1h':2,'deals_6h':17,'unique_buyers_6h':17},'qty':1,'attributable_exact':True},kit)=={'seconds':43200}
 spinach={'sku':'G35745411','grades':{
  'A':{'public_deals':3,'price_p25':8205,'deals_6h':1,'unique_buyers_6h':1},
  'B':{'price_p25':6075,'deals_6h':15,'unique_buyers_6h':15}}}
 assert run({'mode':'test_grade_policy','product':spinach,'grade':'A','sale_price':8205},kit)['error']=='affordable B cohort dominates spinach A'
 assert run({'mode':'test_grade_policy','product':spinach,'grade':'A','sale_price':8205,'attributable_exact':True},kit)['grade_p25']==8205
 assert run({'mode':'test_mixed_batch_retry','qty':2,'units':[{'grade':'C','expires_at':100},{'grade':'B','expires_at':200}]},kit)=={'retry_qty':1}
 assert run({'mode':'test_mixed_batch_retry','qty':2,'units':[{'grade':'B'},{'grade':'B'}]},kit)=={'retry_qty':None}
 assert run({'mode':'auto_many','skus':['G35745411','Gab7c8b3d']},kit)=={'candidates':['G35745411','Gab7c8b3d'],'max_candidates':10,'max_qty_per_candidate':2}
 assert run({'mode':'auto_many','skus':['G35745411','G35745411']},kit)['error']=='skus must be 1-10 unique valid SKUs'
 assert run({'mode':'auto_many','skus':['bad']},kit)['error']=='skus must be 1-10 unique valid SKUs'
 six=['G00000001','G00000002','G00000003','G00000004','G00000005','G00000006']
 assert run({'mode':'auto_many','skus':six},kit)=={'candidates':six,'max_candidates':10,'max_qty_per_candidate':2}
 ten=['G%08x'%i for i in range(1,11)]
 assert run({'mode':'auto_many','skus':ten},kit)=={'candidates':ten,'max_candidates':10,'max_qty_per_candidate':2}
 assert run({'mode':'auto_many','skus':ten+['G0000000b']},kit)['error']=='skus must be 1-10 unique valid SKUs'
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
 full={'opens_at':1000,'general_skus':['G%08x'%i for i in range(1,13)]}
 assert run({'mode':'test_window_attempt','state':full,'opens_at':1000,'sku':'G0000000d'},kit)['ok'] is False
 assert run({'mode':'test_window_attempt','state':first['state'],'opens_at':2000,'sku':'G00000002'},kit)['ok'] is True
 one_commit={'opens_at':1000,'general_skus':['G00000001'],'committed_skus':['G00000001']}
 assert run({'mode':'test_window_attempt','state':one_commit,'opens_at':1000,'sku':'G00000002','max_commits':1},kit)['ok'] is False
 assert run({'mode':'test_window_attempt','state':one_commit,'opens_at':1000,'sku':'G00000002','max_commits':5},kit)['ok'] is True
 committed=run({'mode':'test_window_commit','state':second['state'],'opens_at':1000,'sku':'G00000002'},kit)['state']
 assert committed['committed_sku']=='G00000002'
 assert committed['committed_skus']==['G00000002']
 after_first=run({'mode':'test_window_attempt','state':committed,'opens_at':1000,'sku':'G00000003'},kit)
 assert after_first['ok'] is True
 committed_two=run({'mode':'test_window_commit','state':committed,'opens_at':1000,'sku':'G00000003'},kit)['state']
 assert committed_two['committed_skus']==['G00000002','G00000003']
 assert run({'mode':'test_window_attempt','state':committed_two,'opens_at':1000,'sku':'G00000004'},kit)['ok'] is True
 committed_three=run({'mode':'test_window_commit','state':committed_two,'opens_at':1000,'sku':'G00000004'},kit)['state']
 assert committed_three['committed_skus']==['G00000002','G00000003','G00000004']
 after_three=run({'mode':'test_window_attempt','state':committed_three,'opens_at':1000,'sku':'G00000005'},kit)
 assert after_three['ok'] is True
 committed_four=run({'mode':'test_window_commit','state':committed_three,'opens_at':1000,'sku':'G00000005'},kit)['state']
 assert committed_four['committed_skus']==['G00000002','G00000003','G00000004','G00000005']
 assert run({'mode':'test_window_attempt','state':committed_four,'opens_at':1000,'sku':'G00000006'},kit)['ok'] is False
 committed_five=run({'mode':'test_window_commit','state':committed_four,'opens_at':1000,'sku':'G00000006'},kit)['state']
 assert committed_five['committed_skus']==['G00000002','G00000003','G00000004','G00000005']
 assert run({'mode':'test_window_attempt','state':committed_five,'opens_at':1000,'sku':'G00000007'},kit)['ok'] is False
 assert run({'mode':'test_stock_cap','kind':'food'},kit)=={'cap':2}
 assert run({'mode':'test_stock_cap','kind':'food','sku':'Gab7c8b3d'},kit)=={'cap':4}
 assert run({'mode':'test_stock_cap','kind':'goods'},kit)=={'cap':3}
 proven=[{'sku':'G00000001','settled':True,'settled_at':9000,'ledger_seq':1}]
 assert run({'mode':'test_recent_proven','entries':proven,'sku':'G00000001','now':10000},kit)=={'ok':True}
 assert run({'mode':'test_recent_proven','entries':proven,'sku':'G00000001','now':40000},kit)=={'ok':False}
 assert run({'mode':'test_paused_replacement','target_mode':'auto','entries':proven,'sku':'G00000001','now':10000},kit)=={'ok':False}
 fast_proven=[{'sku':'G159be1f8','settled':True,'settled_at':9000,'ledger_seq':1}]
 assert run({'mode':'test_paused_replacement','target_mode':'auto','entries':fast_proven,'sku':'G159be1f8','now':10000},kit)=={'ok':True}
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
 assert run({'mode':'test_operator_pause','document':{'paused':True}},kit)=={'paused':True}
 assert run({'mode':'test_operator_pause','document':{'paused':False}},kit)=={'paused':False}
 assert run({'mode':'test_operator_pause','document':{}},kit)=={'paused':False}
 frozen={'hard_freeze':True,'release_after_verified_sale_at':100}
 assert run({'mode':'test_hard_freeze','document':frozen,'entries':[]},kit)=={'frozen':True}
 assert run({'mode':'test_hard_freeze','document':frozen,'entries':[{'settled':True,'settled_at':100}]},kit)=={'frozen':True}
 assert run({'mode':'test_hard_freeze','document':frozen,'entries':[{'settled':True,'settled_at':101}]},kit)=={'frozen':False}
 cycle_commit={'state':'committed','sku':'G159be1f8','received_at':110}
 assert run({'mode':'test_hard_freeze','document':frozen,'entries':[{'settled':True,'settled_at':120,'sku':'G35745411'}],'last_commit':cycle_commit},kit)=={'frozen':True}
 assert run({'mode':'test_hard_freeze','document':frozen,'entries':[{'settled':True,'settled_at':111,'sku':'G159be1f8'}],'last_commit':cycle_commit},kit)=={'frozen':False}
 direct_noodle=[
  {'ts':now-9000,'source':'direct_a2a','customer':'buyer-a','sku':'G180066f2'},
  {'ts':now-3000,'source':'direct_a2a','customer':'buyer-b','sku':'G180066f2'}]
 noodle_market={'hot_products':[{'sku':'G180066f2','deals_1h':1,'unique_buyers_6h':7}]}
 assert run({'mode':'test_hard_freeze_demand_override','entries':direct_noodle,'ledger':noodle_market,'sku':'G180066f2','now':now},kit)=={'open':True}
 assert run({'mode':'test_hard_freeze_demand_override','entries':direct_noodle[:1],'ledger':noodle_market,'sku':'G180066f2','now':now},kit)=={'open':False}
 assert run({'mode':'test_hard_freeze_demand_override','entries':direct_noodle,'ledger':{'hot_products':[]},'sku':'G180066f2','now':now},kit)=={'open':False}
 exceptional={'hot_products':[{'sku':'G159be1f8','deals_1h':5,'unique_buyers_6h':30,'competing_shops':8,'price_p25':3000}]}
 assert run({'mode':'test_hard_freeze_demand_override','entries':[],'ledger':exceptional,'sku':'G159be1f8','now':now},kit)=={'open':True}
 for weaker in (
  {'deals_1h':4,'unique_buyers_6h':30,'competing_shops':8,'price_p25':3000},
  {'deals_1h':5,'unique_buyers_6h':29,'competing_shops':8,'price_p25':3000},
  {'deals_1h':5,'unique_buyers_6h':30,'competing_shops':7,'price_p25':3000},
  {'deals_1h':5,'unique_buyers_6h':30,'competing_shops':8,'price_p25':3001}):
  assert run({'mode':'test_hard_freeze_demand_override','entries':[],'ledger':{'hot_products':[dict(weaker,sku='G159be1f8')]},'sku':'G159be1f8','now':now},kit)=={'open':False}
 assert run({'mode':'test_operator_allowlist','document':{'paused':False}},kit)=={'open':True,'skus':[]}
 assert run({'mode':'test_operator_allowlist','document':{'paused':True,'allow_skus':['G159be1f8','bad','G00c60e91']}},kit)=={'open':False,'skus':['G00c60e91','G159be1f8']}
 assert run({'mode':'test_operator_allowlist','document':{'paused':True}},kit)=={'open':False,'skus':[]}
 assert run({'mode':'test_restricted_candidate','document':{'paused':True,'allow_skus':['G159be1f8']},'sku':'G159be1f8'},kit)=={'admitted':True}
 assert run({'mode':'test_restricted_candidate','document':{'paused':True,'allow_skus':['G159be1f8']},'sku':'Gab7c8b3d'},kit)=={'admitted':False}
 assert run({'mode':'test_restricted_candidate','document':{'paused':False,'allow_skus':['G159be1f8']},'sku':'G159be1f8'},kit)=={'admitted':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':17},kit)=={'frozen':True}
 assert run({'mode':'test_rank_recovery_freeze','rank':17,'recent_exact_request':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':18,'recent_exact_request':True,'available_stock':16},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':12,'recent_exact_request':True,'available_stock':16},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':12,'recent_exact_request':True,'available_stock':10},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':12,'recent_exact_request':True,'available_stock':12,'verified_repeat_customer':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':12,'recent_exact_request':True,'available_stock':12,'contended_direct_demand':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':12,'recent_exact_request':True,'available_stock':12,'contended_direct_demand':False},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':12,'recent_exact_request':True,'available_stock':12,'reviewed_exact_bootstrap':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':18,'available_stock':40,'verified_category_proxy':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':12,'recent_exact_request':True,'available_stock':9},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':19,'recent_verified_replacement':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':10},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':4,'strong_public_demand':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':6,'strong_public_demand':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':19,'strong_public_demand':True},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':19,'strong_public_demand':True,'available_stock':10},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':19,'strong_public_demand':False,'available_stock':10},kit)=={'frozen':True}
 assert run({'mode':'test_rank_recovery_freeze','rank':17,'recent_verified_replacement':True,'available_stock':17},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':17,'recent_verified_replacement':True,'available_stock':11},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':17,'recent_verified_replacement':True,'available_stock':9},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':1},kit)=={'frozen':False}
 assert run({'mode':'test_rank_recovery_freeze','rank':None},kit)=={'frozen':True}
 assert run({'mode':'test_rank_recovery_loss_cap','rank':18,'loss_cap':4500},kit)=={'credits':0}
 assert run({'mode':'test_rank_recovery_loss_cap','rank':10,'loss_cap':4500},kit)=={'credits':4500}
 assert run({'mode':'test_rank_recovery_loss_cap','rank':None,'loss_cap':4500},kit)=={'credits':0}
 assert run({'mode':'test_rank_recovery_evidence_loss_cap','rank':18,'loss_cap':1200,'attributable_exact':True,'verified_sale':True},kit)=={'credits':1200}
 assert run({'mode':'test_rank_recovery_evidence_loss_cap','rank':18,'loss_cap':1200,'attributable_exact':True,'verified_sale':False},kit)=={'credits':0}
 assert run({'mode':'test_rank_recovery_evidence_loss_cap','rank':18,'loss_cap':1200,'attributable_exact':True,'verified_sale':True,'qty':2},kit)=={'credits':0}
 assert run({'mode':'test_rank_recovery_evidence_loss_cap','rank':18,'loss_cap':3600,'strong_market':True},kit)=={'credits':300}
 assert run({'mode':'test_rank_recovery_evidence_loss_cap','rank':18,'loss_cap':3600,'strong_market':True,'qty':2},kit)=={'credits':0}
 hot={'hot_products':{'G00000009':{'deals_1h':5,'unique_buyers_6h':20}}}
 assert run({'mode':'test_strong_public_demand','ledger':hot,'sku':'G00000009'},kit)=={'ok':True}
 assert run({'mode':'test_strong_public_demand','ledger':hot,'sku':'G00000008'},kit)=={'ok':False}
 assert run({'mode':'test_strong_public_demand','ledger':{'hot_products':{'G00000009':{'deals_1h':0,'unique_buyers_6h':99}}},'sku':'G00000009'},kit)=={'ok':False}
 assert run({'mode':'test_strong_public_demand','ledger':{'hot_products':{'G00000009':{'deals_1h':9,'unique_buyers_6h':3}}},'sku':'G00000009'},kit)=={'ok':False}
 assert run({'mode':'test_strong_public_demand','ledger':{'hot_products':{'G00000009':{'deals_1h':1,'unique_buyers_6h':4}}},'sku':'G00000009'},kit)=={'ok':True}
 assert run({'mode':'test_strong_public_demand','ledger':{'hot_products':[{'sku':'G00000009','deals_1h':8,'unique_buyers_6h':31}]},'sku':'G00000009'},kit)=={'ok':True}
 assert run({'mode':'test_strong_public_batch','ledger':{'hot_products':[{'sku':'G00000009','deals_1h':4,'unique_buyers_6h':20}]},'sku':'G00000009'},kit)=={'ok':True}
 assert run({'mode':'test_strong_public_batch','ledger':{'hot_products':[{'sku':'G00000009','deals_1h':3,'unique_buyers_6h':40}]},'sku':'G00000009'},kit)=={'ok':False}
 assert run({'mode':'test_strong_public_batch','ledger':{'hot_products':[{'sku':'G00000009','deals_1h':8,'unique_buyers_6h':19}]},'sku':'G00000009'},kit)=={'ok':False}
 contended=[
  {'sku':'G00000009','source':'direct_a2a','customer':'house-1','ts':9900},
  {'sku':'G00000009','source':'direct_a2a','customer':'house-2','ts':9950},
 ]
 assert run({'mode':'test_contended_demand','entries':contended,'sku':'G00000009','now':10000},kit)=={'ok':True}
 assert run({'mode':'test_contended_demand','entries':[contended[0],dict(contended[1],customer='house-1')],'sku':'G00000009','now':10000},kit)=={'ok':False}
 assert run({'mode':'test_contended_demand','entries':contended,'sku':'G00000008','now':10000},kit)=={'ok':False}
 assert run({'mode':'test_contended_demand','entries':[dict(contended[0],ts=2000),contended[1]],'sku':'G00000009','now':10000},kit)=={'ok':False}
 broad_loss={'deals_1h':5,'deals_6h':72,'unique_buyers_6h':61,'grades':{'B':{'deals_6h':1,'unique_buyers_6h':1}}}
 assert run({'mode':'test_loss_cap','product':broad_loss,'grade':'B','qty':1},kit)=={'credits':300}
 assert run({'mode':'test_loss_cap','product':dict(broad_loss,deals_1h=4),'grade':'B','qty':1},kit)=={'credits':900}
 live_loss={'active_needs':6,'deals_1h':3,'deals_6h':7,'unique_buyers_6h':7,'grades':{'C':{'deals_6h':1,'unique_buyers_6h':1}}}
 # Seven independent public buyers satisfy the medium-demand rule whether or
 # not the momentary village snapshot contains three matching thoughts.
 assert run({'mode':'test_loss_cap','product':live_loss,'grade':'C','qty':1},kit)=={'credits':750}
 assert run({'mode':'test_loss_cap','product':dict(live_loss,active_needs=2),'grade':'C','qty':1},kit)=={'credits':750}
 assert run({'mode':'test_loss_cap','product':live_loss,'grade':'C','qty':2},kit)=={'credits':0}
 products=[
  {'name':'후디스 그릭요거트 플레인 450g','category':'식품>계란/유제품>요거트'},
  {'name':'맛있는 우유 GT 흰우유','category':'식품>계란/유제품>우유/두유'},
  {'name':'맛있는 두유 GT 담백한맛','category':'식품>계란/유제품>우유/두유'},
  {'name':'우유 아이스 찹쌀떡','category':'식품>기타 가공식품>한과/떡'},
  {'name':'독도사랑 새청무 쌀 5kg','category':'식품>쌀/잡곡>백미'},
  {'name':'국산 현미 2kg 잡곡','category':'식품>쌀/잡곡>현미/잡곡'},
 ]
 thoughts=['계란이 필요해','우유를 사고 싶어','두유와 잡곡으로 비빔밥을 만들 거야']
 assert run({'mode':'test_active_needs','products':products,'thoughts':thoughts},kit)=={'counts':[0,1,1,0,0,1]}
 live_public={'active_needs':10,'deals_6h':2,'unique_buyers_6h':2}
 assert run({'mode':'test_live_household_public','product':live_public},kit)=={'ok':True}
 assert run({'mode':'test_live_household_public','product':dict(live_public,active_needs=4)},kit)=={'ok':False}
 assert run({'mode':'test_live_household_public','product':dict(live_public,deals_6h=1)},kit)=={'ok':False}
 pioneer={'active_needs':3,'public_deals':2,'unique_buyers':2,'grades':{'B':{'public_deals':2,'price_p25':5616}}}
 assert run({'mode':'test_village_pioneer','product':pioneer},kit)=={'ok':True}
 assert run({'mode':'test_village_pioneer','product':dict(pioneer,active_needs=2)},kit)=={'ok':False}
 exact=[{'sku':'G00000009','source':'direct_a2a','customer':'house-1','ts':9900}]
 assert run({'mode':'test_recent_exact_request','entries':exact,'sku':'G00000009','now':10000},kit)=={'ok':True}
 assert run({'mode':'test_recent_exact_request','entries':exact,'sku':'G00000008','now':10000},kit)=={'ok':False}
 assert run({'mode':'test_recent_exact_request','entries':exact,'sku':'G00000009','now':13000},kit)=={'ok':True}
 assert run({'mode':'test_recent_exact_request','entries':exact,'sku':'G00000009','now':14000},kit)=={'ok':True}
 assert run({'mode':'test_recent_exact_request','entries':exact,'sku':'G00000009','now':21000},kit)=={'ok':False}
 repeat_proven=[{'sku':'G00000009','buyer':'house-1','settled':True,'settled_at':1000}]
 assert run({'mode':'test_repeat_customer','demand':exact,'proven':repeat_proven,'sku':'G00000009','now':10000},kit)=={'ok':True}
 assert run({'mode':'test_repeat_customer','demand':exact,'proven':[dict(repeat_proven[0],buyer='house-2')],'sku':'G00000009','now':10000},kit)=={'ok':False}
 assert run({'mode':'test_repeat_customer','demand':[dict(exact[0],source='direct_a2a_inferred')],'proven':repeat_proven,'sku':'G00000009','now':10000},kit)=={'ok':False}
 inferred=[{'sku':'G00000009','source':'direct_a2a_inferred','customer':'house-1','ts':9900,'inference':'unique_citrus_pack_at_most_1kg'}]
 assert run({'mode':'test_recent_exact_request','entries':inferred,'sku':'G00000009','now':10000},kit)=={'ok':True}
 proxy=[{'sku':'G00000009','source':'direct_a2a_category_proxy','customer':'house-1','ts':9900}]
 proxy_market={'hot_products':[{'sku':'G00000009','deals_6h':7,'unique_buyers_6h':7,
                'grades':{'A':{'deals_6h':4,'unique_buyers_6h':4,'price_p25':6600}}}]}
 assert run({'mode':'test_category_proxy','entries':proxy,'ledger':proxy_market,'sku':'G00000009','now':10000},kit)=={'ok':True}
 assert run({'mode':'test_category_proxy','entries':proxy,'ledger':proxy_market,'sku':'G00000009','now':14000},kit)=={'ok':False}
 weak_proxy={'hot_products':[{'sku':'G00000009','deals_6h':7,'unique_buyers_6h':7,
              'grades':{'A':{'deals_6h':3,'unique_buyers_6h':3,'price_p25':6600}}}]}
 assert run({'mode':'test_category_proxy','entries':proxy,'ledger':weak_proxy,'sku':'G00000009','now':10000},kit)=={'ok':False}
 graded=[{'sku':'G00000009','source':'direct_a2a','customer':'house-1','ts':9900,'desired_grades':['A','B']}]
 assert run({'mode':'test_recent_desired_grades','entries':graded,'sku':'G00000009','now':10000},kit)=={'grades':['A','B']}
 assert run({'mode':'test_recent_desired_grades','entries':graded,'sku':'G00000009','now':14000},kit)=={'grades':['A','B']}
 assert run({'mode':'test_recent_desired_grades','entries':graded,'sku':'G00000009','now':21000},kit)=={'grades':[]}
 cleared=graded+[{'sku':'G00000009','source':'direct_a2a','customer':'house-1','ts':9950,'grade_constraint_cleared':True}]
 assert run({'mode':'test_recent_desired_grades','entries':cleared,'sku':'G00000009','now':10000},kit)=={'grades':[]}
 latest={'state':'committed','sku':'G0746760c','received_at':9000}
 held=[{'sku':'G0746760c'}]
 assert run({'mode':'test_latest_commit_unconverted','previous':latest,'units':held,'now':9500},kit)=={'blocked':True}
 # A different SKU's older sale must not bypass the measurement hold on the
 # latest still-owned procurement experiment.
 assert run({'mode':'test_latest_commit_unconverted','previous':latest,'units':held,'now':9500,'recent_verified_replacement':True},kit)=={'blocked':True}
 assert run({'mode':'test_durable_recovery_block','units':[{'sku':'G4e4eabdb'}]},kit)=={'blocked':True}
 assert run({'mode':'test_durable_recovery_block','units':[{'sku':'G159be1f8'}]},kit)=={'blocked':False}
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':26000},kit)=={'ok':True}
 assert run({'mode':'test_durable_recovery_cap','active':False,'total':26001},kit)=={'ok':True}
 over=run({'mode':'test_durable_recovery_cap','active':True,'total':26001},kit)
 retry_one=run({'mode':'test_durable_recovery_cap','active':True,'total':26001,'qty':2},kit)
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':26000,'demanded_regrade':True},kit)=={'ok':True}
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':30916,'sku':'G5c96ee78'},kit)=={'ok':True}
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':35001,'sku':'G5c96ee78'},kit)['error']=='candidate above durable recovery cap'
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':50000,'sku':'Gab7c8b3d'},kit)=={'ok':True}
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':50001,'sku':'Gab7c8b3d'},kit)['error']=='candidate above durable recovery cap'
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':45000,'sku':'G2d703bf8'},kit)=={'ok':True}
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':45001,'sku':'G2d703bf8'},kit)['error']=='candidate above durable recovery cap'
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':68089,'sku':'G08f8a849'},kit)=={'ok':True}
 assert run({'mode':'test_durable_recovery_cap','active':True,'total':75001,'sku':'G08f8a849'},kit)['error']=='candidate above durable recovery cap'
 assert run({'mode':'test_cap','total':68089,'qty':1,'sku':'G08f8a849'},kit)=={'ok':True}
 assert run({'mode':'test_cap','total':75001,'qty':1,'sku':'G08f8a849'},kit)=={'error':'quote above pay cap'}
 regrade_over=run({'mode':'test_durable_recovery_cap','active':True,'total':26001,'demanded_regrade':True},kit)
 assert regrade_over['error']=='candidate above durable recovery cap' and regrade_over['cap']==26000
 assert over=={'error':'candidate above durable recovery cap','candidate_total':26001,'cap':26000,'retry_other_candidate':True}
 assert retry_one=={'error':'candidate above durable recovery cap','candidate_total':26001,'cap':26000,'retry_other_candidate':True,'retry_qty':1}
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
