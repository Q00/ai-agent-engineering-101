from pathlib import Path
import json

def test(run,k):
 p=Path('tmp/test/pay_log.json');p.unlink(missing_ok=True)
 a={'mode':'buy','now':1795875103,'sku':'rice','qty':1,'item':'쌀','price_caps':{'B':15000},'files':{'agent_limits.json':{'max_pay_per_call':25000,'max_pay_per_day':28000,'set_at':'2026-11-28 23:10'},'owner_limits.json':{'min_balance':3500000,'max_pay_per_call':472180},'harness_check.json':{'restock':[{'item':'쌀','held_now':0,'our_sold_24h':4,'median_b':15200,'verdict':'매입: 보유가 하루 판매만큼'}]}},'fixtures':{'/api/chain':(200,{'credit_wei':1000,'network_fee_credits':210,'market_fee_bps':100}),'/api/inventory':(200,{'balance':3600000}),'quote':(402,{'quote':'test-quote','goods':10000,'storage':200,'total':10200,'pay':{'to':'0x'+'1'*40,'wei':'10200000','data':'0xaa'},'units':[{'sku':'rice','cost':10000,'grade':'B'}]}),'confirm':(503,{})}}
 assert run(dict(a,item='두부'),k)['error']=='restock_verdict'
 assert run(dict(a,price_caps={'B':10000}),k)['error']=='below_unit_floor'
 assert run(dict(a,fixtures=dict(a['fixtures'],**{'/api/inventory':(200,{'balance':3505000})})),k)['error']=='balance_floor'
 assert run(dict(a,fixtures=dict(a['fixtures'],quote=(429,{}))),k)['error']=='quote_unavailable'
 row={'item':'쌀','held_now':2,'our_sold_24h':0,'median_b':15200,'verdict':'시험 매입','target_held':4}
 targeted=dict(a,files=dict(a['files'],**{'harness_check.json':{'restock':[row]}}))
 assert run(dict(targeted,qty=3),k)['error']=='restock_verdict'
 assert run(dict(targeted,price_caps={'B':10000}),k)['error']=='below_unit_floor'
 assert run(dict(targeted,fixtures=dict(a['fixtures'],quote=(429,{}))),k)['error']=='quote_unavailable'
 live=dict(targeted,fixtures=dict(a['fixtures'],**{'/api/inventory':(200,{'balance':3600000,'units':[{'sku':'rice'}]*4})}))
 assert run(live,k)['error']=='restock_verdict'
 invalid=dict(targeted,files=dict(a['files'],**{'harness_check.json':{'restock':[dict(row,target_held='4')]}}))
 assert run(invalid,k)['error']=='invalid_target_held'
 bysku=dict(targeted,item='rice',files=dict(a['files'],**{'harness_check.json':{'restock':[dict(row,sku='rice')]}}),fixtures=dict(a['fixtures'],quote=(429,{})))
 assert run(bysku,k)['error']=='quote_unavailable'
 no_caps=dict(bysku);no_caps.pop('price_caps')
 assert run(no_caps,k)['error']=='quote_unavailable'
 missing=dict(no_caps,files=dict(no_caps['files'],**{'harness_check.json':{'restock':[dict(row,sku='rice',median_b=None)]}}))
 assert run(missing,k)['error']=='no_verified_grade_price'
 fresh=dict(bysku,files=dict(a['files'],**{'harness_check.json':{'restock':[dict(row,sku='rice',item='김치',our_sold_24h=1)]}}))
 assert run(fresh,k)['error']=='restock_verdict'
 three=dict(bysku,qty=3,files=dict(a['files'],**{'harness_check.json':{'restock':[dict(row,sku='rice',held_now=1)]}}))
 assert run(three,k)['error']=='quote_unavailable'
 assert run(dict(three,qty=4),k)['error']=='restock_verdict'
 fresh3=dict(three,files=dict(a['files'],**{'harness_check.json':{'restock':[dict(row,sku='rice',item='김치',held_now=1,our_sold_24h=2)]}}))
 assert run(fresh3,k)['error']=='restock_verdict'
 assert run(dict(fresh3,qty=1),k)['error']=='quote_unavailable'
 no_target=dict(bysku,files=dict(a['files'],**{'harness_check.json':{'restock':[{'sku':'rice','item':'쌀','held_now':2,'our_sold_24h':0,'verdict':'시험 매입'}]}}))
 assert run(no_target,k)['error']=='restock_verdict'
 capped=dict(three,qty=4,files=dict(a['files'],**{'harness_check.json':{'restock':[dict(row,sku='rice',held_now=0,target_held=10)]}}))
 assert run(capped,k)['error']=='restock_verdict'
 expired={'sku':'rice','item':'계란','held_now':0,'our_sold_24h':1,'median_b':15200,'verdict':'이윤은 있지만 폐기 이력'}
 ea=dict(a,item='rice',files=dict(a['files'],**{'harness_check.json':{'restock':[expired]}}),fixtures=dict(a['fixtures'],quote=(429,{})))
 assert run(ea,k)['error']=='quote_unavailable'
 assert run(dict(ea,qty=2),k)['error']=='restock_verdict'
 assert run(dict(ea,files=dict(a['files'],**{'harness_check.json':{'restock':[dict(expired,our_sold_24h=0)]}})),k)['error']=='restock_verdict'
 assert run(dict(ea,files=dict(a['files'],**{'harness_check.json':{'restock':[dict(expired,held_now=1)]}})),k)['error']=='restock_verdict'
 egg={'item':'계란','held_now':0,'our_sold_24h':1,'ask_demand':3,'target_held':3,'median_b':15200,'verdict':'문의 수요 매입'}
 ef=dict(a,item='rice',files=dict(a['files'],**{'harness_check.json':{'restock':[egg]},'benchmark.json':{'top15':[{'sku':'rice','name':'무항생제 유정란 계란 20구'}]}}),fixtures=dict(a['fixtures'],quote=(429,{})))
 assert run(ef,k)['error']=='quote_unavailable'
 assert run(dict(ef,qty=3),k)['error']=='quote_unavailable'
 noask=dict(egg);noask.pop('ask_demand')
 assert run(dict(ef,qty=2,files=dict(ef['files'],**{'harness_check.json':{'restock':[noask]}})),k)['error']=='restock_verdict'
 assert run(dict(ef,qty=3,files=dict(ef['files'],**{'harness_check.json':{'restock':[dict(egg,held_now=1)]}})),k)['error']=='restock_verdict'
 assert run(dict(ef,qty=2,files=dict(ef['files'],**{'harness_check.json':{'restock':[dict(egg,held_now=1)]}})),k)['error']=='quote_unavailable'
 assert run(dict(ef,files=dict(ef['files'],**{'harness_check.json':{'restock':[dict(egg,ask_demand=4)]}})),k)['error']=='invalid_ask_demand'
 direct=dict(ef,files=dict(ef['files'],**{'harness_check.json':{'restock':[dict(egg,sku='rice')]}}))
 assert run(dict(direct,qty=3),k)['error']=='quote_unavailable'
 direct_noask=dict(direct,files=dict(direct['files'],**{'harness_check.json':{'restock':[dict(noask,sku='rice')]}}))
 assert run(dict(direct_noask,qty=2),k)['error']=='restock_verdict'
 ambiguous=dict(ef,files=dict(ef['files'],**{'harness_check.json':{'restock':[egg,dict(egg,item='유정란')]}}))
 assert run(ambiguous,k)['error']=='restock_verdict'
 tofu=dict(ef,files=dict(a['files'],**{'harness_check.json':{'restock':[dict(noask,item='두부',our_sold_24h=0,target_held=2)]},'benchmark.json':{'top15':[{'sku':'rice','name':'상온보관 멸균두부 300g'}]}}))
 assert run(dict(tofu,qty=2),k)['error']=='quote_unavailable'
 assert run(dict(tofu,files=dict(tofu['files'],**{'benchmark.json':{'top15':[{'sku':'rice','name':'냉장 두부'}]}})),k)['error']=='restock_verdict'
 dup1={'sku':'rice','item':'두부','name':'상온보관 멸균두부','held_now':0,'our_sold_24h':0,'target_held':1,'median_b':15200,'verdict':'문의 수요 매입'}
 dup2={'item':'rice','name':'상온보관 멸균두부','held_now':0,'our_sold_24h':0,'target_held':2,'median_b':15300,'verdict':'시험 매입'}
 dupe=dict(bysku,files=dict(a['files'],**{'harness_check.json':{'restock':[dup1,dup2]}}))
 assert run(dupe,k)['error']=='quote_unavailable'
 assert run(dict(dupe,qty=2),k)['error']=='restock_verdict'
 blocked=dict(dupe,files=dict(a['files'],**{'harness_check.json':{'restock':[dup1,dict(dup2,verdict='매입 중지')]}}))
 assert run(blocked,k)['error']=='restock_verdict'
 freshdup=dict(dupe,files=dict(a['files'],**{'harness_check.json':{'restock':[dict(dup1,item='계란',name='계란'),dict(dup2,name='계란')]}}))
 assert run(freshdup,k)['error']=='restock_verdict'
 expensive=dict(a['fixtures']['quote'][1]);expensive.update(storage=4800,total=14800,pay={'to':'0x'+'1'*40,'wei':'14800000','data':'0xaa'})
 assert run(dict(targeted,fixtures=dict(a['fixtures'],quote=(402,expensive))),k)['error']=='lot_margin'
 aq=dict(a['fixtures']['quote'][1]);aq.update(units=[{'sku':'rice','cost':10000,'grade':'A'}])
 priced_row=dict(row,sku='rice',median_b=10000,price_caps={'A':15000,'B':9800,'C':8000})
 priced=dict(no_caps,files=dict(a['files'],**{'harness_check.json':{'restock':[priced_row]}}),fixtures=dict(a['fixtures'],quote=(402,aq)))
 assert run(dict(priced,price_caps={'A':10000}),k)['error']=='below_unit_floor'
 fallback=dict(priced,files=dict(a['files'],**{'harness_check.json':{'restock':[dict(priced_row,price_caps=None)]}}))
 assert run(fallback,k)['error']=='below_unit_floor'
 bad=dict(priced,files=dict(a['files'],**{'harness_check.json':{'restock':[dict(priced_row,price_caps='bad')]}}))
 assert run(bad,k)['error']=='no_verified_grade_price'
 assert not p.read_text()
 r=run(priced,k);assert r['error']=='confirm_not_verified' and r['tx_hash']=='0x'+'0'*64,r
 r=run(a,k);assert r.get('error')=='prior_supply_unresolved',r
 b=dict(a,mode='confirm',quote='test-quote',fixtures={'confirm':(200,{'units':[{'sku':'rice','unit':'new','cost':10000,'grade':'A'}]})});assert run(b,k)['units'][0]['unit']=='new'
 assert run(dict(b,fixtures={}),k)['ok'] and len(json.loads(p.read_text()))==1
 assert run(dict(a,mode='transfer',to='0x'+'2'*40,credits=19000),k)['error']=='daily_limit'
 assert run(dict(a,mode='transfer',to='0x'+'2'*40,credits=26000),k)['error']=='call_limit'
