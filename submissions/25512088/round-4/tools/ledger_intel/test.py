def test(run,kit):
 r=run({'sku':'NONEXISTENT','mode':'hot'},kit)
 assert isinstance(r.get('available'),bool)
 if r.get('available'): assert r['hot_products']==[] and 'households' not in r
 products=[
  {'sku':'G00000001','name':'owned','deals_1h':9,'deals_6h':20,'unique_buyers_6h':20,'grades':{'B':{'deals_6h':10,'unique_buyers_6h':10}}},
  {'sku':'G00000002','name':'eligible','deals_1h':8,'deals_6h':10,'unique_buyers_6h':9,'grades':{'B':{'deals_6h':5,'unique_buyers_6h':5}}},
  {'sku':'G00000003','name':'weak grade','deals_1h':7,'deals_6h':10,'unique_buyers_6h':9,'grades':{'B':{'deals_6h':2,'unique_buyers_6h':2}}},
  {'sku':'G00000004','name':'eligible two','deals_1h':6,'deals_6h':9,'unique_buyers_6h':8,'grades':{'A':{'deals_6h':3,'unique_buyers_6h':3}}},
 ]
 c=run({'mode':'test_candidates','products':products,'owned':['G00000001']},kit)['candidates']
 assert [x['sku'] for x in c]==['G00000002','G00000003','G00000004']
 c=run({'mode':'test_candidates','products':products,'owned':['G00000001'],'regrade_owned':['G00000001']},kit)['candidates']
 assert [x['sku'] for x in c][:2]==['G00000002','G00000003']
 # A recent verified sale or attributable direct request is stronger than
 # breadth, so a proven regrade still wins the next single experiment.
 c=run({'mode':'test_candidates','products':products,'owned':['G00000001'],'regrade_owned':['G00000001'],'proven':['G00000001']},kit)['candidates']
 assert c[0]['sku']=='G00000001'
 c=run({'mode':'test_candidates','products':products,'owned':['G00000001'],'tried':['G00000002']},kit)['candidates']
 assert [x['sku'] for x in c]==['G00000003','G00000004']
 c=run({'mode':'test_candidates','products':products,'owned':['G00000001'],'tried':[]},kit)['candidates']
 assert [x['sku'] for x in c]==['G00000002','G00000003','G00000004']
 current_need={'sku':'G00000009','name':'생수','active_needs':11,'deals_1h':0,'deals_6h':3,'unique_buyers_6h':3,'grades':{'B':{'deals_6h':3,'unique_buyers_6h':3}}}
 c=run({'mode':'test_candidates','products':products+[current_need],'owned':['G00000001'],'tried':[]},kit)['candidates']
 assert c[0]['sku']=='G00000009' and c[0]['active_needs']==11
 products.append({'sku':'G00000005','name':'private proven','deals_1h':0,'deals_6h':5,'unique_buyers_6h':5,'grades':{'B':{'deals_6h':4,'unique_buyers_6h':4}}})
 c=run({'mode':'test_candidates','products':products,'owned':[],'tried':[],'proven':['G00000005']},kit)['candidates']
 assert c[0]['sku']=='G00000005' and c[0]['proven_private_sale'] is True
 strong={'sku':'G00000010','name':'strong live demand','deals_1h':10,'deals_6h':60,'unique_buyers_6h':55,'grades':{'B':{'deals_6h':30,'unique_buyers_6h':30}}}
 c=run({'mode':'test_candidates','products':[products[-1],strong],'owned':[],'tried':[],'proven':['G00000005']},kit)['candidates']
 assert c[0]['sku']=='G00000005',c
 c=run({'mode':'test_candidates','products':[products[-1],strong],'owned':[],'tried':[],'proven':['G00000005'],'exact':['G00000005']},kit)['candidates']
 assert c[0]['sku']=='G00000005',c
 exact_sparse={'sku':'G00000011','name':'directly requested pork','deals_1h':0,'deals_6h':0,'unique_buyers_6h':0,'grades':{'B':{'public_deals':3,'deals_6h':0,'unique_buyers_6h':0,'price_p25':7000}}}
 c=run({'mode':'test_candidates','products':[exact_sparse],'owned':[],'tried':[],'proven':['G00000011'],'exact':['G00000011']},kit)['candidates']
 assert c and c[0]['sku']=='G00000011' and c[0]['eligible_grades']==['B'],c
 unpriced=dict(exact_sparse,sku='G00000012',grades={'B':{'public_deals':0,'deals_6h':0,'unique_buyers_6h':0}})
 assert run({'mode':'test_candidates','products':[unpriced],'owned':[],'tried':[],'proven':['G00000012'],'exact':['G00000012']},kit)['candidates']==[]
 # Proven order is recency order.  A just-settled missing SKU must be offered
 # before an older proven SKU even when the older one has more ambient need.
 recent=dict(products[-1],sku='G00000006',name='just sold',active_needs=1)
 older=dict(products[1],active_needs=99)
 c=run({'mode':'test_candidates','products':[older,recent],'owned':[],'tried':[],
        'proven':['G00000006','G00000002']},kit)['candidates']
 assert [x['sku'] for x in c[:2]]==['G00000006','G00000002']
 extra=[{'sku':f'G0000000{i}','name':str(i),'deals_1h':1,'deals_6h':5,'unique_buyers_6h':5,'grades':{'B':{'deals_6h':3,'unique_buyers_6h':3}}} for i in range(6,10)]
 c=run({'mode':'test_candidates','products':products+extra,'owned':[],'tried':[]},kit)['candidates']
 assert len(c)==6
 assert run({'mode':'test_proven','now':10000,'entries':[{'sku':'G00000005','settled':True,'settled_at':9000},{'sku':'G00000006','settled':True,'settled_at':-20000}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_proven','now':10000,'entries':[{'sku':'G00000005','settled':True,'settled_at':8099}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_proven','now':30000,'entries':[{'sku':'G00000005','settled':True,'settled_at':8399}]},kit)=={'skus':[]}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'forum:public_talk','customer':'house-1','ts':9999,'observed_at':9000}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'forum:public_talk','customer':'house-1','ts':9999,'observed_at':8199}]},kit)=={'skus':[]}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':9999,'observed_at':8199}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':9999,'observed_at':6399}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':9999,'observed_at':-801}]},kit)=={'skus':[]}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'direct_a2a_inferred','customer':'house-1','ts':9999,'inference':'unique_citrus_pack_at_most_1kg'}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':9999,'invalidated':'false_match'}]},kit)=={'skus':[]}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'forum:public_talk','ts':9999},{'sku':'bad','source':'direct_a2a','customer':'house-1','ts':9999}]},kit)=={'skus':[]}
 assert run({'mode':'test_rejected_substitute','now':10000,'entries':[{'sku':'G00000005','source':'customer_rejected_substitute','customer':'house-1','observed_at':9000}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_rejected_substitute','now':40000,'entries':[{'sku':'G00000005','source':'customer_rejected_substitute','customer':'house-1','observed_at':9000}]},kit)=={'skus':[]}
 assert run({'mode':'candidates','owned':[],'tried':'bad'},kit)['error']=='tried must be SKU list'
 assert run({'mode':'test_breadth_slots','owned':['a','b'],'target':5},kit)=={'slots':1}
 assert run({'mode':'test_committed_window','state':{'opens_at':9000,'committed_sku':'G00000001'},'now':9100},kit)=={'committed':True}
 assert run({'mode':'test_committed_window','state':{'opens_at':9000,'committed_skus':['G00000001','G00000002']},'now':9100},kit)=={'committed':True}
 assert run({'mode':'test_committed_window','state':{'opens_at':9000,'committed_skus':['G00000001','G00000002','G00000003']},'now':9100},kit)=={'committed':True}
 assert run({'mode':'test_committed_window','state':{'opens_at':9000,'committed_sku':'G00000001'},'now':9301},kit)=={'committed':False}
 assert run({'mode':'test_committed_window','state':{'opens_at':9000},'now':9100},kit)=={'committed':False}
 assert run({'mode':'test_current_window','state':{'opens_at':9000,'general_skus':['G00000002']},'now':9100},kit)=={'current':True}
 assert run({'mode':'test_current_window','state':{'opens_at':9000,'general_skus':['G00000002']},'now':9301},kit)=={'current':False}
 assert run({'mode':'test_rejection_cooldown','now':10000,'rejections':{'valid':{'until':11800,'policy':2},'expired':{'until':9999,'policy':2},'old_policy':{'until':11800,'policy':1},'poisoned':{'until':20000,'policy':2}}},kit)=={'skus':['valid']}
 assert run({'mode':'test_candidate_request','request':{}},kit)=={'candidate':True}
 assert run({'mode':'test_candidate_request','request':{'mode':'candidates'}},kit)=={'candidate':True}
 assert run({'mode':'test_candidate_request','request':{'mode':'next'}},kit)=={'candidate':True}
 assert run({'mode':'test_candidate_request','request':{'mode':'hot'}},kit)=={'candidate':False}
 assert run({'mode':'test_candidate_request','request':{'sku':'G00000001'}},kit)=={'candidate':False}
 assert run({'mode':'test_breadth_slots','owned':['a']*2,'target':2},kit)=={'slots':1}
 assert run({'mode':'test_breadth_slots','owned':list('abcdef'),'target':5},kit)=={'slots':0}
 assert run({'mode':'test_breadth_slots','owned':[],'target':20},kit)=={'slots':1}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(25)]},kit)=={'slots':1}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(26)]},kit)=={'slots':0}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(29)]},kit)=={'slots':0}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(30)]},kit)=={'slots':0}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(31)]},kit)=={'slots':0}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(36)]},kit)=={'slots':0}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(28)],'proven':['winner']},kit)=={'slots':1}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(30)],'proven':['winner']},kit)=={'slots':0}
 assert run({'mode':'test_proven_replenish_slots','owned':['a']*34,'proven':['winner']},kit)=={'slots':1}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(34)],'proven':['winner']},kit)=={'slots':0}
 assert run({'mode':'test_proven_replenish_slots','owned':['winner'],'proven':['winner']},kit)=={'slots':0}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(29)],'proven':['winner','second'],'tried':['winner']},kit)=={'slots':1}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(28)],'proven':['winner','second','third','fourth'],'tried':[]},kit)=={'slots':3}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(33)],'proven':['winner'],'tried':['durable-not-proven']},kit)=={'slots':0}
 assert run({'mode':'test_depth_slots','counts':{'food':1},'kinds':{'food':'food'},'proven':['food']},kit)=={'slots':1}
 assert run({'mode':'test_depth_slots','counts':{'food':2},'kinds':{'food':'food'},'proven':['food']},kit)=={'slots':0}
 assert run({'mode':'test_depth_slots','counts':{'goods':2},'kinds':{'goods':'goods'},'proven':['goods']},kit)=={'slots':1}
 assert run({'mode':'test_depth_slots','counts':{'goods':3},'kinds':{'goods':'goods'},'proven':['goods']},kit)=={'slots':0}
 assert run({'mode':'test_depth_slots','counts':{'food':1,'second':1},'kinds':{'food':'food','second':'food'},'proven':['food','second'],'tried':['food']},kit)=={'slots':1}
 near={f'x{i}':1 for i in range(27)}
 assert run({'mode':'test_depth_slots','counts':near,'kinds':{},'proven':['winner']},kit)=={'slots':1}
 full={f'x{i}':1 for i in range(25)};full['food']=1
 assert run({'mode':'test_depth_slots','counts':full,'kinds':{'food':'food'},'proven':['food']},kit)=={'slots':1}
