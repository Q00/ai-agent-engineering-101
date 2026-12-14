def test(run,kit):
 import sys
 ns=run.__globals__;choose=ns['choose'];now=100
 units=[{'unit':'1','sku':'G159be1f8','grade':'B','expires_at':200},{'unit':'2','sku':'G159be1f8','grade':'A','expires_at':300}]
 lines=[{'sku':'G159be1f8','grade':'B','units':[{'unit':'1','price':1000}]},{'sku':'G159be1f8','grade':'A','units':[{'unit':'2','price':2000}]}]
 assert choose(units,set(),lines,now)[1]['unit']=='1'
 assert choose(units,{'1'},lines,now) is None
 assert choose(units,set(),lines,250) is None
