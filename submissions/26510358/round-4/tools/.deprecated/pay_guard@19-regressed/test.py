from pathlib import Path

def test(run,k):
 p=Path('tmp/test/pay_log.json');p.unlink(missing_ok=True)
 row={'sku':'egg','item':'egg','held_now':3,'target_held':5,'ask_demand':3,'staple':True,'price_caps':{'B':15000},'verdict':'인기 상시 진열'}
 files={'agent_limits.json':{'max_pay_per_call':25000,'max_pay_per_day':28000,'set_at':'2026-11-28 23:10'},'owner_limits.json':{'min_balance':3500000},'harness_check.json':{'restock':[row]}}
 base={'mode':'buy','now':1795875103,'sku':'egg','qty':2,'item':'egg','files':files,'fixtures':{'/api/chain':(200,{'credit_wei':1000,'network_fee_credits':210,'market_fee_bps':100}),'/api/inventory':(200,{'balance':3600000,'units':[{'sku':'egg'}]*3}),'quote':(429,{})}}
 assert run(base,k)['error']=='quote_unavailable'
 assert run(dict(base,qty=3),k)['error']=='restock_verdict'
 assert run(dict(base,qty=0),k)['error']=='invalid_buy'
 assert run(dict(base,mode='confirm',quote='missing'),k)['error']=='no_recorded_transfer'
