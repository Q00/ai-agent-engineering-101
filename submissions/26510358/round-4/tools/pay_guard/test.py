from pathlib import Path

def test(run,k):
 p=Path('tmp/test/pay_log.json');p.unlink(missing_ok=True)
 row={'sku':'egg','item':'egg','name':'계란','held_now':3,'target_held':5,'ask_demand':3,'staple':True,'price_caps':{'B':15000},'verdict':'인기 상시 진열'}
 a={'mode':'buy','now':1795875103,'sku':'egg','qty':2,'item':'egg','files':{'agent_limits.json':{'max_pay_per_call':25000,'max_pay_per_day':28000,'set_at':'2026-11-28 23:10'},'owner_limits.json':{'min_balance':3500000,'max_pay_per_call':472180},'harness_check.json':{'restock':[row]}},'fixtures':{'/api/chain':(200,{'credit_wei':1000,'network_fee_credits':210,'market_fee_bps':100}),'/api/inventory':(200,{'balance':3600000,'units':[{'sku':'egg'}]*3}),'quote':(429,{})}}
 assert run(a,k)['error']=='quote_unavailable'
 assert run(dict(a,qty=3),k)['error']=='restock_verdict'
 fresh=dict(row,staple=False)
 assert run(dict(a,files=dict(a['files'],**{'harness_check.json':{'restock':[fresh]}})),k)['error']=='restock_verdict'
 live=dict(a['fixtures'],**{'/api/inventory':(200,{'balance':3600000,'units':[{'sku':'egg'}]*5})})
 assert run(dict(a,fixtures=live),k)['error']=='restock_verdict'
 assert run(dict(a,qty=0),k)['error']=='invalid_buy'
 assert run(dict(a,mode='confirm',quote='missing'),k)['error']=='no_recorded_transfer'
 unit_row={'sku':'egg','item':'egg','name':'계란','held_now':0,'target_held':1,'ask_demand':1,'staple':True,'price_caps':{'B':1500},'verdict':'인기 상시 진열'}
 unit_files=dict(a['files'],**{'harness_check.json':{'restock':[unit_row]}})
 unit_quote=(402,{'quote':'q-unit','total':1310,'goods':1280,'storage':30,'pay':{'wei':1310000,'to':'0x'+'1'*40,'data':'0x'},'units':[{'unit':'u1','sku':'egg','grade':'B','cost':1280}]})
 unit_fixtures={'/api/chain':(200,{'credit_wei':1000,'network_fee_credits':100,'market_fee_bps':100}),'/api/inventory':(200,{'balance':3600000,'units':[]}), 'quote':unit_quote}
 unit_args={'mode':'buy','now':1795875103,'sku':'egg','qty':1,'item':'egg','files':unit_files,'fixtures':unit_fixtures}
 unit_result=run(unit_args,k)
 assert unit_result['error']=='below_unit_floor'
 assert unit_result['margin']=={'expected_net':1275,'goods_cost':1280,'storage':30,'network_fee':100,'shortfall':5,'grades':['B']}
 lot_row=dict(unit_row)
 lot_quote=(402,{'quote':'q-lot','total':1280,'goods':1250,'storage':30,'pay':{'wei':1280000,'to':'0x'+'1'*40,'data':'0x'},'units':[{'unit':'u1','sku':'egg','grade':'B','cost':1250}]})
 lot_fixtures={'/api/chain':(200,{'credit_wei':1000,'network_fee_credits':100,'market_fee_bps':100}),'/api/inventory':(200,{'balance':3600000,'units':[]}), 'quote':lot_quote}
 lot_result=run(dict(unit_args,fixtures=dict(lot_fixtures,quote=(429,{}))),k)
 assert lot_result['error']=='quote_unavailable'
 # storage and network fees do not create a separate lot-level rejection
 no_storage_quote=(429,{})
 no_storage_fixtures=dict(lot_fixtures,quote=no_storage_quote)
 no_storage_result=run(dict(unit_args,fixtures=no_storage_fixtures),k)
 assert no_storage_result['error']=='quote_unavailable'
 # negative storage must be rejected as an invalid quote
 negative_storage_quote=(402,{'quote':'q-negative-storage','total':1240,'goods':1250,'storage':-10,'pay':{'wei':1240000,'to':'0x'+'1'*40,'data':'0x'},'units':[{'unit':'u1','sku':'egg','grade':'B','cost':1250}]})
 negative_storage_result=run(dict(unit_args,fixtures=dict(lot_fixtures,quote=negative_storage_quote)),k)
 assert negative_storage_result['error']=='invalid_quote'
 lot_result=run(dict(unit_args,fixtures=lot_fixtures),k)
 assert lot_result['error']=='lot_margin'
 assert lot_result['margin']=={'expected_net':1275,'goods_cost':1250,'storage':30,'network_fee':100,'shortfall':75,'grades':['B']}
 allowed_quote=(402,{'quote':'q-storage-allowed','total':6000,'goods':1000,'storage':5000,'pay':{'wei':6000000,'to':'0x'+'1'*40,'data':'0x'},'units':[{'unit':'u1','sku':'egg','grade':'B','cost':1000}]})
 allowed_fixtures=dict(lot_fixtures,quote=allowed_quote,confirm=(200,{'units':[{'unit':'u1','sku':'egg','grade':'B','cost':1000}]}))
 allowed_result=run(dict(unit_args,fixtures=allowed_fixtures),k)
 assert allowed_result['ok'] is True
