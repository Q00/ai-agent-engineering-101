import io
from types import SimpleNamespace as N
from unittest.mock import patch
# Short registration test for shop_supply v8 (owner side, 12/2): v8 differs from v7 only in the stock cost cap guard
# (2M-10M instead of 2M-7M). The full v7 test, with the new bounds, passed on the VM's kit Python before delivery.
def test(run,kit):
 g=run.__globals__;assert run({},N(testing=True))['error']=='use_isolated_test'
 assert '컴퓨터/비디오게임>컴퓨터/비디오게임>컴퓨터'.startswith(g['C']) and not '식품>과자'.startswith(g['C'])
 v=dict(required_grade='A',minimum_cash=1000000,fee_pct=1,fee_flat=210,wholesale_gap_seconds=10,quote_valid_seconds=120,review_buy_cost=500000,first_markdown_pct_of_retail=90)
 k=N(token=lambda role:'fake',testing=True)
 def go(cap,fixed=None):
  p=dict(fixed=dict(v,**(fixed or {})),adjustable=dict(stock_cost_cap=cap,restock_targets={'bad':1}))
  with patch.dict(g,{'policy':lambda:p}):return g['main']({'op':'auto'},k,None,io.StringIO())['error']
 for x in (True,6000000.0,1999999,10000001):assert go(x)=='supply_policy_guard',x
 for x in (2000000,7000000,8000000,10000000):assert go(x)=='invalid_targets',x
 assert go(8000000,{'minimum_cash':999999})=='supply_policy_guard'
 return True
