def test(run,kit):
 assert run({'items':[]},kit)=={'waited':0,'total':0,'results':[]}
 assert run({},kit)['results']==[]
 assert run({'items':[{'sku':'x'}]},kit)['test'] is True
